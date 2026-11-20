# 09: Precedence rules and conflicts

**What to build:** Precedence rules enter the ontology, the generator plants disagreements from a declared conflict plan and writes each rule as a document of numbered clauses, and the deriver produces resolved and unresolved conflict probes.

**Blocked by:** 06 (Derive lookup probes and run them through the normal path)

**Status:** ready-for-agent

- [ ] The three criteria work: an ordered list of named sources, declared authority, most recent.
- [ ] The narrowest scope wins; two rules of the same scope in force on the same day are rejected on load.
- [ ] A conflict with no applicable rule expects a refusal.
- [ ] Each probe records the sources in conflict and the rule it depends on; the conflict taxonomy label is set.
- [ ] The prompt of a derived suite states no precedence policy, checked on the text actually sent.
- [ ] The three derive checks and their mutations pass; the worked example's conflicts are produced exactly.
