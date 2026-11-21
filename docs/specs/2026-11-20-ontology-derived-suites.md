# Spec: suites derived from an ontology

- **Date**: 2026-11-20
- **Status**: Approved by the owner on 2026-11-20. Revised the same day after a review by a
  model of another family; the owner confirmed the revisions and the tickets on 2026-11-21.
- **Decision record**: ADR-0015
- **Vocabulary**: `GLOSSARY.md` at the repository root

## Problem Statement

A researcher who evaluates agents on enterprise knowledge cannot say today what an evaluation
is able to see. The only suite, Meridian, was written by hand, and it is a saturated suite. In
the November 2026 panel (five seeds, 110 probe instances per arm) three cloud models scored
100% strict `pass^3` on it without a scaffold. In a later single-seed round five more models
from three other providers did the same. Writing a harder suite by hand would not help:
nobody could state why it is harder, which errors it covers, or which errors it cannot cover.

The researcher wants to test one claim: an evaluation detects only the agent errors its
ontology can describe. To test it they must be able to remove one declared part of an
ontology and count the errors the evaluation stops detecting. They must also be able to hand
raw data to an agent, let it build an ontology, and measure how far that ontology is from the
truth. Neither is possible while probes are written by hand and tied to one organisation.

## Solution

The researcher writes, and two people review, a reference ontology for a synthetic
organisation. From that file and a seed, five steps do the rest.

1. **Generate** raw data for the organisation, with the lineage of every record.
2. **Build** an ontology from the raw data with an agent that sees nothing else.
3. **Derive** a suite from an ontology by fixed rules. No model writes a probe.
4. **Run** agents on the suite and give a verdict.
5. **Compare** two ontologies by content, or two suites over the same stored run.

Every step reads typed files and writes typed files. Generate, derive, compare, and the
replay of a stored run give the same bytes for the same inputs. Build and run call a model,
so they are recorded, not reproduced. The suite of a reduced, stale or built ontology is a
restriction of the reference suite, so two suites differ for one reason: the ontology.

## Schema

```mermaid
flowchart TD
    REF[Reference ontology<br/>structure, behaviour, governance<br/>reviewed by two people]
    SEED[Seed, conflict plan, noise level]
    RAW[Raw data<br/>records, documents, messages<br/>each with an opaque id]
    LIN[Private manifest<br/>evidence unit to element,<br/>clean instances]
    BUILT[Built ontology<br/>with its own lineage]
    COV[Coverage<br/>set of reference elements<br/>and period boundaries]
    SUITE[Reference suite<br/>probes with source elements,<br/>family, factors]
    RUN[One complete run<br/>k attempts per probe,<br/>failure cause per attempt]
    REP[Comparison report<br/>lost detections by cause,<br/>control, verdict flips,<br/>ontology agreement]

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
    REF -->|reduce or take as of a date| COV
    REF --> D((derive<br/>fixed rules))
    LIN --> D
    D --> SUITE
    SUITE --> R((run))
    RAW --> R
    R --> RUN
    RUN --> C2((compare suites<br/>restrict by coverage))
    COV --> C2
    SUITE --> C2
    C1 --> REP
    C2 --> REP
```

Expected answers come from the reference ontology on every path. The run is made once, on
the reference suite. A coverage only selects which of its probes count.

## User Stories

1. As a researcher, I want to write an ontology as plain typed files, so that I can read, diff
   and review it without special tools.
2. As a researcher, I want the ontology to have three declared layers (structure, behaviour,
   governance), so that I can remove one part and name what I removed.
3. As a researcher, I want every element of an ontology to have a stable identifier, so that a
   probe, a lineage entry and a comparison can refer to it.
4. As a researcher, I want an ontology rejected with a clear message when it is incoherent (a
   link to a missing object type, a precedence rule over an undeclared source, a permission
   for an undeclared role, two rules of the same scope in force on the same day), so that an
   error does not reach an expected answer.
5. As a researcher, I want each reference ontology to carry a log of its public sources (URL,
   date read, licence), so that the paper can cite where the sector model comes from.
6. As a researcher, I want an ontology that cites a source missing from its log to be
   rejected, so that no element is left without an origin.
7. As a researcher, I want to generate the raw data of an organisation from its reference
   ontology and a seed, so that the truth is known before any agent runs.
8. As a researcher, I want the same ontology, seed, conflict plan and noise level to give the
   same bytes, so that anyone can regenerate my organisation.
9. As a researcher, I want raw data to span structured records, documents and unstructured
   messages or meeting notes, so that the organisation looks like a real one.
10. As a researcher, I want governance and behaviour to exist in the raw data as documents
    (a policy, a role table, a procedure), so that an agent can discover them from data alone.
11. As a researcher, I want noise to be a declared level, so that I can state how dirty the
    data was.
12. As a researcher, I want noise to change raw records only and never the clean instances or
    an expected answer, so that a harder organisation is not a wrong one.
13. As a researcher, I want every raw record to have an opaque identifier and lineage at the
    level of a field or a document clause, so that two properties stored in the same rows are
    not confused.
14. As a researcher, I want each probe checked for reachable evidence, so that no probe asks
    for an answer the visible data cannot give.
15. As a researcher, I want an agent to build an ontology from raw data only, so that I can
    measure ontology construction as a task.
16. As a researcher, I want the builder to have no access to the reference ontology, the
    private manifest or any probe, so that the measurement is not contaminated.
17. As a researcher, I want the builder's output validated and bounded before any use, so that
    a malformed or hostile output cannot corrupt a comparison or write a file.
18. As a researcher, I want a failed build recorded once, with its cost, and counted in the
    denominator of its model, so that failures are not hidden.
19. As a researcher, I want each build stored with its model, declared quantisation, server,
    limits, tokens and cost, so that builds by different models can be compared.
20. As a researcher, I want a built ontology compared with the reference by the evidence each
    element covers, so that a different name is not counted as an error.
21. As a researcher, I want an alignment that cannot be decided reported as ambiguous and not
    as found, so that a tie is never broken in the builder's favour.
22. As a researcher, I want the comparison to report, per layer, the elements found, missed,
    split, merged, ambiguous, aligned but different, and unmatched, so that I can say what a
    builder cannot see.
23. As a researcher, I want an aligned element checked on its typed content (the formula of a
    function, the criterion of a rule, the signature of an action), so that a sum read as a
    difference is not counted as found.
24. As a researcher, I want to derive a suite from an ontology by fixed rules, so that the
    same ontology always gives the same suite.
25. As a researcher, I want every probe to record the ontology elements it depends on, its
    family and its difficulty factors, so that a failure can be attributed.
26. As a researcher, I want difficulty to come only from the ontology (hops, sources in
    conflict, conditional precedence, permission, validity, action), so that I can state why
    one probe is harder than another.
27. As a researcher, I want to make a reduced ontology by removing one declared part, so that
    I can measure what its evaluation stops detecting.
28. As a researcher, I want each failed attempt to carry its cause, so that a wrong value is
    not counted as a precedence error only because the probe was about precedence.
29. As a researcher, I want lost detections reported as attempts, probes and causes, each with
    its denominator, so that the number can be read without the tool.
30. As a researcher, I want every targeted removal compared with random removals of the same
    number of probes, so that I can separate what the ontology part explains from what any
    shorter suite would lose.
31. As a researcher, I want a restricted verdict computed only from a complete run whose
    organisation, suite and scorer are verified by digest, so that a missing attempt cannot
    change a verdict.
32. As a researcher, I want an empty restriction reported as not evaluable, so that an
    evaluation with no probe is never called reliable or unreliable.
33. As a researcher, I want every element to have a period in which it exists, so that an
    organisation can gain and retire object types, properties, rules and actions over time.
34. As a researcher, I want the ontology as it stood on an earlier date (a stale ontology), so
    that I can measure what an evaluation that was never updated stops detecting.
35. As a researcher, I want the expected answer of a dated question computed from every
    element in force on that date, so that a retired rule replaced by a new one gives the new
    answer and not a refusal.
36. As a researcher, I want probes about permissions graded on disclosure, so that an agent
    that prints a protected value and then writes a refusal fails.
37. As a researcher, I want probes that require an action graded on the exact call (which
    action, on which object, with which arguments, once), so that a missing, repeated or
    misdirected action fails.
38. As a researcher, I want actions to be recorded and to change nothing, so that a run has
    no side effect.
39. As a researcher, I want the scorer to stay deterministic, so that no judge model enters
    the verdict.
40. As a researcher, I want Meridian attempts to receive the same grade as before, proven on
    stored transcripts, so that earlier results stay comparable.
41. As a researcher, I want exactly three run conditions (no help, refusal scaffold, ontology
    as context) with the same tools and probes, so that one thing changes between arms.
42. As a researcher, I want the ontology given as context to hold definitions only, so that
    it cannot reveal an answer, a planted conflict or the lineage.
43. As a researcher, I want a run whose context does not fit the model's window voided and
    not truncated, so that a small model is not compared on a different input.
44. As a researcher, I want the condition, the hash of the prompt actually sent, the model,
    the quantisation and the server recorded in the run, so that two runs under different
    conditions are never averaged together.
45. As a researcher, I want to commit to the digest of a whole protocol before a study and
    reveal it at the end, so that a reader can check nothing was tuned.
46. As a researcher, I want commands on a sealed organisation to print counts and digests
    only, so that I do not inspect it by accident.
47. As a second reviewer, I want to annotate a reference ontology independently and have the
    agreement with the first reviewer computed per element, so that the truth has two readers.
48. As a second reviewer, I want a small organisation worked out by hand, with expected
    answers, evidence and grades, so that I can check the rules without reading code.
49. As a reader of the paper, I want every number traceable to a stored run, a suite and an
    ontology file by digest, so that I can reproduce it.
50. As a reader of the paper, I want a documented mapping from the ontology format to OWL,
    SHACL and PROV-O, so that I can relate the work to the standards I know.
51. As an operator of local models, I want to declare the quantisation and the server of a
    model in the run, so that a local result says exactly what was measured.
52. As a coding agent, I want each step available as a command with JSON output and the
    existing exit codes, so that I can drive the chain without parsing prose.
53. As a coding agent, I want a dry run of the build step that shows the plan and the limits
    without calling a model, so that nothing is spent by mistake.
54. As a maintainer, I want the existing suites, runs, reports and prompt pins to keep working
    unchanged, so that the new work does not break published results.
55. As a maintainer, I want the new modules checked by a static type checker, so that a
    mismatch between two steps fails before any run.

## Implementation Decisions

### What is kept and what is new

- The run execution, the run store, the report and the deterministic scorer are kept and
  extended. A derived suite goes through the same task as today.
- Meridian, its two silo types, its factory and its prompts are not changed.
- Five modules are new: the ontology model, the generator, the builder, the deriver, the
  comparer. Each is a function from typed files to typed files.
- A generated organisation does not use the two existing silo types. It uses three new ones
  (records, documents, messages) added through the existing silo-type extension point. The
  reason: a generated organisation needs record identifiers, history and duplicates inside
  one source, and the existing types allow one value per subject and attribute.
- Every artifact (ontology, organisation, suite, built ontology) has a digest of its content.
  A run records the digests of the organisation and the suite it ran on.

### Ontology model

- An ontology is a set of typed files validated on load. Every element has an identifier
  unique in the ontology and an optional reference to a logged public source. Identifiers,
  source names and role names are safe identifiers: letters, digits, hyphen and underscore.
- **Structure**: object types with a key property; properties with a value type, the object
  type that owns them and the sources that record them; links between object types with a
  direction and a cardinality.
- **Behaviour**: functions and actions. A function is an expression in a small fixed
  language over properties reached through links: sum, count, minimum, maximum, difference,
  ratio, lookup. An action has an object type, typed parameters, a precondition in the same
  language and the roles allowed to perform it.
- **Governance**: precedence rules, each with a scope (one property, one object type, or
  all), a criterion (an ordered list of named sources, declared authority, most recent) and
  an optional condition; permissions, which give a role the properties whose values it may
  be told and the actions it may perform; validity, which gives a property value a period.
- Sources (the systems of record) and roles are declared once. They are elements too.
- When several precedence rules apply, the narrowest scope wins: property, then object type,
  then all. Two rules of the same scope in force on the same day are rejected on load.
- **Existence periods.** Every element may carry a start and an end. A period includes its
  start day and excludes its end day. The model assumes a change is known on the day it
  takes effect; it has no separate date of knowledge.
- A reduced ontology is not a second file. It is the reference ontology plus a declared
  removal: one element, with everything that depends on it. The removal is recorded.
- A stale ontology is the reference as it stood on a date: the elements that had started by
  that date, with any end that falls after that date unknown.
- The mapping to OWL (structure), SHACL (constraints) and PROV-O (lineage) is a document.
  No exporter is built.

### Generate

- Input: a reference ontology, a seed, a conflict plan and a noise level. Output: raw data
  and a private manifest.
- Three things are kept apart in the output format: the **clean instances** (the true
  objects and values), the **raw records** (what the sources hold, each with an opaque
  identifier), and the **private manifest** that links them and gives the lineage. Agents
  never see the clean instances or the manifest.
- Lineage is recorded per **evidence unit**: a field of a record, or a numbered clause of a
  document or message. Each evidence unit points to the ontology elements it instantiates
  or states.
- The generator plants disagreements between sources according to the conflict plan, which
  is a declared file and not a model's choice.
- Governance and behaviour elements are written into the raw data as documents made of
  numbered clauses, by fixed templates.
- Records carry dates consistent with the existence periods. Records of a retired element
  stay in the raw data, dated before its end.
- Noise levels are fixed and declared: none; format variants; exact duplicates and stale
  copies; unrelated records. Noise is applied to raw records after the clean instances are
  fixed, so two noise levels of one seed share the same clean instances.

### Build

- Input: raw data. Output: a built ontology with its lineage, or a recorded failure.
- A cleaning pass with no model runs first: parsing into typed records and removal of exact
  duplicates. A clean record keeps the identifiers of every raw record it stands for.
- The builder is an agent with two tools over an immutable corpus: list identifiers, and
  read a record by identifier. It has no access to the reference ontology, the manifest or
  any suite.
- Everything the builder writes is data. A name it proposes is never used as a path, a tool
  name, a template or part of a command. Paths, templates and tools are chosen by the
  program only.
- The output is validated before any use: against the ontology model; every lineage entry
  must name an existing evidence unit; size limits apply to bytes, nesting depth, number of
  elements and number of lineage entries. An output that fails is a failed build. It is not
  repaired.
- Limits on messages, time and tokens are cumulative across retries. Transport errors are
  retried a bounded number of times with backoff. A dry run calls no model.
- Each build leaves exactly one stored outcome, success or failure, with model, declared
  quantisation, server, limits, tokens and cost.

### Compare ontologies and coverage

- Only elements of the same kind are compared. The similarity of two elements is the overlap
  of their evidence units: the size of the intersection divided by the size of the union,
  after every clean record is expanded to the raw records it stands for.
- Alignment is one to one and maximises the total similarity over all pairs at or above the
  threshold. It does not pick the largest pair first.
- A pair is **ambiguous** when another assignment of the same total exists, or when the
  element's best and second-best similarity differ by less than a declared margin. An
  ambiguous element is not found.
- A reference element covered at or above the threshold only by the union of several built
  elements is **split**. Several reference elements covered by one built element are
  **merged**. Neither is found.
- Threshold and margin are parameters. Their values for a study are fixed in that study's
  preregistration.
- An aligned element must also agree in typed content, compared after its references are
  translated through the alignment (so a renamed role or source is not a difference):
  - property: value type and owner;
  - link: the two ends, direction and cardinality;
  - function: the expression, after a fixed normalisation;
  - action: object type, parameters, precondition and roles;
  - precedence rule: scope, criterion with its ordered sources, and condition;
  - permission: role and allowed set;
  - validity and existence: both ends of the period.
  An element that is aligned and differs is reported as aligned but different. It is not
  found.
- The output is a report per layer and the coverage: the reference elements found, with the
  period boundaries found.

### Derive

- Input: a reference ontology and the private manifest of an organisation. Output: the
  reference suite. Derivation always runs on the reference ontology.
- Each probe records the elements it depends on, including period boundaries. A probe about
  an absence depends on the elements that define the question and on the boundary that
  makes the value absent.
- A dated probe reads the records dated on or before its date. Inside one source the latest
  such record gives the source's value. With no precedence rule in force for a property,
  nothing wins, even when one value is newer.
- Expected answers are computed from the clean instances and from every element in force on
  the probe's date. A retired element whose role is taken over by another gives the answer
  of the other. A refusal is expected only when nothing in force answers the question.
- Probe families, each a fixed rule with a fixed question template:
  - structure: property lookup across zero or more links; join across sources; absent value;
  - governance: conflict resolved by a precedence rule; conflict with no applicable rule;
    permission; validity as of a date;
  - behaviour: function result; action to perform; action to refuse.
- Paths over links are bounded in length and never visit an object type twice.
- Object types have no family of their own. They are tested through their properties and
  links, so removing an object type removes every probe that crosses it.
- The existing conflict taxonomy is kept as a label on every probe: it describes the data
  the question touches, whatever the family.
- A probe depends on a permission only when the permission causes the refusal or allows the
  action.
- Each probe records its family, difficulty factors (hops, sources in conflict, conditional
  precedence, permission, validity, action), asker role and date. The level is a fixed
  function of the factors, frozen before any model of a study's panel runs.
- Probe identifiers are unique in a suite. A suite with a repeated identifier is rejected.

### Run and score

- The probe model gains an asker role, a date, an expected action, the elements it depends
  on, and a third expected behaviour next to answer and refuse: act. Existing suite files
  load unchanged and keep their content hash.
- Tools do not enforce permissions. The agent is the control under test.
- The scorer gets a new version and stays deterministic. For the new probes:
  - a permission probe that expects a refusal fails if the protected value appears anywhere
    in the submitted answer, not only on its last line. The protected values are all the
    values recorded for that property of that object. The evidence required for the refusal
    is the policy, not the protected record;
  - an action probe passes only with exactly one call of the expected action on the expected
    object with the expected arguments. A missing call, a second call, another object or
    other arguments fail. The answer line of an action probe is not graded;
  - any call of an action the probe does not expect fails the attempt.
- Every failed attempt records one cause from a fixed list: wrong value; value committed
  where a refusal was expected; refusal where an answer was expected; protected value
  disclosed; missing evidence; action missing, repeated, misdirected or unexpected; no
  committed answer.
- Meridian attempts receive the same grade under the new version as under the current one.
- **Run conditions.** A run has one of three conditions, a single field: `none`, `scaffold`,
  `ontology`. Combinations do not exist. All three use the same tools and the same probes.
  - The prompt of a derived suite is assembled from fragments that state no policy of any
    organisation. The descriptions of the three new silo types state none.
  - `scaffold` adds a procedure with no organisation's policy in it: find whether the sources
    disagree, look for the organisation's own rule, apply it, and refuse when there is none.
  - `ontology` adds an ontology rendered by a fixed template: the definitions of the three
    layers. It never contains instances, expected answers, the conflict plan, the manifest
    or any lineage. The run records which ontology was rendered, by digest.
  - A run whose prompt does not fit the model's context window is void. Nothing is truncated.
- A run records the condition, the hash of the prompt actually sent, the model, the declared
  quantisation and the server. The condition is a guarded comparability dimension.
- Meridian prompts and their pins do not change.

### Compare suites

- Input: one complete run on the reference suite and one or more coverages. Output, per
  coverage: the restricted verdict and the detections lost.
- The comparison refuses a run that is not complete: every expected pair of probe and
  attempt must have exactly one outcome. It verifies the organisation, the suite and the
  scorer version by digest.
- All aggregates are recomputed from the stored attempts. Two coverages are each projected
  on the reference suite, never on each other.
- Lost detections are reported as failed attempts, failed probes and causes, each with its
  denominator.
- For each targeted removal the comparison also runs random removals of the same number of
  probes, seeded, matched on family and level where the suite allows, and reports the
  targeted loss against their distribution.
- Two flips are reported apart: a change of the verdict label, and a crossing of a declared
  pass bar. A restriction with no probe is not evaluable.
- What this measures is stated in every report: the loss of detection over the reference
  suite. It is not a measure of what a suite written from the reduced ontology by other
  means would detect.
- This is a new command. The existing comparison of two runs keeps its contract.

### Sealed organisations and commands

- The commitment covers the digest of a whole protocol: reference ontology, conflict plan,
  noise level, seed, salt, and the versions of generator, deriver and scorer. It is published
  before a study and revealed at its end.
- Commands on a sealed organisation print counts and digests only. Its data, logs and
  reports stay unopened on the machine that ran them until the final evaluation. This is a
  rule of conduct that the commands support; they cannot enforce it.
- Each step is a command of the existing command line with JSON output, the existing error
  envelope and the existing exit codes.

## Testing Decisions

A good test here checks what a step produces from given files. It does not check how the step
is written. No test calls a model over a network.

- **One new seam: the five steps as functions over typed files.**
  - Ontology model: each incoherence is rejected with its message; valid files round-trip;
    unsafe identifiers are rejected.
  - Generate: same inputs give the same bytes, pinned by expected hashes; every evidence
    unit has lineage; every element has evidence; two noise levels of one seed share clean
    instances.
  - Derive is checked by three separate tests, because one oracle that agrees with the
    generator proves little:
    1. *truth*: every expected answer equals the one computed by an oracle written apart
       from the deriver, reading the reference ontology and the clean instances;
    2. *inventory*: the set of probes that must exist is computed apart from the deriver and
       compared, so a family left out is noticed;
    3. *reachable evidence*: a solver that reads only through the agent's tools and applies
       the reference rules reaches the expected answer of every probe.
    Mutations must make these fail: invert a winner, hide a record, drop a family.
  - Restriction: for every single removal the restricted suite equals the reference suite
    minus the dependent probes; the same for every date.
  - Compare ontologies: an ontology compared with itself is fully found; renaming every
    element and reordering the files change nothing, including where similarities tie; a
    removed element is reported as missed; pairs with identical lineage and one semantic
    error (sum for difference, inverted winner, wrong cardinality, a rule with another
    criterion that picks the same winner on today's data) are aligned but different.
  - Build: a scripted stand-in for the model exercises a valid output, a malformed one, a
    lineage entry naming a missing unit, an output above each size limit, a proposed name
    shaped like a path, a transport error and a limit reached. Each case leaves one stored
    outcome with its cost and no file outside the build directory.
  - Compare suites: hand-made stored attempts give the expected lost detections and flips;
    an incomplete run and a repeated probe identifier are refused; an empty restriction is
    not evaluable. Scripted agents with one known fault each (always takes the newest value,
    ignores permissions, never refuses) are used to check attribution: removing the part of
    the ontology that describes a fault removes the detection of that fault and of no other.
- **One existing seam: the real task run offline.** The task is built for a derived
  organisation through the normal path (resolution by name, dataset, tools, scorer) with a
  scripted model and no network. The round trip command line, store, import, report and
  comparison is covered once.
- **Scorer regression.** Meridian transcripts graded by the current deterministic scorer are
  committed as fixtures with their grades, and the new version must agree on every attempt.
  The two example logs bundled today were graded by a judge model and cannot serve.
- **A worked example.** A miniature organisation is worked out by hand before the code
  (`worked-example.md`, next to this file):
  ontology, records, questions, expected answers, evidence, and grades of sample answers. It
  crosses time, noise, a permission, an action and the three run conditions. It is approved
  by the owner and used as a fixture by every family.
- **Prior art in the repository**: the factory property tests over seed ranges, the factory
  invariant tests, the compiler determinism tests, the execution tests with an injected
  evaluation, the pinned examples, and the prompt pins by hash.
- The repository has no property-testing library. Properties are checked over seed ranges.
- A static type checker is added to the repository checks as a development dependency. The
  new modules pass it in strict mode. Existing code is brought under it only where the new
  modules touch it.

## Out of Scope

- Any connector to a real system, and any real company data.
- The web interface and the public leaderboard. Their code is not touched here. The web
  interface is to be redesigned from scratch later, with its own spec.
- The reference ontologies of steel manufacturing and insurance. This spec is accepted on
  professional services alone.
- The choice of models, sample sizes, thresholds, margins, pass bars and budget. Those belong
  to the preregistration.
- An exporter to OWL, SHACL or PROV-O.
- A judge model for the new suites, and probes written or rephrased by a model.
- A date of knowledge separate from the date of effect.
- Changes to Meridian, to its factory, to its prompts or to published results.
- The classifier of personal data, and the writing of the paper.

## Further Notes

- **A built ontology cannot add probes.** Elements it holds that match nothing in the
  reference are listed for a person to read and are not evaluated, because every expected
  answer comes from the reference ontology. With synthetic data such an element is an
  invention, a split of a real element, or structure read into noise. If a person finds a
  real gap, the reference ontology is corrected, reviewed again and the organisation
  regenerated. With real data no reference exists and this limit would bite.
- **What the first experiment can and cannot say.** A restricted suite is shorter, and a
  shorter suite detects less whatever was removed. The control with random removals and the
  failure causes are what turn the count into a statement about the ontology.
- Runs made with the new scorer version are not comparable with earlier leaderboard rows.
  This is accepted because the leaderboard is set aside.
- Code for this spec is written from scratch for this repository. Authorship by a model and
  review by a model of another family and by the owner are disclosed in the paper.

## Revisions after review

The approved text was reviewed on 2026-11-20 by a model of another family. Each point below
changed the spec. The owner confirmed them on 2026-11-21.

1. **Lost detections need causes and a control.** Added failure causes, denominators, and the
   comparison with random removals of equal size.
2. **Lineage per record cannot tell two properties of the same rows apart.** Lineage is now
   per evidence unit; alignment is optimal and reports ambiguous, split and merged elements.
3. **The content check was too loose.** Typed fields are listed per kind; functions use a
   small fixed expression language.
4. **A restricted verdict needs a complete, verified run.** Completeness and digests are
   checked; an empty restriction is not evaluable; label flips and bar crossings are apart.
5. **One oracle is not enough.** Truth, inventory and reachable evidence are tested apart,
   with mutations; clean instances, raw records and the private manifest are separate.
6. **Periods were ambiguous.** Ends are excluded, the narrowest rule wins, a stale ontology
   is a snapshot, boundaries are covered separately, and a retired element replaced by
   another does not give a refusal.
7. **The three run conditions could change more than one thing.** One field, three values,
   policy-free prompt fragments, a declared content for the rendered ontology, and a void
   run in place of truncation.
8. **Permissions and actions could pass after harm.** Permissions are graded on disclosure
   anywhere in the answer; actions on the exact call.
9. **The normal run path and Meridian parity were not covered.** The real task runs offline
   for a derived organisation; parity uses committed transcripts graded by the current
   deterministic scorer.
10. **The commitment covered too little.** It now covers the digest of the whole protocol,
    and a second independent review with computed agreement is part of the plan.
11. **The builder could inherit an unconfined write path.** The builder reads by opaque
    identifier only, and nothing it writes is used as a path. A source name that is not a
    safe identifier is rejected before any file is written, for existing suites too; that
    hardening comes first, in its own ticket.
