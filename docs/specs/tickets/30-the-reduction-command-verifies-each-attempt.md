# 30: The reduction command verifies each attempt

**What to build:** A stored run can today be complete by identifier and attempt and still hold an invalidated attempt, an attempt of another question, or a score whose fields disagree. The reduction command verifies every attempt against the suite and grades it again from its transcript.

**Blocked by:** 10 (Restricted suite and the comparison of suites)

**Status:** done (local commit, not published)

**Origin:** review of the first experiment's method, 2026-11-21.

- [x] Each sample's question and probe metadata equal the suite's for that identifier.
- [x] An invalidated sample is refused.
- [x] Each attempt is graded again from its stored transcript by the scorer the receipt names, and the result must equal the stored grade; a difference is refused with the probe and attempt.
- [x] A receipt with no log digest is refused.
- [x] A suite written by an older deriver version is refused with a message that says to derive it again, so every reduction uses the current dependencies.
- [x] Each case the review reproduced is a test that fails before the change.
