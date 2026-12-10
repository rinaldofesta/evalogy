# Spec: the paper check

Status: draft, 2026-12-10. Decisions come from a grill with the owner, with advice from two reviewers of other model families. Stage 1 must ship before the preprint of 14 December 2026; stage 2 ships with the journal version.

## Problem Statement

The paper "The Ontology Bound" reports numbers that a reader cannot check today. Some come from scripts that live only on the author's machine. Some were computed in a way the instrument does not offer: the **Class ablation** of Fig. 7 filtered probes by family, and the instrument's own restriction gives different counts. The local model's 32% on unresolved conflicts rests on run files that are not in the repository. The paper prints no digest, so "every number is traceable by content digest" cannot be followed. A cross-review found forty-odd places where the paper and the code disagree, and nothing stops a new disagreement from appearing after the next edit to either.

A reader who wants to know whether the claims hold has no single thing to run.

## Solution

One command, with no model, no network and no keys, regenerates every offline number of the paper from a checkout of the repository and compares each with its **Expected value**. It prints PASS or DIFF per item and exits non-zero on any DIFF. This is the **Paper check**. It runs in CI, so a number in the paper cannot drift from the code without a red build.

The instrument gains the one capability the paper relies on and does not have: a **Class ablation** command, with the exact test and Benjamini–Hochberg correction the paper describes. The paper check calls it; it does not reimplement it.

The paper prints a **Release anchor**: the full commit of release v0.5.0 and the SHA-256 of the expected-value file. Everything else is bound through that file.

The Meridian panel gets a per-attempt outcome table in the repository, without any model text, so the panel numbers that today need the author's run store can be recomputed by anyone.

Where the paper describes something the code does not do, the paper is reworded (listed under Further Notes); the code is not stretched to match.

## Schema

```mermaid
flowchart TD
    subgraph repo[Repository at the release tag]
        O[Validation ontology] --> G[generate + derive]
        B[Borea fixture] --> G
        G --> S[Derived suites]
        S --> BL[Strategy baselines]
        S --> CA[Class ablation command]
        BL --> CA
        O --> CA
        CA --> AJ[Ablation report: m, losses, exact p, BH q per cell]
        BB[Committed Borea builds] --> CMP[compare + restriction]
        MT[Meridian attempt table] --> MS[Panel statistics]
        SE[commit / sealed generate / verify / unseal] --> SR[Round-trip verdict]
    end
    S --> PC
    BL --> PC
    AJ --> PC
    CMP --> PC
    MS --> PC
    SR --> PC
    EV[Expected values: value, printed form, paper locations] --> PC[Paper check]
    MAN[Plain-text manuscript, full mode only] -.-> PC
    PC -->|every item matches| PASS[exit 0, PASS list]
    PC -->|any item differs| DIFF[exit non-zero, DIFF list]
```

## User Stories

1. As a reader of the preprint, I want one command that checks the paper's offline numbers, so that I can trust them without trusting the authors.
2. As a reader, I want the command to need no API key, no network and no paid call, so that I can run it on any laptop.
3. As a reader, I want the paper to print the commit and the digest of the expected-value file, so that I know which state of the repository the paper speaks for.
4. As a reader, I want each checked number to name where the paper prints it, so that I can find it in the PDF.
5. As a reader, I want a PASS or DIFF per number, so that a disagreement points at one claim and not at the whole paper.
6. As a reader, I want the command to exit non-zero on any DIFF, so that I can use it in my own scripts.
7. As a reader, I want the command to leave my home directory and the checkout untouched, so that running it is safe.
8. As a reader, I want a fast mode that runs in seconds, so that I try it before deciding to read the code.
9. As a reader, I want a full mode that also runs the test suite, the type checker, the linter and the long checks, so that I can verify the software claims of the paper.
10. As a reader, I want to rerun the class ablation of Fig. 7 with the instrument's own command, so that the figure is a product of the tool and not of a private script.
11. As a researcher, I want to run a class ablation on my own ontology, suite and strategy report, so that I can measure what my evaluation would miss.
12. As a researcher, I want the classes to have fixed names (functions, rules, periods, actions, permissions, governance), so that two studies that remove "rules" remove the same thing.
13. As a researcher, I want each class to remove its elements and everything that cannot exist without them, and nothing else, so that a class does not silently include another.
14. As a researcher, I want period boundaries removed as boundaries, not as the elements that own them, so that removing periods does not remove properties.
15. As a researcher, I want the governance class to keep the documents source, so that facts that source carries for other classes (such as property retirements) stay in the suite.
16. As a researcher, I want for each class and strategy the number of probes removed, the detections lost, the exact one-sided p and the BH-adjusted q, so that I can tell a real loss from chance.
17. As a researcher, I want the exact test to be the upper hypergeometric tail including the observed value, so that the p matches the formula in the paper.
18. As a researcher, I want BH applied once across all cells of the run, so that the false discovery rate holds for the table I report.
19. As a researcher, I want a strategy with no failures left out of the tests, and the report to say so, so that the number of tests is not inflated by cells that cannot lose anything.
20. As a researcher, I want a class that removes no probe reported as NOT EVALUABLE, so that an empty restriction is never read as "no loss".
21. As a researcher, I want the command to refuse an ontology whose digest differs from the one the suite was derived from, so that I never ablate the wrong ontology.
22. As a researcher, I want JSON output, so that I can plot or compare results without parsing text.
23. As a researcher, I want a worked example of the exact test that I can recompute by hand, so that I can check the implementation myself.
24. As a reader, I want the Meridian panel numbers (pass^3 per arm, intervals, pairwise Fisher with BH, paired intervals, the local model's per-category rates) recomputed from data in the repository, so that the 32% claim stops depending on the author's machine.
25. As a reader, I want the Meridian table to hold no prompt and no model output, so that it can be published under the data licence.
26. As a reader, I want each Meridian row to carry the scorer version and the digest of the original log, so that the table can later be tied to the logs.
27. As a reader, I want voided runs kept in a separate, marked file and excluded from every denominator, so that the published rates match the preregistration.
28. As a reader, I want every attempt of the ledger present exactly once in the table, so that no run is silently dropped.
29. As a reader, I want the panel's analysis scripts to read the committed table, so that they run outside the author's machine.
30. As a reader, I want the worked example's comparison builds (all-renamed, and one rule changed) committed with the script that generates them, so that I can rerun the 32/32, 30/32 and 34/35 results.
31. As a reader, I want Table VI checked by applying the restriction directly, so that no fabricated run is needed.
32. As a reader, I want the sealed protocol round trip checked (commit, sealed generation, verification, unsealing), and a tampered copy to fail verification, so that the sealing claim is tested and not only described.
33. As a reader, I want decimals compared at the precision the paper prints them, so that the check tests the paper's text and not a hidden tolerance.
34. As a reader, I want a printed inequality checked against the unrounded value, so that "p ≤ 1.1 × 10⁻¹²" fails when the true value is 1.149 × 10⁻¹².
35. As an author, I want the full mode to read a plain-text export of the manuscript and confirm that every expected printed form appears at each listed location, so that a stale number in the abstract or a caption fails the check.
36. As an author, I want the check to run in CI on every pull request, so that a change to the code or to an expected value cannot land with a DIFF.
37. As an author, I want the CI job to run with no network, no keys and an empty Evalogy home, so that CI proves what a reader can reproduce.
38. As an author, I want the release tag to require a passing full mode, so that the anchor printed in the paper always points to a checked state.
39. As an author, I want the exhaustive assignment test to cover 4,000 random instances plus the fixed case counted apart, so that the paper's sentence is true as written.
40. As an author, I want the linter locked in the development dependencies, so that the full mode lints offline.
41. As an author, I want the README to show the current version, the ontology commands and a "Reproducing the paper" section, so that a reader finds the check from the front page.
42. As an author, I want the README to give the real duration of the test suite, so that a reader is not surprised by three minutes.
43. As a reader of stage 2, I want the figures regenerated from the check's outputs, so that a figure cannot disagree with its numbers.
44. As a researcher in stage 2, I want to run the class ablation on stored runs of real agents, not only on strategy reports, so that E1 can be carried out with models.

## Implementation Decisions

**Release and stages**

- Stage 1 ships as release v0.5.0 before 14 December 2026. The preprint cites v0.5.0, its full commit and the SHA-256 of the expected-value file. PyPI is unchanged; publishing to it stays a manual decision of the owner. The paper check runs from a checkout of the repository, because the published package carries neither the study material nor the check.
- Stage 1 holds: the Class ablation command; the paper check in fast and full modes; the expected-value file; the Meridian attempt table and the updated panel scripts; the committed Borea builds; the 4,000-instance assignment test; the linter in the development group; the data licence extended to the research data; CHANGELOG and README for 0.5.0.
- Stage 2 holds: figures regenerated from the check's outputs (plotting as an optional dependency group); class ablation over stored runs.

**Class ablation command**

- A new subcommand of `evalogy ontology`. It takes an ontology, the derived suite and a strategy report from `ontology baselines`, and one or more `--class` options with fixed names: functions, rules, periods, actions, permissions, governance. It writes JSON.
- Each class is the set of its elements plus what the existing removal rule cascades from them. periods removes boundary facts only. governance holds roles, permissions and precedence rules, not the documents source. The paper's "governance + actions" cell is two classes passed together. The class definitions are written once, in the instrument's documentation.
- The command reuses the existing removal and restriction functions. It verifies that the ontology digest matches the suite's derivation, as `ontology reduce` does.
- Per (class, strategy) cell it reports: probes removed m; probes kept; detections lost x; the strategy's failures K; the exact one-sided p = P(X ≥ x) under the hypergeometric distribution (population = suite size, successes = K, draws = m), the observed value included; the BH-adjusted q computed once across all evaluable cells of the run; NOT EVALUABLE where m = 0; and the strategies excluded for having no failure.
- The existing Monte Carlo control of `ontology reduce` is unchanged: its contract, and its tests that fix Monte Carlo above 4,096 combinations, stay as they are.

**Paper check**

- Lives in a top-level `reproduce/` directory: one entry point, run with the locked environment, plus an expected-value file. It is not part of the published package.
- It works in a temporary directory and never writes to the checkout or to the user's Evalogy home.
- It computes statistics with the Python standard library only (exact fractions and integer combinatorics; no new dependency).
- Each expected value records: an identifier, the value (or set, or digest), the printed form in the paper, and every paper location that prints it (abstract, section, table, figure, caption).
- Comparison: integers, probe sets, digests and exact fractions must be equal. A decimal is rounded from the exact value with round-half-up to the printed precision, written in one canonical form (one form for scientific notation and the minus sign), and compared as a string with the printed form. A printed inequality is also checked against the unrounded value.
- Fast mode: every offline number. Full mode adds the test suite, the type checker, the linter, the 4,000-instance assignment check, and, when given a plain-text export of the manuscript, a check that each printed form appears at each listed location.
- Exit 0 only when every item passes; otherwise a non-zero exit and the list of DIFFs.
- Coverage in stage 1: validation ontology counts (Table VII); derived suite counts by family and level (Fig. 4); ceiling bounds (Table VIII); the seven strategies by family and level (Figs. 5–6); the Cochran–Armitage trend; the class ablation (Fig. 7 and its prose); family sizing; the worked example (Tables V–VI, 32/32, 30/32, 34/35); the sealing round trip; the Meridian panel numbers (Fig. 3 and Section 9).

**Meridian attempt table**

- One row per attempt, keyed by (run, probe, attempt). Columns: model, condition, seed, probe, conflict type, attempt index, passed, failure cause under scorer `det-4`, whether a limit was hit, the committed side where the panel scripts classify it, and the SHA-256 of the original log.
- Built once from the author's local run store by a script committed next to it. Every attempt of the ledger appears exactly once. The 13 voided runs go to a separate, marked file and are excluded from every denominator.
- No prompt, record text or model output is stored. The original logs are not published; the paper says the table-to-numbers path is checkable and the logs-to-table path is bound by digest only.
- The panel's analysis, failure classification and side-counting scripts read the table instead of the run store; the side-counting script imports the renamed package.
- The data licence (CC-BY-4.0) is extended to the research data; the scripts there stay under the code licence.

**Worked example**

- The two comparison builds (all elements renamed and reordered; one precedence rule's criterion changed) are committed as ready directories with the script that generates them. The check regenerates them and requires identical contents, then runs the comparison on them.
- Table VI is checked by restricting the derived suite with each reduced coverage and comparing the kept probe IDs.

**Sealing**

- The check runs commit, sealed generation, commitment verification and unsealing, and requires success. It then alters one byte of a raw record of the organisation and requires the verification to exit 3. The sealed command reports no reason by design, so the exit code is the only signal. No fixed digest is compared, because the nonce is random.

**Tooling**

- The linter is pinned in the development dependency group and the lock, at the version CI uses today.
- A new required CI job runs the fast mode with locked dependencies installed first, then with no network, no provider keys and an empty Evalogy home. Its duration is measured on the runner before it is called fast.
- The release workflow requires the full mode to pass on the tagged commit.

## Testing Decisions

- Two seams only, both external, agreed with the owner: the CLI of the class ablation command, and the paper check run as a whole process. No test targets internal helpers.
- A good test runs the real command on real fixtures and asserts on its output or exit code. It never asserts on how a number was computed.
- Class ablation command, through the CLI as the existing command tests do:
  - On the validation ontology with the seven strategies: the counts the grill fixed (rules m = 6, periods m = 10, governance + actions m = 51 with 248 kept, the four retired-property failures left for four strategies), the number of evaluable cells and the excluded strategy.
  - The hand-computable example (rules × most_recent) gives the documented p.
  - A class that removes nothing gives NOT EVALUABLE.
  - A mismatched ontology digest is refused with a non-zero exit.
  - An unknown class name is refused.
  - On the worked example, removing a class gives the expected kept set.
- Paper check, run as a process on the repository:
  - It passes on the release commit in fast mode.
  - Altering one expected value makes it exit non-zero with a DIFF on exactly that item.
  - Altering a printed form so the rounding no longer matches gives a DIFF.
  - An inequality that holds after rounding but not on the exact value gives a DIFF.
  - In full mode with a manuscript export, removing one printed number from the export gives a DIFF at that location.
  - It leaves the checkout and the Evalogy home unchanged.
  - A Meridian table with a duplicated or missing attempt fails.
- The assignment test's random loop runs 4,000 instances; the fixed case stays a separate test.
- Prior art: the CLI tests of the ontology commands; the sealing tests for tamper cases; the leaderboard and contract drift gates in CI for a deterministic render compared in CI.

## Out of Scope

- Running any language model, paid or local, and the E1–E3 experiments with agents.
- Publishing the original Meridian logs or any model output.
- Publishing 0.5.0 to PyPI (owner's decision).
- Level-matched controls, dated and undated strata, τ and μ calibration, agreement between reviewers: the paper is reworded to state them as protocol for future work.
- Changing `ontology reduce` or its Monte Carlo control.
- The web UI.
- Removing the draft notice from the reference ontology: it stays until tickets 22 and 23 close.

## Further Notes

Ablation of the validation ontology with the instrument's restriction, computed on 2026-12-10 at commit 1edabb8 (299 probes; six strategies with failures; the exact test and BH as specified above). The paper check will pin these values:

| Class | m | Kept |
|---|---|---|
| functions | 13 | 286 |
| rules | 6 | 293 |
| periods | 10 | 289 |
| actions | 22 | 277 |
| permissions | 41 | 258 |
| governance + actions | 51 | 248 |

- 36 evaluable cells; 23 significant at BH q < 0.05; 10 with zero lost detections; 3 non-significant with losses: rules × never_refuse (x = 1, q = 0.856), periods × never_refuse (x = 4, q = 0.066), periods × read_all_apply_none (x = 4, q = 0.079).
- The hand-computable example: rules × most_recent, N = 299, K = 47, m = 6, x = 4, p = P(X ≥ 4) = 0.006399, q = 0.010.
- Without governance and actions, four strategies (most_recent, never_refuse, always_refuse_conflict, read_all_apply_none) still fail 4 retired-property probes each; always_act, ignore_permissions and rule_follower fail none.

Paper edits that follow from this spec, made as suggestions in the shared document:

- Abstract, Section 10.3 and Fig. 7 with the instrument's ablation above, in place of 25 significant cells, eleven zero-loss cells, rules m = 5, periods m = 8 and governance + actions m = 58. One sentence on why the documents source stays: it carries property retirements, which is why four strategies still differ on four retired-property probes.
- Section 10.5: "4,000 random instances" stays true once the test is raised.
- Section 9 and the Introduction: the Meridian baseline prompt stated the resolution rule; saturation holds "with a prompt that states the resolution rule but no refusal procedure".
- Threats to validity: the Fisher tests are not conservative relative to the paired analysis with a perfect reference.
- Section 7: describe the generated fixture (3 handbook documents, 11 properties, Q5 on 30 June 2026, Q9 on 31 March 2026).
- Sections 4–6: actions and rules as the code defines them, periods only on properties, links and rules, functions aligned by expression and boundaries by their owner, the number of tools, Table IV with `answer_not_exact`, the sealed protocol binding the generation inputs only, noise leaving expected answers (not whole suites) identical.
- Code and Data Availability: the Release anchor, the checkout command, and what the Meridian table does and does not let a reader verify.
- Level-matched controls, dated strata and τ/μ calibration in the future tense.

The paper check makes these edits testable: once the expected-value file lists each printed number and its locations, the full mode with the manuscript export confirms the edits landed everywhere.
