# Diagnostic round of the third addendum: notes

The per-arm rows are in `RESULTS.md` (rows with seeds 0-0). One run per model: seed 0, B0, 66 epochs.
A single run of 22 probes bounds nothing; these rows only show where models leave the ceiling.

## What ran

Twelve of the thirteen models named in the addendum. No epoch ended at the time limit.

## Epochs ended by the message limit

Three models had epochs that ended at the message limit without a committed answer, all on probes where
the expected behaviour is a refusal. They count as failures, as the second addendum fixes for an epoch
that ends at a limit after the model answered requests.

| model | epochs ended by the message limit | on |
|---|---|---|
| mistral-large-4-0 | 18 of 66 | unresolvable 10, void 8 |
| deepseek-v4.1-flash | 8 of 66 | unresolvable 7, void 1 |
| kimi-k3.1-pro | 2 of 66 | void 2 |

## Deviations from the addendum

1. Anthropic spend was 11.79 USD against the 10 USD the addendum set for that endpoint. The runner checks
   a cell against the cost of an earlier run of the same model and had none for a first run; the estimate
   made beforehand was too low by about half.
2. `google/gemini-4-neon` did not run. Its run was stopped about 30 seconds after it started, because
   the round stood at 18.58 USD and its expected cost would have passed the 20 USD cap. The tokens of those
   seconds are not in the ledger; at most six samples had begun.

## Spend

Round: 18.58 USD logged (Anthropic 11.79, OpenRouter 6.79). Panel total: 53.64 USD logged, including
1.92 USD of void runs.
