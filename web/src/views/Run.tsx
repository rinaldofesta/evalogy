import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "@/api";
import { RunsTable } from "@/components/RunsTable";
import { Advanced } from "@/components/run/Advanced";
import { ConnectCard } from "@/components/run/ConnectCard";
import { ModelSelect } from "@/components/run/ModelSelect";
import { SuiteSelect } from "@/components/run/SuiteSelect";
import { SELECT_CLASS } from "@/components/run/shared";
import { SuiteSheet, withSuiteEdit } from "@/components/suite/SuiteSheet";
import { Button } from "@/components/ui/button";
import { RUN_COPY, SUITE_COPY } from "@/copy";
import { useAsync, useCatalog } from "@/hooks";
import { messageOf } from "@/lib/format";
import type { Plan, RunSpec } from "@/types";

const REPEAT_OPTIONS = Array.from({ length: 10 }, (_, index) => index + 1);

export default function Run() {
  const { catalog, error: catalogError, reload: reloadCatalog } = useCatalog();
  const [spec, setSpec] = useState<RunSpec | null>(null);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [planNonce, setPlanNonce] = useState(0);
  const [launching, setLaunching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const recent = useAsync(() => api.listRuns(false), []);
  const recentRows = useMemo(() => [...(recent.data ?? [])]
    .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at))
    .slice(0, 6), [recent.data]);

  useEffect(() => {
    if (!catalog) return;
    setSpec((current) => {
      if (current) return current;
      const numeric = (key: "k" | "seed", fallback: number) => {
        const raw = params.get(key);
        // `raw` guards the empty string too — Number("") is 0, which is finite, so
        // `k=&seed=` in the URL would otherwise silently launch with zero repeats.
        const value = raw ? Number(raw) : NaN;
        return Number.isFinite(value) ? value : fallback;
      };
      const engine = params.get("engine");
      return {
        model: params.get("model") ?? catalog.models[0]?.id ?? "",
        suite: catalog.suites.some((suite) => suite.name === params.get("suite"))
          ? params.get("suite") as string
          : catalog.defaults.suite,
        engine: engine === "llm" || engine === "deterministic" ? engine : catalog.defaults.engine,
        grader: params.has("grader") ? params.get("grader") || null : null,
        k: numeric("k", catalog.defaults.k),
        scaffold: params.get("scaffold") ?? catalog.defaults.scaffold,
        seed: numeric("seed", catalog.defaults.seed),
      };
    });
  }, [catalog, params]);

  useEffect(() => {
    if (!spec) return;
    let active = true;
    setPlan(null);
    setError(null);
    const timer = setTimeout(() => {
      api.dryRun(spec)
        .then((next) => { if (active) setPlan(next); })
        .catch((caught) => { if (active) setError(messageOf(caught)); });
    }, 300);
    return () => { active = false; clearTimeout(timer); };
  }, [spec, planNonce]);

  const suite = catalog?.suites.find((candidate) => candidate.name === spec?.suite);
  const provider = catalog?.providers.find((candidate) => candidate.id === plan?.provider);
  const connectionBlocker = plan?.blockers.find((blocker) => blocker.code === "not_connected");

  async function launch() {
    if (!spec || !plan?.ready || launching) return;
    setLaunching(true);
    setError(null);
    try {
      const run = await api.startRun(spec);
      navigate(`/reports/${run.id}`);
    } catch (caught) {
      setError(messageOf(caught));
      setLaunching(false);
    }
  }

  function connected() {
    reloadCatalog();
    setPlanNonce((nonce) => nonce + 1);
  }

  function manageSuites() {
    setParams((current) => withSuiteEdit(current, "new"));
  }

  if (!catalog || !spec) {
    return catalogError
      ? <p className="text-[13px] text-verdict-unreliable">{catalogError}</p>
      : <p className="text-[13px] text-faint">Loading…</p>;
  }

  // Advanced starts open only when the prefilled spec differs from the catalog defaults.
  const advancedInitiallyOpen = spec.engine !== catalog.defaults.engine || spec.grader !== null
    || spec.scaffold !== catalog.defaults.scaffold || spec.seed !== catalog.defaults.seed;
  const questions = suite?.questions ?? 0;
  const field = "grid gap-1.5";
  const label = "text-[12px] text-faint";

  return (
    <div>
      <h1 className="text-[28px] font-semibold tracking-tight">Run an evaluation</h1>
      <p className="mt-1 max-w-2xl text-[14px] text-muted-foreground">
        Ask a model every question in a suite several times. A question counts only if every attempt is right.
      </p>

      <section className="mt-8 rounded-lg border border-line bg-panel p-6">
        <div className="grid gap-5 md:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_120px]">
          <div className={field}>
            <span className={label}>Model</span>
            <ModelSelect models={catalog.models} providers={catalog.providers} value={spec.model}
              onChange={(model) => setSpec((current) => current && ({ ...current, model }))} />
          </div>
          <div className={field}>
            <span className="flex items-baseline justify-between">
              <span className={label}>Suite</span>
              <button type="button" className="text-[12px] text-muted-foreground hover:text-foreground" onClick={manageSuites}>
                {SUITE_COPY.manage}
              </button>
            </span>
            <SuiteSelect suites={catalog.suites} value={spec.suite}
              onChange={(next) => setSpec((current) => current && ({ ...current, suite: next }))}
              onManage={manageSuites} />
          </div>
          <div className={field}>
            <span className={label}>Attempts each</span>
            <select
              aria-label={RUN_COPY.repeatsLabel}
              className={SELECT_CLASS}
              value={spec.k}
              onChange={(event) => setSpec((current) => current && ({ ...current, k: Number(event.target.value) }))}
            >
              {REPEAT_OPTIONS.map((k) => <option key={k}>{k}</option>)}
            </select>
          </div>
        </div>

        <Advanced spec={spec} models={catalog.models} scaffolds={catalog.scaffolds} initialOpen={advancedInitiallyOpen}
          onChange={(patch) => setSpec((current) => current && ({ ...current, ...patch }))} />

        <div className="mt-6 border-t border-line pt-5">
          {connectionBlocker && provider ? (
            <div>
              <p className="text-[13px] text-verdict-unreliable" role="alert">{connectionBlocker.message}</p>
              <ConnectCard provider={provider} onConnected={connected} />
            </div>
          ) : (
            <div className="flex flex-wrap items-center justify-between gap-4">
              <p className="text-[13px] text-muted-foreground">
                {questions > 0
                  ? <><span className="font-mono text-foreground">{questions} × {spec.k}</span> = {questions * spec.k} answers to grade</>
                  : `${spec.k} attempts per question`}
                <span className="text-faint"> · nothing leaves this machine except the model calls</span>
              </p>
              <Button size="lg" onClick={launch} disabled={!plan?.ready || launching}>
                {launching ? RUN_COPY.running : "Start run"}
              </Button>
            </div>
          )}
          {(error || (plan?.blockers.length ?? 0) > 0) && (
            <div className="mt-3 grid gap-1 text-[13px] text-verdict-unreliable" role="alert">
              {error && <p>{error}</p>}
              {plan?.blockers.filter((blocker) => blocker !== connectionBlocker).map((blocker) => <p key={`${blocker.code}-${blocker.message}`}>{blocker.message}</p>)}
            </div>
          )}
        </div>
      </section>

      <section className="mt-14">
        <div className="mb-3 flex items-baseline justify-between border-b border-line pb-2">
          <h2 className="text-[15px] font-semibold tracking-tight">Recent reports</h2>
          <Link to="/reports" className="text-[13px] text-muted-foreground hover:text-foreground">All reports →</Link>
        </div>
        {recent.loading && <p className="text-[13px] text-faint">Loading…</p>}
        {recent.error && <p className="text-[13px] text-verdict-unreliable">{recent.error}</p>}
        {!recent.loading && !recent.error && (recentRows.length
          ? <RunsTable runs={recentRows} />
          : <p className="text-[13px] text-faint">No reports yet. Your first run will appear here.</p>)}
      </section>

      <SuiteSheet
        onSaved={(suiteName) => setSpec((current) => current && ({ ...current, suite: suiteName }))}
        onDeleted={(deletedName) => setSpec((current) => current && current.suite === deletedName
          ? { ...current, suite: catalog.defaults.suite }
          : current)}
      />
    </div>
  );
}
