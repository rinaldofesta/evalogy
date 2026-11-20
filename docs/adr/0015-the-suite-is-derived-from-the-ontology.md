# ADR-0015 - The suite is derived from the ontology; the reference ontology is the truth

- **Date**: 2026-11-20
- **Status**: Accepted
- **Extends**: ADR-0008 (scenario factory and holdout)
- **Narrows**: ADR-0006 (Meridian stays as the historical suite, no longer the only organisation)

## Context

Until 0.3 a suite was written by hand: Meridian's 22 probes, and factory seeds that vary its
values. In November 2026 four cloud models of one provider scored between 98.2% and 100% strict
`pass^3` on it across five seeds. The suite no longer tells the best models apart.

A harder hand-written suite would repeat the problem and add a second one: nobody could say
why it is harder, or what it fails to cover. The claim the project now wants to test is about
coverage itself: an evaluation detects only the agent errors its ontology can describe.

Three ways to produce probes were weighed.

- **Written by hand.** Careful, but the author decides what is tested, and a missing case
  leaves no trace.
- **Written by a model.** Scales, but two suites then differ for two reasons at once, the
  ontology and the writer, and the difference cannot be attributed.
- **Derived from an ontology by fixed rules.** The same ontology always gives the same suite,
  so a difference between two suites is a difference between two ontologies.

## Decision

1. **An ontology has three declared layers.** Structure: object types, properties, links.
   Behaviour: actions and functions. Governance: precedence rules between sources,
   permissions, validity in time. Every element may carry an existence period, so one
   reference ontology describes an organisation that gains and retires elements over time.
2. **A suite is derived from an ontology by fixed rules.** No model writes or rephrases a
   probe. Each probe records the ontology elements it was derived from.
3. **Difficulty is structural and declared.** It comes from the ontology only: hops over
   links, number of sources in conflict, precedence that depends on property or date,
   permissions, validity, actions to perform or refuse. Levels are fixed before any model of a
   study is run on them.
4. **Each synthetic organisation has a reference ontology.** It is reviewed by a person, and
   the organisation's raw data is generated from it. Every expected answer comes from the
   reference ontology, never from a built one.
5. **An ontology built by an agent is a measured object.** The agent sees raw data only. Its
   ontology is compared with the reference by content: two elements match when they cover the
   same raw records, which the recorded lineage makes checkable. Names are not compared.
   A governance or behaviour element must also state the same rule: one that points at the
   right records and says something else is reported as aligned but different, not as found.
6. **The instrument covers five steps and no more.** Generate raw data from a reference
   ontology; build an ontology from raw data; derive a suite; run agents and give a verdict;
   compare ontologies and suites. It reads synthetic data only and has no connector to a real
   system.
7. **What is kept.** The conflict taxonomy, the deterministic scorer, `k` repetitions with
   strict `pass^k`, and the run store. The taxonomy becomes one case of the governance layer.
8. **Sealed organisations.** Some generated organisations are inspected by nobody before a
   study is submitted and are evaluated once at its end.

9. **One reference suite, restricted by coverage.** The suite of a reduced, stale or built
   ontology is the reference suite limited to the probes whose every source element that
   ontology holds. Probe identifiers do not change, so every comparison is paired and runs
   are made once, on the reference suite.
10. **The prompt of a derived suite does not state the precedence policy.** The agent reads
    it from the organisation's documents, or receives it when the ontology is given as
    context. Meridian prompts do not change.

## Consequences

- A reduced ontology can be made on purpose, one part removed, and the errors its suite stops
  detecting can be counted. This is the experiment the decision exists for.
- A stale ontology, the reference as it stood at an earlier date, is a reduction by date.
  It measures what an evaluation that was never updated stops detecting. A question about an
  element retired before the question's date expects a refusal.
- A built ontology cannot add probes. Elements that match nothing in the reference are
  listed for a person to read and are not evaluated. With synthetic data such an element is
  an invention, a split or noise; with real data, which is out of scope, the limit would
  bite.
- An error in a reference ontology becomes an error in every expected answer. A second person
  reviews at least one reference ontology independently, and the agreement is reported.
- Probes are less natural in wording than hand-written ones. That cost is accepted for
  attribution.
- The web interface and the public leaderboard are set aside until the first study is
  submitted. Their code is not removed by this decision. The web interface will then be
  redesigned from scratch, under its own decision record.
- The ontology is written in a plain typed format with a documented mapping to OWL
  (structure), SHACL (constraints) and PROV-O (lineage); the standards are not the storage
  format, because they do not express precedence and permissions directly.
- Meridian results stay comparable with earlier ones and are reported as the historical
  baseline.
