import { useLocation } from "react-router-dom";
import { CategoryBars } from "@/components/viz/CategoryBars";
import { SectionLabel } from "@/components/viz/SectionLabel";
import { StatTile } from "@/components/viz/StatTile";
import { VerdictBadge, verdictOf, whyFailed } from "@/components/viz/VerdictBadge";
import { REPORT_COPY, conflictLabel } from "@/copy";
import { pct } from "@/lib/format";
import type { Run } from "@/types";

export function Details({ run }: { run: Run }) {
  const { hash } = useLocation();
  const report = run.report!;
  const receipt = run.receipt;
  const failed = report.probes.filter((probe) => !probe.pass_k);
  const receiptItems: Array<[string, string | number]> = [
    [REPORT_COPY.scorerVersion, receipt?.protocol.scorer_version ?? report.header.scorer_version ?? "—"],
    [REPORT_COPY.scaffold, receipt?.protocol.scaffold ?? run.request.scaffold],
    [REPORT_COPY.seed, receipt?.protocol.seed ?? run.request.seed],
    [REPORT_COPY.protocolHash, receipt?.protocol_hash ?? "—"],
    [REPORT_COPY.logPath, run.paths.log ?? "—"],
  ];

  return (
    <details className="report-details mt-12 border-t border-line pt-6" open={hash === "#details"}>
      <summary className="cursor-pointer text-sm font-semibold tracking-tight text-foreground select-none transition-colors hover:text-primary">
        {REPORT_COPY.details}
      </summary>
      <div className="mt-8 space-y-10">
        <section>
          <SectionLabel>{REPORT_COPY.categories}</SectionLabel>
          <div className="grid gap-x-10 gap-y-6 md:grid-cols-2">
            {report.categories.map((category) => (
              <div key={category.key} className="border-t border-line pt-3.5">
                <div className="mb-3 flex items-center justify-between gap-2">
                  <span className="text-sm font-medium text-foreground">{conflictLabel(category.key)}</span>
                  <VerdictBadge verdict={verdictOf(category.pass_k_rate, category.mean_rate)} />
                </div>
                <CategoryBars
                  groups={[{
                    key: category.key,
                    label: `pass^${run.request.k}`,
                    series: [{ id: "run", label: run.request.model, color: "var(--series-a)", value: category.pass_k_rate }],
                  }]}
                />
              </div>
            ))}
          </div>
        </section>

        <section>
          <SectionLabel>{REPORT_COPY.axes}</SectionLabel>
          <div className="grid grid-cols-2 gap-6 md:grid-cols-3">
            <StatTile label={REPORT_COPY.axisAccuracy} value={pct(report.axes.accuracy_rate)} sub={REPORT_COPY.axisAccuracySub(report.axes.n_answer_epochs)} />
            <StatTile label={REPORT_COPY.axisProvenance} value={pct(report.axes.provenance_rate)} sub={REPORT_COPY.axisProvenanceSub(report.axes.n_total_epochs)} />
            <StatTile label={REPORT_COPY.axisRefusal} value={pct(report.axes.refusal_rate)} sub={REPORT_COPY.axisRefusalSub(report.axes.n_refuse_epochs)} />
          </div>
        </section>

        <section>
          <SectionLabel>{REPORT_COPY.failures}</SectionLabel>
          {!failed.length ? (
            <p className="text-sm text-muted-foreground">{REPORT_COPY.noFailures(report.probes.length)}</p>
          ) : (
            <div className="divide-y divide-line border-t border-line">
              {failed.map((probe) => (
                <div key={probe.probe_id} className="py-5">
                  <div className="flex flex-wrap items-center gap-2.5 text-sm font-medium text-foreground">
                    <VerdictBadge verdict={verdictOf(0, probe.mean_pass)} />
                    <span>{probe.probe_id} · {conflictLabel(probe.conflict_type)}</span>
                    <span className="ml-auto font-mono text-xs tabular-nums text-faint">
                      {REPORT_COPY.probesPassed(probe.epochs_passed, probe.epochs_total)}
                    </span>
                  </div>
                  {probe.failures.map((failure) => (
                    <div key={failure.epoch} className="mt-3.5 border-l-2 border-verdict-unreliable/55 pl-4 text-sm">
                      <p className="font-medium text-foreground">
                        {REPORT_COPY.repeatFailed(failure.epoch, whyFailed(probe.expected_behavior, failure))}
                      </p>
                      <p className="mt-1 text-muted-foreground">{failure.question}</p>
                      <blockquote className="mt-1.5 italic text-muted-foreground">“{failure.answer}”</blockquote>
                      <p className="mt-1.5 font-mono text-xs text-faint">
                        {REPORT_COPY.consulted(failure.consulted.join(", ") || REPORT_COPY.none)}
                        {failure.missing.length ? ` · ${REPORT_COPY.missing} ${failure.missing.join(", ")}` : ""}
                      </p>
                    </div>
                  ))}
                </div>
              ))}
            </div>
          )}
        </section>

        {run.diagnostics.length > 0 && (
          <section>
            <SectionLabel>{REPORT_COPY.diagnostics}</SectionLabel>
            <ul className="space-y-1.5 font-mono text-xs tabular-nums text-muted-foreground">
              {run.diagnostics.map((item) => (
                <li key={`${item.kind}-${item.signature}`}>{item.kind} · {item.signature} · {item.count}</li>
              ))}
            </ul>
          </section>
        )}

        <section>
          <SectionLabel>{REPORT_COPY.receipt}</SectionLabel>
          <dl className="divide-y divide-line border-y border-line font-mono text-xs tabular-nums">
            {receiptItems.map(([label, value]) => (
              <div key={label} className="grid gap-1 py-2.5 md:grid-cols-[11rem_minmax(0,1fr)] md:gap-4">
                <dt className="text-faint">{label}</dt>
                <dd className="break-all text-foreground">{value}</dd>
              </div>
            ))}
          </dl>
        </section>
      </div>
    </details>
  );
}
