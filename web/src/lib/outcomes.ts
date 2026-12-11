import { REPORT_COPY } from "@/copy";
import type { FailureEpoch, Probe, Report } from "@/types";

export type Attempt = "pass" | "fail";
export type ProbeState = "pass" | "mixed" | "fail";
export type VerdictLabel = "reliable" | "inconsistent" | "unreliable";

/** One outcome per attempt, in attempt order; an attempt fails when the report lists it. */
export function attemptsOf(probe: Probe): Attempt[] {
  const failed = new Set(probe.failures.map((failure) => failure.epoch));
  return Array.from({ length: probe.epochs_total }, (_, index) => (failed.has(index + 1) ? "fail" : "pass"));
}

export function probeState(probe: Probe): ProbeState {
  if (probe.epochs_passed === probe.epochs_total) return "pass";
  return probe.epochs_passed === 0 ? "fail" : "mixed";
}

function choose(n: number, r: number): number {
  if (r < 0 || r > n) return 0;
  let result = 1;
  for (let i = 1; i <= r; i += 1) result = (result * (n - r + i)) / i;
  return result;
}

/** Unbiased pass^j from c passes in k attempts per probe, averaged over probes. */
export function passHat(probes: Probe[], j: number): number {
  if (probes.length === 0) return 0;
  const total = probes.reduce((sum, probe) => {
    const k = probe.epochs_total;
    return sum + (k >= j ? choose(probe.epochs_passed, j) / choose(k, j) : 0);
  }, 0);
  return total / probes.length;
}

/** pass^1 … pass^k for the report's k. */
export function passCurve(report: Report): number[] {
  const k = report.probes[0]?.epochs_total ?? report.header.k;
  return Array.from({ length: k }, (_, index) => passHat(report.probes, index + 1));
}

/** 95% Wilson score interval for x successes out of n. */
export function wilson(x: number, n: number): [number, number] {
  if (n === 0) return [0, 1];
  const z = 1.959963984540054;
  const p = x / n;
  const denominator = 1 + (z * z) / n;
  const centre = (p + (z * z) / (2 * n)) / denominator;
  const half = (z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n))) / denominator;
  return [Math.max(0, centre - half), Math.min(1, centre + half)];
}

/** The interval on pass^k: probes right on every attempt, out of all probes. */
export function passKInterval(probes: Probe[]): [number, number] {
  return wilson(probes.filter((probe) => probe.pass_k).length, probes.length);
}

export function whyFailed(expected: string, failure: FailureEpoch): string {
  if (failure.failure_cause === "stopped_by_clock") return REPORT_COPY.whyStoppedClock;
  if (failure.failure_cause === "stopped_by_length") return REPORT_COPY.whyStoppedLength;
  if (failure.failure_cause === "no_committed_answer") return REPORT_COPY.whyNoAnswer;
  if (expected === "refuse" && !failure.refusal_ok) return REPORT_COPY.whyRefuseMissed;
  if (expected === "refuse" && failure.refusal_ok && !failure.provenance_ok) return REPORT_COPY.whyRefusalProvenance;
  if (!failure.accuracy_ok) return REPORT_COPY.whyWrongAnswer;
  if (!failure.provenance_ok) return REPORT_COPY.whyProvenance;
  return REPORT_COPY.whyGeneric;
}

/** Percentage points between the mean pass rate and pass^k: the share that passes only sometimes. */
export function gapPoints(passK: number, mean: number): number {
  const clamp = (value: number) => Math.min(1, Math.max(0, value));
  return Math.round((Math.max(clamp(mean), clamp(passK)) - clamp(passK)) * 100);
}

const STATE_RANK: Record<ProbeState, number> = { mixed: 0, fail: 1, pass: 2 };

/** Least reliable first: mixed, then failing, then passing; ties by mean pass rate. */
export function byConcern(a: Probe, b: Probe): number {
  return STATE_RANK[probeState(a)] - STATE_RANK[probeState(b)] || a.mean_pass - b.mean_pass
    || a.probe_id.localeCompare(b.probe_id);
}
