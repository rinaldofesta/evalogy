# 09: Precedence rules and conflicts

**What to build:** Precedence rules enter the ontology, the generator plants disagreements from a declared conflict plan and writes each rule as a document of numbered clauses, and the deriver produces resolved and unresolved conflict probes.

**Decisions for this ticket.**
- Governance lives in its own file of the ontology directory. A structure-only ontology has none.
- Two criteria are built here: an ordered list of named sources, and most recent. Declared authority needs a new attribute on a raw record and is left to a follow-up ticket.
- A property whose sources disagree is left out of the clean instance and given in the conflict plan with one value per source. A plan is read from a file, or drawn from the seed by a fixed, documented rule.
- With the most-recent criterion, the value shared by all sources on the latest date wins. Different values on that date require a refusal.
- A resolved conflict requires three pieces of evidence: the two fields and the clause that states the rule.
- Two parts. Part A: governance model, conflict plan, documents silo type, generation. Part B: the two probe families with their checks.

**Blocked by:** 06 (Derive lookup probes and run them through the normal path)

**Status:** done (local commits, not published). The declared-authority criterion is ticket 27.

- [x] The documents silo type registers through the existing extension point, serves documents by identifier, and its description states no policy.
- [x] The format says what a clean instance holds for a property whose sources disagree: the per-source values come from the conflict plan, and the true value is what the rules in force give. The Borea fixture, which today repeats the CRM value in every source, is corrected to the worked example.
- [x] The three criteria work: an ordered list of named sources, declared authority, most recent.
- [x] The narrowest scope wins; two rules of the same scope in force on the same day are rejected on load.
- [x] A conflict with no applicable rule expects a refusal.
- [x] Each probe records the sources in conflict and the rule it depends on; the conflict taxonomy label is set.
- [x] The prompt of a derived suite states no precedence policy, checked on the text actually sent.
- [x] The three derive checks and their mutations pass; the worked example's conflicts are produced with the same content: object, property, expected answer, evidence and dependencies. The wording comes from the fixed template.
