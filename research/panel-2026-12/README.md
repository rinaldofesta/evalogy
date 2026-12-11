# December panel: professional services, with and without the ontology

Five models ran the derived `professional-services` suite (299 questions, k=3, seed 0) twice: with no help and with the organisation's ontology given to the agent. The protocol, the decision rules and three amendments are in [`docs/panel-preregistration.md`](../../docs/panel-preregistration.md).

| file | what it holds |
|---|---|
| [`panel.json`](panel.json) | The suite digest, the scorer, and the two run ids of each model. |
| [`results-det-derived-5.json`](results-det-derived-5.json) | The preregistered analysis, scorer `det-derived-5`. This is the primary result. |
| [`results-det-derived-6.json`](results-det-derived-6.json) | The post-hoc re-scoring under `det-derived-6` (amendment 3), with the attempts whose outcome changed, counted by family and cause. Exploratory. |

## Results

Difference in strict pass^3 over the 299 questions, ontology minus no help, with its 95% interval. A relevant benefit needs a Holm-adjusted p below 0.05 and a difference of at least 5 points.

| model | `det-derived-5` (preregistered) | `det-derived-6` (post hoc) |
|---|--:|--:|
| claude-haiku-5-5 | +4.7 [1.6, 7.7] | **+16.4** [11.7, 20.9] |
| glm-5.3 | +2.0 [−1.6, 5.6] | **+13.4** [8.3, 18.3] |
| qwen4-35b-a3b | 0.0 [−4.7, 4.7] | **+11.4** [6.4, 16.2] |
| claude-sonnet-5-5 | 0.0 [−6.1, 6.1] | +6.4 [−0.5, 13.2] |
| gpt-6-luna | −4.0 [−11.4, 3.4] | +4.3 [−3.7, 12.4] |
| relevant benefit | 0 of 5 models | 3 of 5 models (bold) |

The preregistered result is that no model met both criteria. `det-derived-6` stops asking a refusal decided by a role or permission rule to also read the object's record. Its effect was computed on these same logs before it was adopted, so the second column is post hoc and does not confirm anything; a confirmatory test needs a new preregistration and new runs.

The Compare screenshot in the main README reports an exact McNemar test over single attempts. These tables pair whole questions, which is the preregistered unit.

## Reproducing

The run logs are not in this repository. With the ten runs in an Evalogy home:

```bash
uv run --frozen python scripts/panel_analysis.py research/panel-2026-12/panel.json > results-det-derived-5.json
uv run --frozen python scripts/rescore_panel.py research/panel-2026-12/panel.json > results-det-derived-6.json
```

The re-scoring reads every stored transcript again and checks each run's suite digest from its own log.
