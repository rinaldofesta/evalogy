"""Classify the failing attempts of the seed-0 baseline runs by what the agent committed."""

import collections
import json
import re
import sys
from pathlib import Path

from inspect_ai.log import read_eval_log

ANSWER = re.compile(r"ANSWER:\s*(.+)", re.I)
RUNS = Path.home() / ".tessera" / "runs"


def passed(sample) -> bool:
    for score in (sample.scores or {}).values():
        value = score.value
        if isinstance(value, dict):
            value = value.get("reliability", value.get("pass", next(iter(value.values()))))
        return value in (1, 1.0, True, "C")
    return False


def kind_of(sample) -> tuple[str, str]:
    completion = (sample.output.completion if sample.output else "") or ""
    answers = ANSWER.findall(completion)
    limit = getattr(sample, "limit", None)
    if not answers:
        shown = completion[-90:].replace("\n", " ")
        if limit is not None:
            return f"no answer, {limit.type} limit", shown
        return "no ANSWER line", shown
    if "cannot determine" in answers[-1].lower():
        return "refused", answers[-1][:90]
    return "committed a value", answers[-1][:90]


def main() -> None:
    wanted = sys.argv[2:]
    for line in Path(sys.argv[1]).read_text().splitlines():
        if not line.strip():
            continue
        run = json.loads(line)
        if run["status"] != "completed" or run["seed"] != 0 or run["scaffold"] != "baseline":
            continue
        if wanted and not any(w in run["model"] for w in wanted):
            continue
        counts: collections.Counter = collections.Counter()
        totals: collections.Counter = collections.Counter()
        examples: dict = {}
        for sample in read_eval_log(str(RUNS / run["id"] / "log.eval")).samples:
            key = (sample.metadata["conflict_type"], sample.metadata["expected_behavior"])
            totals[key] += 1
            if passed(sample):
                continue
            kind, shown = kind_of(sample)
            counts[(key, kind)] += 1
            examples.setdefault((key, kind), (sample.id, shown))
        print(f"\n## {run['model']}  ({run['id']})")
        if not counts:
            print("- no failing attempt")
        for (key, kind), n in sorted(counts.items()):
            probe, shown = examples[(key, kind)]
            print(f"- {key[0]} / expected {key[1]}: {kind}: {n} of {totals[key]} attempts; "
                  f"e.g. {probe}: {shown!r}")


if __name__ == "__main__":
    main()
