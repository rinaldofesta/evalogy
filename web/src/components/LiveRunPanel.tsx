import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { tilesFrom, VerdictMosaic } from "@/components/VerdictMosaic";
import { SectionLabel } from "@/components/viz/SectionLabel";
import { StatTile } from "@/components/viz/StatTile";
import { StatusBadge } from "@/components/viz/StatusBadge";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { LIVE_COPY } from "@/copy";
import { useRunStatus } from "@/hooks";
import { elapsed, pct, shortModel } from "@/lib/format";
import type { Run } from "@/types";

interface LiveRunPanelProps {
  jobId: string;
  questions: number;
  repeats: number;
  model: string;
  suite: string;
  onTerminal?: (run: Run) => void;
}

export function LiveRunPanel({ jobId, questions, repeats, model, suite, onTerminal }: LiveRunPanelProps) {
  const watch = useRunStatus(jobId);
  const run = watch.run;
  const status = run?.status ?? "running";
  const [startedAt] = useState(Date.now);
  const [, tick] = useState(0);

  useEffect(() => {
    if (status !== "queued" && status !== "running") return;
    const timer = setInterval(() => tick((n) => n + 1), 1000);
    return () => clearInterval(timer);
  }, [status]);

  useEffect(() => {
    if (watch.terminal && run) onTerminal?.(run);
  }, [onTerminal, run, watch.terminal]);

  const tiles = useMemo(() => (run?.report ? tilesFrom(run.report) : undefined), [run?.report]);
  // Report dimensions supersede pre-launch estimates, since the left form remains editable.
  const mosaicQuestions = run?.report?.probes.length ?? questions;
  const mosaicRepeats = run?.report?.probes[0]?.epochs_total ?? run?.report?.header.k ?? repeats;

  return (
    <Card className="gap-5 p-6">
      <SectionLabel className="mb-0">
        {status === "completed"
          ? LIVE_COPY.doneTitle(shortModel(model))
          : LIVE_COPY.liveTitle(shortModel(model), suite)}
      </SectionLabel>

      <div className="flex items-center gap-3">
        <StatusBadge status={status} />
        {(status === "queued" || status === "running") && (
          <span className="font-mono text-xs tabular-nums text-faint">{elapsed(startedAt)}</span>
        )}
      </div>

      {mosaicQuestions > 0 && (
        <VerdictMosaic questions={mosaicQuestions} repeats={mosaicRepeats} tiles={tiles} />
      )}

      {status === "completed" && run?.report && (
        <>
          {run.verdict?.sentence && <p className="text-sm font-medium text-foreground">{run.verdict.sentence}</p>}
          <div className="grid grid-cols-2 gap-6">
            <StatTile label={LIVE_COPY.reliability} value={pct(run.report.overall.pass_k_rate)} sub={LIVE_COPY.reliabilitySub(run.report.header.k)} />
            <StatTile label={LIVE_COPY.average} value={pct(run.report.overall.mean_rate)} sub={LIVE_COPY.averageSub} />
          </div>
          <div>
            <Button variant="outline" size="sm" nativeButton={false} render={<Link role="link" to={`/reports/${jobId}`} />}>
              {LIVE_COPY.openDetail}
            </Button>
          </div>
        </>
      )}

      {(status === "failed" || status === "interrupted" || status === "void") && (watch.error || run?.error) && (
        <Alert variant="destructive">
          <AlertDescription className="break-words font-mono text-xs">{watch.error ?? run?.error}</AlertDescription>
        </Alert>
      )}
    </Card>
  );
}
