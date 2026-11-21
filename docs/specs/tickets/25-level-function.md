# 25: Level function

**What to build:** The level of a probe is a fixed function of its recorded factors, and a suite reports its probes per family and level.

**Decisions.**
- The level is computed from the factors recorded on the probe at derivation and from nothing else. It is not stored on the probe: it is computed where it is reported, so a new table version re-levels a stored suite without deriving it again.
- The table is one declared data file with a version, shipped with the package. A factor the table does not know is an error, never level zero.
- The worked example annotates factors, not levels, so the third acceptance criterion is read as: every question of the worked example gets a level from the table, pinned in a test. The level is the number of ontology mechanisms a probe combines: one for each recorded factor at or above the value from which the table says it counts (links crossed, more than one source, a permission, a retired property, an action, more than one operand). A plain lookup is level 0. No weights.
- The table is a proposal until the owner confirms it; it is frozen in the preregistration, before any model of a study's panel runs. Two factors of the spec are not recorded today (a dated question, a rule that depends on a period): they are listed as open and the deriver is not changed here.
- Reports that break results down by family also break them down by level, and name the table version.

**Blocked by:** 08 (Structure families complete); 09 (Precedence rules and conflicts); 11 (Existence periods, validity and the stale ontology); 12 (Permissions); 14 (Actions)

**Status:** done

- [x] The function computes the level from the probe's recorded difficulty factors alone.
- [x] Its table is a declared file with a version.
- [x] A test pins the level computed for every question of the worked example.
