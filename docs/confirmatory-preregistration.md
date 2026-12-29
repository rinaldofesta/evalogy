# Confirmatory study: does the ontology help on organisations never used before?

> **Status: registered.** The design was approved by the owner on 2026-12-28 and registered on 2026-12-29. The registration is this document
> with `research/confirmatory-2027-01/registration.json`, as first merged into `main`: no model had then been run
> on a study organisation. Later changes are listed at the end, with their date.

## Why

The December panel (`docs/panel-preregistration.md`) found a relevant benefit in 0 of 5 models under its
preregistered scorer `det-derived-5`, and one in 3 of 5 under `det-derived-6`. The second result is
exploratory: the correction was adopted after its effect was seen on the same logs. All 442 attempts it
changed are in `permission_denied` (301) and `action_refused_role` (141). This study tests the claim on new
organisations with a scorer frozen beforehand.

## Hypotheses

- **Primary.** Given the reference ontology, a model passes more questions on every attempt than with no
  help, on organisations never used before. H0 per model: organisations' net gains are symmetric around 0.
- **Secondary 1.** The benefit remains without `permission_denied` and `action_refused_role`.
- **Secondary 2.** The ontology does better than the same statements given as plain prose.

The two families of secondary 1 were 35 of December's 299 questions and about 10% of the questions in trial
organisations. Without them, December under `det-derived-6` gave Haiku +5.3 (adjusted p 0.022), Qwen4 +4.9,
GLM +2.3, Sonnet +0.8 and Luna −4.9 points, the last four not significant. A primary benefit alone may
therefore mean only that the model was told who may see or do what. The report states both answers together.

## Conditions

| Condition | What the system prompt adds |
|---|---|
| `none` | Nothing. The handbook can be read with the tools. |
| `ontology` | The rendered reference ontology. |
| `text` | The same statements as one paragraph of prose: no sections, lists or identifiers of properties, rules and permissions (6,243 characters against 6,033). |

The scorer counts the handbook as read under `ontology` and `text`. The rendered ontology now
states each precedence rule in the handbook's words, so what is credited is what was given. This makes the
`ontology` prompt different from December's.

## Scorer and protocol (to be frozen)

- Scorer `det-derived-7`, deriver version 17. Against `det-derived-6`: a retired property needs only the
  retirement clause; an ordered rule does not need the sources after the one that decides; naming a permitted
  field that holds the same amount as a protected one is not a disclosure. The first two were found in part
  on December's logs. The hand-built cases are in `tests/test_scorer_arm_fairness.py`.
- The strict answer format stays. Format errors are reported apart.
- Everything else as in December: 120 messages and 1,800 s per attempt, k = 3, at most eight questions at
  once, one retry after a provider error, a run void above 1% of attempts stopped by clock or length.
- `registration.json` holds the digests of the ontology, of each rendered block and of each organisation's
  questions. The runs use the code of the commit that registers it. A scorer
  defect found after the first run does not change the primary analysis.

## Organisations

- **Number.** 12, with 1,797 questions.
- **Generation.** Reference ontology `professional-services`, noise 0, no `--with-history`: with a history one
  source can hold two dated values and no rule says which holds.
- **Seeds.** In order from 20270101. Seed 0, seeds used in calibration, tests, examples and documents, seeds
  701 and 702, and the trial seeds 990001 and 990100 to 990139 are excluded; none is in the range used.
- **Acceptance, on aggregate counts only.** A seed is accepted if derivation succeeds, there are at least 120
  questions, and every family except `conflict_unresolved` is present. The first 12 accepted form the study.
  Seeds 20270101 to 20270117 were tried and 5 rejected, listed in `registration.json` with the reason. In 40 trial seeds 27 were accepted, with 151 questions on
  average; derivation failed for 4.
- **Sealing.** `ontology commit` for each seed; the 12 commitments are published with this document before any
  run, next to the digests of what `ontology generate --sealed` made from them. The seeds follow from the rule
  above, so they are public: the commitments prove that nothing was changed later, not that the seeds are
  secret. Protocol files stay private until the results are published.
- **Limit.** All organisations share one ontology. The result generalises to new organisations of this kind,
  not to other ontologies or sectors.

## Models

Haiku 5.5, GLM 5.3, Qwen4 35B-A3B and GPT-6 Luna. Sonnet 5.5 is left out for cost. The
first condition rotates by organisation and model. No company account, key, data or machine is used.

## Measure, test and threshold

- **Measure.** Strict pass^3 per question; effect = difference over all questions of the organisations.
- **Threshold.** Relevant benefit: Holm-adjusted p < 0.05 across the models **and** at least +5 points.
- **Test.** Exact two-sided sign-flip over organisations, instead of McNemar over questions. McNemar treats
  every question as independent. If the effect varies between organisations, that is false for pooled
  questions. In simulation with no average effect, McNemar at 5% was wrong 4 to 5% of the time when
  organisations were alike, 8 to 13% with a spread of 3 points and 17 to 29% with a spread of 6; the
  sign-flip stayed between 2 and 5%. The pooled McNemar p is reported beside it.
- **Interval.** 95%, by inverting the same test, not adjusted for the number of models.
- **Secondary questions.** Tested only for models with a relevant primary benefit, same test and threshold,
  Holm within each question.
- **Stopped attempts.** The whole decision is repeated with stopped attempts counted for and against each
  condition; a verdict is robust only if it is the same in all three.
- **Described, not tested.** The effect without the evidence requirement, the effect with format errors
  forgiven, results by family and by organisation, failure causes, stops and spend.
- **Code.** `scripts/confirmatory_analysis.py`, tested on invented runs in `tests/test_confirmatory_analysis.py`.

## Power

`research/confirmatory-2027-01/simulate_power.py`, 4,000 repetitions per cell, 12 organisations, about 1,660
questions, per-model alpha 0.01 (Holm's strictest step for five models, so slightly pessimistic for four).
Discordant questions: 20% (Haiku, GLM and Qwen4 in December) or 40% (nearer Sonnet and Luna). Each cell is the
probability of a significant test, then of the verdict "relevant benefit".

| Spread between organisations | True +5, 20% | True +5, 40% | True +10, 20% | True +10, 40% |
|---|--:|--:|--:|--:|
| 0 points | 88%, 49% | 53%, 41% | 100%, 100% | 100%, 100% |
| 3 points | 64%, 46% | 39%, 34% | 100%, 100% | 98%, 98% |
| 6 points | 29%, 27% | 21%, 20% | 92%, 92% | 83%, 83% |

- With a true effect of exactly 5 points the verdict cannot exceed about one half at any size, because the
  threshold is the effect itself. The study is sized for 10 points, not 5.
- With 6 organisations the test can never pass the corrected level; with 8 it finds 10 points in 37 to 97% of cases.
- The spread between organisations is an assumption. December had one organisation, so nothing measures it.
- Secondary 1 expects smaller effects and has correspondingly less power.

## Spend

December's logs hold token counts, not amounts. Tokens at the public OpenRouter list prices of 2026-12-28,
scaled from 299 to 1,812 questions:

| Model | December, both conditions | Study, `none` + `ontology` | `text` adds |
|---|--:|--:|--:|
| Haiku 5.5 | 4.13 | 25 | 10 |
| GLM 5.3 | 17.14 | 104 | 47 |
| Qwen4 35B-A3B | 2.49 | 15 | 5 |
| GPT-6 Luna | 3.04 | 18 | 8 |
| **Four models** | **26.80** | **162** | **70** |
| Sonnet 5.5 (left out) | 74.94 | 454 | 184 |

USD. `text` is assumed to cost as much as `ontology`. Trial organisations have fewer objects than December's,
so an attempt may cost less; the pilot measures it. December recomputed this way is 102 USD, more than the
64 USD noted at the time; the difference is not explained and is to be checked on the providers' invoices.

**Cap:** 300 USD in total, pilot and relaunches included. Per model: Haiku 50, GLM 170, Qwen4 30, Luna 30. A run
starts only if the model's spend, plus the dearest run of that model so far, stays within its cap. OpenRouter
spend is counted at 1.3 times the list price: during the pilot the key was charged 4.22 USD against 3.28
computed. Other use of the same key may explain part of it.

## Pilot

One accepted organisation from seeds starting at 20279001, never part of the study, k = 1, every model and
condition; cap 10 USD. It measures cost, stops and answers not committed. Pass rates and effects are not
looked at. The study starts only if every run is valid, with under 5% of attempts uncommitted and under 1%
stopped by messages, clock or length.

**Result, 2026-12-28** (`research/confirmatory-2027-01/pilot.json`): seed 20279001, 154 questions. All 12 valid runs
pass the gate; the largest share of uncommitted attempts is 1.3%, with no attempt stopped. Spend at list prices is
4.53 USD, which projects to 160 USD for the study, or about 195 with the OpenRouter factor. Seven earlier launches
failed on their first call because two keys had expired; no attempt completed. No pass rate was read.

## Stopping rules

- No stop for efficacy or futility, and no added organisations.
- A void run is relaunched once. If void again, that organisation leaves that model's analysis; a model with
  fewer than 10 organisations is not evaluated. A run that fails before its end counts as void.
- If the provider refuses every call (key or credit), or the machine stops, the model pauses and resumes later;
  that launch does not count. Nor does a run stopped because the provider's address could not be reached for ten
  minutes in a row, or because it lasted over three hours: it is launched again, up to five times. Its spend counts.
- Reaching a cap stops new runs of that model. It is analysed on its complete organisations if they are 10 or more.
- `research/confirmatory-2027-01/run_study.py` applies these rules and shows no pass rate.
- A scorer or harness defect found during the runs is reported to the owner, with no pass rate read.

## What will be concluded

| Result for a model | Conclusion |
|---|---|
| Significant, at least +5 | The ontology brings a relevant benefit on new organisations of this kind. |
| ... and not outside the two families | The demonstrated benefit is limited to access and role rules. |
| ... and not above `text` | No advantage of the structure over the same statements as prose is shown. |
| Significant, 0 to +5 | A benefit below the threshold: not relevant. |
| Not significant, interval wholly below +5 | No relevant benefit; December's exploratory result is not confirmed. |
| Not significant, interval reaching +5 | Inconclusive. It is not evidence of no effect. |
| Significant, below 0 | The ontology does harm. |

Every model is reported, whatever its result. If no model shows a relevant benefit, the report says so in its
first sentence. "Not above `text`" is never read as "equal to `text`".

## Changes after registration

- **2026-12-29, launcher only.** The Anthropic key reached its account usage limit during the study. The provider
  refused every call with an error the launcher did not recognise as a refusal, so 30 Haiku launches were counted as
  void instead of pausing the model. Under the stopping rule above they do not count. The launcher now recognises the
  message, the 30 launches are marked as refused after matching each run's own error, and Haiku resumes on the 15 cells
  still missing. Their spend, 0.48 USD, counts. The other three models had completed every run. The analysis had been
  computed once on the incomplete set and was set aside without being read; no pass rate or effect was read before this
  change. Scorer, questions, conditions, analysis and caps are unchanged.
