# 42: Release 0.5.0 with the paper check in CI

**What to build:** The preprint can cite a release whose numbers CI keeps honest.

**Blocked by:** 35, 36, 37, 38, 39, 40, 41

**Status:** ready-for-agent

**Origin:** spec [`../2026-12-10-paper-check.md`](../2026-12-10-paper-check.md), 2026-12-10.

- [x] A required CI job installs locked dependencies, then runs fast mode with no network, no provider keys and an empty Evalogy home; its duration is measured on the runner and reported.
- [x] The release workflow requires full mode to pass on the tagged commit.
- [x] CHANGELOG has a 0.5.0 section; the version is 0.5.0 everywhere the version check reads it.
- [x] README shows the current version, the ontology commands, a "Reproducing the paper" section, and the measured duration of the test suite.
- [ ] Tag v0.5.0 is pushed; PyPI is not published (owner's decision).
- [ ] The release anchor (full commit, SHA-256 of the expected-value file) is reported to the owner for the paper.
