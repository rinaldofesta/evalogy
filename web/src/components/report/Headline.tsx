import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { VerdictMosaic, tilesFrom } from "@/components/VerdictMosaic";
import { GapBar, gapPoints } from "@/components/viz/GapBar";
import { StatTile } from "@/components/viz/StatTile";
import { GAP_COPY, REPORT_COPY } from "@/copy";
import { fmtTs, pct } from "@/lib/format";
import { rerunHref } from "@/lib/rerun";
import { cn } from "@/lib/utils";
import type { Run } from "@/types";

const VERDICT_COLOR = {
  reliable: "text-verdict-reliable",
  inconsistent: "text-verdict-inconsistent",
  unreliable: "text-verdict-unreliable",
} as const;

function sentenceParts(sentence: string): [string, string] {
  const end = sentence.indexOf(".");
  return end < 0 ? [sentence, ""] : [sentence.slice(0, end + 1), sentence.slice(end + 1).trim()];
}

interface HeadlineProps {
  run: Run;
  suiteLabel: string;
  onSave: () => void;
  onCopy: () => void;
  onCompare: () => void;
  onArchive: () => void;
}

export function Headline({ run, suiteLabel, onSave, onCopy, onCompare, onArchive }: HeadlineProps) {
  const report = run.report!;
  const verdict = run.verdict!;
  const [clause, rest] = sentenceParts(verdict.sentence);
  const gap = gapPoints(verdict.pass_k_rate, verdict.mean_rate);
  const perfect = verdict.pass_k_rate >= 1 - 1e-9;

  return (
    <section className="report-headline grid items-start gap-10 lg:grid-cols-[minmax(0,1fr)_auto]">
      <div className="min-w-0">
        <p className="font-mono text-xs tabular-nums text-faint">
          {suiteLabel} · {run.request.model} · {run.request.k} repeats · {fmtTs(run.created_at)}
        </p>
        <h1 className={cn("mt-2.5 text-3xl font-semibold leading-[1.12] tracking-[-0.025em] md:text-4xl", VERDICT_COLOR[verdict.label])}>
          {clause}
        </h1>
        {rest && <p className="mt-2.5 max-w-2xl text-base leading-relaxed text-foreground">{rest}</p>}

        <div className="mt-7">
          <GapBar passK={verdict.pass_k_rate} mean={verdict.mean_rate} k={run.request.k} />
          <div className="mt-2.5 flex flex-wrap items-center gap-x-6 gap-y-1.5 text-xs tabular-nums text-muted-foreground">
            <span>
              <i aria-hidden="true" className={cn("gap-swatch", perfect ? "bg-verdict-reliable" : "bg-primary")} />
              {GAP_COPY.rightEveryTime} {pct(verdict.pass_k_rate)}
            </span>
            <span>
              <i aria-hidden="true" className="gap-swatch gap-hatch border border-verdict-inconsistent/40" />
              {GAP_COPY.onlySometimes} +{gap} pp
            </span>
            <span>
              <i aria-hidden="true" className="gap-swatch border border-line-strong bg-raised" />
              {GAP_COPY.never}
            </span>
          </div>
        </div>

        <div className="mt-7 grid grid-cols-2 gap-8">
          <StatTile label={`pass^${run.request.k} — ${GAP_COPY.rightEveryTime}`} value={pct(verdict.pass_k_rate)} />
          <StatTile label="mean — right on average" value={pct(verdict.mean_rate)} />
        </div>

        <div className="report-actions mt-7 flex flex-wrap items-center gap-2">
          <Button onClick={onSave}>{REPORT_COPY.save}</Button>
          <Button variant="outline" onClick={onCopy}>{REPORT_COPY.copySummary}</Button>
          <Button variant="outline" onClick={onCompare}>{REPORT_COPY.compare}</Button>
          <Button variant="outline" nativeButton={false} render={<Link role="link" to={rerunHref(run)} />}>{REPORT_COPY.runAgain}</Button>
          {run.source !== "bundled" && (
            <Button variant="ghost" onClick={onArchive}>
              {run.archived ? REPORT_COPY.restore : REPORT_COPY.archive}
            </Button>
          )}
        </div>
      </div>
      <div className="flex justify-start lg:justify-end">
        <VerdictMosaic questions={report.probes.length} repeats={run.request.k} tiles={tilesFrom(report)} size="lg" />
      </div>
    </section>
  );
}
