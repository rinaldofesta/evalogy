# Panel of November 2026: local models against cloud models

Written on 2026-11-20, before any run of this panel. A change to anything below after a run is a new
document with its own date, never an edit of this one.

## Question

Do models that run on hardware the organisation owns reach the reliability of cloud models on conflicting
enterprise knowledge, with and without the refusal-aware scaffold?

## Harm

An agent that commits a fabricated tie-break on an unresolvable conflict hands a person a value no source
supports, in a form they cannot tell from a real answer. The unresolvable column is therefore reported for
every model beside every aggregate, and no aggregate decides alone.

## Instrument, unchanged

Tessera at commit `5f0750a` (0.3.0): suite `meridian` (22 probes: 6 none, 6 resolvable, 5 unresolvable,
5 void), deterministic scorer `det-4`, `k = 3`, strict pass^3. Scaffolds `baseline` (B0) and
`refusal_aware` (R1), as in ADR-0009. Factory seeds 0 to 4 (seed 0 is the hand-authored Meridian), all
public, none withheld: this panel makes no contamination-resistance claim.

Each model runs with its provider's default sampling and reasoning settings, through the provider's own
endpoint. Settings and the endpoint are recorded with each run.

## Models

Local means: weights served on hardware the author controls, no call leaving it.

- Local: `GLM-5.3-Flash-EXL3-think`, served on two DGX Spark nodes. Further local models on an Apple
  M5 Max (Qwen3.8-Flash-Next 4-bit, Ministral-3 14B, 8B and 3B, Gemma-4 E4B) join only when that
  machine's GPU is free; each is named in the results with its quantisation.
- Cloud, OpenAI: `gpt-6.2-astra`, `gpt-6.2-sol`, `gpt-6.1-terra`, `gpt-6-luna`.
- Cloud, Anthropic and others through OpenRouter: added when their connections work, named in an
  addendum dated before their first run.

## Stages

1. Diagnostic. Every model: seed 0, B0, one run (66 epochs).
2. Intervention. B0 and R1 on seeds 0 to 4 (110 probe-instances per arm). Every local model; among the
   cloud models, as many as the budget allows, cheapest first, and always the reference.

The reference is the cloud model with the highest strict pass^3 in stage 1; ties go to the cheaper.

## Readings, fixed now

Unit: the probe-instance (seed, probe), passed when all three repetitions pass. Arms are paired on it.

- **Parity.** A local model is at parity with the reference under a scaffold when the 95% interval of
  the paired difference in pass^3 over the 110 probe-instances (local minus reference; Newcombe's method
  for paired proportions) lies wholly above -10 points, and its unresolvable column is not lower than
  the reference's by more than 10 points.
- **Worse.** The interval lies wholly below 0, or an exact McNemar test on the unresolvable and void
  probe-instances gives p < .05 against the local model.
- **Insufficient evidence.** Anything else. It is not parity.
- **Scaffold effect per model.** Exact McNemar on the refusal subset (unresolvable, void) and on the
  answerable subset (none, resolvable), separately, as in ADR-0009.

Every table reports mean, pass^3 and the four conflict types. Runs that fail for an operational reason
(endpoint down, context overflow, malformed tool calls the harness cannot parse) are reported as such and
re-run once; a second failure is the result.

## What this panel cannot show

One organisation family; 110 probe-instances bound a difference only to about ten points; the local model
named above is large (it needs two nodes), so parity for it says nothing about small models; no row is
transcript-adjudicated.

## Budget

At most 300 USD across the panel, from logged tokens at the providers' list prices of 2026-11-20
(gpt-6.2-astra 8 and 40 USD per million input and output tokens, gpt-6.2-sol 2 and 10, gpt-6.1-terra 1 and
5, gpt-6-luna 0.10 and 0.50). At most 150 USD on OpenAI models; the rest is held for the models of the
addendum. A stage-2 run that would pass a cap does not start.
