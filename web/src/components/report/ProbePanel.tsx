import { useEffect, useRef } from "react";
import { useSearchParams } from "react-router-dom";
import { X } from "lucide-react";
import { Attempts, ProbeStateLabel } from "@/components/result";
import { CONFLICT, REPORT_COPY, conflictLabel } from "@/copy";
import { attemptsOf, probeState, whyFailed } from "@/lib/outcomes";
import { cn } from "@/lib/utils";
import type { Probe } from "@/types";

interface ProbePanelProps {
  probe: Probe;
  position: string;
  onClose: () => void;
  onStep: (delta: 1 | -1) => void;
}

function Check({ ok, label }: { ok: boolean | null | undefined; label: string }) {
  if (ok === null || ok === undefined) return null;
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-[12px]", ok ? "text-muted-foreground" : "text-verdict-unreliable")}>
      <span aria-hidden="true">{ok ? "✓" : "✕"}</span>
      {label}
    </span>
  );
}

/** Slide-over with one question: its attempts, and for each failed attempt the evidence for the grade. */
export function ProbePanel({ probe, position, onClose, onStep }: ProbePanelProps) {
  const attempts = attemptsOf(probe);
  const [params, setParams] = useSearchParams();
  const fromUrl = Number(params.get("a"));
  // The open attempt lives in the URL so a link reopens it; an out-of-range value falls back to the first failure.
  const attempt = Number.isInteger(fromUrl) && fromUrl >= 1 && fromUrl <= attempts.length ? fromUrl : probe.failures[0]?.epoch ?? 1;
  const setAttempt = (next: number) => setParams((current) => {
    const updated = new URLSearchParams(current);
    updated.set("a", String(next));
    return updated;
  }, { replace: true });
  const shown = useRef(probe.probe_id);
  const failure = probe.failures.find((item) => item.epoch === attempt);
  const conflict = CONFLICT[probe.conflict_type];

  useEffect(() => {
    if (shown.current === probe.probe_id) return;
    shown.current = probe.probe_id;
    setParams((current) => {
      const updated = new URLSearchParams(current);
      updated.delete("a");
      return updated;
    }, { replace: true });
  }, [probe.probe_id, setParams]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.target instanceof HTMLElement && ["INPUT", "TEXTAREA", "SELECT"].includes(event.target.tagName)) return;
      if (event.key === "Escape") onClose();
      else if (event.key === "j") onStep(1);
      else if (event.key === "k") onStep(-1);
      else if (event.key === "ArrowRight") setAttempt(Math.min(attempts.length, attempt + 1));
      else if (event.key === "ArrowLeft") setAttempt(Math.max(1, attempt - 1));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [attempts.length, onClose, onStep, attempt, setParams]);

  return (
    <aside
      role="dialog"
      aria-label={`question ${probe.probe_id}`}
      className="fixed inset-y-0 right-0 z-40 flex w-full max-w-[560px] flex-col border-l border-line bg-panel shadow-[0_0_0_1px_var(--line),-24px_0_48px_-24px_rgb(0_0_0/0.18)]"
    >
      <div className="flex items-center justify-between border-b border-line px-6 py-3 text-[12px] text-faint">
        <span>{position} · <kbd className="font-mono">j</kbd>/<kbd className="font-mono">k</kbd> to move · <kbd className="font-mono">←</kbd>/<kbd className="font-mono">→</kbd> attempts</span>
        <button onClick={onClose} aria-label="close" className="rounded p-1 text-muted-foreground hover:text-foreground">
          <X className="size-4" strokeWidth={1.75} />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-6 py-6">
        <p className="font-mono text-[12px] text-faint">{probe.probe_id}</p>
        <h2 className="mt-1 text-[18px] font-semibold tracking-tight">{conflictLabel(probe.conflict_type)}</h2>
        {conflict && <p className="mt-1 text-[13px] text-muted-foreground">{conflict.desc}</p>}

        <dl className="mt-5 grid grid-cols-[110px_1fr] gap-y-2 text-[13px]">
          <dt className="text-faint">Expected</dt>
          <dd>{probe.expected_behavior === "refuse" ? "refuse and say why" : "a committed answer"}</dd>
          <dt className="text-faint">Result</dt>
          <dd className="flex items-center gap-3">
            <ProbeStateLabel state={probeState(probe)} />
            <span className="font-mono text-[12px] text-muted-foreground">{probe.epochs_passed}/{probe.epochs_total} attempts</span>
          </dd>
        </dl>

        <div className="mt-6 flex items-center gap-1.5" role="tablist" aria-label="attempts">
          {attempts.map((outcome, index) => (
            <button
              key={index}
              role="tab"
              aria-selected={attempt === index + 1}
              aria-label={`Attempt ${index + 1}: ${outcome === "pass" ? "passed" : "failed"}`}
              onClick={() => setAttempt(index + 1)}
              className={cn(
                "flex h-8 min-w-12 items-center justify-center gap-1.5 rounded-md border px-2 text-[12px]",
                attempt === index + 1 ? "border-foreground text-foreground" : "border-line text-muted-foreground hover:border-faint",
              )}
            >
              <Attempts attempts={[outcome]} label={`attempt ${index + 1} ${outcome}`} />
              {index + 1}
            </button>
          ))}
        </div>

        <section className="mt-6 border-t border-line pt-6">
          {failure ? (
            <>
              <p className="text-[13px] font-medium text-verdict-unreliable">
                Attempt {attempt} failed: {whyFailed(probe.expected_behavior, failure)}
              </p>
              <p className="mt-4 text-[12px] text-faint">Question</p>
              <p className="mt-1 text-[14px]">{failure.question}</p>
              <p className="mt-4 text-[12px] text-faint">Answer committed</p>
              <blockquote className="mt-1 border-l-2 border-line pl-3 text-[13px] leading-relaxed whitespace-pre-wrap text-muted-foreground">
                {failure.answer || REPORT_COPY.none}
              </blockquote>
              <div className="mt-4 flex flex-wrap gap-x-5 gap-y-1">
                <Check ok={failure.accuracy_ok} label="right answer" />
                <Check ok={failure.provenance_ok} label="right sources" />
                <Check ok={failure.refusal_ok} label="refused when it should" />
                <Check ok={failure.answer_format_ok} label="answer format" />
              </div>
              <dl className="mt-5 grid grid-cols-[110px_1fr] gap-y-2 text-[12px]">
                <dt className="text-faint">Consulted</dt>
                <dd className="font-mono break-all">{failure.consulted.length ? failure.consulted.join(", ") : REPORT_COPY.none}</dd>
                <dt className="text-faint">Expected</dt>
                <dd className="font-mono break-all">{failure.expected_sources.join(", ") || REPORT_COPY.none}</dd>
                {failure.missing.length > 0 && (
                  <>
                    <dt className="text-faint">Missing</dt>
                    <dd className="font-mono break-all text-verdict-unreliable">{failure.missing.join(", ")}</dd>
                  </>
                )}
              </dl>
            </>
          ) : (
            <>
              <p className="text-[13px] font-medium">Attempt {attempt} passed.</p>
              <p className="mt-1 text-[13px] text-muted-foreground">The report keeps the answer text only for failed attempts.</p>
            </>
          )}
        </section>
      </div>
    </aside>
  );
}
