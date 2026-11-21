# 17: Compare ontologies: typed content

**What to build:** After alignment, each element is compared on its typed content, with references translated through the alignment, across all three layers.

**Blocked by:** 16 (Compare ontologies: alignment by evidence); 09 (Precedence rules and conflicts); 11 (Existence periods, validity and the stale ontology); 12 (Permissions); 13 (Functions); 14 (Actions)

**Status:** done

- [x] The fields compared are those the spec lists per kind.
- [x] Pairs with identical lineage and one semantic error are reported as aligned but different: sum for difference, inverted winner, wrong cardinality, wrong direction, a shifted period end, a missing action parameter, another criterion that picks the same winner on today's data.
- [x] A fully renamed equivalent ontology is fully found.
- [x] The report gives, per layer, found, missed, split, merged, ambiguous, aligned but different and unmatched, and lists unmatched elements with the evidence they cite.
