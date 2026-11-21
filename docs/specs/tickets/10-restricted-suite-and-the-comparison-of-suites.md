# 10: Restricted suite and the comparison of suites

**What to build:** A reduced ontology is declared as a removal, its coverage restricts the reference suite, and a new command reports, from one complete stored run, the restricted verdict and the detections lost, with a control.

**Decisions for this ticket.**
- A probe also depends on the sources its evidence lives in: the source of a looked-up field, every source in conflict, and the documents source of a rule's clause. An ontology that does not know a source cannot describe a conflict with it. The worked example's dependency table gains the sources.
- What a removal takes with it: an object type takes its properties, its links and the rules scoped to any of them; a property takes the rules scoped to it; a source takes the properties and links only it records and the rules that name it.
- The run is read from its stored log, one outcome per probe and attempt, not from the summary.
- The control is stratified by family: each random removal takes, from each family, as many probes as the targeted one. Levels do not exist yet (ticket 25). The number of draws and their seed are given on the command line; there is no hidden default.
- The command is `tessera ontology reduce`.

**Blocked by:** 07 (Attempt contract: failure cause); 09 (Precedence rules and conflicts)

**Status:** done (local commit, not published). The control is reported in two forms, by family and by size.

- [x] For every single removal the restricted suite equals the reference suite minus the dependent probes.
- [x] A run that lacks an attempt, or whose organisation, suite or scorer digest does not match, is refused.
- [x] Lost detections are reported as attempts, probes and causes, each with its denominator.
- [x] Random removals of the same size, seeded and matched on family and level where possible, are reported next to the targeted one.
- [x] Label flips and crossings of a declared pass bar are reported apart; an empty restriction is not evaluable.
- [x] Scripted agents with one known fault each confirm attribution: removing the part that describes a fault removes the detection of that fault and of no other.
- [x] The existing comparison of two runs keeps its contract and its tests.
