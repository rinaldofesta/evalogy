# 36: Paper check: model-free numbers

**What to build:** A reader runs one command from a checkout and sees PASS or DIFF for every model-free number of the paper. This ticket builds the paper check end to end for the validation ontology and the strategies; later tickets add more items to the same mechanism.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

**Origin:** spec [`../2026-12-10-paper-check.md`](../2026-12-10-paper-check.md), 2026-12-10.

- [ ] One entry point under a top-level `reproduce/` directory, run with the locked environment; it is not part of the published package.
- [ ] An expected-value file records, per item, an identifier, the value (number, set or digest), the printed form in the paper, and every paper location that prints it.
- [ ] Integers, probe sets, digests and exact fractions must be equal. Decimals are rounded from the exact value with round-half-up to the printed precision, in one canonical form, and compared as strings. A printed inequality is also checked on the unrounded value.
- [ ] Statistics use the Python standard library only.
- [ ] It works in a temporary directory with its own Evalogy home and never writes to the checkout or the user's home.
- [ ] Exit 0 only when every item passes; otherwise a non-zero exit and the list of DIFFs.
- [ ] Items covered: Table VII counts; derived suite by family and level (Fig. 4); ceiling bounds (Table VIII); the seven strategies by family and level (Figs. 5 and 6); the Cochran–Armitage trend (z range and exact one-sided p); family sizing (n = 60, m = 10, m = 20).
- [ ] Tests run the check as a process: it passes on the repository; altering one expected value gives a DIFF on that item only; a printed form that rounding does not reproduce gives a DIFF; the trend's "p ≤ 1.1 × 10⁻¹²" gives a DIFF while the exact value is 1.149 × 10⁻¹²; the checkout and the Evalogy home are unchanged afterwards.
