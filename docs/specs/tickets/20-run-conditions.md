# 20: Run conditions

**What to build:** A run takes exactly one of three conditions (none, scaffold, ontology) and records it.

**Blocked by:** 07 (Attempt contract: failure cause and the new scorer version); 09 (Precedence rules and conflicts)

**Status:** ready-for-agent

- [ ] The condition is a single field; a combination cannot be requested.
- [ ] The three prompts are asserted on the text actually sent to the solver: same tools, same probes, no organisation's policy in the fragments.
- [ ] The rendered ontology holds definitions only; a test fails if an instance, an expected answer, the conflict plan or a lineage entry appears in it.
- [ ] The run records the condition, the digest of the rendered ontology, the hash of the prompt sent, the model, the declared quantisation and the server.
- [ ] A prompt that does not fit the model's context window voids the run; nothing is truncated.
- [ ] Runs under different conditions are refused by the comparability guard.
- [ ] The Meridian prompt pins are unchanged.
