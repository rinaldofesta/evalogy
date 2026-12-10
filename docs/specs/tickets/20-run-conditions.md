# 20: Run conditions

**What to build:** A run takes exactly one of three conditions (none, scaffold, ontology) and records it.

**Decisions for this ticket.**
- The condition is an option of the run for derived suites: `none` (the default), `scaffold`, or `ontology`. The older scaffold option stays for hand-written suites and stays refused for derived ones; the new option is refused for hand-written suites.
- `scaffold` adds one fixed paragraph that states no organisation's policy: check whether the sources disagree; look for the organisation's own rule and apply it; with no rule, do not pick a side; check whether the person asking may be told the value or may perform the action.
- `ontology` adds an ontology rendered by a fixed template. The run is given the ontology directory to render: the reference one, or any other in the same format (a built one). The rendering holds definitions only.
- The operator declares the model's quantisation, server and context window with the run; they are recorded, not checked against the model. When a context window is declared, a prompt that a fixed, documented estimate puts above it blocks the run before it starts. An attempt that the model ends for length voids the run.
- The run records the condition, the digest of the rendered ontology and the hash of the prompt actually sent. Runs under different conditions are not comparable.

**Blocked by:** 07 (Attempt contract: failure cause and the new scorer version); 09 (Precedence rules and conflicts)

**Status:** done (local commit, not published)

- [x] The condition is a single field; a combination cannot be requested.
- [x] The three prompts are asserted on the text actually sent to the solver: same tools, same probes, no organisation's policy in the fragments.
- [x] The rendered ontology holds definitions only; a test fails if an instance, an expected answer, the conflict plan or a lineage entry appears in it.
- [x] The run records the condition, the digest of the rendered ontology, the hash of the prompt sent, the model, the declared quantisation and the server.
- [x] A prompt that does not fit the model's context window voids the run; nothing is truncated.
- [x] Runs under different conditions are refused by the comparability guard.
- [x] The Meridian prompt pins are unchanged.
