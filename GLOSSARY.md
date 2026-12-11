# Evalogy

An instrument that measures whether an evaluation of LLM agents on enterprise knowledge detects the errors that harm a person, and how that depends on the ontology the evaluation is derived from.

## Language

**Evaluation success**:
An evaluation succeeds when it detects the agent error that harms a person. It is a property of the evaluation, never of the agent's score.
_Avoid_: good eval, high score, eval quality

**Ontology as specification**:
The role in which the ontology is the source from which probes, conflict cases and expected answers are derived. Thresholds of a study belong to its preregistration.
_Avoid_: ontology grounding (that names the other role)

**Ontology as context**:
The role in which the ontology is handed to the agent at run time to help it answer.
_Avoid_: ontology as specification

**Structure**:
The layer of the ontology that says what exists: object types, their properties and the links between them.
_Avoid_: semantic layer (cited only as the industrial origin), schema, data model

**Behaviour**:
The layer of the ontology that says what can be done: actions and functions over the objects.
_Avoid_: kinetic layer (cited only as the industrial origin), operations

**Governance**:
The layer of the ontology that says what holds and for whom: precedence rules, permissions and validity in time.
_Avoid_: dynamic layer, policy layer, security layer

**Reference ontology**:
The hand-reviewed ontology of a synthetic organisation, from which its raw data is generated. It is the truth against which everything else is measured.
_Avoid_: gold ontology, ground truth schema

**Built ontology**:
The ontology an agent reconstructs from the raw data alone, with its lineage.
_Avoid_: extracted schema, generated ontology

**Reduced ontology**:
A reference ontology with one declared part removed on purpose, to measure what an evaluation derived from it stops detecting.
_Avoid_: ablated ontology, partial ontology

**Stale ontology**:
The reference ontology as it stood on an earlier date: the elements that had started by then, with any later end unknown.
_Avoid_: old version, outdated schema, ontology drift

**Existence period**:
The dates between which an element of the ontology exists in the organisation, start included and end excluded.
_Avoid_: version, lifecycle, validity (kept for the period in which a property value holds)

**Value history**:
The dated values one source recorded for one property of an object. A value holds from its recording day until the next value in that source or the end of the property's existence period.

**Coverage**:
The set of reference-ontology elements that a reduced, stale or built ontology holds. It decides which probes of the reference suite exist.
_Avoid_: recall, completeness score

**Evidence unit**:
The smallest piece of raw data that lineage points to: one field of a record, or one numbered clause of a document or message.
_Avoid_: record (too coarse), span, chunk

**Difficulty factor**:
A measurable feature of what a probe asks the agent to do, such as crossing links or using several sources.

**Level**:
The number of distinct difficulty factors that reach their counting threshold on a probe.

**Run condition**:
What an agent is given beyond the question and the tools: nothing, a refusal scaffold, or an ontology as context. A run has exactly one.
_Avoid_: arm (kept for a study's design), mode, setting

**Launch**:
The runs started together for one model on one organisation, one per run condition, with the same seed, number of attempts and suite. The effect of a condition is read inside a launch.
_Avoid_: experiment, batch, group

**Sealed organisation**:
A synthetic organisation reserved for the final evaluation of a study. Until the protocol is revealed, operator commands disclose counts and digests. The evaluated agents receive the data required by their tasks.
_Avoid_: holdout, test set

**Protocol commitment**:
The published digest of the private, replayable protocol that fixes a study organisation, its generation inputs and the versions of its measuring instrument before evaluation.

**Precedence rule**:
The part of the ontology that says which source wins when two sources disagree on a property. It decides whether the right answer to a conflict is a value or a refusal.
_Avoid_: tie-break, source priority, authority setting

**Reference model**:
A public, citable description of a sector (a process framework, a standard, published company reports) from which a sector's ontology is derived.
_Avoid_: benchmark (that word is kept for suites), template

**Lineage**:
The recorded path from an evidence unit of a raw record to the clean record and the ontology element built from it, so every element of the ontology can be traced to its source.
_Avoid_: provenance (kept for an agent's cited sources), audit trail

**Synthetic organisation**:
An invented organisation, plausible for its sector, with its ontology and its data, containing no real company data.
_Avoid_: fake company, demo tenant, Meridian (that is one instance)

**Sector**:
The kind of business a synthetic organisation represents (professional services, steel manufacturing, insurance). Each sector has at least one synthetic organisation.
_Avoid_: industry vertical, domain

**Saturated suite**:
A suite on which the best models all pass, so it no longer tells them apart.
_Avoid_: solved benchmark, easy suite

**Element class**:
A kind of ontology element taken as a whole, such as all precedence rules or all existence period boundaries, together with what cannot exist without it.
_Avoid_: element type, category

**Class ablation**:
Removing one **Element class** from the ontology and measuring which detections the restricted suite loses, for each agent or strategy.
_Avoid_: ablation study, knockout

**Paper check**:
A run, with no model and no network, that regenerates every offline number in a paper from the repository and compares each one with its **Expected value**.
_Avoid_: workbench, reproduction script, replication

**Expected value**:
A number, set or digest that a paper reports, recorded next to its source so a **Paper check** can confirm it.
_Avoid_: golden value, fixture value

**Release anchor**:
The commit and the digest of the **Expected value** list, printed in a paper so the paper binds to one state of the repository.
_Avoid_: artifact hash, paper digest
