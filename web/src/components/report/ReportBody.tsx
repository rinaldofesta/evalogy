import { useCallback, useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import { Attempts, IntervalGlyph, ProbeStateLabel, SplitBar, percent } from "@/components/result";
import { ProbePanel } from "@/components/report/ProbePanel";
import { REPORT_COPY, conflictLabel, engineLabel } from "@/copy";
import { attemptsOf, byConcern, passCurve, passKInterval, probeState, type ProbeState } from "@/lib/outcomes";
import { cn } from "@/lib/utils";
import type { Run } from "@/types";

type Filter = "all" | ProbeState;
const FILTERS: { key: Filter; label: string }[] = [
  { key: "all", label: "All" },
  { key: "mixed", label: "Sometimes" },
  { key: "fail", label: "Never" },
  { key: "pass", label: "Every time" },
];

function Section({ title, aside, children }: { title: string; aside?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="mt-14">
      <div className="mb-4 flex items-baseline justify-between gap-4 border-b border-line pb-2">
        <h2 className="text-[15px] font-semibold tracking-tight">{title}</h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

/** pass^1 … pass^k as a stepped column chart: how fast reliability decays with repeats. */
export function PassCurve({ values }: { values: number[] }) {
  return (
    <div>
      <div className="mt-5 flex h-28 items-end gap-2" role="img" aria-label={values.map((value, index) => `pass^${index + 1} ${percent(value)}`).join(", ")}>
        {values.map((value, index) => (
          <div key={index} className="relative h-full w-10">
            <span
              className={cn("absolute inset-x-0 bottom-0 rounded-t-[3px]", index === values.length - 1 ? "bg-foreground" : "bg-foreground/25")}
              style={{ height: `${Math.max(2, value * 100)}%` }}
            />
            <span
              className="absolute inset-x-0 text-center font-mono text-[11px] text-muted-foreground"
              style={{ bottom: `calc(${Math.max(2, value * 100)}% + 4px)` }}
            >
              {percent(value)}
            </span>
          </div>
        ))}
      </div>
      <div className="mt-1.5 flex gap-2 border-t border-line pt-1.5">
        {values.map((_, index) => (
          <span key={index} className="w-10 text-center font-mono text-[11px] text-faint">{index + 1}</span>
        ))}
      </div>
      <p className="mt-1 text-[11px] text-faint">attempts that must all pass</p>
    </div>
  );
}

export function ReportBody({ run }: { run: Run }) {
  const report = run.report!;
  const [params, setParams] = useSearchParams();
  const filter = (params.get("show") as Filter | null) ?? "all";
  const openId = params.get("q");

  const sorted = useMemo(() => [...report.probes].sort(byConcern), [report.probes]);
  const counts = useMemo(() => {
    const result: Record<Filter, number> = { all: sorted.length, pass: 0, mixed: 0, fail: 0 };
    for (const probe of sorted) result[probeState(probe)] += 1;
    return result;
  }, [sorted]);
  const shown = filter === "all" ? sorted : sorted.filter((probe) => probeState(probe) === filter);
  const curve = useMemo(() => passCurve(report), [report]);
  const openIndex = shown.findIndex((probe) => probe.probe_id === openId);
  const openProbe = openIndex >= 0 ? shown[openIndex] : sorted.find((probe) => probe.probe_id === openId);

  const setParam = useCallback((key: string, value: string | null) => {
    setParams((current) => {
      const next = new URLSearchParams(current);
      if (value === null) next.delete(key);
      else next.set(key, value);
      return next;
    }, { replace: true });
  }, [setParams]);

  const step = useCallback((delta: 1 | -1) => {
    if (shown.length === 0) return;
    const from = openIndex >= 0 ? openIndex : 0;
    const next = shown[Math.min(shown.length - 1, Math.max(0, from + delta))];
    setParam("q", next.probe_id);
  }, [openIndex, setParam, shown]);

  const receipt = run.receipt;
  const axes = report.axes;

  return (
    <>
      <Section title="Reliability as repeats grow">
        <div className="grid gap-10 md:grid-cols-[auto_1fr]">
          <PassCurve values={curve} />
          <p className="max-w-md self-end text-[13px] leading-relaxed text-muted-foreground">
            Each column is the share of questions answered right on every one of the first <i>j</i> attempts.
            The last column is pass^{report.header.k}, the number this report is judged on. A steep drop means
            the model is right on average but not every time.
          </p>
        </div>
      </Section>

      <Section title="By question type">
        <table className="w-full border-collapse text-[13px]">
          <thead>
            <tr className="text-left text-[12px] text-faint">
              <th className="pb-2 font-normal">Type</th>
              <th className="pb-2 text-right font-normal">Questions</th>
              <th className="pb-2 pl-8 text-right font-normal">pass^k</th>
              <th className="pb-2 pl-3 font-normal"><span className="sr-only">every time against on average</span></th>
              <th className="pb-2 text-right font-normal">Mean</th>
            </tr>
          </thead>
          <tbody>
            {report.categories.map((category) => (
              <tr key={category.key} className="border-t border-line/70">
                <td className="py-2.5">{conflictLabel(category.key)}</td>
                <td className="py-2.5 text-right font-mono text-[12px] text-muted-foreground">{category.n_probes}</td>
                <td className="py-2.5 pl-8 text-right font-mono font-medium">{percent(category.pass_k_rate)}</td>
                <td className="py-2.5 pl-3"><SplitBar passK={category.pass_k_rate} mean={category.mean_rate} /></td>
                <td className="py-2.5 text-right font-mono text-[12px] text-muted-foreground">{percent(category.mean_rate)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <dl className="mt-6 grid grid-cols-3 gap-6 text-[13px]">
          {[
            { label: REPORT_COPY.axisAccuracy, value: axes.accuracy_rate, n: axes.n_answer_epochs },
            { label: REPORT_COPY.axisProvenance, value: axes.provenance_rate, n: axes.n_total_epochs },
            { label: REPORT_COPY.axisRefusal, value: axes.refusal_rate, n: axes.n_refuse_epochs },
          ].map((axis) => (
            <div key={axis.label}>
              <dt className="text-[12px] text-faint">{axis.label}</dt>
              <dd className="mt-0.5 font-mono text-[15px]">
                {axis.n && axis.value !== null ? percent(axis.value) : "—"}
                <span className="ml-2 text-[11px] text-faint">of {axis.n ?? 0}</span>
              </dd>
            </div>
          ))}
        </dl>
      </Section>

      <Section
        title="Questions"
        aside={(
          <div className="flex gap-1" role="group" aria-label="filter questions">
            {FILTERS.map((item) => (
              <button
                key={item.key}
                aria-pressed={filter === item.key}
                onClick={() => setParam("show", item.key === "all" ? null : item.key)}
                className={cn(
                  "rounded-md px-2.5 py-1 text-[12px] transition-colors",
                  filter === item.key ? "bg-foreground text-background" : "text-muted-foreground hover:bg-raised hover:text-foreground",
                )}
              >
                {item.label} <span className="ml-0.5 font-mono opacity-70">{counts[item.key]}</span>
              </button>
            ))}
          </div>
        )}
      >
        {shown.length === 0 ? (
          <p className="text-[13px] text-faint">No questions in this group.</p>
        ) : (
          <table className="w-full border-collapse text-[13px]">
            <thead>
              <tr className="text-left text-[12px] text-faint">
                <th className="pb-2 font-normal">Question</th>
                <th className="pb-2 font-normal">Type</th>
                <th className="pb-2 font-normal">Attempts</th>
                <th className="pb-2 font-normal">Right</th>
                <th className="pb-2 font-normal">First failure</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((probe) => {
                const state = probeState(probe);
                const first = probe.failures[0];
                return (
                  <tr
                    key={probe.probe_id}
                    tabIndex={0}
                    aria-selected={probe.probe_id === openId}
                    onClick={() => setParam("q", probe.probe_id)}
                    onKeyDown={(event) => { if (event.key === "Enter") setParam("q", probe.probe_id); }}
                    className={cn(
                      "cursor-pointer border-t border-line/70 outline-none hover:bg-raised/60 focus-visible:bg-raised",
                      probe.probe_id === openId && "bg-raised",
                    )}
                  >
                    <td className="py-2.5 pr-4 font-mono text-[12px]">{probe.probe_id}</td>
                    <td className="py-2.5 pr-4 text-muted-foreground">{conflictLabel(probe.conflict_type)}</td>
                    <td className="py-2.5 pr-4"><Attempts attempts={attemptsOf(probe)} /></td>
                    <td className="py-2.5 pr-4"><ProbeStateLabel state={state} /></td>
                    <td className="max-w-[340px] truncate py-2.5 text-muted-foreground">
                      {first ? first.question : ""}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </Section>

      {run.diagnostics.length > 0 && (
        <Section title={REPORT_COPY.diagnostics}>
          <ul className="space-y-1 text-[12px] text-muted-foreground">
            {run.diagnostics.map((item) => (
              <li key={`${item.kind}-${item.signature}`} className="font-mono">{item.kind} · {item.signature} · {item.count}</li>
            ))}
          </ul>
        </Section>
      )}

      <Section title="How this was measured">
        <dl className="grid grid-cols-[150px_1fr] gap-x-6 gap-y-1.5 text-[12px] md:grid-cols-[150px_1fr_150px_1fr]">
          {[
            ["Model", report.header.model],
            ["Grader", report.header.grader ? `${engineLabel(report.header.engine)} · ${report.header.grader}` : engineLabel(report.header.engine)],
            ["Attempts per question", String(report.header.k)],
            ["Questions", String(report.probes.length)],
            ["Scaffold", receipt?.protocol.scaffold ?? run.request.scaffold],
            ["Seed", String(receipt?.protocol.seed ?? run.request.seed)],
            ["Scorer", receipt?.protocol.scorer_version ?? report.header.scorer_version ?? "—"],
            ["Evalogy", receipt?.runtime.evalogy_version ?? "—"],
            ["Tokens", receipt ? receipt.usage.total_tokens.toLocaleString() : "—"],
            ["Cost", receipt?.usage.billed_cost != null ? `$${receipt.usage.billed_cost.toFixed(4)}` : "—"],
            ["Duration", receipt?.timing.duration_seconds != null ? `${Math.round(receipt.timing.duration_seconds)} s` : "—"],
            ["Created", report.header.created.slice(0, 16).replace("T", " ")],
            ["Protocol hash", receipt?.protocol_hash ?? "—"],
            ["Log", run.paths.log ?? "—"],
          ].map(([label, value]) => (
            <div key={label} className="contents">
              <dt className="text-faint">{label}</dt>
              <dd className="font-mono break-all text-muted-foreground">{value}</dd>
            </div>
          ))}
        </dl>
      </Section>

      {openProbe && (
        <ProbePanel
          probe={openProbe}
          position={openIndex >= 0 ? `${openIndex + 1} of ${shown.length}` : openProbe.probe_id}
          onClose={() => setParam("q", null)}
          onStep={step}
        />
      )}
    </>
  );
}

/** Verdict line: the word, pass^k with its interval, and the mean, in one row. */
export function Hero({ run }: { run: Run }) {
  const report = run.report!;
  const verdict = run.verdict!;
  const [low, high] = passKInterval(report.probes);
  return (
    <div className="grid gap-8 md:grid-cols-[1fr_auto] md:items-end">
      <div>
        <p className={cn(
          "text-[44px] leading-none font-semibold tracking-tight",
          verdict.label === "reliable" && "text-verdict-reliable",
          verdict.label === "inconsistent" && "text-verdict-inconsistent",
          verdict.label === "unreliable" && "text-verdict-unreliable",
        )}>
          {verdict.label === "reliable" ? "Reliable" : verdict.label === "inconsistent" ? "Inconsistent" : "Unreliable"}
        </p>
        {verdict.sentence && <p className="mt-3 max-w-xl text-[15px] leading-relaxed text-muted-foreground">{verdict.sentence}</p>}
      </div>
      <dl className="flex gap-10">
        <div>
          <dt className="text-[12px] text-faint">pass^{report.header.k}</dt>
          <dd className="mt-1 font-mono text-[32px] leading-none font-medium">{percent(report.overall.pass_k_rate)}</dd>
          <dd className="mt-2 flex items-center gap-2 text-[11px] text-faint">
            <IntervalGlyph value={report.overall.pass_k_rate} low={low} high={high} className="w-20" />
            {percent(low)}–{percent(high)}
          </dd>
        </div>
        <div>
          <dt className="text-[12px] text-faint">mean</dt>
          <dd className="mt-1 font-mono text-[32px] leading-none text-muted-foreground">{percent(report.overall.mean_rate)}</dd>
          <dd className="mt-2 text-[11px] text-faint">n = {report.probes.length} questions</dd>
        </div>
      </dl>
    </div>
  );
}
