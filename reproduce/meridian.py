"""Recompute the Meridian panel's strict-pass comparisons from published outcomes."""

from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
from itertools import combinations
from math import comb
from pathlib import Path
from runpy import run_path

PANEL = Path(__file__).resolve().parents[1] / "research" / "panel-2026-11"
ATTEMPTS = PANEL / "attempts.jsonl"
LOCAL = "openai-api/mlx/GLM-5.3-Flash-EXL3-think"
REFERENCE = "openai/gpt-6.1-terra"
ALPHA = Fraction(1, 20)


@lru_cache
def lower_limit(k, n):
    """Invert P(X >= k) = .025, comparing integer binomial tails on a dyadic grid."""
    if k == 0:
        return Fraction(0)
    denominator = 2**45
    lo, hi = 0, denominator
    target = denominator**n
    coefficients = [comb(n, x) for x in range(k, n + 1)]
    while hi - lo > 1:
        mid = (lo + hi) // 2
        tail = sum(c * mid**x * (denominator - mid)**(n - x)
                   for x, c in enumerate(coefficients, k))
        if 40 * tail < target:
            lo = mid
        else:
            hi = mid
    return Fraction(lo + hi, 2 * denominator)


def fisher(a, n, b, m):
    """Condition on margins and sum all tables no more probable than the observed one."""
    successes = a + b
    observed = comb(n, a) * comb(m, b)
    weights = (comb(n, x) * comb(m, successes - x)
               for x in range(max(0, successes - m), min(n, successes) + 1))
    return Fraction(sum(w for w in weights if w <= observed), comb(n + m, successes))


def measurements(work):
    analysis = run_path(str(PANEL / "analyze.py"))
    arms = analysis["load"](ATTEMPTS)
    values = {}
    baseline = {}
    for (model, condition), arm in arms.items():
        if condition != "baseline":
            continue
        k, n = sum(passed for _, passed, _ in arm.values()), len(arm)
        baseline[model] = (k, n)
        prefix = "meridian.arm." + model.split("/")[-1]
        values[prefix + ".rate"] = Fraction(k, n)
        values[prefix + ".lower"] = lower_limit(k, n)
        values[prefix + ".upper"] = 1 - lower_limit(n - k, n)
    values["meridian.arms"] = len(baseline)
    values["meridian.perfect"] = sum(k == n for k, n in baseline.values())
    for n in sorted({n for _, n in baseline.values()}):
        values[f"meridian.arms.{n}"] = sum(size == n for _, size in baseline.values())
        values[f"meridian.perfect.{n}"] = sum(k == size == n for k, size in baseline.values())
        values[f"meridian.ceiling.{n}"] = 1 - Decimal("0.05") ** (Decimal(1) / n)
        threshold = next(k for k in reversed(range(n)) if fisher(k, n, n, n) < ALPHA)
        values[f"meridian.threshold.{n}"] = threshold
        values[f"meridian.threshold.{n}.rate"] = Fraction(threshold, n)

    top = {model for model, (k, n) in baseline.items() if Fraction(k, n) >= Fraction(98, 100)}
    pairs = sorted((fisher(*baseline[a], *baseline[b]), a, b) for a, b in combinations(baseline, 2))
    significant = max((i for i, (p, _, _) in enumerate(pairs, 1) if p <= ALPHA * i / len(pairs)), default=0)
    top_ps = [p for p, a, b in pairs if a in top and b in top]
    values.update({"meridian.pairs": len(pairs), "meridian.significant": significant,
                   "meridian.top.arms": len(top), "meridian.top.pairs": len(top_ps),
                   "meridian.top.significant": sum(a in top and b in top for _, a, b in pairs[:significant]),
                   "meridian.top.min_p": min(top_ps)})

    for condition in ("baseline", "refusal_aware"):
        arm, ref = arms[LOCAL, condition], arms[REFERENCE, condition]
        if arm.keys() != ref.keys():
            raise ValueError(f"unpaired local and reference instances: {condition}")
        local = [arm[k][1] for k in sorted(arm)]
        reference = [ref[k][1] for k in sorted(arm)]
        prefix = "meridian.local." + condition
        values[prefix + ".rate"] = Fraction(sum(local), len(local))
        for label, point in zip(("difference", "lower", "upper"),
                                analysis["newcombe_paired"](local, reference), strict=True):
            values[prefix + "." + label] = Decimal(str(point))
        if condition == "baseline":
            subset = [passed for kind, passed, _ in arm.values() if kind == "unresolvable"]
            values[prefix + ".unresolved"] = Fraction(sum(subset), len(subset))
    return values
