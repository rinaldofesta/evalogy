"""Random removals matched to a targeted removal by family and level, or by size."""

from collections import defaultdict
from collections.abc import Collection, Hashable, Iterable, Iterator
from itertools import combinations, product
from math import comb, prod
from random import Random
from statistics import median
from typing import Any, TypeVar

_K = TypeVar("_K", bound=Hashable)

MAX_EXACT_EXCLUSIONS = 4096
_FAMILY_QUESTION = "Among probes of the same families, does this removal lose more than a random exclusion of the same size?"
_FAMILY_LEVEL_QUESTION = "Among probes of the same families and levels, does this removal lose more than a random exclusion of the same size?"
_SIZE_QUESTION = "Does this removal lose more than a random exclusion of the same size from the whole suite?"


def _uniform_index(size: int, rng: Random) -> int:
    # Discard the remainder so every index owns equally many of random()'s 53-bit values.
    width = (1 << 53) // size
    while True:
        index = int(rng.random() * (1 << 53)) // width
        if index < size:
            return index


def draw_control(families: dict[_K, list[str]], counts: dict[_K, int], rng: Random) -> list[str]:
    selected = []
    for family, ids in families.items():
        count = counts[family]
        if count == len(ids):
            selected.extend(ids)
        elif count:
            pool = ids.copy()
            for _ in range(count):
                index = _uniform_index(len(pool), rng)
                selected.append(pool[index])
                pool[index] = pool[-1]
                pool.pop()
    return selected


def _loss(values: Iterable[int]) -> tuple[int, int]:
    attempts = probes = 0
    for value in values:
        attempts += value
        probes += value > 0
    return attempts, probes


def _pool_losses(values: list[int], quota: int) -> Iterator[tuple[int, int]]:
    if quota <= len(values) // 2:
        yield from map(_loss, combinations(values, quota))
    else:
        total_attempts, total_probes = _loss(values)
        for kept in combinations(values, len(values) - quota):
            attempts, probes = _loss(kept)
            yield total_attempts - attempts, total_probes - probes


def _distribution(losses: list[int], target: int, informative: bool, exact: bool) -> dict[str, float]:
    count = sum(loss >= target for loss in losses)
    share = count / len(losses) if exact else (count + 1) / (len(losses) + 1)
    return {"min": min(losses), "median": median(losses), "max": max(losses), "informative": informative,
            "count_at_least_target": count, "share_at_least_target": share}


def _level_pools(
    families: dict[str, list[str]], counts: dict[str, int], levels: dict[str, int], removed: Collection[str],
) -> tuple[dict[tuple[str, int], list[str]], dict[tuple[str, int], int]] | None:
    pools: dict[tuple[str, int], list[str]] = {}
    for family, ids in families.items():
        by_level: defaultdict[int, list[str]] = defaultdict(list)
        for key in ids:
            by_level[levels[key]].append(key)
        pools.update({(family, number): by_level[number] for number in sorted(by_level)})
    quotas = dict.fromkeys(pools, 0)
    for key in removed:
        for pool, ids in pools.items():
            if key in ids:
                quotas[pool] += 1
    if any(quota > len(pools[pool]) for pool, quota in quotas.items()):
        return None
    if any(sum(quotas[pool] for pool in pools if pool[0] == family) != count for family, count in counts.items()):
        return None
    return pools, quotas


def control_losses(
    families: dict[str, list[str]], counts: dict[str, int], failures: dict[str, int],
    *, failed_attempts: int, failed_probes: int, draws: int, seed: int,
    levels: dict[str, int] | None = None, removed: Collection[str] | None = None,
) -> dict[str, dict[str, object]]:
    excluded = sum(counts.values())
    controls: dict[str, dict[str, object]] = {}
    family_pools: dict[Any, list[str]] = families
    family_quotas: dict[Any, int] = counts
    matching, family_question = "family", _FAMILY_QUESTION
    if levels is not None and removed is not None and (leveled := _level_pools(families, counts, levels, removed)):
        family_pools, family_quotas = leveled
        matching, family_question = "family_and_level", _FAMILY_LEVEL_QUESTION
    for name, question, pools, quotas in (
        ("by_family", family_question, family_pools, family_quotas),
        ("by_size", _SIZE_QUESTION, {"suite": sorted(failures)}, {"suite": excluded}),
    ):
        groups = [([failures[key] for key in ids], quotas[group]) for group, ids in pools.items()]
        ranges = [(min(values), max(values)) for values, quota in groups if 0 < quota < len(values)]
        attempts_vary = any(low < high for low, high in ranges)
        probes_vary = any(low == 0 < high for low, high in ranges)
        possible = prod(comb(len(values), quota) for values, quota in groups)
        exact = possible <= MAX_EXACT_EXCLUSIONS
        control: dict[str, object] = {"question": question}
        if name == "by_family":
            control["matching"] = matching
        attempts: list[int] = []
        probes: list[int] = []
        if exact:
            control.update(method="exact", enumerated=possible)
            for selection in product(*(_pool_losses(values, quota) for values, quota in groups)):
                attempts.append(sum(pair[0] for pair in selection))
                probes.append(sum(pair[1] for pair in selection))
            if possible == 1:
                control["reason"] = "Only one exclusion satisfies the control's quotas."
        else:
            control.update(method="monte_carlo", draws=draws, seed=seed)
            rng = Random(f"{seed}:{name}")
            for _ in range(draws):
                selected = draw_control(pools, quotas, rng)
                attempt_loss, probe_loss = _loss(failures[key] for key in selected)
                attempts.append(attempt_loss)
                probes.append(probe_loss)
        control["failed_attempts"] = _distribution(attempts, failed_attempts, attempts_vary, exact)
        control["failed_probes"] = _distribution(probes, failed_probes, probes_vary, exact)
        controls[name] = control
    return controls
