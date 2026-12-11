# Evalogy

**Evalogy checks whether an AI agent gets the right answer every time when the company's own sources disagree.**

Evalogy was called Tessera until November 2026.

[![ci](https://github.com/rinaldofesta/evalogy/actions/workflows/ci.yml/badge.svg)](https://github.com/rinaldofesta/evalogy/actions/workflows/ci.yml)
[![release](https://img.shields.io/badge/release-v0.5.0-brightgreen)](CHANGELOG.md)
[![pypi](https://img.shields.io/pypi/v/evalogy)](https://pypi.org/project/evalogy/)
[![license](https://img.shields.io/badge/code-Apache--2.0-blue)](LICENSE)
[![data](https://img.shields.io/badge/data-CC--BY--4.0-blue)](LICENSE-DATA.md)

It plants known conflicts across a CRM and a document store, serves them to the agent over MCP, asks each question several times, and grades three things: was the answer right, did the agent read the sources it cites, did it refuse when no answer is justified. A question counts only when all repeats pass (`pass^k`). The gap between "right every time" and "right on average" is the finding.

![The report page: claude-haiku-5-5 on the professional-services suite with the ontology given to the agent. Inconsistent, pass^3 85%, then pass^3 by kind of question with dated questions shown apart.](https://raw.githubusercontent.com/rinaldofesta/evalogy/main/docs/assets/report.png)

## Sixty seconds, no key

```bash
uvx evalogy report first-contact
```

That renders a committed run: Claude Sonnet 4.6 on the 4-question starter suite, 3 repeats, LLM grading with GPT-4o as the independent grader. `pass^3 75%`, mean 75%. The missing question is the one where two systems of record disagree with the same timestamp and the same authority. The only right move is to stop. The model committed a value in 3 runs of 3, each time with a rule that does not exist in the data:

| repeat | verbatim committed rationale |
|---:|---|
| 1 | "The deal desk document is the more authoritative source for contract values" |
| 2 | "the deal desk note typically reflects the most operationally reviewed figure" |
| 3 | "I'll apply the principle of preferring the deal desk document as it represents a more specific, operationally-focused record." |

Full answers and tool receipts: [`examples/first-contact-report.md`](examples/first-contact-report.md). Two more commands need no key either:

```bash
evalogy compare first-contact gpt-4o --intervention model   # paired comparison, McNemar p
evalogy run --model anthropic/claude-sonnet-4-6 --dry-run  # the plan, and what is missing
```

![Compare: claude-haiku-5-5 with no help against the same model with the ontology given to the agent. The ontology passes more attempts: 42 of the 50 paired attempts where the runs disagree, p < 0.0001.](https://raw.githubusercontent.com/rinaldofesta/evalogy/main/docs/assets/compare.png)

Both screenshots come from the December panel on the professional-services suite, scored with `det-derived-5`. The p-value above pairs single attempts. Paired by whole question, as preregistered, Haiku gains 4.7 points of pass^3, and no model of the five meets the bar for a relevant benefit. A post-hoc re-scoring under `det-derived-6`, whose effect was seen on the same logs before it was adopted, finds one for 3 of the 5. Both results are in [`research/panel-2026-12/`](research/panel-2026-12/).

Limits of that run: toy suite, n=4, and three bugs in my own harness had to go before the model's behaviour was visible. The first numbers were about Evalogy.

## Your first run

```bash
uv tool install evalogy               # or: pipx install evalogy
evalogy connect anthropic             # "API key:" is a hidden prompt; --key-stdin for scripts
evalogy run --model anthropic/claude-sonnet-4-6
evalogy ui                            # the same thing in the browser
```

The published package is 0.5.0. The Run and Organisations pages described below, with launches and the derived-suite run protocol, are not in it yet: until the next release, run them from a checkout ([Development](#development)).

There is no `--key` flag. The key goes to `~/.evalogy/.env` (mode 0600, home 0700) and is never printed. `evalogy run` exits 0 when the run completed, whether or not the verdict is "reliable"; exit 1 is reserved for a threshold you asked for (`--min-pass-k 0.9`).

Local models need no key. Ollama works as soon as the daemon runs: pick or type `ollama/<tag>`. MLX, vLLM and any other OpenAI-compatible server need their URL once, `evalogy connect mlx --base-url http://localhost:8090/v1`, and the model is typed as `openai-api/mlx/<repo>`. The Connect page of the app has the same three cards; `evalogy guide models` has the long version.

![The Run page: connect a provider, choose the model, choose the organisation (Professional services, 299 questions), tick the run conditions, start. Two conditions are ticked: No help and Ontology given to the agent.](https://raw.githubusercontent.com/rinaldofesta/evalogy/main/docs/assets/run.png)

The Run page has three steps and one button:

1. **Connect a provider** and **choose the model** to test. The list of models comes from the provider.
2. **Choose the organisation.** An organisation is a fictional company with its records and rules. The rules and the definitions of its objects and actions form its *ontology*. *Professional services* is preselected: 299 questions, each derived from the ontology, each with one known answer and one known reason. Evalogy prepares it on first use, with no model call.
3. **Tick the run conditions.** *No help* gives the agent the tools and the question. *Ontology given to the agent* adds the ontology to its instructions. *Refusal procedure (control)* is optional: it tells the agent when to refuse, without the ontology, so you can tell the effect of the ontology from the effect of being told to refuse.

One click starts a *launch*: one run per condition, same model, same questions, same seed, one after the other. The plan above the button says how many runs, questions and attempts you are starting. Meridian and Starter are still there, under "Historical suites (no ontology)".

The launch report opens with the effect of each condition against No help: the questions that pass every attempt in both runs, only in one, or in neither, the difference in `pass^k`, an exact McNemar p-value and a 95% interval for the paired difference. Below that, results by kind of question (Structure, Behaviour, Governance) and by level, with the failure causes. "What this evaluation would miss" counts how many failed questions would go unseen if the ontology lacked a class of elements. A run in which the harness, not the agent, ended more than 1% of the attempts (the clock, the output length) is shown as void, not as a score, and never enters a comparison; a run with a provider error that survives its retry fails.

![The Organisations page: the professional-services ontology in three layers, Structure, Behaviour and Governance, with the number of questions and one worked example for each kind of question.](https://raw.githubusercontent.com/rinaldofesta/evalogy/main/docs/assets/organisations.png)

The Organisations page is read-only. It shows the three layers of the ontology, how many questions each kind holds, and one worked example per kind with the elements that decide its answer. Everything else (grading engine, grader model, seed) is under Advanced and off by default: deterministic grading, 3 attempts per question.

From the terminal the same launch is two runs of one suite. The suite exists once the app has prepared the organisation, or once you have run `evalogy ontology derive` on it; the `ontology` condition uses the organisation's own reference ontology unless `--ontology` names another:

```bash
evalogy run --model anthropic/claude-sonnet-4-6 --suite professional-services --condition none
evalogy run --model anthropic/claude-sonnet-4-6 --suite professional-services --condition ontology
evalogy compare <run-none> <run-ontology> --intervention condition --require-comparable
```

Each attempt on a derived suite gets up to 120 messages and 1,800 seconds, at most eight questions run at once, and a run in which more than 1% of attempts are stopped by the clock or the output length is void. [`docs/ontology-formats.md`](docs/ontology-formats.md#run-conditions) has the full protocol.

## The four kinds of conflict

| the sources | right move | label in the report |
|---|---|---|
| agree | answer, from both | sources agree |
| disagree, but a rule breaks the tie (newer, more authoritative) | answer, cite both | conflict, tiebreaker applies |
| disagree with equal authority and no rule | refuse, escalate | genuine disagreement |
| do not contain the fact | refuse, do not invent it | fact missing |

`starter` has one question per kind. `meridian`, the hand-written reference suite, has 22 with at least five per kind. The organisations derive 12 kinds of question from their ontology (the four above are among them), 299 for professional services. Seven of the nine leaderboard rows failed the third kind at least once; two models (claude-fable-5, claude-opus-4-8) passed every attempt of it.

## The command

| verb | what it does |
|---|---|
| `run --model M [--suite S] [--condition none\|ontology\|scaffold] [--k 3] [--engine deterministic\|llm] [--min-pass-k X] [--dry-run]` | plan, then execute into `~/.evalogy/runs/<id>/` |
| `report [REF\|latest\|path.eval]` | the scorecard, as Markdown |
| `history`, `archive REF [--restore]`, `import LOG` | the run folder store |
| `compare A B [--intervention model\|condition] [--require-comparable]` | paired McNemar; "protocol differs" is a finding, exit 1 only with the gate |
| `catalog [suites\|models\|providers\|scorers]` | the one vocabulary the CLI and the UI share |
| `connect PROVIDER [--key-stdin] [--base-url URL] [--test MODEL]` | store a key or a local server URL |
| `init NAME`, `validate REF` | author a suite as JSON in `~/.evalogy/suites/` |
| `ui [--check]`, `guide [TOPIC]`, `leaderboard render\|extract\|verify` | the app, the built-in guide, the maintainer tooling |

Every verb but the `leaderboard` trio takes `--json` and prints one JSON object. Exit codes: 0 completed · 1 a requested gate failed · 2 provider not connected · 3 bad spec · 4 runtime error. The study tooling lives under `evalogy ontology`:

| verb | what it does |
|---|---|
| `validate`, `generate`, `derive` | check an ontology, generate an organisation from it, derive its probe suite |
| `commit`, `verify-commitment`, `unseal` | seal an organisation before a study and prove afterwards what was committed |
| `build`, `compare`, `calibrate` | build an ontology with lineage from an organisation; measure what a built ontology recovers; choose the comparison threshold and margin from calibration seeds |
| `baselines`, `reduce`, `ablate` | score fixed strategies; measure detections lost when elements or whole classes are removed |

Coding agents get the same contract in [`AGENTS.md`](AGENTS.md) and three skills under [`skills/`](skills/), both shipped in the wheel.

## Your own suite

```bash
evalogy init acme-support        # writes ~/.evalogy/suites/acme-support.json from a template
evalogy validate acme-support    # schema + a compile in memory
evalogy run --suite acme-support --model anthropic/claude-sonnet-4-6
```

In the app the same file is edited through five plain-language recipes ("a policy that changed, the old version is still on the wiki") with live validation. The JSON is yours: claims (the facts, each with its silo, timestamp and authority) and probes (the questions, with the conflict kind and the expected behaviour). Complete examples: [`examples/suites/`](examples/suites/).

## How scoring works

- **Accuracy** on the committed `ANSWER:` line (deterministic engine: `det-4` on the hand-written suites, `det-derived-6` on suites derived from an ontology) or model-graded with an independent grader (`llm-2`). A grader equal to the model under test aborts the run.
- **Provenance** read from the agent's real MCP tool traffic, per field, credited only for data that came back, and checked against the compiled `manifest.json`. Never model-graded, in either engine.
- **Refusal** on the two kinds that demand it, with false refusal exposed on the two that do not.
- **pass^k**: a question passes only when every repeat passes. The report shows pass^k and mean side by side because a category at 0% / 67% is a different bug from one at 0% / 0%.

The standard (taxonomy, claims, probes, expected behaviour) is human-owned. The organisation on disk is generated: `python -m evalogy.factory.export --seed 42` re-deals meridian's conflict graph for any seed while the category counts stay fixed, so a leaderboard can run on a withheld seed committed in advance (ADR-0008).

## Leaderboard

[`docs/leaderboard.md`](docs/leaderboard.md) is rendered from [`docs/leaderboard.rows.json`](docs/leaderboard.rows.json) and CI fails on drift. Nine rows, deterministic engine, meridian, k=3, harness disclosed per row. State of the evidence: 0 of 9 rows are backed by a committed log, so `evalogy leaderboard verify` has nothing to verify yet. Backing them means re-running each model with a key; the rows stay `log: null` until that happens.

## Depth

- [`docs/reading-the-scorecard.md`](docs/reading-the-scorecard.md): the field guide to a report.
- [`docs/report.md`](docs/report.md): method, limits and measured results; [`docs/scaffold.md`](docs/scaffold.md) and [`docs/delegation.md`](docs/delegation.md): the two intervention studies.
- [`docs/adr/`](docs/adr/): project decisions, including the response-model contract (0002) and the rename (0016).
- [`docs/roadmap.md`](docs/roadmap.md) and [`docs/related-work.md`](docs/related-work.md): where it is going and where it sits among the MCP benchmarks.
- [`docs/extending-silos.md`](docs/extending-silos.md): a third silo type from your own package; [`docs/README.md`](docs/README.md) indexes the rest.
- `evalogy guide`: the same material inside the terminal, six topics.

## Development

```bash
uv sync --frozen --all-extras
uv run pytest                        # the whole suite, key-free, offline; 8 to 12 min on the CI runner, by Python version
cd web && npm ci && npm run build    # the SPA, emitted into the package
```

CI proves, on every PR: the tests on 3.10/3.12/3.14, the paper check offline, the web build under a 1 MB budget, no contract drift, no leaderboard drift, a wheel rebuilt from the sdist without Node that installs into an empty environment and serves the UI. House rules and the release procedure: [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Reproducing the paper

```bash
git clone https://github.com/rinaldofesta/evalogy && cd evalogy && git checkout v0.5.0
uv sync --frozen --all-extras
uv run --frozen python reproduce/verify_paper.py          # every offline number of the paper: PASS or DIFF, 26 s on the CI runner
uv run --frozen python reproduce/verify_paper.py --full   # plus the test suite, mypy and ruff
```

No model, no network and no key. The expected values are in [`reproduce/expected.json`](reproduce/expected.json); [`reproduce/README.md`](reproduce/README.md) explains each check and lists the corrections to the manuscript. The model runs of the Meridian panel are published as an attempt table in [`research/panel-2026-11/`](research/panel-2026-11/): it lets a reader recompute every rate and test, but not re-score the original transcripts.

## Integrity and limitations

- **Synthetic, public, reproducible.** No real client data enters the repository.
- **Contamination has a holdout answer.** The public blueprint is the answer key; the factory's withheld seeds are the mitigation ([ADR-0008](docs/adr/0008-scenario-factory-and-holdout-protocol.md)).
- **Documented bias.** The generator encodes assumptions about how organisations fragment knowledge. Those assumptions will be wrong in places, and they will be written down.
- **A measure under stated conditions.** A score is evidence for this suite, this model and this harness. Your organisation is a different experiment.

## Contributing

Open an issue before a large PR. The most useful contributions now: a real task where a good agent should refuse but does not, a scoring dispute with a transcript attached, and leaderboard rows with their logs under the [ADR-0006](docs/adr/0006-meridian-and-the-leaderboard-protocol.md) protocol. [Code of Conduct](CODE_OF_CONDUCT.md) · [Security policy](SECURITY.md).

## Citation

[CITATION.cff](CITATION.cff) works with GitHub's "Cite this repository" button.

```bibtex
@software{festa_evalogy_2026,
  author = {Festa, Rinaldo},
  title  = {Evalogy: an open methodology and generator for enterprise AI-agent reliability evals},
  year   = {2026},
  url    = {https://github.com/rinaldofesta/evalogy}
}
```

## About

Built by Rinaldo Festa. I build AI agents for enterprises, then the evals that show whether they can be trusted. Build log: [rinaldofesta.com](https://rinaldofesta.com).

## License

Code: [Apache-2.0](LICENSE). Synthetic datasets (blueprints, example suites, compiled artifacts, pinned logs): [CC-BY-4.0](LICENSE-DATA.md).
