import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "@/api";
import { RunsTable } from "@/components/RunsTable";
import { Advanced } from "@/components/run/Advanced";
import { ConnectCard } from "@/components/run/ConnectCard";
import { ModelPicker } from "@/components/run/ModelPicker";
import { ProviderSetup } from "@/components/run/ProviderSetup";
import { SuiteChooser } from "@/components/run/SuiteChooser";
import { SELECT_CLASS } from "@/components/run/shared";
import { SuiteSheet, withSuiteEdit } from "@/components/suite/SuiteSheet";
import { Button } from "@/components/ui/button";
import { RUN_COPY, SUITE_COPY } from "@/copy";
import { useAsync, useCatalog, useDiscoveredModels } from "@/hooks";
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
        model: params.get("model") ?? "",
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
    if (!spec.model) { setPlan(null); return; }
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

  const groups = useDiscoveredModels(catalog?.providers, planNonce);
  // A keyless local server counts as in use only once it answered with models.
  const live = groups.filter((group) => group.provider.fields.some((field) => field.required) || group.models.length > 0);
  const activeProviders = live.map((group) => group.provider.id);
  const discovered = live.flatMap((group) => group.models.map((model) => ({ ...model, provider: group.provider.id, connected: true })));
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
  const label = "text-[12px] text-faint";
  const hasProvider = activeProviders.length > 0;

  return (
    <div>
      <h1 className="text-[28px] font-semibold tracking-tight">Run an evaluation</h1>
      <p className="mt-1 max-w-2xl text-[14px] leading-relaxed text-muted-foreground">
        Evalogy asks a model questions whose answers sit in company sources that sometimes disagree, several times each,
        and checks whether it is right every time. <Link to="/how-it-works" className="text-foreground underline underline-offset-2">How it works</Link>
      </p>

      <ol className="mt-10 grid gap-10">
        <Step n={1} title="Connect a provider" hint="Paste an API key, or the URL of a local server. Evalogy then asks the provider which models you can use.">
          <ProviderSetup providers={catalog.providers} active={activeProviders} onConnected={connected} />
        </Step>

        <Step n={2} title="Choose the model to test" hint={hasProvider ? "The list comes from your providers, so it is always current." : "Connect a provider first."} muted={!hasProvider}>
          {hasProvider && (
            <ModelPicker groups={live} value={spec.model}
              onChange={(model) => setSpec((current) => current && ({ ...current, model }))} />
          )}
        </Step>

        <Step n={3} title="Choose the test" hint="A suite is a set of questions about a fictional company whose records disagree on purpose. Pick one, and how many times each question is asked." muted={!spec.model}>
          <div className="flex items-baseline justify-between">
            <span className={label}>Suite</span>
            <button type="button" className="text-[12px] text-muted-foreground hover:text-foreground" onClick={manageSuites}>
              {SUITE_COPY.manage}
            </button>
          </div>
          <div className="mt-1.5">
            <SuiteChooser suites={catalog.suites} value={spec.suite}
              onChange={(next) => setSpec((current) => current && ({ ...current, suite: next }))} />
          </div>

          <div className="mt-6 grid gap-5 sm:grid-cols-[160px_1fr] sm:items-start">
            <label className="grid gap-1.5">
              <span className={label}>Attempts per question</span>
              <select
                aria-label={RUN_COPY.repeatsLabel}
                className={SELECT_CLASS}
                value={spec.k}
                onChange={(event) => setSpec((current) => current && ({ ...current, k: Number(event.target.value) }))}
              >
                {REPEAT_OPTIONS.map((k) => <option key={k}>{k}</option>)}
              </select>
            </label>
            <div className="rounded-md bg-raised px-4 py-3 text-[13px] leading-relaxed text-muted-foreground">
              <p className="font-medium text-foreground">What happens when you start</p>
              <ol className="mt-1.5 list-decimal space-y-1 pl-4">
                <li>The model gets tools to search the company's records and answers each of the {questions || "N"} questions.</li>
                <li>Each question is asked {spec.k} {spec.k === 1 ? "time" : "times"}, from scratch: {questions ? `${questions * spec.k} answers in all` : "every attempt is independent"}.</li>
                <li>Each answer is graded: right value, right sources read, refusal when the records cannot settle it.</li>
                <li>A question counts as reliable only if all {spec.k} attempts pass. The report opens when the run ends.</li>
              </ol>
            </div>
          </div>
          <Advanced spec={spec} models={discovered} scaffolds={catalog.scaffolds} initialOpen={advancedInitiallyOpen}
            onChange={(patch) => setSpec((current) => current && ({ ...current, ...patch }))} />

          <div className="mt-6 flex flex-wrap items-center justify-between gap-4 border-t border-line pt-5">
            <p className="text-[13px] text-muted-foreground">
              {spec.model
                ? <><span className="font-medium text-foreground">{spec.model}</span> · {questions > 0 ? `${questions} questions × ${spec.k} attempts = ${questions * spec.k} answers` : `${spec.k} attempts per question`}</>
                : "No model chosen yet."}
            </p>
            <Button size="lg" onClick={launch} disabled={!spec.model || !plan?.ready || launching}>
              {launching ? RUN_COPY.running : "Start run"}
            </Button>
          </div>
          {(error || (plan?.blockers.length ?? 0) > 0) && (
            <div className="mt-3 grid gap-1 text-[13px] text-verdict-unreliable" role="alert">
              {error && <p>{error}</p>}
              {plan?.blockers.map((blocker) => <p key={`${blocker.code}-${blocker.message}`}>{blocker.message}</p>)}
            </div>
          )}
          {connectionBlocker && provider && (
            <div className="mt-3"><ConnectCard provider={provider} onConnected={connected} /></div>
          )}
        </Step>
      </ol>

      <section className="mt-16">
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

function Step({ n, title, hint, muted, children }: { n: number; title: string; hint: string; muted?: boolean; children: React.ReactNode }) {
  return (
    <li className="grid gap-x-6 gap-y-3 md:grid-cols-[220px_1fr]">
      <div>
        <p className="flex items-center gap-2.5">
          <span className={muted ? "flex size-6 items-center justify-center rounded-full border border-line font-mono text-[12px] text-faint" : "flex size-6 items-center justify-center rounded-full bg-foreground font-mono text-[12px] text-background"}>{n}</span>
          <span className={muted ? "text-[15px] font-semibold tracking-tight text-faint" : "text-[15px] font-semibold tracking-tight"}>{title}</span>
        </p>
        <p className="mt-2 text-[12px] leading-relaxed text-faint">{hint}</p>
      </div>
      <div className={muted ? "pointer-events-none opacity-50" : ""}>{children}</div>
    </li>
  );
}
