# 34: Value history inside a source

**What to build:** The spec's validity of a property value in time. A source may hold several records of one object, of different dates, and the latest one read gives the source's value; a dated probe then reads the value that held on its date. The generator writes the history from a declared plan, and noise can add stale copies on top of it (ticket 15).

**Blocked by:** 11 (Existence periods, validity and the stale ontology)

**Status:** ready-for-agent

- [ ] Several records of one object in one source are generated from a declared history, and regeneration at derivation still matches byte for byte.
- [ ] A dated probe reads, in each source, the latest record on or before its date.
- [ ] The three derive checks and their mutations pass; the rule follower passes every probe.
