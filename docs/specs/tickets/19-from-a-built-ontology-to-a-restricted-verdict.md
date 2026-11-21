# 19: From a built ontology to a restricted verdict

**What to build:** The pieces of the second experiment run in one chain: build, compare with the reference, take the coverage, restrict the suite, report.

**Decisions.**
- The reduction takes a build directory in place of a list of elements to remove: it reads the build's outcome, compares the built ontology with the reference on the organisation, and removes every reference element and boundary that is not in the coverage. Threshold and margin are required there too.
- No intermediate coverage file is trusted: the comparison runs again from the stored build, so the report cannot name a coverage that the build does not give.
- A build whose outcome is not a success gives the empty coverage. Its report says the build is not evaluable and carries the outcome's status and model, so that a count over builds keeps it in the denominator.
- The report names by digest the reference ontology, the organisation, the built ontology, the suite and the run, and refuses inputs whose digests do not agree with one another.

**Blocked by:** 10 (Restricted suite and the comparison of suites); 17 (Compare ontologies: typed content); 18 (Build step)

**Status:** ready-for-agent

- [ ] A stored successful build yields a coverage and a restricted verdict from a stored run.
- [ ] A failed build is counted in the denominator of its model and yields the empty coverage, reported as not evaluable.
- [ ] The report names, by digest, the organisation, the built ontology, the suite and the run.
- [ ] The chain runs offline in a test with a scripted builder and scripted attempts.
