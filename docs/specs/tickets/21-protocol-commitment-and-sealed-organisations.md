# 21: Protocol commitment and sealed organisations

**What to build:** A study commits to the digest of its whole protocol before it starts and reveals it at the end; commands on a sealed organisation print counts and digests only.

**Decisions.**
- The commitment is one digest over a canonical protocol document: digest of the reference ontology, digest of the conflict plan (or its absence), noise level, seed or digest of the clean instances, salt, and the versions of generator, deriver, scorer and level table. A random nonce keeps the committed digest from being guessed from public parts. Committing prints only the digest; the protocol document and the nonce stay private until the reveal.
- Verification takes the revealed protocol and the nonce and recomputes the digest; it also regenerates the organisation and checks that it is the one committed to.
- Sealing is a property of the organisation, recorded in its private files at generation and carried by the suite derived from it and by its runs. It is not an option the caller may forget on a later command.
- On a sealed organisation every command prints counts and digests only: no record, question, expected answer, model answer, identifier of a record, or name of an object. This is enforced at one choke point of the output, in text and in JSON, including errors. Its files are written with owner-only permissions.
- Unsealing is the reveal: an explicit command that needs the nonce.
- The Meridian holdout commitment is not touched; a test keeps it verifying.

**State on 2026-11-21.** Not implemented. The first attempt stopped on a finding: the web API serves a stored run (report and receipt, with probe ids, questions and model answers) and its event stream sends the stored error text, and neither path crosses the command line's output guard. The guard for sealed artifacts therefore belongs where a run is read from the store, so that the command line and the API both cross it. Next step: implement with the guard at that point, and have the API answer a sealed run with counts and digests only.

**Blocked by:** 06 (Derive lookup probes and run them through the normal path)

**Status:** ready-for-agent

- [ ] The commitment covers the reference ontology, the conflict plan, the noise level, the seed, the salt and the versions of generator, deriver and scorer.
- [ ] Changing any one of them makes verification fail.
- [ ] Generate, derive, run and report on a sealed organisation print no record, question or answer.
- [ ] The existing Meridian holdout commitment keeps verifying.
