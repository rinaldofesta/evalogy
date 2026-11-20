# 19: From a built ontology to a restricted verdict

**What to build:** The pieces of the second experiment run in one chain: build, compare with the reference, take the coverage, restrict the suite, report.

**Blocked by:** 10 (Restricted suite and the comparison of suites); 17 (Compare ontologies: typed content); 18 (Build step)

**Status:** ready-for-agent

- [ ] A stored successful build yields a coverage and a restricted verdict from a stored run.
- [ ] A failed build is counted in the denominator of its model and yields the empty coverage, reported as not evaluable.
- [ ] The report names, by digest, the organisation, the built ontology, the suite and the run.
- [ ] The chain runs offline in a test with a scripted builder and scripted attempts.
