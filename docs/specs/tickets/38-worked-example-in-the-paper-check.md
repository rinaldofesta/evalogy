# 38: Worked example in the paper check

**What to build:** A reader reruns the worked example and the ontology comparison of the paper from files in the repository, without the test helpers.

**Blocked by:** 36 (Paper check: model-free numbers)

**Status:** ready-for-agent

**Origin:** spec [`../2026-12-10-paper-check.md`](../2026-12-10-paper-check.md), 2026-12-10.

- [ ] The two comparison builds (all elements renamed and reordered; one precedence rule's criterion changed to most_recent) are committed as ready directories with the script that generates them; the check regenerates them and requires identical contents.
- [ ] The check runs the ontology comparison on both builds: 32 of 32 found, and 30 of 32 with the rule and its start boundary aligned but different.
- [ ] Table VI is checked by restricting the derived suite with each reduced coverage and comparing the kept probe IDs; 34 of 35 kept for the changed rule.
- [ ] Expected values cover the 35 probes, their families and levels (6, 24, 5) and the answers and levels of Table V as the generated fixture gives them.
