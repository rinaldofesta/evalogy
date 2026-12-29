"""Power and false-positive rate of the confirmatory design (docs/confirmatory-preregistration.md).

    uv run --frozen --with numpy python research/confirmatory-2027-01/simulate_power.py > power.json

Each organisation asks 93 to 172 questions (the range and median of 36 trial organisations) and has its own
true effect, normal around the mean effect with standard deviation `spread`. A question is discordant with
probability `discordant` (December: 0.19 to 0.21 for three models, 0.37 and 0.51 for the others).
The spread between organisations is an assumption: December had one organisation, so nothing measures it.
"""

import json
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

REPS = 4000
SEED = 20261228


def mcnemar(b: np.ndarray, c: np.ndarray) -> np.ndarray:
    keys, inverse = np.unique(np.stack([np.minimum(b, c), b + c], 1), axis=0, return_inverse=True)
    log_factorial = np.concatenate([[0.0], np.cumsum(np.log(np.arange(1, keys[:, 1].max() + 2)))])
    p = np.empty(len(keys))
    for i, (low, n) in enumerate(keys):
        j = np.arange(low + 1)
        p[i] = min(1.0, 2 * np.exp(log_factorial[n] - log_factorial[j] - log_factorial[n - j] - n * np.log(2)).sum())
    return p[inverse.ravel()]


def sign_flip(net: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    orgs = net.shape[1]
    if orgs <= 12:
        signs = 1.0 - 2 * ((np.arange(2**orgs)[:, None] >> np.arange(orgs)) & 1)
        extra = 0
    else:
        signs, extra = rng.choice([-1.0, 1.0], size=(4095, orgs)), 1
    observed = np.abs(net.sum(1))
    hits = np.zeros(len(net))
    for block in np.array_split(signs, max(1, len(signs) // 512)):
        hits += (np.abs(net @ block.T) >= observed[:, None]).sum(1)
    return (hits + extra) / (len(signs) + extra)


def scenario(case: tuple[int, tuple[int, float, float, float]]) -> dict[str, float]:
    index, (orgs, effect, spread, discordant) = case
    rng = np.random.default_rng([SEED, index])
    sizes = rng.triangular(93, 150, 173, size=(REPS, orgs)).astype(int)
    true = np.clip(rng.normal(effect, spread, size=(REPS, orgs)), -discordant, discordant)
    gains = rng.binomial(sizes, (discordant + true) / 2)
    losses = rng.binomial(sizes - gains, ((discordant - true) / 2) / (1 - (discordant + true) / 2))
    observed = (gains.sum(1) - losses.sum(1)) / sizes.sum(1)
    p_flip, p_mcnemar = sign_flip((gains - losses).astype(float), rng), mcnemar(gains.sum(1), losses.sum(1))
    bar = observed >= 0.05
    return {"organisations": orgs, "questions": round(float(sizes.sum(1).mean())), "effect": effect, "spread": spread, "discordant": discordant,
            "flip_05": float((p_flip < 0.05).mean()), "flip_holm": float((p_flip < 0.01).mean()),
            "mcnemar_05": float((p_mcnemar < 0.05).mean()), "mcnemar_holm": float((p_mcnemar < 0.01).mean()),
            "relevant_flip_holm": float(((p_flip < 0.01) & bar).mean())}


if __name__ == "__main__":
    cases = [(j, e, s, d) for d in (0.2, 0.4) for s in (0.0, 0.03, 0.06) for e in (0.0, 0.05, 0.08, 0.10)
             for j in (6, 8, 10, 12, 16, 20)]
    with ProcessPoolExecutor(6) as pool:
        json.dump(list(pool.map(scenario, enumerate(cases))), sys.stdout, indent=1)
