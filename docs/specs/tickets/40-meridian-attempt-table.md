# 40: Meridian attempt table

**What to build:** Anyone can recompute the Meridian panel numbers, including the local model's 32% on unresolved conflicts, from data in the repository, without any model text.

**Blocked by:** 36 (Paper check: model-free numbers)

**Status:** ready-for-agent

**Origin:** spec [`../2026-12-10-paper-check.md`](../2026-12-10-paper-check.md), 2026-12-10.

- [ ] A committed script builds the table from the author's local run store, one row per attempt keyed by (run, probe, attempt): model, condition, seed, probe, conflict type, attempt index, passed, failure cause under scorer `det-4`, whether a limit was hit, the committed side where classified, and the SHA-256 of the original log.
- [ ] The table holds all 4,092 attempts of the 62 ledger runs, each exactly once; the 13 voided runs go to a separate, marked file.
- [ ] No prompt, record text or model output is in either file.
- [ ] The panel's analysis, failure classification and side-counting scripts read the table; the side-counting script imports the renamed package; all three run on a machine without the run store.
- [ ] The data licence covers the research data under CC-BY-4.0; the scripts there stay under the code licence.
- [ ] The paper check verifies Fig. 3 and Section 9 from the table: pass^3 per arm, Clopper–Pearson intervals, the ceiling bounds, the 136 Fisher tests with BH (21 significant, none among the top nine, smallest raw p), the distinguishability thresholds, the local model's paired intervals and its 32%.
- [ ] A table with a duplicated or missing attempt makes the check fail.
