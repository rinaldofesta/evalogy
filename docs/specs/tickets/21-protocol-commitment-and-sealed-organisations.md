# 21: Protocol commitment and sealed organisations

**What to build:** A study commits to the digest of its whole protocol before it starts and reveals it at the end; commands on a sealed organisation print counts and digests only.

**Blocked by:** 06 (Derive lookup probes and run them through the normal path)

**Status:** ready-for-agent

- [ ] The commitment covers the reference ontology, the conflict plan, the noise level, the seed, the salt and the versions of generator, deriver and scorer.
- [ ] Changing any one of them makes verification fail.
- [ ] Generate, derive, run and report on a sealed organisation print no record, question or answer.
- [ ] The existing Meridian holdout commitment keeps verifying.
