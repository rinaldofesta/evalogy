# Paper check

From a checkout with the locked development environment installed, run

```sh
uv run --frozen python reproduce/verify_paper.py
```

The check replays the [authored professional-services organisation](../ontologies/professional-services/README.md) through ontology validation, generation, derivation and the seven deterministic baselines. All CLI output files and the Evalogy home live in a temporary directory. The run needs no network, keys or model.

Each line gives the item ID, PASS or DIFF, and the expected and observed values. Exit 0 means every item matched. Use `--json` for the same results as records, or `--expected PATH` to check a different copy of [expected.json](expected.json). Each expected item names the paper locations for its claim. A zero in a figure can appear as an empty cell.

## Comparing numbers

Counts must match exactly. For decimals, `value` is the published number in base units (0.049 for 4.9%). The check computes with exact fractions or 70-digit decimal precision. It scales percentages by 100, rounds half up to the last printed place, and compares the resulting string with `printed`. Trailing decimal places are significant. Scientific notation uses lowercase `e` and an exponent without a plus sign or leading zeros.

For an upper bound, the check applies the same rounding, then advances one unit in the last printed place if needed to keep the inequality true. It also checks the stated inequality against the unrounded measurement. Thus 1.1488781e-12 rounds to 1.1e-12 as a point estimate and requires 1.2e-12 as a two-significant-digit upper bound.

## Statistical methods

- Table VIII uses the one-sided 95% zero-failure bound, `1 − 0.05^(1/n)`. The five-seed column uses five times each authored family count.
- For the trend test, levels receive scores 0, 1 and 2. Conditional on the observed number of failures, the check enumerates allocations across levels, weights each by the product of its three binomial coefficients, and sums weights at or above the observed score. The z range uses the mean and variance of sampling without replacement. The bound covers the largest exact tail among the six rule-ignoring strategies.
- Family sizing uses the observed failure count of `most_recent` (47 of 299). At a 60% failure share the inclusive hypergeometric tails start at 6 of 10 and 12 of 20.

## Corrections

- **Sec. X-B, `trend.p_max`.** Replace “p ≤ 1.1 × 10⁻¹²” with “p ≤ 1.2 × 10⁻¹²”. The largest exact one-sided tail is approximately 1.1488781 × 10⁻¹² for `always_act`.
- **Sec. X-D, `ceiling.total.5`.** Replace “below 0.2%” with “an upper bound of approximately 0.2%”. At 1,495 instances the bound is 0.200183% to six decimal places. Table VIII already gives the correct one-decimal percentage.
- **Related prose in Sec. IX (Meridian).** At 22 instances the same formula gives 12.73054%. Replace “below 12.7%” with “an upper bound of approximately 12.7%”. The Meridian panel belongs to a later paper check ticket.
