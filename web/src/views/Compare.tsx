import { Link, useSearchParams } from "react-router-dom";
import { api } from "@/api";
import { Attempts, SplitBar, VerdictMark, percent } from "@/components/result";
import { conflictLabel } from "@/copy";
import { useAsync } from "@/hooks";
import { pValue, shortModel } from "@/lib/format";
import { attemptsOf } from "@/lib/outcomes";
import { cn } from "@/lib/utils";
import type { ComparisonResult, Probe, Run } from "@/types";

const ALPHA = 0.05;

function signed(points: number): string {
  if (points === 0) return "±0";
  return `${points > 0 ? "+" : "−"}${Math.abs(points)}`;
}

function Delta({ a, b }: { a: number; b: number }) {
  const points = Math.round((b - a) * 100);
  return <span className="font-mono text-[12px] text-muted-foreground">{signed(points)} pt</span>;
}

/** The paired 2×2: only the discordant cells carry evidence about which run is better. */
function PairTable({ counts, a, b }: { counts: ComparisonResult["overall"]; a: string; b: string }) {
  const cell = "px-4 py-3 text-right font-mono text-[15px]";
  return (
    <table className="border-collapse text-[13px]">
      <thead>
        <tr className="text-[12px] text-faint">
          <th />
          <th className="px-4 pb-2 text-right font-normal">{b} passes</th>
          <th className="px-4 pb-2 text-right font-normal">{b} fails</th>
        </tr>
      </thead>
      <tbody>
        <tr className="border-t border-line">
          <th className="py-3 pr-4 text-left text-[12px] font-normal text-faint">{a} passes</th>
          <td className={cn(cell, "text-muted-foreground")}>{counts.both_pass}</td>
          <td className={cn(cell, "bg-raised font-medium")}>{counts.a_wins}</td>
        </tr>
        <tr className="border-t border-line">
          <th className="py-3 pr-4 text-left text-[12px] font-normal text-faint">{a} fails</th>
          <td className={cn(cell, "bg-raised font-medium")}>{counts.b_wins}</td>
          <td className={cn(cell, "text-muted-foreground")}>{counts.both_fail}</td>
        </tr>
      </tbody>
    </table>
  );
}

function verdictSentence(counts: ComparisonResult["overall"], a: string, b: string): { text: string; significant: boolean } {
  if (counts.discordant === 0) return { text: "No reliable difference: both runs got the same attempts right.", significant: false };
  if (counts.p_value >= ALPHA) {
    return { text: `No reliable difference. They disagree on ${counts.discordant} attempts, which is within chance.`, significant: false };
  }
  const better = counts.b_wins > counts.a_wins ? b : a;
  const wins = Math.max(counts.a_wins, counts.b_wins);
  return { text: `${better} is better. It wins ${wins} of the ${counts.discordant} attempts where the runs disagree.`, significant: true };
}

function changedProbes(a: Run, b: Run): { id: string; type: string; before: Probe; after: Probe }[] {
  const left = new Map(a.report!.probes.map((probe) => [probe.probe_id, probe]));
  return b.report!.probes.flatMap((after) => {
    const before = left.get(after.probe_id);
    if (!before || before.epochs_passed === after.epochs_passed) return [];
    return [{ id: after.probe_id, type: after.conflict_type, before, after }];
  }).sort((x, y) =>
    Math.abs(y.after.mean_pass - y.before.mean_pass) - Math.abs(x.after.mean_pass - x.before.mean_pass) || x.id.localeCompare(y.id));
}

export default function Compare() {
  const [params] = useSearchParams();
  const aId = params.get("a") ?? "";
  const bId = params.get("b") ?? "";
  const state = useAsync(
    () => Promise.all([api.getRun(aId), api.getRun(bId), api.compareRuns(aId, bId)])
      .then(([a, b, comparison]) => ({ a, b, comparison })),
    [aId, bId],
  );

  if (!aId || !bId) return <p className="text-[13px] text-muted-foreground">Pick two reports on the <Link className="underline" to="/reports">Reports</Link> page.</p>;
  if (state.loading) return <p className="text-[13px] text-faint">Comparing…</p>;
  if (state.error || !state.data) return <p className="text-[13px] text-verdict-unreliable" role="alert">{state.error ?? "Comparison failed."}</p>;

  const { a, b, comparison } = state.data;
  if (!a.report || !b.report || !a.verdict || !b.verdict) return <p className="text-[13px] text-muted-foreground">Both runs must be completed reports.</p>;

  const nameA = shortModel(a.request.model);
  const nameB = a.request.model === b.request.model ? `${shortModel(b.request.model)} (B)` : shortModel(b.request.model);
  const labelA = a.request.model === b.request.model ? `${nameA} (A)` : nameA;
  const sentence = verdictSentence(comparison.overall, labelA, nameB);
  const changed = changedProbes(a, b);
  const categories = new Map(comparison.categories.map((category) => [category.key, category]));
  const keys = [...new Set([...a.report.categories.map((c) => c.key), ...b.report.categories.map((c) => c.key)])];

  return (
    <div>
      <nav className="mb-6 text-[12px] text-faint" aria-label="breadcrumb">
        <Link to="/reports" className="hover:text-foreground">Reports</Link>
        <span className="mx-1.5">/</span>
        <span>Compare</span>
      </nav>

      <div className="grid gap-px overflow-hidden rounded-lg border border-line bg-line md:grid-cols-2">
        {[{ run: a, role: "Baseline", name: labelA }, { run: b, role: "Candidate", name: nameB }].map(({ run, role, name }) => (
          <Link key={run.id} to={`/reports/${run.id}`} className="bg-panel p-5 hover:bg-raised/50">
            <p className="text-[12px] text-faint">{role}</p>
            <p className="mt-1 text-[17px] font-semibold tracking-tight">{name}</p>
            <p className="text-[12px] text-muted-foreground">{run.request.suite} · k={run.request.k}</p>
            <div className="mt-4 flex items-end justify-between gap-4">
              <VerdictMark verdict={run.verdict!.label} />
              <div className="text-right">
                <span className="font-mono text-[24px] leading-none font-medium">{percent(run.verdict!.pass_k_rate)}</span>
                <span className="ml-1 text-[12px] text-faint">pass^{run.request.k}</span>
              </div>
            </div>
          </Link>
        ))}
      </div>

      {!comparison.compatible && (
        <p className="mt-4 text-[13px] text-verdict-inconsistent" role="status">
          Not a clean comparison: {comparison.unexpected_dimensions.join(", ")} also differ{comparison.unexpected_dimensions.length === 1 ? "s" : ""}.
        </p>
      )}

      <section className="mt-12 grid gap-10 md:grid-cols-[1fr_auto]">
        <div>
          <p className={cn("text-[24px] leading-snug font-semibold tracking-tight", !sentence.significant && "text-muted-foreground")}>
            {sentence.text}
          </p>
          <p className="mt-3 max-w-lg text-[13px] leading-relaxed text-muted-foreground">
            Paired by question and attempt: {comparison.overall.matched} pairs.
            Exact McNemar test on the {comparison.overall.discordant} pairs where one run passed and the other failed,
            p = {pValue(comparison.overall.p_value)}.
            {comparison.overall.dropped.length > 0 && ` ${comparison.overall.dropped.length} attempts had no match and were left out.`}
          </p>
          {comparison.changed_dimensions.length > 0 && (
            <p className="mt-2 text-[12px] text-faint">Changed: {comparison.changed_dimensions.join(", ")}</p>
          )}
        </div>
        <PairTable counts={comparison.overall} a={labelA} b={nameB} />
      </section>

      <section className="mt-14">
        <h2 className="mb-4 border-b border-line pb-2 text-[15px] font-semibold tracking-tight">By question type</h2>
        <table className="w-full border-collapse text-[13px]">
          <thead>
            <tr className="text-left text-[12px] text-faint">
              <th className="pb-2 font-normal">Type</th>
              <th className="pb-2 text-right font-normal">{labelA}</th>
              <th className="pb-2 pl-3 font-normal"><span className="sr-only">baseline bar</span></th>
              <th className="pb-2 text-right font-normal">{nameB}</th>
              <th className="pb-2 pl-3 font-normal"><span className="sr-only">candidate bar</span></th>
              <th className="pb-2 text-right font-normal">Change</th>
              <th className="pb-2 pl-6 text-right font-normal">p</th>
            </tr>
          </thead>
          <tbody>
            {keys.map((key) => {
              const left = a.report!.categories.find((c) => c.key === key);
              const right = b.report!.categories.find((c) => c.key === key);
              const pair = categories.get(key);
              return (
                <tr key={key} className="border-t border-line/70">
                  <td className="py-2.5">{conflictLabel(key)}</td>
                  <td className="py-2.5 text-right font-mono">{percent(left?.pass_k_rate)}</td>
                  <td className="py-2.5 pl-3">{left && <SplitBar passK={left.pass_k_rate} mean={left.mean_rate} className="w-16" />}</td>
                  <td className="py-2.5 text-right font-mono">{percent(right?.pass_k_rate)}</td>
                  <td className="py-2.5 pl-3">{right && <SplitBar passK={right.pass_k_rate} mean={right.mean_rate} className="w-16" />}</td>
                  <td className="py-2.5 text-right">{left && right ? <Delta a={left.pass_k_rate} b={right.pass_k_rate} /> : "—"}</td>
                  <td className={cn("py-2.5 pl-6 text-right font-mono text-[12px]", pair && pair.p_value < ALPHA ? "font-medium" : "text-faint")}>
                    {pair ? pValue(pair.p_value) : "—"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>

      <section className="mt-14">
        <h2 className="mb-4 border-b border-line pb-2 text-[15px] font-semibold tracking-tight">
          Questions that changed <span className="ml-1 font-mono text-[12px] font-normal text-faint">{changed.length}</span>
        </h2>
        {changed.length === 0 ? (
          <p className="text-[13px] text-faint">Every question passed the same number of attempts in both runs.</p>
        ) : (
          <table className="w-full border-collapse text-[13px]">
            <thead>
              <tr className="text-left text-[12px] text-faint">
                <th className="pb-2 font-normal">Question</th>
                <th className="pb-2 font-normal">Type</th>
                <th className="pb-2 font-normal">{labelA}</th>
                <th className="pb-2 font-normal">{nameB}</th>
                <th className="pb-2 font-normal"><span className="sr-only">direction</span></th>
              </tr>
            </thead>
            <tbody>
              {changed.map((row) => {
                const better = row.after.epochs_passed > row.before.epochs_passed;
                return (
                  <tr key={row.id} className="border-t border-line/70">
                    <td className="py-2.5 pr-4 font-mono text-[12px]">
                      <Link to={`/reports/${b.id}?q=${encodeURIComponent(row.id)}`} className="hover:underline">{row.id}</Link>
                    </td>
                    <td className="py-2.5 pr-4 text-muted-foreground">{conflictLabel(row.type)}</td>
                    <td className="py-2.5 pr-4"><Attempts attempts={attemptsOf(row.before)} /></td>
                    <td className="py-2.5 pr-4"><Attempts attempts={attemptsOf(row.after)} /></td>
                    <td className={cn("py-2.5 text-[12px]", better ? "text-verdict-reliable" : "text-verdict-unreliable")}>
                      {better ? "▲ better" : "▼ worse"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
