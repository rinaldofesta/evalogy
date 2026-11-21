# 16: Compare ontologies: alignment by evidence

**What to build:** A command compares two ontologies of the structure layer by the evidence their elements cover, and writes a report and a coverage.

**Decisions for tickets 16 and 17, built together.**
- A built ontology is a directory in the ontology format plus a lineage file: for each element, the evidence units it was built from. It holds no clean instance and no reference identifier.
- Elements are compared within their kind. Similarity is the overlap of evidence (intersection over union), after an exact copy's units are mapped to the units they copy.
- The assignment maximises total similarity over pairs at or above the threshold, by an exact method, with no library added. An element is ambiguous when another optimal assignment gives it another partner, or when its best and second-best similarities differ by less than the margin.
- Every kind of element has evidence in the raw data or a stated rule for comparison by content alone. Functions are not written in the raw data: a function is found when a built function has the same normal form once its references are translated through the alignment.
- A period boundary is found when its element is found and the built element states the same date.
- Threshold and margin are required options of the command. There is no default.
- The output is a report per layer and a coverage file that the reduction can take.

**Blocked by:** 05 (Generate an organisation: clean instances, raw records, private manifest)

**Status:** ready-for-agent

- [ ] Similarity is the overlap of evidence units after clean records are expanded to the raw records they stand for.
- [ ] The assignment is one to one and maximises total similarity; a case where taking the largest pair first is worse is tested.
- [ ] Ties and best matches closer than the margin are reported as ambiguous and are not found.
- [ ] Split and merged elements are reported and are not found.
- [ ] An ontology compared with itself is fully found; renaming every element and reordering the files change nothing, also where similarities tie.
- [ ] Threshold and margin are parameters with no default hidden in the code.
