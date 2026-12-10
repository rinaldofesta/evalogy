# 35: Class ablation command

**What to build:** A researcher removes whole element classes from an ontology and learns, for each strategy, how many detections the restricted suite loses and whether that loss exceeds chance. The instrument gains a `evalogy ontology` subcommand that takes an ontology, its derived suite and a strategy report from `ontology baselines`, with one or more fixed class names, and writes JSON.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

**Origin:** spec [`../2026-12-10-paper-check.md`](../2026-12-10-paper-check.md), 2026-12-10.

- [ ] Classes have fixed names: functions, rules, periods, actions, permissions, governance. Each removes its elements and what the existing removal rule cascades from them; periods removes boundary facts only; governance holds roles, permissions and precedence rules, not the documents source. An unknown name is refused with a non-zero exit.
- [ ] The command refuses an ontology whose digest differs from the suite's derivation, with a non-zero exit, as `ontology reduce` does.
- [ ] Per (class, strategy) cell the output gives m, probes kept, lost detections x, the strategy's failures K, the exact one-sided p = P(X ≥ x) under the hypergeometric distribution with the observed value included, and the BH-adjusted q computed once across all evaluable cells of the run.
- [ ] A class that removes no probe is NOT EVALUABLE; a strategy with no failure is excluded from the tests and listed as excluded.
- [ ] On the professional-services ontology with the seven strategies: m = 13, 6, 10, 22, 41 for functions, rules, periods, actions, permissions; governance with actions m = 51 and 248 kept; 36 evaluable cells; 23 with q < 0.05; rule_follower excluded.
- [ ] The instrument documentation defines the six classes and works one example by hand: rules × most_recent, N = 299, K = 47, m = 6, x = 4, p = 0.006399. A CLI test checks the command prints that p.
- [ ] `ontology reduce` and its Monte Carlo control are unchanged; their tests pass untouched.
- [ ] Tests go through the CLI only, on the professional-services ontology and on the worked example.
