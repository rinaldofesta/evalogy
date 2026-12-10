# 31: Controls that can be read without the tool

**What to build:** The two controls sample correctly, but 'informative' and the tail share can mislead.

**Blocked by:** 10 (Restricted suite and the comparison of suites)

**Status:** done (local commit, not published)

**Origin:** review of the first experiment's method, 2026-11-21.

- [x] 'informative' is reported per statistic and is false when the loss cannot vary across the possible exclusions.
- [x] When the number of possible exclusions is small enough to enumerate, the tail is exact; otherwise it is the Monte Carlo estimate (b+1)/(B+1), and the output says which.
- [x] The two controls use different random streams derived from the given seed.
- [x] Every output states that rows for different removals are not additive: one failed attempt can be lost by several removals; the overlap between removals is reported.
- [x] The hand-computable case [1,0,0] with one exclusion reports exactly one third.
