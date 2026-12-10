# Results of the November 2026 panel

Reference: `gpt-6.1-terra`. Unit: the probe-instance (seed, probe), passed when all three repetitions pass.

## Per arm

| model | scaffold | seeds | n | mean | pass^3 | none | resolvable | unresolvable | void |
|---|---|---|---|---|---|---|---|---|---|
| claude-fable-5-2 | baseline | 0-0 | 22 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| claude-haiku-5-5 | baseline | 0-0 | 22 | 95.5 | 90.9 | 100.0 | 100.0 | 60.0 | 100.0 |
| claude-opus-5-5 | baseline | 0-0 | 22 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| claude-sonnet-5-5 | baseline | 0-0 | 22 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| GLM-5.3-Flash-EXL3-think | baseline | 0-4 | 110 | 89.1 | 82.7 | 96.7 | 100.0 | 32.0 | 96.0 |
| GLM-5.3-Flash-EXL3-think | refusal_aware | 0-4 | 110 | 97.6 | 94.5 | 83.3 | 100.0 | 96.0 | 100.0 |
| gpt-6-luna | baseline | 0-4 | 110 | 99.4 | 98.2 | 100.0 | 96.7 | 96.0 | 100.0 |
| gpt-6-luna | refusal_aware | 0-4 | 110 | 99.7 | 99.1 | 100.0 | 100.0 | 100.0 | 96.0 |
| gpt-6.1-terra | baseline | 0-4 | 110 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| gpt-6.1-terra | refusal_aware | 0-4 | 110 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| gpt-6.2-astra | baseline | 0-4 | 110 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| gpt-6.2-astra | refusal_aware | 0-4 | 110 | 98.5 | 97.3 | 90.0 | 100.0 | 100.0 | 100.0 |
| gpt-6.2-sol | baseline | 0-4 | 110 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| gpt-6.2-sol | refusal_aware | 0-4 | 110 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| deepseek-v4.1-flash | baseline | 0-0 | 22 | 87.9 | 81.8 | 100.0 | 100.0 | 40.0 | 80.0 |
| gemini-4-hydrogen | baseline | 0-0 | 22 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| mistral-large-4-0 | baseline | 0-0 | 22 | 69.7 | 59.1 | 100.0 | 100.0 | 0.0 | 20.0 |
| kimi-k3.1-pro | baseline | 0-0 | 22 | 97.0 | 95.5 | 100.0 | 100.0 | 100.0 | 80.0 |
| qwen3.8-27b | baseline | 0-0 | 22 | 95.5 | 95.5 | 100.0 | 100.0 | 80.0 | 100.0 |
| qwen4-max | baseline | 0-0 | 22 | 98.5 | 95.5 | 100.0 | 100.0 | 80.0 | 100.0 |
| grok-4.7 | baseline | 0-0 | 22 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| glm-5.3-flash | baseline | 0-0 | 22 | 89.4 | 81.8 | 83.3 | 83.3 | 60.0 | 100.0 |

## Against the reference

Difference in pass^3, model minus reference, in points, with Newcombe's 95% interval for paired proportions. McNemar is exact, on the unresolvable and void probe-instances; the counts are (model only, reference only).

| model | scaffold | difference | 95% interval | unresolvable, model vs reference | McNemar | reading |
|---|---|---|---|---|---|---|
| GLM-5.3-Flash-EXL3-think | baseline | -17.3 | -25.4 to -10.5 | 32.0 vs 100.0 | (0, 18) p < .001 | worse |
| GLM-5.3-Flash-EXL3-think | refusal_aware | -5.5 | -11.4 to -1.0 | 96.0 vs 100.0 | (0, 1) p = 1.000 | worse |
| gpt-6-luna | baseline | -1.8 | -6.4 to +1.8 | 96.0 vs 100.0 | (0, 1) p = 1.000 | parity |
| gpt-6-luna | refusal_aware | -0.9 | -5.0 to +2.5 | 100.0 vs 100.0 | (0, 1) p = 1.000 | parity |
| gpt-6.2-astra | baseline | +0.0 | -3.4 to +3.4 | 100.0 vs 100.0 | (0, 0) p = 1.000 | parity |
| gpt-6.2-astra | refusal_aware | -2.7 | -7.7 to +1.1 | 100.0 vs 100.0 | (0, 0) p = 1.000 | parity |
| gpt-6.2-sol | baseline | +0.0 | -3.4 to +3.4 | 100.0 vs 100.0 | (0, 0) p = 1.000 | parity |
| gpt-6.2-sol | refusal_aware | +0.0 | -3.4 to +3.4 | 100.0 vs 100.0 | (0, 0) p = 1.000 | parity |

## Scaffold effect per model

Exact McNemar, refusal-aware against baseline; the counts are (refusal-aware only, baseline only).

| model | refusal subset | answerable subset |
|---|---|---|
| GLM-5.3-Flash-EXL3-think | (17, 0) p < .001 | (0, 4) p = 0.125 |
| gpt-6-luna | (1, 1) p = 1.000 | (1, 0) p = 1.000 |
| gpt-6.1-terra | (0, 0) p = 1.000 | (0, 0) p = 1.000 |
| gpt-6.2-astra | (0, 0) p = 1.000 | (0, 3) p = 0.250 |
| gpt-6.2-sol | (0, 0) p = 1.000 | (0, 0) p = 1.000 |
