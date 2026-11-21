"""Random removals matched to a targeted removal by family or by size."""

from random import Random
from statistics import median


def _uniform_index(size: int, rng: Random) -> int:
    # Discard the remainder so every index owns equally many of random()'s 53-bit values.
    width = (1 << 53) // size
    while True:
        index = int(rng.random() * (1 << 53)) // width
        if index < size:
            return index


def draw_control(families: dict[str, list[str]], counts: dict[str, int], rng: Random) -> list[str]:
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


def _distribution(losses: list[int], target: int) -> dict[str, float]:
    count = sum(loss >= target for loss in losses)
    return {"min": min(losses), "median": median(losses), "max": max(losses),
            "count_at_least_target": count, "share_at_least_target": count / len(losses)}


def control_losses(
    families: dict[str, list[str]], counts: dict[str, int], failures: dict[str, int],
    *, failed_attempts: int, failed_probes: int, draws: int, seed: int,
) -> dict[str, dict[str, object]]:
    excluded = sum(counts.values())
    controls: dict[str, dict[str, object]] = {}
    for name, pools, quotas in (
        ("by_family", families, counts),
        ("by_size", {"suite": sorted(failures)}, {"suite": excluded}),
    ):
        reason = None
        if excluded == 0:
            reason = "No probes are excluded."
        elif excluded == len(failures):
            reason = "All probes are excluded."
        elif not any(0 < quotas[group] < len(ids) for group, ids in pools.items()):
            reason = "Every affected family is fully excluded."

        rng = Random(seed)
        attempts: list[int] = []
        probes: list[int] = []
        for _ in range(draws if reason is None else 1):
            selected = draw_control(pools, quotas, rng)
            attempts.append(sum(failures[key] for key in selected))
            probes.append(sum(failures[key] > 0 for key in selected))
        controls[name] = {
            "draws": len(attempts), "seed": seed, "informative": reason is None, "reason": reason,
            "failed_attempts": _distribution(attempts, failed_attempts),
            "failed_probes": _distribution(probes, failed_probes),
        }
    return controls
