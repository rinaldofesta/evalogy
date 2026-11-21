# 25: Level function

**What to build:** The level of a probe is a fixed function of its recorded factors, and a suite reports its probes per family and level.

**Decisions.**
- The level is computed from the factors recorded on the probe at derivation and from nothing else. It is not stored on the probe: it is computed where it is reported, so a new table version re-levels a stored suite without deriving it again.
- The table is one declared data file with a version, shipped with the package. A factor the table does not know is an error, never level zero.
- The worked example is the reference: each of its questions keeps the level annotated there. Where the table cannot give that level from the recorded factors, the ticket stops and reports the question; it does not bend the table per question.
- Reports that break results down by family also break them down by level, and name the table version.

**Blocked by:** 08 (Structure families complete); 09 (Precedence rules and conflicts); 11 (Existence periods, validity and the stale ontology); 12 (Permissions); 14 (Actions)

**Status:** ready-for-agent

- [ ] The function reads factors only; it never reads a model's result.
- [ ] Its table is a declared file with a version.
- [ ] Every probe of the worked example gets the level annotated there.
