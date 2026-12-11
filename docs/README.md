# Evalogy documentation

Start with the field guide, then go as deep as the question needs.

| document | what it answers |
|---|---|
| [`reading-the-scorecard.md`](reading-the-scorecard.md) | How to read a report: pass^k against mean, the four conflict kinds, the three axes, the receipt, and the launch report of an organisation. |
| [`report.md`](report.md) | The technical report on the hand-written suites (`det-4`): method, limits, measured results. Organisations and derived suites are in `ontology-formats.md`. |
| [`leaderboard.md`](leaderboard.md) | The public table on meridian, rendered from [`leaderboard.rows.json`](leaderboard.rows.json). CI fails on drift. |
| [`scaffold.md`](scaffold.md) | The refusal-aware scaffold intervention (ADR-0009): design, paired McNemar, findings. |
| [`delegation.md`](delegation.md) | Reliability under delegation (ADR-0007): producer researches, consumer commits. |
| [`validation.md`](validation.md), [`validation-preregistration.md`](validation-preregistration.md) | The synthetic-to-real transfer question and the pre-registered study that will answer it. |
| [`roadmap.md`](roadmap.md) | What shipped, in order, with evidence, and what is next. |
| [`related-work.md`](related-work.md) | Where Evalogy sits among the MCP benchmarks. |
| [`ontology-formats.md`](ontology-formats.md) | How to write and validate an ontology, reproduce its digest and record lineage for a field or clause; the derived suite, the run conditions and the run protocol. |
| [`mapping-to-standards.md`](mapping-to-standards.md) | How the ontology format relates to OWL, SHACL and PROV-O, and what those standards do not express. |
| [`extending-silos.md`](extending-silos.md) | Adding a silo type from your own package through the entry-point group. |
| [`adr/`](adr/) | The project decisions, one per file. |
| [`specs/`](specs/) | Feature specs: suites derived from an ontology (ADR-0015), then the paper check. |
| [`../reproduce/README.md`](../reproduce/README.md) | The paper check: every offline number of the paper recomputed and compared, and the corrections it found. |
| [`../research/panel-2026-11/`](../research/panel-2026-11/) | The November model panel: ledger, public attempt table, analysis scripts and results. |
| [`panel-preregistration.md`](panel-preregistration.md) | The preregistered December panel on professional services, with its three amendments. |
| [`../research/panel-2026-12/`](../research/panel-2026-12/) | The December panel's run ids and results: the preregistered analysis and the post-hoc re-scoring. |
| [`evalogy-lesson.html`](evalogy-lesson.html) | The interactive lesson the app serves at `/learn`. |

The same material, shorter, is inside the CLI: `evalogy guide` lists six topics. Coding agents get the operating contract in [`../AGENTS.md`](../AGENTS.md) and the skills under [`../skills/`](../skills/).
