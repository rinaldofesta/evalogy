# Using Evalogy as a coding agent

Evalogy measures whether an agent answers questions over disagreeing company sources accurately, with traceable evidence, and with honest refusal when no answer is justified. It repeats each question because an answer that works only sometimes is not reliable.

## Commands and JSON contracts

- `evalogy run --model MODEL --dry-run --json` plans without model calls and returns a plan with `ready`, `blockers`, `request`, `suite`, and `scorer_version`.
- `evalogy run --model MODEL --json` returns the run envelope: `ok`, `id`, `status`, `request`, `verdict`, `gate`, `report`, `receipt`, `diagnostics`, `paths`, and `error`.
- `evalogy report REF --json` returns a stored run envelope; for a raw `.eval` log it returns `{"ok": true, "report": ..., "verdict": ...}`, or `{"ok": false, "status": "void", "diagnostics": [...], "report": null, "verdict": null}` with exit `4` when the log is void.
- `evalogy history --json` returns `{"ok": true, "runs": [...]}`.
- `evalogy catalog [SECTION] --json` returns `{"ok": true, ...requested catalog data..., "defaults": ...}`.
- `evalogy connect PROVIDER --key-stdin --json` returns `{"ok": true, "provider": ..., "probe": ...}`.
- `evalogy compare A B --json` returns `{"ok": true, "comparable": ..., ...paired results...}`.
- `evalogy ui --check --json` returns `{"ok": ..., "api": "ok", "ui_bundle": ..., "home": ..., "env_file": ..., "env_file_present": ...}`. `ok`/`ui_bundle` reflect whether the packaged UI bundle is present; a missing bundle is `"ok": false` with `"ui_bundle": null` and exits `4`, without the `{"error": ...}` envelope below.
- `evalogy guide [TOPIC] --json` returns either `{"ok": true, "topic": ..., "text": ...}` or `{"ok": true, "topics": [...]}` with `--list`.
- `evalogy init NAME --json` returns `{"ok": true, "path": ..., "name": ...}`.
- `evalogy validate REF --json` returns `{"ok": ..., "issues": [...], "questions": ..., "claims": ...}`.
- `evalogy ontology validate PATH --json` returns `{"ok": true, "digest": ...}` for a valid ontology directory. Invalid ontology files use the error envelope below and exit `3`.
- `evalogy ontology generate PATH --seed INTEGER --out DIR --json` returns `digests` and `non_discriminating_rules`. Use `--require-discriminating` to reject a seed missing a probe that distinguishes named-source precedence from recency (exit 3). To replay, replace `--seed` with `--clean-instances FILE` and supply `--conflict-plan FILE` when the organisation has a plan. Use a new or empty output directory. Set `EVALOGY_OUT` to `DIR/raw` for the records and documents MCP servers. See [organisation files](docs/ontology-formats.md#generated-organisation).
- `evalogy ontology derive ONTOLOGY ORGANISATION --out FILE --json` writes a Blueprint to a new file and returns `ok`, `digest`, probe `counts` by family, `skipped_objects` and `inventory`. The same inventory is JSON in a new sibling file with the extension `.coverage`. An input digest mismatch or an organisation with no raw records exits `3`. After compilation, set `EVALOGY_OUT` to the compiler output directory. The actions server reads its catalogue from `actions/actions.json` under the compiled root.
- `evalogy ontology baselines SUITE --json` scores seven deterministic strategies offline on a derived suite file or saved suite name. Read `strategies` for pass rates and failures by family and cause. Use `--out FILE` to save the JSON. A failed `rule_follower` returns the scores and a specification error (exit 3). See [strategy baselines](docs/ontology-formats.md#strategy-baselines).
- `evalogy ontology build RAW --model MODEL --out DIR --json` builds from the raw directory and records one outcome in `DIR/outcome.json`. Use `--dry-run` for the offline plan. See [Build](docs/ontology-formats.md#build) for limits and failure statuses.
- `evalogy ontology compare REFERENCE ORGANISATION BUILT --threshold T --margin M --json` returns outcome counts by layer and kind, per-element decisions, unmatched declarations, unknown evidence units and sorted reference `coverage`. Add `--out FILE` to save the same report to a new file. Invalid submissions or organisation verification failures exit 3. See [built ontologies and comparison](docs/ontology-formats.md#built-ontologies-and-comparison).
- `evalogy ontology calibrate REFERENCE --seeds LIST [--fractions LIST] [--exclude-seeds LIST] --out FILE --json` generates organisations from the calibration seeds at noise levels 0 to 3, perturbs the reference (rename and reorder, evidence removal, equal splits and merges) and writes the exact threshold `tau` and margin `mu` with balanced accuracy and confusion counts to a new file. An empty seed list, a seed in `--exclude-seeds`, an unusable fraction or an existing output file exits `3`. `ontology compare` accepts `--calibration FILE` in place of `--threshold` and `--margin`, and refuses a file made for another reference. See [calibrating the comparison](docs/ontology-formats.md#calibrating-the-comparison).
- `evalogy ontology reduce RUN ONTOLOGY --remove ELEMENT --control-draws N --control-seed S --json` verifies every stored attempt against the current derived suite and replays its deterministic score. It returns `ok`, `run`, `measurement`, `non_additivity`, `pass_bar`, `non_removable` and `removals`. For zero loss, check the row’s `had_direct_probes`. A missing log digest, invalid attempt or stale suite exits `3`. Derive a stale suite again and run it again. Repeat `--remove` or use `--each-element`. Use `--pass-bar FLOAT` to report a threshold crossing. Read each control’s `question`, `method` and per-statistic `informative` flag. For multiple rows, use `overlap.distinct_failed_attempts` to count each loss once. See [restricted suites](docs/ontology-formats.md#restricted-suite) for exact tails, Monte Carlo estimates and pairwise overlap.
- `evalogy ontology reduce RUN ONTOLOGY --build DIR --organisation ORG --threshold T --margin M --control-draws N --control-seed S --json` replays the run against verified build coverage. Read `build.evaluable` and `build.status` before using the restricted verdict. Keep verified failed builds in the model denominator. See [build restrictions](docs/ontology-formats.md#restrict-by-a-stored-build).
- `evalogy ontology ablate ONTOLOGY SUITE BASELINES --class NAME --json` returns the suite population, excluded strategies, test count and one row per class removal. Repeat `--class` for separate rows or join names with `+` for a single removal. Each evaluable cell reports lost failures, an exact upper-tail p and a Benjamini–Hochberg q across the run. Use `--out FILE` to save the JSON to a new file. Invalid classes, a sealed or non-derived suite, a digest mismatch, an unknown baseline probe or an existing output file exit `3`. See [class ablation](docs/ontology-formats.md#class-ablation).

`python reproduce/verify_paper.py [--json] [--full]`, run from a checkout with `uv run --frozen`, recomputes the paper's offline numbers and prints PASS or DIFF per value in `reproduce/expected.json`; it exits 1 on any DIFF.

For a sealed study, publish the digest from `ontology commit` and pass its private file to `ontology generate --sealed --protocol FILE`. A CLI response with `sealed: true` contains aggregate counts or digests. Use it directly, including for dry runs and reports. Replay with `ontology verify-commitment` and reveal with `ontology unseal`. See [protocol files and reveal rules](docs/ontology-formats.md#sealed-organisations-and-protocol-commitments).

Every handled error under `--json` is `{"ok": false, "error": {"code": ..., "message": ..., "fix": ...}}`, except `evalogy validate REF`, which keeps its validation result envelope.

Exit codes are stable:

- `0`: the command completed. A completed evaluation may still be unreliable.
- `1`: a gate you explicitly requested failed, such as `--min-pass-k` or `--require-comparable`. It does not mean an ungated run was unreliable, and unreliability alone does not produce exit 1.
- `2`: a required provider is not connected.
- `3`: the command or suite specification is invalid.
- `4`: Evalogy hit a runtime failure.

`evalogy leaderboard render/extract/verify` are manifest tooling, not eval commands — they never call a model or touch a provider, so they keep their own narrower contract (`0` on success, `2` on an unreadable manifest/log or a verification mismatch) instead of this table.

## State and credentials

State lives under `~/.evalogy`. Set `EVALOGY_HOME` to move all state, or `EVALOGY_ENV_FILE` to move only the credential file.

Connect a key through standard input so it never appears in argv:

```sh
printf '%s' "$KEY" | evalogy connect anthropic --key-stdin
```

Ollama needs no connect step; use `ollama/<tag>`. For MLX, vLLM, and other OpenAI-compatible servers, run `evalogy connect mlx --base-url URL` and use `openai-api/mlx/<repo>`. Run `evalogy guide models` for the long form.

Never echo keys. Do not put a key in a command argument, file under version control, log, report, or agent response.

## Working rules

- Start with `evalogy run --model MODEL --dry-run --json`; connect only the provider named by a blocker.
- Use `evalogy validate NAME` before running an authored suite.
- Read the verdict sentence first, then inspect `pass^k`, `mean`, categories, and the failure appendix.
- Do not run live evaluations in CI unless the required key is explicitly available; dry-runs, validation, reports, and catalog checks are key-free.
- Do not hand-edit `openapi.json` or `docs/leaderboard.md`; use the repository generators.

For detailed procedures, read `skills/evalogy-run/SKILL.md`, `skills/evalogy-author/SKILL.md`, and `skills/evalogy-publish/SKILL.md`.
