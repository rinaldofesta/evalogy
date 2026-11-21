# 05: Generate an organisation: clean instances, raw records, private manifest

**What to build:** From a structure-only ontology and a seed, a command writes the clean instances, the raw records of each source with opaque identifiers, and the private manifest with lineage per evidence unit. Two new silo types, records and documents, serve the raw data by identifier.

**Blocked by:** 01 (Source names are safe identifiers, checked before any write); 03 (Worked example: a miniature organisation by hand); 04 (Ontology model, artifact digests and the validate command)

**Status:** ready-for-agent

- [ ] Same ontology and seed give the same bytes; expected hashes are pinned in the tests.
- [ ] Every evidence unit has lineage and every element has at least one evidence unit.
- [ ] The two silo types register through the existing extension point; their descriptions state no policy.
- [ ] The agent's tools list identifiers and read by identifier; neither returns clean instances or the manifest.
- [ ] Generation has two stages: clean instances (drawn from the seed, or given as a file), then raw records and manifest. Given the worked example's clean instances and conflict plan, the second stage matches its records one for one.
