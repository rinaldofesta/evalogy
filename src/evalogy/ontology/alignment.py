"""Exact one-to-one alignment of evidence within a kind."""

from collections import defaultdict
from dataclasses import dataclass, field
from fractions import Fraction
from math import lcm
from typing import Literal

Outcome = Literal["found", "aligned_different", "ambiguous", "split", "merged", "missed"]
Evidence = dict[str, set[str]]


@dataclass
class Match:
    outcome: Outcome
    reason: str
    partner: str | None = None
    candidates: list[str] = field(default_factory=list)
    differences: list[str] = field(default_factory=list)


def optimal_partners(weights: list[list[Fraction]]) -> list[set[int | None]]:
    """Square Hungarian assignment and alternating tight cycles, O(n^3) operations and O(n^2) space.

    Zero edges and padding extend any optimal partial matching to a permutation.
    In the dual equality graph, an edge belongs to some optimum exactly when it
    lies on an alternating cycle (including a currently assigned edge).
    """
    rows = len(weights)
    cols = len(weights[0]) if rows else 0
    if not rows or not cols:
        return [{None} for _ in weights]
    n = max(rows, cols)
    scale = lcm(*(w.denominator for row in weights for w in row))
    cost = [[0] * (n + 1) for _ in range(n + 1)]
    for i, row in enumerate(weights, 1):
        for j, w in enumerate(row, 1):
            cost[i][j] = -int(scale * w)
    u, v, owner, previous = ([0] * (n + 1) for _ in range(4))
    for i in range(1, n + 1):
        owner[0] = i
        column = 0
        visited = set()
        slack: dict[int, int] = {}
        while owner[column]:
            visited.add(column)
            row_id = owner[column]
            for j in range(1, n + 1):
                if j in visited:
                    continue
                distance = cost[row_id][j] - u[row_id] - v[j]
                if j not in slack or distance < slack[j]:
                    slack[j], previous[j] = distance, column
            column = min(slack, key=slack.__getitem__)
            delta = slack.pop(column)
            for j in visited:
                u[owner[j]] += delta
                v[j] -= delta
            for j in slack:
                slack[j] -= delta
        while column:
            parent = previous[column]
            owner[column] = owner[parent]
            column = parent
    tight = {i: [j for j in range(1, n + 1) if cost[i][j] == u[i] + v[j]] for i in range(1, n + 1)}
    reachable = {}
    for i in tight:
        seen = {i}
        pending = [i]
        while pending:
            for j in tight[pending.pop()]:
                if owner[j] not in seen:
                    pending.append(owner[j])
                    seen.add(owner[j])
        reachable[i] = seen
    return [{j - 1 if cost[i][j] else None for j in tight[i] if i in reachable[owner[j]]}
            for i in range(1, rows + 1)]


def _similarity(a: set[str], b: set[str]) -> Fraction:
    return Fraction(len(a & b), len(a | b) or 1)


def _split(reference: set[str], built: Evidence, threshold: Fraction) -> list[str]:
    groups: dict[tuple[str, ...], list[str]] = defaultdict(list)
    for name, units in built.items():
        if reference & units:
            groups[tuple(sorted(units))].append(name)
    parts = [set(key) for key in sorted(groups)]
    suffix: list[set[str]] = [set() for _ in range(len(parts) + 1)]
    for i in reversed(range(len(parts))):
        suffix[i] = suffix[i + 1] | parts[i]
    if len(parts) < 2:
        return []
    if _similarity(reference, suffix[0]) >= threshold:
        return sorted(name for names in groups.values() for name in names)

    remaining = 100_000

    def witness(i: int, units: set[str], chosen: list[int]) -> list[int]:
        nonlocal remaining
        remaining -= 1
        if remaining < 0:
            raise ValueError("lineage.json: split search exceeds the 100000 subset limit")
        if _similarity(reference, units) >= threshold:
            return chosen
        possible = reference & (units | suffix[i])
        if i == len(parts) or len(possible) < threshold * len(reference | units):
            return []
        return witness(i + 1, units | parts[i], [*chosen, i]) or witness(i + 1, units, chosen)

    return sorted(name for i in witness(0, set(), []) for name in groups[tuple(sorted(parts[i]))])


def align(reference: Evidence, built: Evidence, threshold: Fraction, margin: Fraction) -> dict[str, Match]:
    names, partners = sorted(reference), sorted(built)
    weights = [[_similarity(reference[r], built[b]) for b in partners] for r in names]
    candidates = [[j for j, w in enumerate(row) if w >= threshold] for row in weights]
    optimal = optimal_partners([[w if w >= threshold else Fraction(0) for w in row] for row in weights])
    best_groups: dict[int, list[int]] = defaultdict(list)
    for i, eligible in enumerate(candidates):
        eligible.sort(key=weights[i].__getitem__, reverse=True)
        if eligible and (len(eligible) == 1 or weights[i][eligible[0]] > weights[i][eligible[1]]):
            best_groups[eligible[0]].append(i)
    merged: dict[int, list[int]] = {}
    for j, group in best_groups.items():
        competitors = [i for i in group if optimal[i] <= {j, None}]
        if len(competitors) > 1 and any(j in optimal[i] for i in competitors):
            merged.update((i, competitors) for i in competitors)
    result = {}
    for i, name in enumerate(names):
        eligible = candidates[i]
        options = optimal[i]
        if i in merged:
            group_names = ", ".join(names[k] for k in merged[i])
            result[name] = Match("merged", f"One best partner shared by {group_names}",
                                 candidates=[partners[eligible[0]]])
        elif len(options) > 1:
            result[name] = Match("ambiguous", "Different partners in equal-weight optimal assignments",
                                 candidates=sorted(partners[j] for j in options if j is not None))
        elif len(eligible) > 1 and weights[i][eligible[0]] - weights[i][eligible[1]] < margin:
            best = weights[i][eligible[0]]
            result[name] = Match("ambiguous", f"Best two similarities {best} and {weights[i][eligible[1]]} within margin",
                                 candidates=sorted(partners[j] for j in eligible if best - weights[i][j] < margin))
        elif None not in options:
            j = next(j for j in options if j is not None)
            result[name] = Match("found", f"Evidence similarity {weights[i][j]}", partner=partners[j])
        elif not eligible and (pieces := _split(reference[name], built, threshold)):
            result[name] = Match("split", "Only a union of built elements reaches the threshold", candidates=pieces)
        else:
            reason = "No raw evidence for this reference element" if not reference[name] else "No eligible alignment"
            result[name] = Match("missed", reason)
    return result
