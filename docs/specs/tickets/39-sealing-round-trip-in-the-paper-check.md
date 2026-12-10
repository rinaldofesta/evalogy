# 39: Sealing round trip in the paper check

**What to build:** The paper's sealing claim is exercised, not only described.

**Blocked by:** 36 (Paper check: model-free numbers)

**Status:** done

**Origin:** spec [`../2026-12-10-paper-check.md`](../2026-12-10-paper-check.md), 2026-12-10.

- [x] The check runs commit, sealed generation, commitment verification and unsealing on the validation ontology, in its temporary home, and requires each to succeed.
- [x] It then alters one byte of a raw record and requires the verification to exit 3.
- [x] No fixed digest is compared, because the nonce is random.
