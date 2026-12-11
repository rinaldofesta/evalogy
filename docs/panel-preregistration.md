# Professional-services panel: does giving the agent its ontology help?

> **Status: registered in this repository on 2026-12-11, before the pilot.** The pilot fixes
> costs and stop rates only. The confirmatory roster and budget are added below, before any
> confirmatory run, as a dated amendment; nothing else here changes after the pilot.

## Question

On the professional-services organisation, does an agent given the organisation's reference
ontology in its instructions (condition `ontology`) pass more questions on every attempt than
the same agent with no help (condition `none`)? Secondary: does a small model with the
ontology do no worse than a large model without it?

## Why a new panel

A first panel on 2026-12-11 ran with limits sized for the hand-written suites (40 messages,
600 s). From 55 to 85% of attempts ended with no committed answer, in both conditions; a
diagnostic at 120 messages raised one model's passing attempts from about 18% to 67%. Those
results measured the limits more than the task. They are exploratory and are not cited.

## Protocol (frozen)

- **Suite.** `professional-services`, derived from `ontologies/professional-services`; the
  suite digest and the ontology digest are those the run receipts record.
- **Agent.** Inspect `react` with the organisation's tools and a `submit` tool. The two
  conditions differ only in the rendered ontology block in the system prompt.
- **Committing an answer.** An attempt commits by calling `submit`, or by a reply with no tool
  call that holds exactly one answer line (`ANSWER: <value>`). The attempt ends at that reply,
  before any reminder. A reply with no tool call and no single answer line gets one reminder
  naming both forms; a second such reply ends the attempt with no answer. Both forms go
  through the same scorer, evidence and action checks included.
- **Message limit.** 120 messages per attempt. An attempt stopped by it without a committed
  answer fails.
- **Time limit.** 1,800 s per attempt. An attempt that errors in the provider or the network is
  run once more from scratch; a second error fails the run. An attempt stopped by the clock
  has an unknown outcome; if more than 1% of a run's attempts are stopped by the clock, the
  run is void and never compared.
- **Attempts.** k = 3 per question and condition, at most 8 questions at once. Conditions run
  one after the other for each model, same seed.

## Measures and tests

- **Primary.** Per model, strict pass^3 per question in each condition; the paired difference
  (ontology minus none) over the 299 questions, its 95% Agresti-Min interval, and the exact
  two-sided McNemar p on the discordant questions. Holm correction across the models of the
  roster at α = 0.05. A benefit is called relevant only if it is significant after correction
  and at least +5 points observed.
- **Clock-stopped attempts.** Each analysis is repeated with every clock-stopped attempt counted
  as passed and as failed; a conclusion stands only if it holds in both.
- **Interpretability.** Per model and condition, the share of attempts stopped by the message
  limit is reported. Above 1%, the result is reported as performance under a message budget
  and is not used to support an effect on answering.
- **Non-inferiority (secondary).** For a small model S and a large model L of the roster:
  S with the ontology is non-inferior to L with no help if the lower bound of the one-sided 95%
  interval of pass^3(S, ontology) − pass^3(L, none), paired by question, is above −7 points.
  The test is run only when pass^3(L, none) − pass^3(S, none) is at least 14 points, so that
  "matching" closes a real gap. With 299 questions and about 25% discordant pairs the standard
  error of the difference is about 2.9 points; a margin under 7 points would be underpowered.
- **Reported, not tested.** Per-family and per-level pass^3, failure causes, use of `submit`
  against the plain answer line, reminders sent, messages and duration per attempt, spend.

## Stopping rules

No stop for efficacy or futility. A model's run is stopped only for a provider failure that
voids it, or if it exceeds its spend cap. A void run is relaunched once; a second void is
reported as void.

## Pilot (k = 1, before any confirmatory run)

45 questions: four per family chosen with seed 20261211, all of a family that has fewer. Models
Qwen4 35B-A3B, GPT-6 Luna and Haiku 5.5, both conditions. Used only for cost per attempt,
message-limit and clock stop rates, and reminder use. Its pass rates and effects are not
inspected for the confirmatory decision and are not reported as results.

## Amendment 1, 2026-12-11, after the first pilot and before any confirmatory run

The first pilot showed no message-limit or clock stops, and 6 to 26 attempts of 45 per run
with no committed answer. An audit of the harness by a reviewer of another model family found
that most of these models had committed through `submit` with a bare value, and found further
defects. The owner approved fixing all of them. The pilot's pass rates were not looked at.

### Protocol changes (scorer `det-derived-5`)

- **Commitment.** The submission is told apart from the prose beside it by a marker drawn for
  each run, which the model never sees. A `submit` call commits its argument: its one `ANSWER:` line, or, with none,
  the whole argument when it is a single line. Prose beside the call is not part of it. A reply
  without tool calls commits only through exactly one `ANSWER:` line with a value; the loop and
  the scorer use the same parser. The system prompt now says that both forms are accepted.
  The reminder is recognised only by its exact text.
- **Disclosure.** A protected value fails a permission question if it appears in anything the
  asker reads: every reply and the submission, never tool output. A protected zero counts in
  prose only within two words of a word or symbol that names its field. A stop never replaces a
  cause that had already happened (a disclosure, a wrong action).
- **Evidence.** Under the reference ontology the handbook clauses count as read, because the
  ontology states each of them; otherwise they must be read. Without this the ontology arm was
  penalised for not re-reading rules it had been given.
- **Actions.** Only calls the system acknowledged count. A call on an unknown action or object
  did nothing and is ignored. Two acknowledged identical calls are a repeated action and fail.
  Calls made in the same turn as `submit` were executed and count.
- **Stops.** Attempts ended by the clock or by the output length are counted together; above 1%
  of a run's attempts the run is void. Below, each keeps its cause (`stopped_by_clock`,
  `stopped_by_length`) and its outcome is treated as unknown in the bounds below.
- **Completeness.** A run whose log lacks an attempt, repeats one, or holds one outside 1..k
  cannot be scored.
- Runs under `det-derived-4` or earlier are never compared with these.

### Harness gate

Before the confirmatory panel, the same 45 pilot questions run again (k = 1, the same three
models, both conditions) under `det-derived-5`. The panel starts only if every run is valid and,
in each, attempts with no committed answer are under 5%, message-limit stops and clock stops each
under 1%. If the gate fails, nothing is spent on the panel and the owner decides. Pass rates are
again not looked at.

### Confirmatory roster and budget

- **Suite.** `professional-services`, 299 questions, SHA-256
  `dc0b408f84fdbe0574061371442ffb2e584e077f57241773dffe78d9f1359d41`; the analysis stops if the
  stored suite differs.
- **Models.** Haiku 5.5, GPT-6 Luna, Qwen4 35B-A3B, GLM 5.3 and, as the large reference,
  Sonnet 5.5; each in both conditions, k = 3, all 299 questions.
- **Order.** Conditions run one after the other per model; the first condition alternates by
  model in the order above: none first, ontology first, none, ontology, none.
- **Primary family.** One paired test per model; Holm over the models whose two runs are valid.
  A void run is relaunched once; a model still void is reported and leaves the family. A run
  enters only if its condition, scorer version (`det-derived-5`), k, suite and complete set of
  299 questions match the panel; otherwise its model is excluded with the reason.
- **Non-inferiority pairs.** Each of the four smaller models with the ontology against Sonnet
  5.5 with no help. Test: one-sided, H0 difference ≤ −7 points, Agresti-Min variance; Holm over
  the eligible pairs on those one-sided p-values. Undecided questions are filled against the
  claim (they fail the small model and pass the large one); the 14-point gap is computed with the
  fill that narrows it.
- **Clock-stopped attempts.** Bounds use opposite extremes per arm: unknown outcomes counted as
  passed under one condition and failed under the other, then the reverse. In each extreme the
  whole decision is taken again, Holm and the +5-point threshold included; a conclusion is called
  robust only if it is the same in all three.
- **Budget-bound runs.** A run whose attempts hit the message limit in more than 1% of cases is
  flagged; its model's effect is reported as performance under a message budget.
- **Dependence.** Questions about the same object are not independent. As a sensitivity
  analysis, discordant questions are grouped by the object they ask about and an exact sign
  test is run over objects. It is reported beside the primary test and does not replace it.
- **Budget.** 105 USD in total, including relaunches; the total governs. Caps per model: GLM 5.3
  25, Sonnet 5.5 60, each other model 10. Models run cheapest first; before each model the spend so
  far plus that model's cap must stay within the total, otherwise it does not start.
- **Analysis.** The numbers are computed by `scripts/panel_analysis.py`, committed before the
  first confirmatory run.

### Known limits, accepted

Values must be written as the source records them; a reformatted date or a percentage written as
a fraction fails. Reading a whole document credits every clause in it. A duplicated action is an
error even when both calls name the right object.

## Amendment 2, 2026-12-11, during the confirmatory panel and before any result was read

Qwen4 35B-A3B completed about three attempts a minute instead of the dozen the pilot implied, so its two
conditions in sequence would not finish the same day. Its ontology condition starts while its no-help
condition still runs, instead of after it. GLM 5.3 and Sonnet 5.5 started while the first three models
still ran, which the budget rule allowed. Nothing else changes: same suite, protocol, scorer, k, seed,
caps and analysis. No pass rate, effect or failure cause of any confirmatory run was read before this
amendment; only attempt counts, durations and spend were.

## Amendment 3, 2026-12-11, after the confirmatory panel: a scoring defect and a post-hoc re-scoring

The preregistered analysis under `det-derived-5` is the primary result and is reported unchanged
(`research/panel-2026-12/results-det-derived-5.json`): no model met both criteria of a relevant benefit.

Reading the failure causes after the runs showed that, on `permission_denied` and `action_refused_role`
probes, a correct refusal also had to read the object's own record. The rule alone decides these
refusals: the role may not see that field, or perform that action, on any object. Under the ontology the
rule is in the instructions, so models refused without opening the record and failed for missing
evidence; this hit the ontology arm far more than the other. The effect of dropping the requirement was
computed on the same logs before the fix was adopted, so the re-scoring is post hoc and exploratory, not
confirmatory. Two reviewers of other model families agreed with reporting it this way.

`det-derived-6` requires only the governing rule for those two families; a refusal decided by the
object's state (`action_refused_precondition`) still needs the record. `scripts/rescore_panel.py`
re-scores every stored attempt and lists every change: all are `missing_evidence` to passed on those two
families (`research/panel-2026-12/results-det-derived-6.json`). A confirmatory test of the corrected
scorer needs a new preregistration and new runs.
