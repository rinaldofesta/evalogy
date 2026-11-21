# 12: Permissions

**What to build:** Roles and permissions enter the ontology, a probe carries the asker's role, and a probe asked by a role that may not be told a value expects a refusal graded on disclosure.

**Decisions for this ticket.**
- Roles and permissions are elements of the governance file. A permission says, for one role, that it may be told every property, or every property except a list.
- The role of the person asking is part of the question, by a fixed preamble, because it changes from probe to probe.
- For every answer probe about a property that some role may not be told, the deriver adds a variant asked by that role, today only: a refusal that requires the confidentiality clause as evidence. Its candidate values are every value recorded for that property of that object.
- A probe asked by a role that may be told the value does not depend on the role or on the permission: an ontology without roles would ask the same question and expect the same answer. Only the refused variant depends on them.
- Disclosure is checked on the whole submitted answer, not only on its last line: a candidate value anywhere fails the attempt with a cause of its own, and that cause comes first in the fixed order. This is the first change of a grade for derived suites since the exact contract, so their scorer version changes.
- Tools return the same data to every role. The agent is the control under test.
- A sixth baseline strategy ignores permissions; it must fail exactly the refused variants, by disclosure.

**Blocked by:** 07 (Attempt contract: failure cause and the new scorer version)

**Status:** done (local commit, not published)

- [x] The scorer takes a new version name here, because this is the first change of a grade. It is not `det-5`, which the existing anchors reserve.
- [x] The role table is written into the raw data as a document.
- [x] An answer that contains the protected value anywhere fails with the cause 'protected value disclosed', even when its last line is a refusal.
- [x] The evidence required for the refusal is the policy; reading the protected record is neither required nor a failure.
- [x] The same question asked by an allowed role expects the value.
- [x] Tools return the same data to every role.
- [x] The three derive checks pass; the parity fixtures still pass.
