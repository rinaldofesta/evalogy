# 32: Coverage inventory and strategy baselines

**What to build:** A loss of zero can mean the reference suite never covered the element, and a full score can be reached by a strategy that applies no rule. Before a model runs, the instrument reports what a suite covers and how fixed strategies score on it.

**Blocked by:** 28 (Derived probes: one truth, complete dependencies, reachable names)

**Status:** done (local commit, not published)

**Origin:** review of the first experiment's method, 2026-11-21.

- [x] Derivation reports, per ontology element, the objects eligible, the probes produced and the reason for each exclusion; reduction lists the elements that cannot be removed with the reason.
- [x] Derivation counts the probes that tell strategies apart: resolved conflicts whose winner is not the most recent record, resolved conflicts whose winner is not the first source read, refusals, and answers and refusals on the same property.
- [x] A command scores fixed strategies on a derived suite with no model: always the most recent value, never refuse, refuse every conflict, read everything and apply nothing. Their results are stored like a run.
- [x] A seeded organisation with governance contains, for each rule, at least one conflict whose winner is not the most recent record, or generation reports that it does not.
- [x] Opening a document does not by itself prove a rule was applied; the report says what the evidence axis does and does not show.
