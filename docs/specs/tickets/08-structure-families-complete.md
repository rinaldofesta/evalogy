# 08: Structure families complete

**What to build:** The deriver produces lookups across links, joins across sources and absent-value probes, each with its difficulty factors.

**Decisions for this ticket.**
- A lookup across links follows links from many to one only, so the answer is one value. The other direction gives several objects and belongs to functions (ticket 13).
- A join across sources is a property held by one records source that does not hold the object's name: the name is read in one source and the value in another, joined by the key.
- An absent value expects a refusal and requires, as evidence, the record of the object in the source that would hold the value. Without it an agent that refuses everything would pass without looking. The worked example listed no evidence for its absent-value question; this replaces it and waits for the owner's confirmation.
- A property held by several sources that agree still yields no probe: either source would be enough evidence, and the scorer has no way to say "any of".

**Blocked by:** 06 (Derive lookup probes and run them through the normal path)

**Status:** ready-for-agent

- [ ] Paths are bounded in length and never visit an object type twice; a cyclic ontology derives a finite suite.
- [ ] Every probe records its number of hops and the elements on its path.
- [ ] The three derive checks and their mutations pass for each family.
- [ ] The worked example's structure questions are produced with the same content: object, property, expected answer, evidence and dependencies. The wording comes from the fixed template.
