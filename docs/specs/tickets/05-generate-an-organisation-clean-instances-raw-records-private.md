# 05: Generate an organisation: clean instances, raw records, private manifest

**What to build:** From a structure-only ontology and a seed, a command writes the clean instances, the raw records of each source with opaque identifiers, and the private manifest with lineage per evidence unit. One new silo type, records, serves the raw data by identifier. The documents type arrives with the first documents (ticket 09) and the messages type with ticket 15.

**Blocked by:** 01 (Source names are safe identifiers, checked before any write); 03 (Worked example: a miniature organisation by hand); 04 (Ontology model, artifact digests and the validate command)

**Status:** done (local commit, not published)

- [x] Same ontology and seed give the same bytes; expected hashes are pinned in the tests.
- [x] Every evidence unit has lineage and every element has at least one evidence unit.
- [x] The records silo type registers through the existing extension point; its description states no policy.
- [x] The agent's tools list identifiers and read by identifier; neither returns clean instances or the manifest.
- [x] Generation has two stages: clean instances (drawn from the seed, or given as a file), then raw records and manifest. Given the worked example's clean instances, the second stage produces its structured records one for one (same source, date and fields; identifiers are opaque), except the values later tickets plant: disagreements between sources, the retired field, and everything held in documents and messages. The test names each exception.
