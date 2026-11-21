# 15: Messages source and noise levels

**What to build:** A third silo type serves unstructured messages and meeting notes, and the generator takes a declared noise level.

**Decisions for this ticket.**
- A source of kind messages holds short messages made of numbered clauses. A property recorded in a messages source is written as one clause by a fixed template that names the object and states the value, dated like a record.
- A message is evidence like a record field. A property held only by a messages source yields a lookup; a property held by a records source and a messages source can disagree, through the conflict plan, and a precedence rule may name a messages source or pick the most recent.
- Noise is a declared level given to the generator, applied to raw data after the clean instances and the conflict plan are fixed, and drawn from the seed after everything else. The regeneration check at derivation regenerates the noise too.
- Level 1 writes values in other forms that the answer contract already accepts (a number with a unit word of its field, a thousands separator, other letter case). Level 2 adds exact copies of records under other identifiers, and stale copies: an older record of the same object in the same source with another value. Level 3 adds records about objects no question concerns.
- Reading an exact copy counts as reading the record it copies. A stale value is a competing value of the probe: committing it is a wrong value.
- Two parts. Part A: the messages source. Part B: the noise levels.

**Blocked by:** 06 (Derive lookup probes and run them through the normal path)

**Status:** done (local commits, not published)

- [x] The four levels are: none; format variants; exact duplicates and stale copies; unrelated records.
- [x] Two noise levels of one seed share the same clean instances, byte for byte.
- [x] At every level the reachable-evidence check passes for every probe.
- [x] A stale copy never becomes the winning evidence of a probe; a mutation that makes it so fails the check.
- [x] Messages carry numbered clauses and lineage like documents.
