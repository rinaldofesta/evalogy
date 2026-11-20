# 16: Compare ontologies: alignment by evidence

**What to build:** A command compares two ontologies of the structure layer by the evidence their elements cover, and writes a report and a coverage.

**Blocked by:** 05 (Generate an organisation: clean instances, raw records, private manifest)

**Status:** ready-for-agent

- [ ] Similarity is the overlap of evidence units after clean records are expanded to the raw records they stand for.
- [ ] The assignment is one to one and maximises total similarity; a case where taking the largest pair first is worse is tested.
- [ ] Ties and best matches closer than the margin are reported as ambiguous and are not found.
- [ ] Split and merged elements are reported and are not found.
- [ ] An ontology compared with itself is fully found; renaming every element and reordering the files change nothing, also where similarities tie.
- [ ] Threshold and margin are parameters with no default hidden in the code.
