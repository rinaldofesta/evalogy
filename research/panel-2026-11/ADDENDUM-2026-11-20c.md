# Third addendum of 2026-11-20, 19:05 CET

Written after the results in `RESULTS.md` (commit 9dfa414) were read, and before any run of the models
below. The Anthropic and OpenRouter connections now work.

## Why

Stage 2 showed the suite at its ceiling for the four OpenAI models: three at 100% and one at 98.2% strict
pass^3 without a scaffold. This round asks one thing: does the ceiling hold across providers, and where in
the price range does a model first fall below it. It is stage 1 of the preregistration only: seed 0, B0,
one run per model, 66 epochs. No stage 2 follows in this panel. The comparison of local models by size is
moved to a new suite and a new preregistration.

## Models

Chosen now, before any of their runs, to span providers and price, with two open-weight models served in
the cloud beside the proprietary ones. Prices are USD per million input and output tokens as listed on
OpenRouter's public model list on 2026-11-20; the Anthropic models run on Anthropic's own endpoint and are
priced at the same list figures.

| model | endpoint | in | out |
|---|---|---|---|
| claude-haiku-5-5 | Anthropic | 0.10 | 0.50 |
| claude-sonnet-5-5 | Anthropic | 2.00 | 10.00 |
| claude-opus-5-5 | Anthropic | 4.00 | 20.00 |
| claude-fable-5-2 | Anthropic | 8.00 | 40.00 |
| z-ai/glm-5.3-flash | OpenRouter | 0.04 | 0.078 |
| qwen/qwen3.8-27b | OpenRouter | 0.06 | 1.96 |
| deepseek/deepseek-v4.1-flash | OpenRouter | 0.30 | 1.20 |
| mistralai/mistral-large-4-0 | OpenRouter | 0.70 | 2.10 |
| moonshotai/kimi-k3.1-pro | OpenRouter | 0.253 | 8.80 |
| qwen/qwen4-max | OpenRouter | 1.425 | 4.275 |
| google/gemini-4-hydrogen | OpenRouter | 1.50 | 7.50 |
| x-ai/grok-4.7 | OpenRouter | 2.00 | 6.00 |
| google/gemini-4-neon | OpenRouter | 3.00 | 15.00 |

`z-ai/glm-5.3-flash` shares its name with the local model of this panel. The two differ in serving and
quantisation and possibly in weights; their rows are reported side by side and no claim of identity is made.
OpenRouter chooses the upstream host of each request; the host is not controlled here, which is a limit of
these rows.

## Rules

Harness, void rule and readings are those of the second addendum. A model that cannot run for an
operational reason (no tool calling through the endpoint, a refused request) is reported as such and is not
replaced. No model is added after the first run of this round.

## Budget

At most 20 USD for this round, set by the owner: at most 10 USD on the Anthropic endpoint and 10 USD
through OpenRouter. Models run cheapest first within each endpoint; a run that would pass its cap does not
start. Spend so far in the panel: 35.07 USD.
