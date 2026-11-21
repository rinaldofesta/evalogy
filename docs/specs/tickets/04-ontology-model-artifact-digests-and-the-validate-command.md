# 04: Ontology model, artifact digests and the validate command

**What to build:** A structure-only ontology (object types, properties, links, sources, the public-source log) is written in files, loaded, given a content digest and validated by a command with JSON output. The record, date and lineage formats that later tickets share are fixed here.

**Blocked by:** 00 (Static type checker in the repository checks)

**Status:** done (local commit `927480d`, not published)

- [x] Each incoherence is rejected with its own message: a link to a missing object type, a property with an undeclared source, a repeated identifier, an unsafe identifier, a cited source missing from the log.
- [x] A valid ontology round-trips and its digest does not change with file order or whitespace.
- [x] The formats of a raw record, an evidence unit, a date and a lineage entry are documented and typed.
- [x] The command uses the existing error envelope and exit codes.
- [x] The module passes the type checker in strict mode.
