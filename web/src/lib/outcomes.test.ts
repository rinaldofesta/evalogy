import { describe, expect, it } from "vitest";
import { reportFixture } from "@/test/fixtures";
import type { Probe } from "@/types";
import { attemptsOf, byConcern, gapPoints, passCurve, passHat, passKInterval, probeState, wilson } from "./outcomes";

const probe = (id: string, passed: number, total: number, failedEpochs?: number[]): Probe => ({
  probe_id: id, conflict_type: "none", expected_behavior: "answer",
  epochs_total: total, epochs_passed: passed, pass_k: passed === total, mean_pass: passed / total,
  failures: (failedEpochs ?? Array.from({ length: total - passed }, (_, i) => total - i)).map((epoch) => ({
    epoch, passed: false, accuracy_ok: false, provenance_ok: true, refusal_ok: true,
    question: "q", answer: "a", consulted: [], expected_sources: [], missing: [], answer_format_ok: null,
  })),
});

describe("attempt outcomes", () => {
  it("marks exactly the attempts the report lists as failed", () => {
    expect(attemptsOf(probe("p", 1, 3, [1, 3]))).toEqual(["fail", "pass", "fail"]);
  });

  it("classifies a question as passing, mixed or failing", () => {
    expect([probeState(probe("a", 3, 3)), probeState(probe("b", 1, 3)), probeState(probe("c", 0, 3))]).toEqual(["pass", "mixed", "fail"]);
  });

  it("orders mixed questions first, then failing, then passing", () => {
    const ids = [probe("pass", 3, 3), probe("fail", 0, 3), probe("mixed", 2, 3)].sort(byConcern).map((p) => p.probe_id);
    expect(ids).toEqual(["mixed", "fail", "pass"]);
  });
});

describe("pass^j", () => {
  it("starts at the mean per-question pass rate and ends at pass^k", () => {
    const curve = passCurve(reportFixture);
    const mean = reportFixture.probes.reduce((sum, p) => sum + p.mean_pass, 0) / reportFixture.probes.length;
    expect(curve[0]).toBeCloseTo(mean);
    expect(curve[curve.length - 1]).toBeCloseTo(reportFixture.overall.pass_k_rate);
  });

  it("never rises as j grows and stays within [0, 1] for every small case", () => {
    for (let k = 1; k <= 6; k += 1) {
      for (let c = 0; c <= k; c += 1) {
        const probes = [probe("x", c, k), probe("y", k, k)];
        let previous = 1;
        for (let j = 1; j <= k; j += 1) {
          const value = passHat(probes, j);
          expect(value).toBeGreaterThanOrEqual(0);
          expect(value).toBeLessThanOrEqual(previous + 1e-12);
          previous = value;
        }
      }
    }
  });
});

describe("intervals", () => {
  it("gives the standard 95% Wilson interval", () => {
    const [low, high] = wilson(1, 2);
    expect(low).toBeCloseTo(0.0945, 3);
    expect(high).toBeCloseTo(0.9055, 3);
  });

  it("contains the estimate and stays inside [0, 1], including the edges", () => {
    for (let n = 1; n <= 40; n += 1) {
      for (let x = 0; x <= n; x += 1) {
        const [low, high] = wilson(x, n);
        expect(low).toBeGreaterThanOrEqual(0);
        expect(high).toBeLessThanOrEqual(1);
        expect(low).toBeLessThanOrEqual(x / n + 1e-12);
        expect(high).toBeGreaterThanOrEqual(x / n - 1e-12);
      }
    }
  });

  it("puts pass^k's interval on questions right every time", () => {
    expect(passKInterval(reportFixture.probes)).toEqual(wilson(1, 2));
  });

  it("returns the whole range when there are no questions", () => {
    expect(wilson(0, 0)).toEqual([0, 1]);
  });
});

describe("gap", () => {
  it("counts the points between pass^k and the mean and never goes negative", () => {
    expect(gapPoints(0.5, 0.75)).toBe(25);
    expect(gapPoints(0.8, 0.6)).toBe(0);
  });
});
