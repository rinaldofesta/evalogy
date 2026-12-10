# 21: Protocol commitment and sealed organisations

**What to build:** A study commits to the digest of its whole protocol before it starts and reveals it at the end; commands on a sealed organisation print counts and digests only.

**Decisions.**
- The commitment is one digest over a canonical protocol document: digest of the reference ontology, digest of the conflict plan (or its absence), noise level, seed or digest of the clean instances, salt, and the versions of generator, deriver, scorer and level table. All published digests bind the plain SHA-256 digest to the random protocol nonce using HMAC-SHA-256. Committing prints only the digest; the protocol document and the nonce stay private until the reveal.
- Verification takes the revealed protocol and the nonce and recomputes the digest; it also regenerates the organisation and checks that it is the one committed to.
- Sealing is a property of the organisation, recorded in its private files at generation and carried by the suite derived from it and by its runs. It is not an option the caller may forget on a later command.
- On a sealed organisation every command prints counts and digests only: no record, question, expected answer, model answer, identifier of a record, or name of an object. This is enforced at one choke point of the output, in text and in JSON, including errors. Its files are written with owner-only permissions.
- Unsealing records a reveal by whoever holds the organisation and its private protocol. The owner can already read the private files. Sealing governs operator output on marked artifacts. Detached clean instances and conflict plans carry no marker. A stored run needs the marker in its state or receipt.
- The Meridian holdout commitment is not touched; a test keeps it verifying.

**Blocked by:** 06 (Derive lookup probes and run them through the normal path)

**Status:** done (verified in the worktree)

- [x] The commitment covers the reference ontology, the conflict plan, the noise level, the seed, the salt and the versions of generator, deriver and scorer.
- [x] Changing any one of them makes verification fail.
- [x] Generate, derive, run and report on a sealed organisation print no record, question or answer.
- [x] The existing Meridian holdout commitment keeps verifying.
