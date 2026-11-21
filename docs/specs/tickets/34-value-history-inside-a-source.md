# 34: Value history inside a source

**What to build:** The spec's validity of a property value in time. A source may hold several records of one object, of different dates, and the latest one read gives the source's value; a dated probe then reads the value that held on its date. The generator writes the history from a declared plan, and noise can add stale copies on top of it (ticket 15).

**Decisions.**
- The history is declared in the clean instances: a property value of an object in a source may carry earlier values, each with the date it was recorded. An organisation without a declared history generates exactly the bytes it generates today.
- Each dated value becomes one raw record of that source with its own identifier. A source's value on a day is that of its latest record on or before that day; a source with no record by that day records nothing then.
- Precedence, conflicts, absence and permissions are evaluated on the values each source holds on the probe's day. Today's probes read the latest values.
- The required evidence of a probe names the record that gives each source's value on its day. An earlier record of the same source is a distractor, and its value is a declared distractor value.
- A stale copy added by noise stays what it is: a copy with an older date and the same value rule as before. It never changes the truth, with or without a declared history.
- Seeded generation adds a history only where a stated rule says so, so that existing seeds keep their bytes unless the rule is switched on by an explicit option.

**Blocked by:** 11 (Existence periods, validity and the stale ontology)

**Status:** ready-for-agent

- [ ] Several records of one object in one source are generated from a declared history, and regeneration at derivation still matches byte for byte.
- [ ] A dated probe reads, in each source, the latest record on or before its date.
- [ ] The three derive checks and their mutations pass; the rule follower passes every probe.
