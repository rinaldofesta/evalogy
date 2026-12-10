# 41: Full mode

**What to build:** Before a release or a submission, the author runs the paper check in full mode and also verifies the software claims and that the manuscript prints what the check expects.

**Blocked by:** 36 (Paper check: model-free numbers)

**Status:** ready-for-agent

**Origin:** spec [`../2026-12-10-paper-check.md`](../2026-12-10-paper-check.md), 2026-12-10.

- [ ] Full mode runs fast mode plus the test suite, the type checker and the linter.
- [ ] The linter is pinned in the development dependency group and the lock at the version CI uses, so it runs offline.
- [ ] The exhaustive assignment test runs 4,000 random instances; the fixed case stays a separate test.
- [ ] Given a plain-text export of the manuscript, full mode confirms each expected printed form appears at each listed location; removing one printed number from the export gives a DIFF at that location.
