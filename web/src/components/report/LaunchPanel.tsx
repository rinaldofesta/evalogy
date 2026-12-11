import { Fragment, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/api";
import { CONDITIONS, FAMILIES, LAYERS, LEVEL_LABEL, conditionLabel, familyLabel } from "@/components/organisation/families";
import { cn } from "@/lib/utils";
import type { ComparisonResult, Run, RunBreakdown } from "@/types";

const ORDER = CONDITIONS.map((condition) => condition.id as string);
const pct = (value: number) => `${Math.round(value * 100)}%`;
const pText = (value: number) => (value < 0.0001 ? "p < 0.0001" : `p = ${value.toFixed(4)}`);
const points = (value: number) => `${value >= 0 ? "+" : "−"}${Math.abs(Math.round(value * 100))}`;

/** The runs started together with this one, ordered by condition. */
export function useLaunch(launch: string | null | undefined, status: string | undefined): Run[] {
  const [runs, setRuns] = useState<Run[]>([]);
  useEffect(() => {
    if (!launch) { setRuns([]); return; }
    let active = true;
    const load = () => api.listRuns(true).then((all) => {
      if (!active) return;
      setRuns(all.filter((other) => other.request.launch === launch)
        .sort((a, b) => ORDER.indexOf(a.request.condition ?? "none") - ORDER.indexOf(b.request.condition ?? "none")));
    }).catch(() => undefined);
    void load();
    const timer = setInterval(load, 10_000);
    return () => { active = false; clearInterval(timer); };
  }, [launch, status]);
  return runs;
}

const STATUS: Record<string, string> = {
  queued: "waiting", running: "running", completed: "complete",
  failed: "void, not a result", interrupted: "void, not a result", void: "void, not a result",
};

/** Every condition of the launch, with its status, and the effect of each against No help. */
export function LaunchPanel({ run, runs }: { run: Run; runs: Run[] }) {
  if (runs.length < 2) return null;
  const baseline = runs.find((other) => (other.request.condition ?? "none") === "none");
  const treated = runs.filter((other) => other !== baseline);
  return (
    <section className="mb-10 rounded-lg border border-line bg-panel p-5" aria-label="launch">
      <h2 className="text-[13px] font-semibold tracking-tight">This launch: {runs.length} run conditions, same model and questions</h2>
      <ul className="mt-3 grid gap-1.5 text-[13px]">
        {runs.map((other) => {
          const isVoid = ["failed", "interrupted", "void"].includes(other.status);
          return (
            <li key={other.id} className="flex flex-wrap items-baseline gap-x-3">
              {other.id === run.id
                ? <span className="font-medium">{conditionLabel(other.request.condition)}</span>
                : <Link className="underline underline-offset-2" to={`/reports/${other.id}`}>{conditionLabel(other.request.condition)}</Link>}
              <span className={cn("text-[12px]", isVoid ? "text-verdict-unreliable" : "text-faint")}>{STATUS[other.status] ?? other.status}</span>
              {other.status === "completed" && other.verdict && (
                <span className="font-mono text-[12px] text-muted-foreground">pass^{other.request.k} {pct(other.verdict.pass_k_rate)}</span>
              )}
              {isVoid && (
                <Link className="text-[12px] underline underline-offset-2" to={`/?${relaunch(other)}`}>Relaunch this condition</Link>
              )}
            </li>
          );
        })}
      </ul>
      {baseline && treated.map((other) => (
        <Effect key={other.id} baseline={baseline} treated={other} />
      ))}
    </section>
  );
}

function relaunch(run: Run): string {
  const { model, suite, k, seed } = run.request;
  return new URLSearchParams({ model, suite, k: String(k), seed: String(seed) }).toString();
}

function Effect({ baseline, treated }: { baseline: Run; treated: Run }) {
  const [comparison, setComparison] = useState<ComparisonResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const ready = baseline.status === "completed" && treated.status === "completed";
  useEffect(() => {
    if (!ready) return;
    api.compareRuns(baseline.id, treated.id, "condition").then(setComparison).catch((caught) => setError(String(caught.message ?? caught)));
  }, [ready, baseline.id, treated.id]);
  const label = conditionLabel(treated.request.condition);
  if (!ready) {
    const voided = [baseline, treated].some((r) => ["failed", "interrupted", "void"].includes(r.status));
    return <p className="mt-4 text-[13px] text-muted-foreground">{label} against No help: {voided ? "no effect shown, a run is void." : "shown when both runs are complete."}</p>;
  }
  if (error) return <p className="mt-4 text-[13px] text-verdict-unreliable">{error}</p>;
  if (!comparison?.questions) return null;
  return <EffectSentence label={label} k={treated.request.k} comparison={comparison} />;
}

export function EffectSentence({ label, k, comparison }: { label: string; k: number; comparison: ComparisonResult }) {
  const q = comparison.questions!;
  if (!comparison.compatible) {
    return (
      <p className="mt-4 text-[13px] text-verdict-unreliable">
        {label} against No help: not comparable, {comparison.unexpected_dimensions.join(", ")} also differ.
      </p>
    );
  }
  const significant = q.p_value < 0.05;
  return (
    <div className="mt-4 border-t border-line pt-4">
      <p className="text-[12px] text-faint">{label} against No help · strict pass^{k}, question by question</p>
      <p className="mt-1 text-[22px] font-semibold tracking-tight">
        {pct(q.pass_k_a)} → {pct(q.pass_k_b)}
        <span className="ml-3 font-mono text-[15px] text-muted-foreground">
          {points(q.difference)} points (95% interval {points(q.ci_low)} to {points(q.ci_high)})
        </span>
      </p>
      <p className="mt-1.5 max-w-3xl text-[13px] leading-relaxed text-muted-foreground">
        {significant
          ? `${q.b_wins} questions pass every attempt only with this condition, ${q.a_wins} only without it. Exact paired test on those ${q.discordant} questions: ${pText(q.p_value)}.`
          : `No reliable difference: ${q.b_wins} questions pass only with this condition, ${q.a_wins} only without it (exact paired test, ${pText(q.p_value)}).`}
        {" "}{q.both_pass} pass under both, {q.both_fail} fail under both, out of {q.matched}.
      </p>
    </div>
  );
}

/** Strict pass^k per kind of question, grouped by ontology layer, one column per condition of the launch. */
export function FamilyBreakdown({ run, runs }: { run: Run; runs: Run[] }) {
  // Only a run on an organisation carries a run condition; a historical suite has no families.
  const columns = (runs.length > 1 ? runs : [run]).filter((r) => r.status === "completed" && r.request.condition);
  const [data, setData] = useState<Record<string, RunBreakdown>>({});
  const [missing, setMissing] = useState(false);
  const ids = columns.map((r) => r.id).join(",");
  useEffect(() => {
    let active = true;
    Promise.all(columns.map((r) => (r.breakdown ? Promise.resolve(r) : api.getRun(r.id)).then((full) => {
      if (!full.breakdown) throw new Error("no breakdown");
      return [r.id, full.breakdown] as const;
    })))
      .then((pairs) => { if (active) setData(Object.fromEntries(pairs)); })
      .catch(() => { if (active) setMissing(true); });
    return () => { active = false; };
  }, [ids]);
  if (missing || columns.length === 0 || columns.some((r) => !data[r.id])) return null;
  const first = data[columns[0].id];
  const k = run.request.k;
  const cell = (id: string, key: string, kind: "families" | "levels") => data[id][kind].find((row) => row.key === key);
  // A kind or level with dated questions shows them apart from the undated ones; one without shows nothing extra.
  const strata = (key: string, kind: "families" | "levels") => {
    const row = first[kind].find((r) => r.key === key);
    if (!row?.dated) return null;
    return (["dated", "undated"] as const).map((stratum) => row[stratum] && (
      <tr key={`${key}-${stratum}`} className="border-b border-line/60 text-[12px] text-muted-foreground">
        <td className="py-1 pl-4">{stratum}</td>
        <td className="py-1 text-right font-mono">{row[stratum].questions}</td>
        {columns.map((r) => {
          const value = cell(r.id, key, kind)?.[stratum];
          return <td key={r.id} className="py-1 text-right font-mono">{value ? pct(value.pass_k_rate) : "—"}</td>;
        })}
        {kind === "families" && <td />}
      </tr>
    ));
  };
  return (
    <section className="mt-12" aria-label="by kind of question">
      <h2 className="text-[15px] font-semibold tracking-tight">By kind of question</h2>
      <p className="mt-1 max-w-3xl text-[13px] leading-relaxed text-muted-foreground">
        Each kind of question tests one part of the ontology. A cell is the share of questions whose {k} attempts all passed. Questions that open with "As of a date" are also shown apart from the others.
      </p>
      <table className="mt-4 w-full text-[13px]">
        <thead>
          <tr className="border-b border-line text-left text-[12px] text-faint">
            <th className="py-2 font-normal">Kind</th>
            <th className="py-2 text-right font-normal">Questions</th>
            {columns.map((r) => <th key={r.id} className="py-2 text-right font-normal">{columns.length > 1 ? conditionLabel(r.request.condition) : `pass^${k}`}</th>)}
            <th className="py-2 pl-6 font-normal">Most common failure</th>
          </tr>
        </thead>
        {LAYERS.map((layer) => {
          const rows = first.families.filter((row) => (FAMILIES[row.key]?.layer ?? row.layer) === layer.id);
          if (!rows.length) return null;
          return (
            <tbody key={layer.id}>
              <tr><td colSpan={3 + columns.length} className="pt-4 pb-1 text-[12px] font-semibold uppercase tracking-wide text-faint">{layer.label}</td></tr>
              {rows.map((row) => {
                const cause = Object.entries(cell(columns[columns.length - 1].id, row.key, "families")?.failure_causes ?? {})[0];
                return (
                  <Fragment key={row.key}>
                  <tr className="border-b border-line/60">
                    <td className="py-1.5" title={FAMILIES[row.key]?.tests}>{familyLabel(row.key)}</td>
                    <td className="py-1.5 text-right font-mono text-muted-foreground">{row.questions}</td>
                    {columns.map((r) => {
                      const value = cell(r.id, row.key, "families");
                      return <td key={r.id} className="py-1.5 text-right font-mono">{value ? pct(value.pass_k_rate) : "—"}</td>;
                    })}
                    <td className="py-1.5 pl-6 text-[12px] text-muted-foreground">{cause ? `${cause[0].replace(/_/g, " ")} (${cause[1]})` : ""}</td>
                  </tr>
                  {strata(row.key, "families")}
                  </Fragment>
                );
              })}
            </tbody>
          );
        })}
      </table>
      <table className="mt-8 w-full text-[13px]">
        <thead>
          <tr className="border-b border-line text-left text-[12px] text-faint">
            <th className="py-2 font-normal">Level</th>
            <th className="py-2 text-right font-normal">Questions</th>
            {columns.map((r) => <th key={r.id} className="py-2 text-right font-normal">{columns.length > 1 ? conditionLabel(r.request.condition) : `pass^${k}`}</th>)}
          </tr>
        </thead>
        <tbody>
          {first.levels.map((row) => (
            <Fragment key={row.key}>
            <tr className="border-b border-line/60">
              <td className="py-1.5">{LEVEL_LABEL[row.key] ?? `Level ${row.key}`}</td>
              <td className="py-1.5 text-right font-mono text-muted-foreground">{row.questions}</td>
              {columns.map((r) => {
                const value = cell(r.id, row.key, "levels");
                return <td key={r.id} className="py-1.5 text-right font-mono">{value ? pct(value.pass_k_rate) : "—"}</td>;
              })}
            </tr>
            {strata(row.key, "levels")}
            </Fragment>
          ))}
        </tbody>
      </table>
    </section>
  );
}

const CLASS_LABEL: Record<string, string> = {
  rules: "Precedence rules",
  permissions: "Permissions",
  periods: "Existence-period boundaries",
  actions: "Actions",
  functions: "Functions",
  governance: "The whole Governance layer",
};

/** What this run's evaluation would stop detecting if the ontology lacked one class of elements. */
export function CoverageSection({ run }: { run: Run }) {
  const rows = run.breakdown?.coverage ?? [];
  if (!rows.length) return null;
  const failed = rows[0].failed_questions;
  return (
    <section className="mt-12" aria-label="what this evaluation would miss">
      <h2 className="text-[15px] font-semibold tracking-tight">What this evaluation would miss</h2>
      <p className="mt-1 max-w-3xl text-[13px] leading-relaxed text-muted-foreground">
        This run ({conditionLabel(run.request.condition)}) failed {failed} questions. If the ontology lacked a class of
        elements, the questions derived from it could not be asked, and their failures would go unseen. The last column
        compares with removing as many questions at random.
      </p>
      <table className="mt-4 w-full text-[13px]">
        <thead>
          <tr className="border-b border-line text-left text-[12px] text-faint">
            <th className="py-2 font-normal">Without</th>
            <th className="py-2 text-right font-normal">Questions removed</th>
            <th className="py-2 text-right font-normal">Failures hidden</th>
            <th className="py-2 text-right font-normal">At random</th>
            <th className="py-2 pl-6 font-normal">More than chance?</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.element_class} className="border-b border-line/60">
              <td className="py-1.5">{CLASS_LABEL[row.element_class] ?? row.element_class}</td>
              <td className="py-1.5 text-right font-mono text-muted-foreground">{row.removed_questions}</td>
              <td className="py-1.5 text-right font-mono">{row.lost}</td>
              <td className="py-1.5 text-right font-mono text-muted-foreground">{row.expected_lost.toFixed(1)}</td>
              <td className="py-1.5 pl-6 text-[12px] text-muted-foreground">
                {row.p === null ? "nothing removed" : row.p < 0.05 ? `yes, ${pText(row.p)}` : `no, ${pText(row.p)}`}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
