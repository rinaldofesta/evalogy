# 11: Existence periods, validity and the stale ontology

**What to build:** Elements and property values carry periods, probes carry a date, and a stale ontology can be taken as of a date.

**Blocked by:** 09 (Precedence rules and conflicts); 10 (Restricted suite and the comparison of suites)

**Status:** ready-for-agent

- [ ] A period includes its start day and excludes its end day; this is tested on the boundary days.
- [ ] The expected answer of a dated probe comes from every element in force on that date; a rule replaced by another gives the other's answer, not a refusal.
- [ ] Records of a retired element stay in the raw data, dated before its end.
- [ ] A probe records the period boundaries it depends on; a stale ontology does not cover a boundary later than its date.
- [ ] For every date the restricted suite equals the reference suite minus the probes that depend on what the stale ontology lacks.
- [ ] The worked example's dated questions are produced with the same content, including the leftover record. The wording comes from the fixed template.
