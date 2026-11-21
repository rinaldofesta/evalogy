# 28: Derived probes: one truth, complete dependencies, reachable names

**What to build:** A review of the first experiment's method reproduced cases where a derived probe is wrong, ambiguous or kept after a removal that undoes it. This ticket closes them.

**Blocked by:** 09 (Precedence rules and conflicts); 10 (Restricted suite and the comparison of suites)

**Status:** ready-for-agent

**Origin:** review of the first experiment's method, 2026-11-21.

- [ ] The rule that applies to a property in conflict is always a dependency of the probe, whether it names a winner or causes the refusal; a refusal caused by a rule requires the rule's clause as evidence.
- [ ] A named-sources rule scoped to one property names only sources that record that property; a rule that names another is rejected on load.
- [ ] The clause of a named-sources rule says, by its fixed template, to take the value of the first listed source that records one, in the listed order, and that a source not listed never decides; the clause of most-recent says that the latest record decides and that sources sharing the latest date with different values leave no winner. The documentation says the same.
- [ ] Two properties of one object type whose public field names would collide are rejected on load, so field, question and clause share one name.
- [ ] A naming property cannot be in a conflict plan. An object is asked about only when its naming value is unique among all instances of the organisation, whatever their type.
- [ ] A probe depends on the records source that links the name to the object when exactly one records source holds the naming value.
- [ ] Derivation refuses an organisation whose raw records and documents are not exactly what its clean instances, conflict plan and ontology generate.
- [ ] The prompt of a derived suite lists the organisation's sources with their kind, and the reachable-evidence check is given only what the agent is given: the prompt, the question and the tools.
- [ ] Record and document identifiers are salted per organisation, so they cannot be recomputed from visible keys; the salt is in the private subtree.
- [ ] Each case the review reproduced is a test that fails before the change.
