# Tickets: suites derived from an ontology

Spec: [`../2026-11-20-ontology-derived-suites.md`](../2026-11-20-ontology-derived-suites.md). One file per ticket, numbered in dependency order.

| N | Ticket | Blocked by | Status |
|---|---|---|---|
| 00 | [Static type checker in the repository checks](00-static-type-checker-in-the-repository-checks.md) | none | done |
| 01 | [Source names are safe identifiers, checked before any write](01-source-names-are-safe-identifiers-checked-before-any-write.md) | none | done |
| 02 | [Meridian parity fixtures for the deterministic scorer](02-meridian-parity-fixtures-for-the-deterministic-scorer.md) | none | done |
| 03 | [Worked example: a miniature organisation by hand](03-worked-example-a-miniature-organisation-by-hand.md) | none | done |
| 04 | [Ontology model, artifact digests and the validate command](04-ontology-model-artifact-digests-and-the-validate-command.md) | 00 | done |
| 05 | [Generate an organisation: clean instances, raw records, private manifest](05-generate-an-organisation-clean-instances-raw-records-private.md) | 01, 03, 04 | done |
| 06 | [Derive lookup probes and run them through the normal path](06-derive-lookup-probes-and-run-them-through-the-normal-path.md) | 05 | done |
| 07 | [Attempt contract: failure cause](07-attempt-contract-failure-cause.md) | 02, 06 | done |
| 08 | [Structure families complete](08-structure-families-complete.md) | 06 | done |
| 09 | [Precedence rules and conflicts](09-precedence-rules-and-conflicts.md) | 06 | done |
| 10 | [Restricted suite and the comparison of suites](10-restricted-suite-and-the-comparison-of-suites.md) | 07 | done |
| 11 | [Existence periods, validity and the stale ontology](11-existence-periods-validity-and-the-stale-ontology.md) | 09, 10 | done |
| 12 | [Permissions](12-permissions.md) | 07 | done |
| 13 | [Functions](13-functions.md) | 08 | done |
| 14 | [Actions](14-actions.md) | 07, 12 | done |
| 15 | [Messages source and noise levels](15-messages-source-and-noise-levels.md) | 06 | done |
| 16 | [Compare ontologies: alignment by evidence](16-compare-ontologies-alignment-by-evidence.md) | 05 | done |
| 17 | [Compare ontologies: typed content](17-compare-ontologies-typed-content.md) | 16, 09, 11, 12, 13, 14 | done |
| 18 | [Build step](18-build-step.md) | 05 | done |
| 19 | [From a built ontology to a restricted verdict](19-from-a-built-ontology-to-a-restricted-verdict.md) | 10, 17, 18 | done |
| 20 | [Run conditions](20-run-conditions.md) | 07, 09 | done |
| 21 | [Protocol commitment and sealed organisations](21-protocol-commitment-and-sealed-organisations.md) | 06 | done |
| 22 | [Reference ontology of professional services](22-reference-ontology-of-professional-services.md) | 08, 09, 11, 12, 13, 14, 15 | needs-owner |
| 23 | [Second independent review and agreement](23-second-independent-review-and-agreement.md) | 22 | needs-owner |
| 24 | [Mapping to OWL, SHACL and PROV-O](24-mapping-to-owl-shacl-and-prov-o.md) | 11, 14 | done |
| 25 | [Level function](25-level-function.md) | 08, 09, 11, 12, 14 | done |
| 26 | [Pilot and freeze](26-pilot-and-freeze.md) | 20, 21, 23, 25 | needs-owner |
| 27 | [Declared-authority criterion](27-declared-authority-criterion.md) | 09 | done |
| 28 | [Derived probes: one truth, complete dependencies, reachable names](28-derived-probes-one-truth-complete-dependencies-reachable-nam.md) | 09, 10 | done |
| 29 | [An exact answer contract for derived suites](29-an-exact-answer-contract-for-derived-suites.md) | 28 | done |
| 30 | [The reduction command verifies each attempt](30-the-reduction-command-verifies-each-attempt.md) | 10 | done |
| 31 | [Controls that can be read without the tool](31-controls-that-can-be-read-without-the-tool.md) | 10 | done |
| 32 | [Coverage inventory and strategy baselines](32-coverage-inventory-and-strategy-baselines.md) | 28 | done |
| 33 | [Seeded organisations leave some values absent](33-seeded-organisations-leave-some-values-absent.md) | 08 | done |
| 34 | [Value history inside a source](34-value-history-inside-a-source.md) | 11 | done |

## Paper check

Spec: [`../2026-12-10-paper-check.md`](../2026-12-10-paper-check.md). Stage 1 is 35–42, before the preprint of 14 December 2026; stage 2 is 43–44.

| N | Ticket | Blocked by | Status |
|---|---|---|---|
| 35 | [Class ablation command](35-class-ablation-command.md) | none | done |
| 36 | [Paper check: model-free numbers](36-paper-check-model-free-numbers.md) | none | done |
| 37 | [Class ablation in the paper check](37-class-ablation-in-the-paper-check.md) | 35, 36 | done |
| 38 | [Worked example in the paper check](38-worked-example-in-the-paper-check.md) | 36 | ready-for-agent |
| 39 | [Sealing round trip in the paper check](39-sealing-round-trip-in-the-paper-check.md) | 36 | done |
| 38 | [Worked example in the paper check](38-worked-example-in-the-paper-check.md) | 36 | done |
| 39 | [Sealing round trip in the paper check](39-sealing-round-trip-in-the-paper-check.md) | 36 | ready-for-agent |
| 40 | [Meridian attempt table](40-meridian-attempt-table.md) | 36 | done |
| 41 | [Full mode](41-full-mode.md) | 36 | ready-for-agent |
| 40 | [Meridian attempt table](40-meridian-attempt-table.md) | 36 | ready-for-agent |
| 41 | [Full mode](41-full-mode.md) | 36 | done |
| 42 | [Release 0.5.0 with the paper check in CI](42-release-0-5-0-with-the-paper-check-in-ci.md) | 35, 36, 37, 38, 39, 40, 41 | ready-for-agent |
| 43 | [Figures from the paper check](43-figures-from-the-paper-check.md) | 42 | ready-for-agent (stage 2) |
| 44 | [Class ablation on stored runs](44-class-ablation-on-stored-runs.md) | 35 | ready-for-agent (stage 2) |
