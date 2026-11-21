# 06: Derive lookup probes and run them through the normal path

**What to build:** From a generated organisation, a command derives the simplest family (property lookup with no link) and the suite runs through the normal path: resolved by name, built into the real task, stored, reported.

**How a derived suite is carried.** A derived suite is an ordinary suite file: its claims are the evidence units of the organisation's raw records (one claim per field, in the `records` silo type, with the name of the source it belongs to), and its probes refer to those claims. Compiling it writes `records/records.json` and the usual `manifest.json` of claim locators. The clean instances and private manifest stay in the generated organisation. Everything that already handles a suite (store, validation, run by name, report) handles a derived one.

**Two parts.** Part A: the suite file and the derivation with its three checks. Part B: the run through the normal path, the prompt, the digests in the run, the round trip.

**Blocked by:** 05 (Generate an organisation: clean instances, raw records, private manifest)

**Status:** ready-for-agent

- [ ] Same inputs give the same suite; probe identifiers are unique and a repeated one is rejected.
- [ ] Each probe records the elements it depends on and its family.
- [ ] A question names an object by a property whose value is unique among the instances of its type; the deriver never asks about a name two objects share.
- [ ] The records server reads `records/records.json` under the generated organisation's `raw/` directory or the compiler output directory. A test on the built task verifies that the tools can reach only the raw records.
- [ ] The three derive checks pass for this family: truth by a separate oracle, inventory, reachable evidence through the agent's tools.
- [ ] Mutations make them fail: an inverted value, a hidden record, a family left out.
- [ ] The real task is built offline with a scripted model: dataset, tools and scorer are exercised, with no network.
- [ ] The run records the digests of the organisation and the suite; the round trip command line, store, import and report is covered once.
- [ ] Existing suite files keep their content hash.
