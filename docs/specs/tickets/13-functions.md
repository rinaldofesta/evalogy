# 13: Functions

**What to build:** Functions enter the ontology as expressions in the fixed language, and the deriver produces probes whose expected value is computed.

**Decisions for this ticket.**
- Functions live in a behaviour file of the ontology directory, optional like governance.
- A function belongs to one object type and has one expression in the fixed language: sum, count, minimum or maximum of a property of the objects reached by links (in either direction), the difference or the ratio of two terms, or the lookup of a property. Nothing else, and no nesting beyond one aggregate inside a difference or a ratio.
- A function is computed only from values that are not in conflict and are in force on the probe's date. If any value it needs is in conflict, absent where a number is required, or retired, no function probe is derived for that object and the inventory says why.
- Functions are not written into the raw data as documents: a function is a question the organisation can ask, not a rule it publishes. The question states the computation in words by a fixed template.
- Evidence is every field the computation reads, including the link fields.

**Blocked by:** 08 (Structure families complete)

**Status:** implemented and verified in the local worktree

- [x] The language has sum, count, minimum, maximum, difference, ratio and lookup, and nothing else; an unknown operator is rejected on load.
- [x] Expressions have a normal form, and two equivalent spellings share it.
- [x] Expected values are computed by the separate oracle from clean instances.
- [x] The worked example's function question is produced with the same content: object, property, expected answer, evidence and dependencies. The wording comes from the fixed template.
