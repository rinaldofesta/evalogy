# 29: An exact answer contract for derived suites

**What to build:** The deterministic scorer reads a committed answer loosely: on a probe that expects 60 it passes 'not 60, use 30', '60 or 30', '-60 days' and '60.5 days', and on a refusal it passes 'cannot determine, so use <value>'. For derived suites the committed line is graded exactly, under a scorer version of its own; the scorer of hand-written suites does not change.

**Blocked by:** 28 (Derived probes: one truth, complete dependencies, reachable names)

**Status:** ready-for-agent (the owner confirmed the rule on 2026-11-21)

**Origin:** review of the first experiment's method, 2026-11-21.

- [ ] A refusal is the committed line 'cannot determine' and nothing else on it.
- [ ] A value passes when the committed line equals the expected value after a fixed normalisation by value type; a number may carry thousands separators, a currency symbol and words taken from the property's own name, and nothing else.
- [ ] A line that contains the expected value but is not exact fails with a cause of its own, so format and substance can be told apart in a report.
- [ ] The prompt of a derived suite states the contract in the same words the scorer applies.
- [ ] A table of committed answers graded by hand, including negations, alternatives, units and refusals followed by a value, is written before the code and passes.
- [ ] The scorer version of derived suites has its own name; Meridian parity fixtures still pass.
- [x] The owner confirms the rule before runs: it decides what counts as a right answer.
- [ ] An attempt with no committed answer line fails; there is no reading of the prose in its place.
