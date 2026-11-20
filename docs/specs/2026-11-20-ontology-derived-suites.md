# Spec: suites derived from an ontology

- **Date**: 2026-11-20
- **Status**: Approved by the owner, 2026-11-20
- **Decision record**: ADR-0015
- **Vocabulary**: `GLOSSARY.md` at the repository root

## Problem Statement

A researcher who evaluates agents on enterprise knowledge cannot say today what an evaluation
is able to see. The only suite, Meridian, was written by hand. In November 2026 eight models
from four providers scored 100% strict `pass^3` on it, so it is a saturated suite. Writing a
harder suite by hand would not help: nobody could state why it is harder, which errors it
covers, or which errors it cannot cover.

The researcher wants to test one claim: an evaluation detects only the agent errors its
ontology can describe. To test it they must be able to remove one declared part of an
ontology and count the errors the evaluation stops detecting. They must also be able to hand
raw data to an agent, let it build an ontology, and measure how far that ontology is from the
truth. Neither is possible while probes are written by hand and tied to one organisation.

## Solution

The researcher writes, and a person reviews, a reference ontology for a synthetic
organisation. From that file and a seed, five steps do the rest.

1. **Generate** raw data for the organisation, with the lineage of every record.
2. **Build** an ontology from the raw data with an agent that sees nothing else.
3. **Derive** a suite from an ontology by fixed rules. No model writes a probe.
4. **Run** agents on the suite and give a verdict, as today.
5. **Compare** two ontologies by content, or two suites with their runs.

Every step reads typed files and writes typed files. The same inputs give the same bytes. The
suite of a reduced ontology and the suite of a built ontology are restrictions of the
reference suite, so two suites always differ for one reason: the ontology.

## Schema

```mermaid
flowchart TD
    REF[Reference ontology<br/>structure, behaviour, governance<br/>reviewed by a person]
    SEED[Seed and noise level]
    RAW[Raw data in silos<br/>records, documents, messages]
    LIN[Reference lineage<br/>record to element]
    BUILT[Built ontology<br/>with its own lineage]
    COV[Coverage<br/>set of reference elements]
    SUITE[Suite<br/>probes with source elements,<br/>family and level]
    RUNS[Runs<br/>k repetitions, strict pass^k]
    REP[Comparison report<br/>missed errors, verdict flips,<br/>ontology agreement]

    REF --> G((generate))
    SEED --> G
    G --> RAW
    G --> LIN
    RAW --> B((build<br/>agent, raw data only))
    B --> BUILT
    BUILT --> C1((compare ontologies))
    REF --> C1
    LIN --> C1
    C1 --> COV
    REF -->|reduce: remove one declared part| COV
    REF --> D((derive<br/>fixed rules))
    COV --> D
    RAW --> D
    D --> SUITE
    SUITE --> R((run))
    RAW --> R
    R --> RUNS
    RUNS --> C2((compare suites))
    SUITE --> C2
    C1 --> REP
    C2 --> REP
```

Expected answers come from the reference ontology on every path. A reduced or a built
ontology changes only the coverage, which decides which probes exist.

## User Stories

1. As a researcher, I want to write an ontology as plain typed files, so that I can read, diff
   and review it without special tools.
2. As a researcher, I want the ontology to have three declared layers (structure, behaviour,
   governance), so that I can remove one part and name what I removed.
3. As a researcher, I want every element of an ontology to have a stable identifier, so that a
   probe, a lineage entry and a comparison can refer to it.
4. As a researcher, I want an ontology rejected with a clear message when it is incoherent (a
   link to a missing object type, a precedence rule over an undeclared source, a permission
   for an undeclared role), so that an error does not reach an expected answer.
5. As a researcher, I want each reference ontology to carry a log of its public sources (URL,
   date read, licence), so that the paper can cite where the sector model comes from.
6. As a researcher, I want an ontology that cites a source missing from its log to be
   rejected, so that no element is left without an origin.
7. As a researcher, I want to generate the raw data of an organisation from its reference
   ontology and a seed, so that the truth is known before any agent runs.
8. As a researcher, I want the same ontology, seed and noise level to give the same bytes, so
   that anyone can regenerate my organisation.
9. As a researcher, I want raw data to span structured records, documents and unstructured
   messages or meeting notes, so that the organisation looks like a real one.
10. As a researcher, I want governance and behaviour to exist in the raw data as documents
    (a policy, a role table, a procedure), so that an agent can discover them from data alone.
11. As a researcher, I want noise to be a declared level, so that I can state how dirty the
    data was.
12. As a researcher, I want noise never to change an expected answer, so that a harder
    organisation is not a wrong one.
13. As a researcher, I want every raw record to carry lineage to the ontology elements it
    instantiates or states, so that any element can be traced to its records.
14. As a researcher, I want an agent to build an ontology from raw data only, so that I can
    measure ontology construction as a task.
15. As a researcher, I want the builder to have no access to the reference ontology, the
    lineage or any probe, so that the measurement is not contaminated.
16. As a researcher, I want the builder's output validated before any use, so that a
    malformed or hostile output cannot corrupt a comparison.
17. As a researcher, I want a build that fails validation recorded as a failed build and
    counted, so that failures are not hidden or silently repaired.
18. As a researcher, I want each build stored with its model, declared quantisation, limits,
    tokens and cost, so that builds by different models can be compared.
19. As a researcher, I want a built ontology compared with the reference by the raw records
    each element covers, so that a different name is not counted as an error.
20. As a researcher, I want the comparison to report which reference elements were found,
    which were missed, and which built elements match nothing, per layer, so that I can say
    what a builder cannot see.
21. As a researcher, I want governance and behaviour elements that point at the right
    records but state a different rule reported separately, so that a rule read backwards is
    not counted as found.
22. As a researcher, I want to derive a suite from an ontology by fixed rules, so that the
    same ontology always gives the same suite.
23. As a researcher, I want every probe to record the ontology elements it was derived from,
    its family and its difficulty factors, so that a failure can be attributed.
24. As a researcher, I want difficulty to come only from the ontology (hops, sources in
    conflict, conditional precedence, permission, validity, action), so that I can state why
    one probe is harder than another.
25. As a researcher, I want difficulty levels frozen before any model of a study runs on them,
    so that levels cannot be tuned on results.
26. As a researcher, I want to make a reduced ontology by removing one declared part, so that
    I can measure what its evaluation stops detecting.
27. As a researcher, I want the suite of a reduced ontology to be the reference suite minus
    the probes that depend on the removed part, and nothing else, so that the comparison is
    paired probe by probe.
28. As a researcher, I want probes about permissions (who asks) and validity (as of which
    date), so that the governance layer is tested beyond source precedence.
29. As a researcher, I want probes that require an action to be performed or refused, so that
    the behaviour layer is tested.
30. As a researcher, I want actions to be recorded and to change nothing, so that a run has
    no side effect.
31. As a researcher, I want the scorer to stay deterministic, so that no judge model enters
    the verdict.
32. As a researcher, I want Meridian probes to receive the same grade as before, so that
    earlier results stay comparable.
33. As a researcher, I want to run an agent with no help, with the refusal scaffold, or with
    an ontology as context, so that the three conditions can be compared on the same probes.
34. As a researcher, I want the context condition recorded in the run and guarded like the
    scaffold, so that two runs under different conditions are never averaged together.
35. As a researcher, I want a comparison of two suites with their runs to report missed
    errors and verdict flips, so that the central experiment has its number.
36. As a researcher, I want to commit to the seed of a sealed organisation before a study and
    reveal it at the end, so that a reader can check nobody tuned on it.
37. As a researcher, I want a sealed organisation generated and run without its content
    being printed, so that I do not inspect it by accident.
38. As a second reviewer, I want to read a reference ontology and its generated data side by
    side, so that I can check that the truth is right.
39. As a second reviewer, I want every expected answer recomputed by a separate oracle, so
    that an error in the derivation rules is caught without reading each probe.
40. As a reader of the paper, I want every number traceable to a stored run, a suite and an
    ontology file, so that I can reproduce it.
41. As a reader of the paper, I want a documented mapping from the ontology format to OWL,
    SHACL and PROV-O, so that I can relate the work to the standards I know.
42. As an operator of local models, I want to declare the quantisation and the server of a
    model in the run, so that a local result says exactly what was measured.
43. As a coding agent, I want each step available as a command with JSON output and the
    existing exit codes, so that I can drive the chain without parsing prose.
44. As a coding agent, I want a dry run of the build step that shows the plan and the limits
    without calling a model, so that nothing is spent by mistake.
45. As a maintainer, I want the existing suites, runs and reports to keep working unchanged,
    so that the new work does not break published results.
46. As a researcher, I want every element of an ontology to have a period in which it exists,
    so that an organisation can gain and retire object types, properties, rules and actions
    over time.
47. As a researcher, I want the ontology as it stood at an earlier date (a stale ontology), so
    that I can measure what an evaluation that was never updated stops detecting.
48. As a researcher, I want a question about an element retired before the question's date to
    expect a refusal, so that an agent answering from leftover records is caught.
49. As a researcher, I want the built elements that match nothing listed with their records,
    so that a person can tell an invention from a real gap in the reference ontology.

## Implementation Decisions

### What is kept and what is new

- The existing organisation model (claims in silos plus probes), the compiler, the silo
  servers, the run execution, the run store and the report are kept. A derived suite is
  written in the existing organisation model, extended as described below, so everything
  downstream of a suite needs no second mechanism.
- The Meridian factory stays as it is and serves Meridian only. It is not generalised.
- Five modules are new: the ontology model, the generator, the builder, the deriver, the
  comparer. Each is a function from typed files to typed files.

### Ontology model

- An ontology is a set of typed files validated on load. Every element has an identifier
  unique in the ontology and an optional reference to a logged public source.
- **Structure**: object types with a key property; properties with a value type, the object
  type that owns them and the sources that record them; links between object types with a
  cardinality.
- **Behaviour**: functions, which compute a value from properties across links; actions,
  which have an object type, parameters, a precondition over properties and the roles
  allowed to perform them.
- **Governance**: precedence rules, each with a scope (one property, one object type, or
  all), a criterion (named source wins, declared authority wins, most recent wins) and an
  optional date condition; permissions, which give a role the properties it may read and the
  actions it may perform; validity, which gives a property a period in which a value holds.
- Sources (the systems of record) and roles are declared once and referenced by the layers.
- Every element may carry an existence period (from, to). The reference ontology therefore
  describes the organisation over time in one file: an element added later has a start date,
  a retired one has an end date. There is no separate versioning mechanism.
- A reduced ontology is not a second file. It is the reference ontology plus a declared
  removal: one element, with everything that depends on it. The removal is recorded.
- A stale ontology is a reduction by date: the reference ontology without the elements that
  start after a given date. It uses the same mechanism as any other reduction.
- The mapping to OWL (structure), SHACL (constraints) and PROV-O (lineage) is a document.
  No exporter is built.

### Generate

- Input: a reference ontology, a seed, a noise level. Output: raw data per silo and the
  reference lineage.
- The generator creates instances of object types, values of properties, and the records
  that hold them in each declared source. It plants disagreements between sources according
  to a conflict plan declared in the organisation file, not chosen by a model.
- Governance and behaviour elements are written into the raw data as documents by fixed
  templates. Their lineage points to those documents.
- Records carry dates consistent with the existence periods. Records of a retired element
  stay in the raw data, dated before its end, as leftovers do in a real organisation.
- A third silo type for unstructured messages and meeting notes is added through the existing
  silo-type extension point.
- Noise levels are fixed and declared: none; format variants; exact duplicates and stale
  copies; unrelated records. A generated organisation is rejected if noise changes any
  expected answer.

### Build

- Input: raw data. Output: a built ontology with its lineage, or a recorded failure.
- A cleaning pass with no model runs first: parsing into typed records and removal of exact
  duplicates, with lineage from clean record to raw record.
- The builder is an agent with read tools over the records, including a tool to list them.
  It has no access to the reference ontology, the reference lineage or any suite.
- The builder's output is untrusted input. It is validated against the ontology model, and
  every lineage entry must name an existing record. An output that fails is a failed build.
  It is not repaired.
- The build has declared limits on messages, time and tokens, bounded retries on transport
  errors, and a dry run that calls no model. Each build is stored like a run, with model,
  declared quantisation, limits, tokens and cost.

### Compare ontologies and coverage

- Elements are aligned by lineage: a built element and a reference element of the same kind
  are candidates when their sets of raw records overlap. The overlap is the size of the
  intersection divided by the size of the union. Alignment is one to one, largest overlap
  first, with a fixed order for ties. Names are never compared.
- The overlap threshold is a parameter. Its value for a study is fixed in that study's
  preregistration.
- For governance and behaviour elements, alignment is not enough. The typed content must
  also agree: winner and scope for a precedence rule, role and allowed set for a permission,
  period for validity, precondition and roles for an action. An aligned element whose
  content differs is reported as "aligned, different" and does not count as found.
- The output is a report per layer (found, missed, aligned but different, unmatched) and the
  coverage: the set of reference elements found. Unmatched built elements are listed with
  the records they cite, for a person to read.

### Derive

- Input: a reference ontology, its raw data and a coverage. Output: a suite. With full
  coverage the suite is the reference suite.
- A probe exists only when every element its rule needs is in the coverage. So the suite of a
  reduced or built ontology is the reference suite restricted by coverage, with the same
  probe identifiers. This holds one mechanism for both experiments and makes every
  comparison paired.
- Expected answers are computed from the reference ontology and the generated instances,
  as of the probe's date. A probe about an element that does not exist at that date expects
  a refusal.
- Probe families, each a fixed rule with a fixed question template:
  - structure: property lookup across zero or more links; join across sources; absent value
    (refuse);
  - governance: conflict resolved by a precedence rule; conflict with no applicable rule
    (refuse); permission (the asker's role may or may not read); validity (the value as of a
    date, or refuse when none holds);
  - behaviour: function result; action to perform; action to refuse.
- Object types have no family of their own. They are tested through their properties and
  links, so removing an object type removes every probe that crosses it.
- The existing conflict taxonomy is kept as a label on every probe and becomes one case of
  the governance layer.
- Each probe records its source elements, family, difficulty factors (hops, sources in
  conflict, conditional precedence, permission, validity, action), asker role and as-of date.
  The level is a fixed function of the factors. The table is frozen after a pilot with a
  model outside the study's panel and before any panel model runs.

### Run and score

- The probe model gains an asker role, an as-of date, an expected action and the record of
  its source elements. Existing suites load unchanged.
- Actions are tools that record the call and change nothing.
- The scorer gets a new version and stays deterministic. It adds three signals: the role, the
  date, and the actions called. An attempt that calls an action the probe does not expect
  fails, whatever its answer.
- Meridian probes receive the same grade under the new version as under the current one.
- A run records a context condition next to the scaffold: none, or an ontology rendered
  into the prompt by a fixed template. The condition is a guarded comparability dimension.
- For derived suites the prompt names the sources and the answer contract only. It does not
  state the organisation's precedence policy: that is in the raw data, and in the context
  condition when one is given. Meridian prompts do not change.

### Compare suites

- Input: two suites over the same organisation and the runs made on the larger one. Output:
  per agent, the failures on probes present in one suite and absent from the other (missed
  errors), the verdict on each suite, and whether it flips.
- Runs are made once, on the reference suite. The verdict on a restricted suite is computed
  from the same stored attempts, so no extra model call is spent per reduction.

### Sealed organisations and commands

- The existing seed commitment is reused: a commitment is published before a study and the
  seed is revealed at its end. Commands on a sealed organisation print counts and hashes
  only.
- Each step is a command of the existing command line with JSON output, the existing error
  envelope and the existing exit codes.

## Testing Decisions

A good test here checks what a step produces from given files. It does not check how the step
is written. No test calls a model.

- **One new seam: the five steps as functions over typed files.** Tests give files and read
  files.
  - Ontology model: each incoherence is rejected with its message; valid files round-trip.
  - Generate: same inputs give the same bytes over a range of seeds; every record has
    lineage; every element has at least one record; noise at every level leaves expected
    answers unchanged.
  - Derive: same inputs give the same suite; every probe names its source elements; every
    expected answer equals the one computed by an independent oracle, written separately
    from the deriver and reading only the reference ontology and the instances; for every
    single removal, the reduced suite equals the reference suite minus the dependent probes;
    for every date, the stale suite equals the reference suite minus the probes that depend
    on an element starting after that date; a probe dated after an element's end expects a
    refusal.
  - Compare ontologies: an ontology compared with itself is fully found; renaming every
    element changes nothing; removing an element reports exactly that element as missed; a
    precedence rule with the winner inverted is reported as aligned but different.
  - Build: a scripted stand-in for the model exercises a valid output, a malformed output, a
    lineage entry naming a missing record, an output that tries to read outside the raw
    data, a transport error and a limit reached.
  - Compare suites: hand-made stored attempts give the expected missed errors and flips.
- **One existing seam: run execution with an injected evaluation.** Used for the new probe
  fields, the action tools and the context condition.
- **Scorer regression.** The stored example logs and the Meridian suite are graded by both
  scorer versions and must agree on every attempt.
- **Prior art in the repository**: the factory property tests over seed ranges, the factory
  invariant tests, the compiler determinism tests, the execution tests with an injected
  evaluation, the pinned example logs, and the prompt pins by hash.
- The repository has no property-testing library. Properties are checked over seed ranges,
  as the factory tests do.
- Byte-for-byte determinism is pinned by expected hashes in the tests, so a difference
  between Python versions fails the checks instead of passing unseen.
- A static type checker is added to the repository checks as a development dependency. The
  five new modules pass it in strict mode. Existing code is brought under it only where the
  new modules touch it. Reason: the steps exchange typed files, and a mismatch between two
  steps should fail before any run.

## Out of Scope

- Any connector to a real system, and any real company data.
- The web interface and the public leaderboard. Their code is not touched here. The web
  interface is to be redesigned from scratch later, with its own spec, once the five steps
  exist.
- The reference ontologies of steel manufacturing and insurance. This spec is accepted on
  professional services alone. The other two reuse the same format.
- The choice of models, sample sizes, thresholds and budget. Those belong to the
  preregistration.
- An exporter to OWL, SHACL or PROV-O.
- A judge model for the new suites, and probes written or rephrased by a model.
- Changes to Meridian, to its factory or to published results.
- The classifier of personal data, and the writing of the paper.

## Further Notes

- **A built ontology cannot add probes.** Elements it holds that match nothing in the
  reference are reported and not evaluated, because every expected answer comes from the
  reference ontology (ADR-0015). With synthetic data the cost is small: the raw data is
  generated from the reference, so an unmatched element is an invention, a split of a real
  element, or structure read into noise. If a person finds a real gap, the reference
  ontology is corrected, reviewed again and the organisation regenerated. With real data no
  reference exists and this limit would bite; real data is out of scope.
- **An organisation that changes is covered by existence periods.** Adding an element is the
  mirror of a reduction: the ontology of last year is a stale ontology of today's. Retiring
  an element turns questions about it into refusals after its end date.
- **Two decisions were added to ADR-0015 with this spec**: the content check on governance
  and behaviour elements after alignment, and the prompt for derived suites that no longer
  states the precedence policy. The second changes what an agent with no help has to do, and
  so the size of the effect the third experiment can show.
- **Scorer cost of the new signals.** Runs made with the new scorer version are not
  comparable with earlier rows on the leaderboard, which is guarded by scorer version. This
  is accepted because the leaderboard is set aside.
- Code for this spec is written from scratch for this repository. Authorship by a model and
  review by a model of another family and by the owner are disclosed in the paper.
