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

## Confirmatory roster and budget

To be added as an amendment after the pilot, before any confirmatory run.
