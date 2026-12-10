# 27: Declared-authority criterion

**What to build:** The third criterion of a precedence rule in the spec: the source whose record declares itself binding wins, whatever its date. A raw record gains the attribute that carries the declaration, the conflict plan can set it, the rule clause has its fixed template, and the resolved-conflict family covers it.

**Blocked by:** 09 (Precedence rules and conflicts)

**Status:** done (local commit, not published)

- [x] A raw record can declare itself binding; records without the attribute keep their bytes.
- [x] Two binding records with different values have no winner: the expected behaviour is a refusal.
- [x] The three derive checks and their mutations pass for this criterion.
- [x] The existing `authority_wins` label is used for the resolved probes.
- [x] A text value equal to the refusal phrase 'cannot determine' is rejected when clean instances and conflict plans are validated: the answer contract could not tell it from a refusal.
