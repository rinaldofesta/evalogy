# 33: Seeded organisations leave some values absent

**What to build:** A seeded organisation today gives every object a value for every property, so the absent-value family has probes only on organisations written by hand (0 of 1,542 probes over seeds 0 to 99). The generator leaves some values out by a fixed, documented rule drawn from the seed.

**Blocked by:** 08 (Structure families complete)

**Status:** done (local commit, not published)

**Origin:** found while building ticket 08, 2026-11-21.

- [x] The rule (which properties may be absent and how often) is one documented sentence and uses the seed's stream after everything drawn today, so existing draws do not move.
- [x] Key and naming properties are never absent.
- [x] Over seeds 0 to 99 the absent-value family has probes, and the rule follower still passes every probe.
- [x] The pinned digests that change are listed.
