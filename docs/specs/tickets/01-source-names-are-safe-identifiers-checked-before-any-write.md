# 01: Source names are safe identifiers, checked before any write

**What to build:** A suite whose source name is not a safe identifier (letters, digits, hyphen, underscore) is rejected when it is loaded, and nothing is written. Today the check that a source is known happens after the organisation is written to disk.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] A regression test fails before the change and passes after it: a suite with a crafted source name leaves no file outside the output directory.
- [ ] The rejection is a structured authoring error on every path that loads a suite: command line, API, direct load.
- [ ] A source that no registered silo type provides is rejected before any file is written.
- [ ] Document search and document read apply the same containment rule; a link pointing outside the documents directory is not followed.
- [ ] Meridian, the toy organisation and the bundled example suites load unchanged.
