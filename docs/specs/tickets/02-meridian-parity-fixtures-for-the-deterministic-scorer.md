# 02: Meridian parity fixtures for the deterministic scorer

**What to build:** Meridian attempts graded by the current deterministic scorer are committed as small fixtures with their grades, and a test replays them. Any later scorer version must agree on every attempt.

**Blocked by:** None (can start immediately)

**Status:** done (local commit `1e3b257`, not published)

- [x] Fixtures hold the messages, the completion, the probe and the grade of each attempt, and nothing else from the original logs.
- [x] They cover every conflict type, both expected behaviours, passes and failures, and an attempt ended by a limit.
- [x] The replay test passes on the current scorer.
- [x] No key, account name or machine path appears in a fixture; the credential scan helper passes on them.
