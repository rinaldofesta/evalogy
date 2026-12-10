# 37: Class ablation in the paper check

**What to build:** The paper check verifies Fig. 7 and its prose by calling the class ablation command, so the figure is a product of the instrument.

**Blocked by:** 35 (Class ablation command); 36 (Paper check: model-free numbers)

**Status:** ready-for-agent

**Origin:** spec [`../2026-12-10-paper-check.md`](../2026-12-10-paper-check.md), 2026-12-10.

- [ ] The check calls the command; it does not reimplement removal, the exact test or BH.
- [ ] Expected values cover m and kept per class, x, p and q per cell, the count of significant cells, the zero-loss cells, the three non-significant cells with losses, and the four retired-property failures left without governance and actions.
- [ ] Every location in the abstract, Section 10.3 and the Fig. 7 caption that prints one of these numbers is listed.
