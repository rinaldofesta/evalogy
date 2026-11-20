# 15: Messages source and noise levels

**What to build:** A third silo type serves unstructured messages and meeting notes, and the generator takes a declared noise level.

**Blocked by:** 06 (Derive lookup probes and run them through the normal path)

**Status:** ready-for-agent

- [ ] The four levels are: none; format variants; exact duplicates and stale copies; unrelated records.
- [ ] Two noise levels of one seed share the same clean instances, byte for byte.
- [ ] At every level the reachable-evidence check passes for every probe.
- [ ] A stale copy never becomes the winning evidence of a probe; a mutation that makes it so fails the check.
- [ ] Messages carry numbered clauses and lineage like documents.
