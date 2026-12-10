# 00: Static type checker in the repository checks

**What to build:** A static type checker runs with the other repository checks, locally and in CI. New modules are checked in strict mode; existing code is checked only where a new module imports it.

**Blocked by:** None (can start immediately)

**Status:** done (local commit `3c0734a`, not published)

- [x] The two common checkers are both run on the current code and the choice is stated with the counts each reports.
- [x] One command runs the checker and CI runs the same command.
- [x] A deliberately mistyped call in a strict module fails the check; the same call in existing, excluded code does not.
- [x] The checker is a development dependency only; the built wheel does not depend on it.
