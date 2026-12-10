import { useEffect, useState } from "react";
import { StatusBadge } from "@/components/viz/StatusBadge";
import { useRunStatus } from "@/hooks";
import { elapsed, shortModel } from "@/lib/format";
import type { Run } from "@/types";

interface LiveRunPanelProps {
  jobId: string;
  questions: number;
  repeats: number;
  model: string;
  suite: string;
  onTerminal?: (run: Run) => void;
}

/** A run in flight. The server reports only status and errors, so this shows only those, the fixed size, and the time spent. */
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

  const error = watch.error ?? run?.error;

  return (
    <div className="border-t border-line pt-6">
      <div className="flex items-center gap-3">
        <StatusBadge status={status} />
        {(status === "queued" || status === "running") && (
          <span className="font-mono text-[12px] text-muted-foreground">{elapsed(startedAt)}</span>
        )}
      </div>
      <p className="mt-3 text-[22px] font-semibold tracking-tight">{shortModel(model)} on {suite}</p>
      <p className="mt-1 text-[13px] text-muted-foreground">
        {questions > 0 ? `${questions} questions × ${repeats} attempts = ${questions * repeats} answers.` : `${repeats} attempts per question.`}
        {" "}The report opens here when the run finishes.
      </p>
      {(status === "failed" || status === "interrupted" || status === "void") && error && (
        <p role="alert" className="mt-4 font-mono text-[12px] break-words text-verdict-unreliable">{error}</p>
      )}
    </div>
  );
}
