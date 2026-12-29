# Changelog

All notable changes to Evalogy are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `evalogy ontology calibrate` chooses the comparison threshold and margin on organisations generated from calibration seeds, and `ontology compare --calibration` reads them from its output.
- The Run page starts from an organisation (professional services is preselected). One click starts a launch: one run per condition (No help, Ontology given to the agent, and an optional Refusal procedure control), with the same model, questions and seed.
- The report of a launch shows the paired question-level effect of each condition against No help (exact McNemar test, 95% Agresti-Min interval), results by kind of question under Structure, Behaviour and Governance and by level, and what the evaluation would miss without a class of ontology elements.
- A read-only Organisations page shows the three layers of an ontology, the questions per kind and level, one worked example per kind, and the elements no question tests.
- Run protocol for derived suites under scorer `det-derived-5`: 120 messages and 1,800 seconds per attempt, an answer committed through `submit` or one `ANSWER:` line in a reply without tool calls, disclosure read in every reply, handbook clauses counted as read under the reference ontology, and only acknowledged actions counted.
- A run is void when more than 1% of its attempts are stopped by the clock or the output length. A void run is shown as not a result and is never compared.
- The random-removal control matches by family and level: a random exclusion takes from each (family, level) group as many questions as the removal took, and `control.matching` states the rule used.
- Reports show dated and undated questions as separate strata within each family and level.
- Scorer `det-derived-6`, which replaces `det-derived-5` for derived suites: a refusal decided by a role or permission rule needs only that rule as evidence; a refusal decided by the object's state still needs its record. Its effect on the December panel was computed on the panel's own logs before it was adopted, so that re-scoring is post hoc (amendment 3 of `docs/panel-preregistration.md`). `scripts/rescore_panel.py` re-scores stored runs with the current scorer and lists every changed attempt.
- `research/panel-2026-12/`: the December panel of five models on professional services, with and without the ontology. Preregistered result under `det-derived-5`: no model met the bar for a relevant benefit. Post-hoc re-scoring under `det-derived-6`: three of five did.
- The Run page lists the models each connected provider offers, read from the provider's own model-listing endpoint, and a How it works page explains the flow, the checks and the verdicts.
- The report header names the run condition.

- Run condition `text`: the statements of the rendered ontology as one paragraph of prose, without sections, lists or identifiers. It separates what the ontology says from how it is structured.
- `scripts/confirmatory_analysis.py`, `research/confirmatory-2027-01/` and the preregistration `docs/confirmatory-preregistration.md`: the confirmatory study over several sealed organisations, tested by flipping the sign of whole organisations.
- Scorer `det-derived-7` (deriver version 17), which replaces `det-derived-6`: a retired-property refusal needs only the retirement clause, a conflict decided by an ordered rule does not need the sources after the one that decides, and naming a permitted field is not a disclosure when a protected field holds the same amount. `scripts/rescore_panel.py` uses the current scorer, so the stored `det-derived-6` results are reproduced from commit `ea0fc1a`.

### Changed

- The rendered ontology states each precedence rule in the handbook's words, including when no value holds: the scorer counts the handbook as read under the ontology, so the two must say the same.

- Compare pairs two runs of the same model under different conditions as a comparison of the condition, and names each side by its condition.
- Runs retry an attempt that ends in a provider error once, and run at most eight questions at once.
- The user documentation describes organisations, launches and the launch report; the glossary defines Launch.
- Provider SDK minimum versions are raised, and Inspect is upgraded to 0.3.297.

### Fixed

- Compare chooses the request field that differs as the compared dimension: two runs that differ only in seed compare the seed, and a run without a condition is never compared as a condition. The Compare picker and the Compare cards name each run's condition.
- `scripts/rescore_panel.py` gives an attempt stopped by the clock or the output length the same cause as the report does, checks each run's suite digest from its own log, and refuses a log with a missing or duplicate attempt or graded by another scorer than the panel names.
- The documentation states the void rule as the code applies it: a run is void when more than 1% of its attempts are stopped, not on a single stop.

### Removed

- `compare_report_sets`, the pooled comparison of repeated runs, which nothing called since the experiments were removed.


## [0.5.0] - 2026-12-10

### Added

- `evalogy ontology ablate` measures baseline failures lost when element classes are removed, with exact hypergeometric probabilities and Benjamini–Hochberg correction across the run.
- `reproduce/verify_paper.py` regenerates the paper's model-free numbers offline and prints PASS or DIFF for each expected value in `reproduce/expected.json`.
- The paper check verifies Fig. 7 and its accompanying prose against all 36 class-ablation tests.
- The paper check verifies the sealing round trip and rejection of a one-byte change to a raw record.
- The paper check reproduces Borea’s selected probes, coverage reductions and both built ontology comparisons.
- The paper check reproduces the Meridian panel from public attempt outcomes, including paired intervals and unresolved-conflict scores.
- Full paper verification runs the software checks, including 4,000 seeded assignment comparisons, and checks printed numbers at their manuscript locations.

### Changed

- CI runs the paper check offline as a required job; the release workflow runs it in full mode on the tagged commit.
- ruff is pinned in the locked dev dependencies.

## [0.4.0] - 2026-12-10

This release is the instrument described in the paper "The Ontology Bound: Measuring What
Evaluations of Enterprise LLM Agents Can Detect" (ADR-0015).

### Added

- `evalogy ontology validate`: an ontology in three layers (structure, behaviour and
  governance), with shared record and lineage formats and a content digest.
- `evalogy ontology generate`: a synthetic organisation from seeded clean instances, with
  records, documents and messages sources, a conflict plan, existence periods, value history,
  noise levels and values left absent.
- `evalogy ontology derive`: an ordinary suite file derived from the ontology, with expected
  answers, required evidence and per-probe dependency sets. Probe families cover lookups,
  joins, absent values, resolved and unresolved conflicts, dated probes, retired properties,
  permissions with a refused variant, functions and actions graded on the call. Each probe
  records its level as a count of mechanisms. A coverage inventory is written beside the suite.
- `evalogy ontology baselines`: seven deterministic strategies scored offline on a derived suite.
- `evalogy ontology reduce`: removes ontology elements, verifies and re-grades every stored
  attempt, and compares the lost detections with exact or Monte Carlo size-matched controls.
- `evalogy ontology build` and `evalogy ontology compare`: a bounded agent writes an ontology
  with lineage from raw data, and the result is compared with the reference by evidence and
  typed content. `reduce --build` turns a stored build into a restricted verdict.
- `evalogy ontology commit`, `verify-commitment` and `unseal`: protocol commitments and sealed
  organisations.
- Three run conditions for derived suites and a `void` run status.
- An exact answer contract for derived suites under its own scorer version; every failed
  attempt records one cause, and no grade changes.
- A draft reference ontology of a professional services firm in `ontologies/`, and a mapping
  of the ontology format to OWL, SHACL and PROV-O in `docs/mapping-to-standards.md`.
- A static type checker in the repository checks, strict on the ontology package.

### Changed

- The README installs `evalogy` from PyPI, where 0.3.0 was published on 2026-11-21.

### Fixed

- A source name must be a safe, registered identifier before any write.
- No write or read of a compiled organisation leaves its output directory through a link.

## [0.3.0] - 2026-11-21

### Added

- A single `evalogy` command with `run`, `report`, `history`, `archive`, `import`,
  `compare`, `catalog`, `connect`, `init`, `validate`, `ui`, `guide`, and
  `leaderboard render`, `leaderboard extract`, and `leaderboard verify`.
- A `~/.evalogy` home for credentials, user suites, and durable folder-per-run storage.
- One ADR-0002 run payload shared by the CLI, API, and UI, with operational status,
  verdict, explicit gate result, report, receipt, diagnostics, paths, and redacted errors.
- A credential-safe catalog and offline dry-run planning before any model call.
- A three-view Run, Reports, and Connect web UI with light mode, bundled into the wheel.
- Packaging for publication on PyPI as `evalogy`.
- Ollama and MLX (or any OpenAI-compatible server) as first-class cards on the Connect
  page and in `evalogy connect`; an `evalogy guide models` topic explains the three cases.

### Changed

- The project is renamed from Tessera to Evalogy: the distribution, the command and the
  import package are `evalogy`, the home directory is `~/.evalogy` and the environment
  variables are `EVALOGY_*`. The names `tessera` and `tessera-eval` on PyPI belong to
  unrelated projects. Logs and receipts written under the old name are still read.
- Deterministic grading and the `starter` suite are now the defaults.
- `toy` is a deprecated suite alias for `starter`; the underlying protocol org remains `toy`.
- User-authored suites now live in `~/.evalogy/suites`.
- The API contract is capped at 16 paths and centered on `/api/catalog` and `/api/runs`.
- `ollama/qwen3.5:latest` left the default model list; local models are typed by id.

### Removed

- The `app` optional dependency extra.
- The `tessera-variant` and `tessera-validate-transfer` console scripts.
- Separate behavior behind the report, leaderboard and API console scripts; they remain,
  as `evalogy-report`, `evalogy-leaderboard` and `evalogy-api`, deprecated aliases of the
  single command for the 0.3 release.
- The experiments API and tab, standalone model-discovery and preflight endpoints, the
  in-app leaderboard and dashboard, and the raw claims editor.
- The `runs.db` store. Existing `.eval` runs can be re-imported with `evalogy import`.

### Fixed

- The README installs from the repository. It pointed to `tessera-eval` on PyPI, which
  is an unrelated project.
- Connecting MLX also writes the placeholder `MLX_API_KEY` that inspect_ai's
  OpenAI-compatible client requires, so MLX runs no longer fail at model initialisation.
- The stale scaffold literal that prevented the API from launching supported scaffolds.
- Import-time creation of `runs.db`.
- Default state, suite, run, environment-file, and result paths depending on the current
  working directory.

### Security

- A suite whose source name is not a safe, registered identifier is rejected when it is
  loaded. Before, a crafted name made the compiler write outside its output directory.
- The compiler refuses a link that leaves the output directory before its first write, and
  the CRM lookup and the document tools do not follow one.
- Provider keys never appear in process arguments; `.env` is written with mode `0600`
  under a newly created `~/.evalogy` home with mode `0700`.

[Unreleased]: https://github.com/rinaldofesta/evalogy/compare/v0.5.0...HEAD
[0.5.0]: https://github.com/rinaldofesta/evalogy/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/rinaldofesta/evalogy/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/rinaldofesta/evalogy/releases/tag/v0.3.0
