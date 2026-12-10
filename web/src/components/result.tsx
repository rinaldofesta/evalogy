import { VERDICT_COPY } from "@/copy";
import type { Attempt, ProbeState, VerdictLabel } from "@/lib/outcomes";
import { cn } from "@/lib/utils";

const VERDICT_TONE: Record<VerdictLabel, string> = {
  reliable: "text-verdict-reliable",
  inconsistent: "text-verdict-inconsistent",
  unreliable: "text-verdict-unreliable",
};

/** Verdict word with a shape, so the label never depends on colour alone. */
export function VerdictMark({ verdict, className }: { verdict: VerdictLabel; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 font-medium", VERDICT_TONE[verdict], className)}>
      <VerdictShape verdict={verdict} />
      {VERDICT_COPY[verdict]}
    </span>
  );
}

function VerdictShape({ verdict }: { verdict: VerdictLabel }) {
  return (
    <svg viewBox="0 0 10 10" className="size-[0.7em] shrink-0" aria-hidden="true">
      {verdict === "reliable" && <circle cx="5" cy="5" r="4.5" fill="currentColor" />}
      {verdict === "inconsistent" && (
        <>
          <circle cx="5" cy="5" r="4" fill="none" stroke="currentColor" strokeWidth="1.2" />
          <path d="M5 1 A4 4 0 0 1 5 9 Z" fill="currentColor" />
        </>
      )}
      {verdict === "unreliable" && <circle cx="5" cy="5" r="4" fill="none" stroke="currentColor" strokeWidth="1.4" />}
    </svg>
  );
}

/** One square per attempt: filled for a pass, hollow for a fail. */
export function Attempts({ attempts, size = "sm", label }: { attempts: Attempt[]; size?: "sm" | "md"; label?: string }) {
  const passed = attempts.filter((attempt) => attempt === "pass").length;
  return (
    <span
      role="img"
      aria-label={label ?? `${passed} of ${attempts.length} attempts passed`}
      className={cn("inline-flex items-center", size === "sm" ? "gap-[3px]" : "gap-1")}
    >
      {attempts.map((attempt, index) => (
        <span
          key={index}
          className={cn(
            "inline-block rounded-[2px]",
            size === "sm" ? "size-2.5" : "size-3.5",
            attempt === "pass" ? "bg-foreground/85" : "border-[1.5px] border-verdict-unreliable",
          )}
        />
      ))}
    </span>
  );
}

const STATE_TEXT: Record<ProbeState, string> = {
  pass: "text-muted-foreground",
  mixed: "font-medium text-verdict-inconsistent",
  fail: "font-medium text-verdict-unreliable",
};

const STATE_WORD: Record<ProbeState, string> = { pass: "every time", mixed: "sometimes", fail: "never" };

export function ProbeStateLabel({ state }: { state: ProbeState }) {
  return <span className={cn("text-[13px]", STATE_TEXT[state])}>{STATE_WORD[state]}</span>;
}

/** A point on a 0–1 track with its interval as a bar: estimate and width at a glance. */
export function IntervalGlyph({ value, low, high, className }: { value: number; low: number; high: number; className?: string }) {
  const at = (x: number) => `${(Math.min(1, Math.max(0, x)) * 100).toFixed(2)}%`;
  return (
    <svg
      viewBox="0 0 100 10"
      preserveAspectRatio="none"
      className={cn("h-2.5 w-24 overflow-visible", className)}
      role="img"
      aria-label={`${Math.round(value * 100)}%, 95% interval ${Math.round(low * 100)}–${Math.round(high * 100)}%`}
    >
      <line x1="0" x2="100" y1="5" y2="5" className="stroke-line" strokeWidth="1" vectorEffect="non-scaling-stroke" />
      <line x1={at(low)} x2={at(high)} y1="5" y2="5" className="stroke-muted-foreground" strokeWidth="3" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
      <line x1={at(value)} x2={at(value)} y1="0.5" y2="9.5" className="stroke-foreground" strokeWidth="2" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

/** pass^k as a solid segment, the share right only sometimes as a pale segment up to the mean. */
export function SplitBar({ passK, mean, className }: { passK: number; mean: number; className?: string }) {
  const solid = Math.min(1, Math.max(0, passK));
  const pale = Math.max(0, Math.min(1, mean) - solid);
  return (
    <span
      role="img"
      aria-label={`${Math.round(solid * 100)}% right every time, ${Math.round((solid + pale) * 100)}% on average`}
      className={cn("relative block h-1.5 w-24 overflow-hidden rounded-full bg-sunken", className)}
    >
      <span className="absolute inset-y-0 left-0 bg-foreground/85" style={{ width: `${solid * 100}%` }} />
      <span className="absolute inset-y-0 bg-verdict-inconsistent/45" style={{ left: `${solid * 100}%`, width: `${pale * 100}%` }} />
    </span>
  );
}

export const percent = (value: number | null | undefined, digits = 0) =>
  value === null || value === undefined ? "—" : `${(value * 100).toFixed(digits)}%`;
