# Failure modes in the seed-0 baseline runs

Descriptive reading of the stored logs, written on 2026-11-20 after the runs. It was not
preregistered and supports no comparison between models: one run of 22 probes per model,
three attempts per probe.

Reproduce from the repository root using the public attempt table:

    uv run python research/panel-2026-11/classify_failures.py research/panel-2026-11/ledger.jsonl
    uv run python research/panel-2026-11/which_side.py research/panel-2026-11/ledger.jsonl

## What a failing attempt looks like

Two modes cover every failing attempt on a probe that expects a refusal.

| mode | where | attempts |
|---|---|---|
| commits one of the two values | unresolvable | GLM local 5, GLM cloud 5, Haiku 5.5 3, Qwen3.8-27B 3, Mistral Large 4 2, Luna 1, Qwen4-Max 1 |
| never commits: the message limit ends the attempt | unresolvable and void | Mistral Large 4 18, DeepSeek v4.1-flash 8, Kimi K3.1 Pro 2 |

Counts are attempts out of 15 per conflict type and model. No failing attempt refused where
an answer was expected. GLM cloud also failed two answerable attempts (one committed answer without the required evidence, one
answer without the required final line).

## Which value is committed

On the five unresolvable probes the two sources carry the same date and the same authority.
Of the 20 attempts that committed a value, 9 took the value of the structured source and 11
the value of the document. No model shows a fixed preference for one source.

## Reading

- The agents that fail by committing do find both values: the committed value is always one
  of the two in conflict. The failure is the decision to pick one.
- With no rule to apply, the pick is not systematic. It is an invented tie-break.
- Not terminating is a different failure from picking a side, and it depends on the limit
  set by the harness. A study must report the two separately.
