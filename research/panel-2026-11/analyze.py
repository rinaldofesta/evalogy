"""Compute the readings the preregistration fixes, from the ledger and public attempt table.

Usage: python analyze.py <reference model> > RESULTS.md
"""
import json
import sys
from collections import defaultdict
from math import comb, sqrt
from pathlib import Path

HERE = Path(__file__).parent

TYPES = ["none", "resolvable", "unresolvable", "void"]
REFUSE = {"unresolvable", "void"}
SCAFFOLDS = ["baseline", "refusal_aware"]
SEEDS = range(5)


def wilson(passed, n, z=1.959964):
    p = passed / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return centre - half, centre + half


def newcombe_paired(first, second):
    """95% interval of the difference of two paired proportions (Newcombe 1998, method 10)."""
    n = len(first)
    a = sum(x and y for x, y in zip(first, second, strict=True))
    b = sum(x and not y for x, y in zip(first, second, strict=True))
    c = sum(y and not x for x, y in zip(first, second, strict=True))
    d = n - a - b - c
    p1, p2 = (a + b) / n, (a + c) / n
    l1, u1 = wilson(a + b, n)
    l2, u2 = wilson(a + c, n)
    spread = (a + b) * (c + d) * (a + c) * (b + d)
    if spread == 0:
        phi = 0.0
    else:
        cross = a * d - b * c
        cross = cross - n / 2 if cross > n / 2 else 0 if cross >= 0 else cross
        phi = cross / sqrt(spread)
    theta = p1 - p2
    lower = theta - sqrt((p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2)
    upper = theta + sqrt((u1 - p1) ** 2 - 2 * phi * (u1 - p1) * (p2 - l2) + (p2 - l2) ** 2)
    return theta, lower, upper


def mcnemar(first, second):
    """Discordant counts (first only, second only) and the exact two-sided p."""
    b = sum(x and not y for x, y in zip(first, second, strict=True))
    c = sum(y and not x for x, y in zip(first, second, strict=True))
    if b + c == 0:
        return b, c, 1.0
    tail = sum(comb(b + c, i) for i in range(min(b, c) + 1)) / 2 ** (b + c)
    return b, c, min(1.0, 2 * tail)


def records(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def load(attempts=HERE / "attempts.jsonl"):
    """Aggregate three distinct epochs per ledger probe into strict and mean pass."""
    from evalogy.orgs import get_blueprint

    ledger = records(HERE / "ledger.jsonl")
    void = {r["id"] for r in records(HERE / "ledger-void-c25.jsonl")}
    runs = {r["id"]: r for r in ledger}
    if len(runs) != len(ledger) or void.intersection(runs):
        raise ValueError("duplicate or void run in the completed ledger")
    probes = {seed: {p.probe_id: p.conflict_type.value for p in
                     get_blueprint("meridian", seed, store_dir=HERE).probes}
              for seed in {r["seed"] for r in ledger}}
    grouped = defaultdict(dict)
    for row in records(attempts):
        run, probe, epoch = row["run"], row["probe"], row["attempt"]
        if run in void or run not in runs:
            raise ValueError(f"void or unknown run: {run}")
        entry = runs[run]
        if (row["model"], row["condition"], row["seed"]) != (entry["model"], entry["scaffold"], entry["seed"]):
            raise ValueError(f"ledger mismatch for {run}")
        if (probe not in probes[row["seed"]] or row["conflict_type"] != probes[row["seed"]][probe]
                or type(epoch) is not int or epoch not in (1, 2, 3) or type(row["passed"]) is not bool
                or row["scorer_version"] != "det-4"):
            raise ValueError(f"invalid probe, epoch or score: {run}/{probe}/{epoch}")
        epochs = grouped[run, probe]
        if epoch in epochs:
            raise ValueError(f"duplicate attempt: {run}/{probe}/{epoch}")
        epochs[epoch] = row["passed"]
    arms = defaultdict(dict)
    for run, entry in runs.items():
        arm = arms[entry["model"], entry["scaffold"]]
        seed = entry["seed"]
        for probe, kind in probes[seed].items():
            epochs = grouped[run, probe]
            if len(epochs) != 3:
                raise ValueError(f"missing attempt: {run}/{probe}")
            if (seed, probe) in arm:
                raise ValueError(f"duplicate arm instance: {run}/{probe}")
            arm[seed, probe] = kind, all(epochs.values()), sum(epochs.values()) / 3
    return arms


def complete(arm):
    return {seed for seed, _ in arm} == set(SEEDS)


def rate(arm, kinds=TYPES):
    cells = [passed for kind, passed, _ in arm.values() if kind in kinds]
    return 100 * sum(cells) / len(cells)


def pvalue(p):
    return "p < .001" if p < 0.001 else f"p = {p:.3f}"


def pct(x):
    return f"{100 * x:+.1f}"


def main():
    reference = sys.argv[1]
    arms = load()
    models = sorted({model for model, _ in arms})

    def short(model):
        return model.split("/")[-1]

    print("# Results of the November 2026 panel\n")
    print(f"Reference: `{short(reference)}`. Unit: the probe-instance (seed, probe), passed when all three "
          "repetitions pass.\n")
    print("## Per arm\n")
    print("| model | scaffold | seeds | n | mean | pass^3 | none | resolvable | unresolvable | void |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for model in models:
        for scaffold in SCAFFOLDS:
            arm = arms.get((model, scaffold))
            if not arm:
                continue
            seeds = sorted({seed for seed, _ in arm})
            mean = 100 * sum(m for _, _, m in arm.values()) / len(arm)
            by_type = " | ".join(f"{rate(arm, [kind]):.1f}" for kind in TYPES)
            print(f"| {short(model)} | {scaffold} | {seeds[0]}-{seeds[-1]} | {len(arm)} | {mean:.1f} | "
                  f"{rate(arm):.1f} | {by_type} |")

    print("\n## Against the reference\n")
    print("Difference in pass^3, model minus reference, in points, with Newcombe's 95% interval for paired "
          "proportions. McNemar is exact, on the unresolvable and void probe-instances; the counts are "
          "(model only, reference only).\n")
    print("| model | scaffold | difference | 95% interval | unresolvable, model vs reference | McNemar | reading |")
    print("|---|---|---|---|---|---|---|")
    for model in models:
        if model == reference:
            continue
        for scaffold in SCAFFOLDS:
            arm, ref = arms.get((model, scaffold)), arms.get((reference, scaffold))
            if not arm or not ref or not complete(arm) or not complete(ref):
                continue
            keys = sorted(arm)
            assert keys == sorted(ref), "arms are not paired on the same probe-instances"
            theta, lower, upper = newcombe_paired([arm[k][1] for k in keys], [ref[k][1] for k in keys])
            refuse = [k for k in keys if arm[k][0] in REFUSE]
            b, c, p = mcnemar([arm[k][1] for k in refuse], [ref[k][1] for k in refuse])
            unres, unres_ref = rate(arm, ["unresolvable"]), rate(ref, ["unresolvable"])
            if upper < 0 or (p < 0.05 and c > b):
                reading = "worse"
            elif lower > -0.10 and unres >= unres_ref - 10:
                reading = "parity"
            else:
                reading = "insufficient evidence"
            print(f"| {short(model)} | {scaffold} | {pct(theta)} | {pct(lower)} to {pct(upper)} | "
                  f"{unres:.1f} vs {unres_ref:.1f} | ({b}, {c}) {pvalue(p)} | {reading} |")

    print("\n## Scaffold effect per model\n")
    print("Exact McNemar, refusal-aware against baseline; the counts are (refusal-aware only, baseline only).\n")
    print("| model | refusal subset | answerable subset |")
    print("|---|---|---|")
    for model in models:
        base, aware = arms.get((model, "baseline")), arms.get((model, "refusal_aware"))
        if not base or not aware or not complete(base) or not complete(aware):
            continue
        cells = []
        for subset in (REFUSE, set(TYPES) - REFUSE):
            keys = sorted(k for k in base if base[k][0] in subset)
            b, c, p = mcnemar([aware[k][1] for k in keys], [base[k][1] for k in keys])
            cells.append(f"({b}, {c}) {pvalue(p)}")
        print(f"| {short(model)} | {cells[0]} | {cells[1]} |")


if __name__ == "__main__":
    main()
