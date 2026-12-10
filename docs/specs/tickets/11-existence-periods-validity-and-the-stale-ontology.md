# 11: Existence periods, validity and the stale ontology

**What to build:** Elements and property values carry periods, probes carry a date, and a stale ontology can be taken as of a date.

**Decisions for this ticket.**
- An organisation has a declared today. The prompt of a derived suite states it, and a probe with no date is asked today.
- An element may carry a start and an end; a period includes its first day and excludes its last. Two rules of one scope may coexist when their periods do not overlap.
- A rule that starts after the organisation's first day is written in a document dated its start, by a fixed template that says from when it applies and which rule it replaces. A retired property is announced by a clause dated its end. Records dated before the end keep the field: they are the leftovers.
- A dated probe reads the records dated on or before its date and the elements in force on that date.
- Dates of dated probes are fixed by rule: for each change that affects a property (a rule starting or ending, the property ending), the day before the change and the day of the change.
- A period boundary is a coverable fact of its own. A stale ontology as of a date holds the elements started by then and only the ends that had happened by then.
- For a retired property the candidate values of the refusal are the leftover values, so a committed leftover is counted as a value where a refusal was expected.
- The validity of a single value over time (several records of one object in one source) is not built here: it needs record history in the generator and is ticket 34.
- Two parts. Part A: periods in the model, today, generation of dated documents and leftovers. Part B: dated probes, the retired-property family, strategies, inventory, the stale ontology in the reduction.

**Blocked by:** 09 (Precedence rules and conflicts); 10 (Restricted suite and the comparison of suites)

**Status:** done (local commits, not published). The validity of one value in time is ticket 34.

- [x] A period includes its start day and excludes its end day; this is tested on the boundary days.
- [x] The expected answer of a dated probe comes from every element in force on that date; a rule replaced by another gives the other's answer, not a refusal.
- [x] Records of a retired element stay in the raw data, dated before its end.
- [x] A probe records the period boundaries it depends on; a stale ontology does not cover a boundary later than its date.
- [x] For every date the restricted suite equals the reference suite minus the probes that depend on what the stale ontology lacks.
- [x] The worked example's dated questions are produced with the same content, including the leftover record. The wording comes from the fixed template.
