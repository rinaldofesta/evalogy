# 14: Actions

**What to build:** Actions enter the ontology, each becomes a tool that records its call and changes nothing, and the deriver produces probes for an action to perform and an action to refuse.

**Blocked by:** 07 (Attempt contract: failure cause and the new scorer version); 12 (Permissions)

**Status:** ready-for-agent

- [ ] An action probe passes only with exactly one call of the expected action on the expected object with the expected arguments.
- [ ] A missing call, a second call, another object, other arguments, and any action the probe does not expect each fail with their own cause.
- [ ] An action is refused when its precondition is false or the asker's role may not perform it.
- [ ] A run leaves no state behind an action call.
- [ ] The parity fixtures still pass; the worked example's two action questions are graded as annotated.
