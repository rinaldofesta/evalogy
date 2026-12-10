# Paper check

From a checkout with the locked development environment installed, run

```sh
uv run --frozen python reproduce/verify_paper.py
```

The check replays the [authored professional-services organisation](../ontologies/professional-services/README.md) through ontology validation, generation, derivation, the seven deterministic baselines and class ablation. All CLI output files and the Evalogy home live in a temporary directory. The run needs no network, keys or model.

Each line gives the item ID, PASS or DIFF, and the expected and observed values. Exit 0 means every item matched. Use `--json` for the same results as records, or `--expected PATH` to check a different copy of [expected.json](expected.json). Each published claim lists its paper locations. The exact p and q fractions underlying Fig. 7 have empty location lists because the paper does not print those fractions. A zero in a figure can appear as an empty cell.

## Comparing numbers

Counts must match exactly. For decimals, `value` is the published number in base units (0.049 for 4.9%). The check computes with exact fractions or 70-digit decimal precision. It scales percentages by 100, rounds half up to the last printed place, and compares the resulting string with `printed`. Trailing decimal places are significant. Scientific notation uses lowercase `e` and an exponent without a plus sign or leading zeros.

For an upper bound, the check applies the same rounding, then advances one unit in the last printed place if needed to keep the inequality true. It also checks the stated inequality against the unrounded measurement. Thus 1.1488781e-12 rounds to 1.1e-12 as a point estimate and requires 1.2e-12 as a two-significant-digit upper bound.

## Statistical methods

- Table VIII uses the one-sided 95% zero-failure bound, `1 − 0.05^(1/n)`. The five-seed column uses five times each authored family count.
- For the trend test, levels receive scores 0, 1 and 2. Conditional on the observed number of failures, the check enumerates allocations across levels, weights each by the product of its three binomial coefficients, and sums weights at or above the observed score. The z range uses the mean and variance of sampling without replacement. The bound covers the largest exact tail among the six rule-ignoring strategies.
- Fig. 7 uses a single [class ablation](../docs/ontology-formats.md#class-ablation) across six removals. Each cell gives the observed loss and the expected loss under random removal, `m × K / N`, to one decimal place. The check records the exact p and adjusted q from the command and uses the unrounded q to check the figure’s significance shading.
- Family sizing uses the observed failure count of `most_recent` (47 of 299). At a 60% failure share the inclusive hypergeometric tails start at 6 of 10 and 12 of 20.

## Sealing round trip

The check commits the authored professional-services inputs and verifies the sealed organisation against the digest returned by that run. It changes one byte of a client name in the raw records, checks that verification exits 3, then restores the original bytes and unseals the organisation. Each commitment uses a fresh nonce.
## Borea worked example

The check generates Borea from its [authored instances and conflict plan](../tests/fixtures/borea), then derives the suite. The [Q1–Q14 mapping](borea.py) identifies the generated probes used in Section VII. Table V prints ten of their answers. For each of the nine Table VI rows, the check applies the instrument’s element removal or stale-date coverage to the suite and compares the surviving IDs among those fourteen. The expected file stores the kept IDs and the table prints the questions removed.

The [two ready builds](fixtures/borea-builds) share the generated evidence. One renames the declarations, updates their references and reverses the order of declarations and lineage. The other changes only R1’s criterion to `most_recent`. To regenerate them from the repository root, use a fresh output directory:

```sh
work=$(mktemp -d)
borea=tests/fixtures/borea
uv run --frozen evalogy ontology generate "$borea/ontology" --clean-instances "$borea/clean-instances.json" --conflict-plan "$borea/conflict-plan.json" --out "$work/org"
uv run --frozen python reproduce/generate_borea_builds.py "$work/org" "$work/builds"
```

The paper check compares the files byte for byte before running `ontology compare` with threshold 1 and margin 0 on both builds. For the changed rule, it restricts all 35 probes using the reported coverage and checks the 34 surviving IDs.

## Corrections

- **Sec. X-B, `trend.p_max`.** Replace “p ≤ 1.1 × 10⁻¹²” with “p ≤ 1.2 × 10⁻¹²”. The largest exact one-sided tail is approximately 1.1488781 × 10⁻¹² for `always_act`.
- **Sec. X-D, `ceiling.total.5`.** Replace “below 0.2%” with “an upper bound of approximately 0.2%”. At 1,495 instances the bound is 0.200183% to six decimal places. Table VIII already gives the correct one-decimal percentage.
- **Related prose in Sec. IX (Meridian).** At 22 instances the same formula gives 12.73054%. Replace “below 12.7%” with “an upper bound of approximately 12.7%”.
- **Abstract and Sec. X-C.** Replace “25 of 36” with “23 of 36”. Restricting the suite by each probe’s dependencies gives 23 cells with adjusted q < 0.05.
- **Abstract and Sec. X-C.** Replace “the remaining eleven lose no detections at all” with “of the remaining 13 cells, ten lose no detections and three lose detections”. A nonzero loss can occur under size-matched random removal.
- **Fig. 7 caption.** Replace “Every non-significant cell has zero lost detections” with “Ten non-significant cells lose no detections and three lose detections”. Removing rules loses one for `never_refuse` (q = 0.856). Removing periods loses four each for `never_refuse` (q = 0.066) and `read_all_apply_none` (q = 0.079).
- **Sec. X-C and Fig. 7.** Replace the five rule-resolved conflicts and three failures with six probes removed and four detections lost for `most_recent` (q = 0.010). The restriction counts every probe that depends on a removed rule.
- **Sec. X-C.** Replace the single unresolved-conflict claim with “Without governance and actions, 248 probes remain. Four strategies still fail the four retired-property probes. The other three pass every retained probe.” The governance class keeps the documents source that records property retirements.
- **Sec. X-C, the restriction without governance and actions.** Replace “keeps no resolved-conflict, retired-property, permission or action probe” with “keeps no conflict, permission or action probe, but keeps the eight retired-property probes”. Those probes depend on the documents source, which the governance class keeps.
- **Sec. X-C, the non-significant cells.** Replace “The other eleven all have zero lost detections” and “the removal of precedence rules and periods for the strategies that apply them” with the ten zero-loss cells and the three cells that lose detections without reaching significance: rules × `never_refuse`, periods × `never_refuse` and periods × `read_all_apply_none`.
- **Sec. X-C, dated probes.** Replace “Probes added by dating are retained, so the removals of existence periods are conservative”. Removing the period boundaries also removes the dated variants that depend on them: four undated and four dated retired-property probes, and one undated and one dated resolved conflict.
- **Introduction, contribution 5, and Sec. V-E.** Replace “full protocol” with “generation inputs and software and level-table versions”. The committed protocol omits study choices such as the model panel, budget and pass bar.
- **Sec. VII, ontology.** Replace “nine properties” with “eleven properties”. The generated reference includes the two key properties.
- **Sec. VII, data.** Replace “five handbook documents” with “three handbook documents” and “clause d-05#1” with “clause 1 of the 1 July handbook document”. The generator groups clauses by date and assigns document IDs by digest.
- **Table V and Sec. VII, Q5.** Replace 15 May with 30 June 2026 in the question and dependency explanation. The deriver selects the day before the 1 July rule change.
- **Sec. VII, Q9.** Use 31 March 2026 for the dated discount question in place of the hand example’s 20 March. The deriver selects the day before the property retires.
- **Introduction, Sec. IX and Fig. 3.** Describe the baseline as “with a prompt that states the resolution rule, without the refusal-aware scaffold”. Its instructions supplied the authority and recency rules.
- **Sec. XI, statistical threats.** Replace “conservative relative to the paired analysis” with “unpaired tests on aggregate counts”. At 17/22 against 22/22, Fisher gives p = 0.0485 and paired exact McNemar gives p = 0.0625.

Not checked by this script: the sentence that every significant cell removes probes governed by a rule the strategy ignores, and the colour scale of Fig. 7.

## Meridian panel

Fig. 3 and Sec. IX use the [public attempt table](../research/panel-2026-11/attempts.jsonl). Each strict pass requires all three epochs for the same seed and probe. The check matches attempt keys and arm assignments to the completed ledger and the seeded Meridian probe inventory. It inverts exact binomial tails for the two-sided Clopper–Pearson intervals. The ceiling uses the one-sided 95% zero-failure bound. Pairwise Fisher tests sum fixed-margin tables at most as likely as the observed table. The Benjamini–Hochberg step-up uses all baseline pairs at 5%. The distinguishability thresholds use unadjusted two-sided tests against a perfect arm of the same size. Local-model intervals pair each probe-instance with the reference in the same scaffold.

To regenerate the tables from the original archives, run `uv run --frozen python research/panel-2026-11/build_attempts.py /path/to/runs`. Each row includes the SHA-256 of the archive and the stored det-4 pass flag. Historical scores lack a failure-cause label, so the exporter applies det-4's cause mapping to the stored axes and final-line presence. The committed side is recorded for the original seed-zero baseline analysis. The tables omit all answer text. Readers can reproduce statistics from the grades; replaying grading requires the original logs.

The [void table](../research/panel-2026-11/attempts-void.jsonl) contains the 804 archived attempts of the 13 excluded runs. Two archives are partial (52 and 26 samples). The 239 errored samples without scores have null pass, scorer and cause fields. No void attempt enters the panel statistics.
## Full mode and manuscript checks

Run `uv run --frozen python reproduce/verify_paper.py --full` to run the fast check followed by pytest, mypy and the locked Ruff from the checkout root. Each tool has its own result and timeout (20, 5 and 2 minutes respectively). The fast check writes nothing to the checkout. Full mode runs the repository's own test suite, whose subprocesses can leave ignored bytecode caches under `src/`; tracked files stay unchanged. The assignment test compares 4,000 matrices drawn with seed 52 against exhaustive search. The fixed two-by-two counterexample runs separately.

Add `--manuscript PATH` to check a local Word document or plain-text export in memory. Each numeric printed form gets a result for each listed location. For example, `manuscript.trend.p_max@Sec. X-B` checks the bound in subsection 10.2. Bare figure references produce SKIP because the values are in images. Figure captions are searchable.

The Word reader includes paragraphs, table cells and Office Math text in document order. For text exports, keep headings, captions and cells on separate lines. Table boundaries in plain text are inferred from the next heading, caption or prose paragraph. The check looks for the printed number anywhere in the named location. Numbers written in words and equations lost in export can therefore produce DIFFs. Use the Word file to check equations.
