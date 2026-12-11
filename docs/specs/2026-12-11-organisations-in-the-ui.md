# Spec: organisations and run conditions in the UI

Status: draft, 2026-12-11. Decisions come from a grill in two rounds. The owner delegated the answers to two reviewers of other model families and asked for the choices best for the product; the designer settled the points where they differed. The owner reviews this spec before release.

## Problem Statement

The paper's claim is about ontologies: an evaluation detects only the agent errors its ontology can describe, and an agent given the ontology as context may answer better. The UI says nothing about either. It offers two hand-written suites, Starter and Meridian, on which the engine refuses the ontology condition, and Meridian is a **Saturated suite**: on 2026-12-10, nine of eleven current models scored 95% or more strict pass^3 on it.

A first-time user therefore cannot see what the paper measures, cannot run an agent with and without the ontology, and cannot read the effect. The engine can already do all of it from the command line: generate a **Synthetic organisation** from its **Reference ontology**, derive a suite of 299 questions, and run any **Run condition**.

## Solution

The organisation becomes what a user evaluates. Step 3 of the Run page is "Choose the organisation"; *Professional services* is preselected. The user ticks the run conditions (no help and ontology given to the agent by default; the refusal procedure is optional) and launches. One click starts one run per condition, same model and seed: a **Launch**.

The report of a launch opens with the effect of the ontology on strict pass^k, question by question, then breaks results down by the 12 families, grouped under **Structure**, **Behaviour** and **Governance**, and by **Level**. A read-only Organisations page shows the reference ontology's three layers, how many questions each family holds, one worked example per family, and the elements no question tests. A report can say what the evaluation would stop detecting if the ontology lacked one class of elements.

Meridian and Starter stay, under "Historical suites (no ontology)".

## Schema

```mermaid
flowchart TD
    subgraph pick[Run page]
        P[Provider and model] --> O[Organisation<br/>preselected: professional services]
        O --> C{Run conditions<br/>none + ontology by default<br/>scaffold optional}
        C --> N[Plan: runs x questions x attempts<br/>cost range when known]
    end
    N -->|launch| L[Launch: one run per condition<br/>same model, seed, k, suite digest]
    L --> R1[Run: none]
    L --> R2[Run: ontology]
    L --> R3[Run: scaffold, optional]
    R1 & R2 & R3 --> V{Every run complete<br/>and valid?}
    V -- no --> X[Void run shown with reason<br/>never paired, relaunch that condition]
    V -- yes --> E[Launch report<br/>paired question-level effect<br/>each condition against none]
    E --> F[By family and level]
    E --> Q[Question panel<br/>why it exists / what the agent received]
    E --> M[What this evaluation would miss<br/>per element class, vs random removal]
    subgraph org[Organisations page, read-only]
        S[Structure] --- B[Behaviour] --- G[Governance]
        S & B & G --> D[Questions per family and level<br/>worked examples, untested elements]
    end
    O -. details .-> org
```

## User Stories

1. As a first-time user, I want the Run page to start from an organisation, so that I see that Evalogy evaluates an agent on a company's records and rules.
2. As a first-time user, I want one line saying where the 299 questions come from, so that I know nobody wrote them by hand.
3. As a user, I want "no help" and "ontology given to the agent" ticked by default, so that one launch answers the paper's question for my model.
4. As a researcher, I want the refusal procedure as an optional third condition, labelled as a control, so that I can separate the effect of the ontology from the effect of being told to refuse.
5. As a user, I want to see before launch how many runs, questions and attempts I am starting, so that I am not surprised by a long or expensive run.
6. As a user with a priced provider, I want a cost range per condition with its basis, so that I can decide before I pay; when there is no basis I want "Cost unknown".
7. As a user, I want the runs of one launch grouped, so that I find them together in Reports.
8. As a user, I want the launch report to open with the effect of the ontology on strict pass^k, so that the first thing I read is the paper's measurement for my model.
9. As a researcher, I want that effect computed on one outcome per question and condition, with an exact paired test on those pairs, so that the test measures what the headline states.
10. As a researcher, I want the effect shown only when both runs are complete, valid and differ only in the condition, so that a broken or mismatched run never makes a headline.
11. As a user, I want each condition compared with "no help" when I launch three, so that the scaffold reads as a control, not a rival.
12. As a user, I want results by family, grouped under Structure, Behaviour and Governance, with question counts, so that twelve rows are readable.
13. As a user, I want results by level, so that I see whether harder questions fail more.
14. As a user, I want failure causes beside each family, so that I know how the model fails, not only how often.
15. As a user, I want a void run shown as "void, not a result" with its reason and a button to relaunch that condition, so that I never read a stalled run as a wrong model.
16. As a user, I want completed attempts of a void run still inspectable, so that I can see what went wrong.
17. As a user, I want live progress per condition, so that I know a long run is moving.
18. As a user, I want the question panel to show "Why this question exists": the ontology elements it was derived from, its family and level, so that I can check the derivation.
19. As a user, I want "What the agent received": the rendered ontology of the run, by digest, so that I can see exactly what helped or did not.
20. As a user, I want the failure cause beside each failed attempt.
21. As a first-time user, I want an Organisations page with the three layers in plain language, so that I understand what an ontology is from a real one.
22. As a user, I want question counts per family and level on that page.
23. As a user, I want one worked example per family, from the question to the elements that decide its answer, so that the fixed rules are tangible.
24. As a researcher, I want the elements no question is derived from listed, so that I can see what the suite does not test.
25. As a researcher, I want the report to say how many of this run's failed questions would go undetected if the ontology lacked a class of elements, beside the loss from removing as many questions at random, so that the paper's coverage claim is visible on my own run.
26. As a researcher, I want to compare two complete runs on the same suite digest, seed and k even when model and condition both differ, so that I can put a small model with the ontology beside a frontier model without it.
27. As a researcher, I want that comparison to describe, not attribute: counts of both passed, only A, only B, neither, and a paired confidence interval for the difference in strict pass^k, never a "matches" verdict, so that no equivalence is claimed without a margin fixed in advance.
28. As a user, I want the preparation of an organisation (generation and derivation) to happen on first use without model calls, with the seed and digests visible, so that I never run `generate` or `derive` myself but can verify the material.
29. As a user, I want navigation Run, Reports, Organisations, Providers, How it works, with Compare reachable from Reports.
30. As a user, I want Reports to list launches, one row per model and organisation, every condition with its status, and historical-suite runs labelled.
31. As a first-time user, I want How it works to follow the five steps of the instrument (generate, build, derive, run, compare) with the organisation and its ontology at the centre.
32. As a user of Meridian or Starter, I want them still available, labelled saturated and setup check, so that old reports stay comparable.

## Implementation Decisions

- **Launch.** A run request may carry a launch identifier. The API accepts one request with a list of conditions and creates one run per condition with the same launch identifier, model, seed, k and suite. Runs of a launch execute one after another, so two runs never compete for the provider. A launch is not a new stored object: it is the set of runs sharing the identifier.
- **Organisations in the catalog.** The catalog lists organisations: name, sector, question count, counts per family and level, reference-ontology digest, suite digest, seed, preparation state. Authored organisations ship in the wheel under package data. Preparation (generate, then derive into the run store's suites) runs on first request, locally, and is idempotent by digest.
- **Organisation detail.** A read-only endpoint returns the three layers of the reference ontology as structured data (object types, properties, links; actions and functions; precedence rules, permissions, existence periods), counts per family and level, one example question per family with the element identifiers it was derived from, and the elements no question uses.
- **Question-level paired effect.** A new comparison mode reduces each run to one outcome per question (all k attempts passed), pairs by question identifier, and reports the four cells, the difference in strict pass^k, an exact McNemar p-value on the discordant questions, and a 95% confidence interval for the paired difference. The existing attempt-level comparison stays for the Compare page details. Eligibility: same suite digest, seed and k; both runs complete and valid. The intended dimension is the condition inside a launch; across launches any dimensions may differ and the result is labelled descriptive.
- **Families and levels.** The report of a derived-suite run carries per-family and per-level pass^k, mean, question count and failure causes. Families map to layers by a fixed table in the engine.
- **Coverage section.** The engine gains a per-class restriction of a stored run: remove all elements of one class jointly, restrict the suite, count the run's failed questions that leave the suite, and compute the random-removal expectation and exact p-value as the class ablation does. The UI shows it read-only, for the condition it was computed on. Class names follow the glossary (precedence rules, permissions, existence-period boundaries, actions, functions).
- **Void runs.** A run with an attempt that hit a clock limit, errored, or overflowed the context window is void (engine rule already shipped for clock limits and length limits). Void runs keep their completed transcripts and never enter a comparison or headline.
- **Cost.** The plan returns attempts per condition. When OpenRouter prices are known for the model and earlier runs of the same suite, model and condition recorded token usage, the plan returns a cost range per condition with the number of runs and the price date it rests on; otherwise "unknown".
- **Wording.** "Organisation", subtitle "a fictional company with its data and rules; the rules and the definitions of its objects and actions form its ontology". Conditions: "No help", "Ontology given to the agent", "Refusal procedure (control)".

## Testing Decisions

- Test behaviour at the HTTP API and the rendered page, as the existing view tests do with mocked API calls; test engine additions through the CLI JSON, as `tests/test_run_conditions.py` does.
- The question-level comparison gets a property test: swapping A and B negates the difference and swaps the discordant cells; identical runs give zero difference and p = 1.
- A launch with a void run produces no headline; a launch whose runs differ in suite digest is refused.
- Organisation preparation is tested offline on the Borea fixture: second preparation is a no-op by digest.
- Coverage counts are tested against hand-counted removals on Borea.

## Out of Scope

- Building an ontology with an agent, reduced and stale ontologies as separate runs, sealed organisations and the paper check stay in the CLI.
- An ontology editor.
- Resuming an interrupted run; the user relaunches the void condition.
- An equivalence verdict between models; it needs a margin fixed in a preregistration.
- A quick trial of 12 questions. Both reviewers wanted it; it needs a seed-chosen subset suite and a separate label in every list. It is the first follow-up.
- Bundling paid model outputs as sample reports.

## Further Notes

- On 2026-12-10, a stall in Inspect's OpenAI-SDK client at 22 concurrent questions turned seven of eleven Meridian runs into false 0% pass^3. Runs now use at most eight questions at once and void on a clock limit. The UI must never show a void run as a score.
- The professional-services organisation is the only authored one; the Organisations page must not look empty with one entry: it opens directly on it.
