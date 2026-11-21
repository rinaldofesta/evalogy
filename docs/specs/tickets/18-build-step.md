# 18: Build step

**What to build:** A command hands the raw data of an organisation to a builder agent and stores one outcome: a validated built ontology with lineage, or a failure.

**Decisions.**
- The command takes the raw directory of an organisation, never the organisation directory: the clean instances and the private files are not reachable from what the builder is given.
- The builder reads through two tools, list and read by identifier, over the cleaned corpus held in memory. It ends by submitting the ontology files and the lineage as one structured value. Nothing the builder writes is used as a path, a tool name, a template or a part of a command.
- The submission is checked by the loader of built ontologies with its limits, and every lineage unit must exist in the corpus. A submission that fails is a failed build with its reason; it is not repaired.
- One outcome file per build directory, written once, for success and for failure. The built ontology files are written only on success, under fixed names.
- Model, limits, retries and operator declarations follow the run command. The stand-in for tests is a scripted model; no test calls a network.

**Blocked by:** 05 (Generate an organisation: clean instances, raw records, private manifest)

**Status:** ready-for-agent

- [ ] A cleaning pass with no model parses records and removes exact duplicates, keeping every raw identifier.
- [ ] The builder has two tools, list and read by identifier, over an immutable corpus, and no path to the reference ontology, the manifest or a suite.
- [ ] No name written by the builder is used as a path, tool name, template or command part.
- [ ] A scripted stand-in exercises: a valid output, a malformed one, a lineage entry naming a missing unit, an output above each size limit, a name shaped like a path, a transport error, a limit reached.
- [ ] Each case leaves exactly one stored outcome with model, declared quantisation, server, limits, tokens and cost, and no file outside the build directory.
- [ ] Limits are cumulative across retries; retries are bounded with backoff.
- [ ] The dry run prints the plan and the limits and calls no model.
