# 10: Restricted suite and the comparison of suites

**What to build:** A reduced ontology is declared as a removal, its coverage restricts the reference suite, and a new command reports, from one complete stored run, the restricted verdict and the detections lost, with a control.

**Blocked by:** 07 (Attempt contract: failure cause and the new scorer version)

**Status:** ready-for-agent

- [ ] For every single removal the restricted suite equals the reference suite minus the dependent probes.
- [ ] A run that lacks an attempt, or whose organisation, suite or scorer digest does not match, is refused.
- [ ] Lost detections are reported as attempts, probes and causes, each with its denominator.
- [ ] Random removals of the same size, seeded and matched on family and level where possible, are reported next to the targeted one.
- [ ] Label flips and crossings of a declared pass bar are reported apart; an empty restriction is not evaluable.
- [ ] Scripted agents with one known fault each confirm attribution: removing the part that describes a fault removes the detection of that fault and of no other.
- [ ] The existing comparison of two runs keeps its contract and its tests.
