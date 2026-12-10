"""Count seed-zero baseline failures by the recorded commitment and limit."""

import collections
import sys
from pathlib import Path

from analyze import HERE, REFUSE, records


def main() -> None:
    wanted = sys.argv[2:]
    attempts = collections.defaultdict(list)
    for row in records(HERE / "attempts.jsonl"):
        if row["seed"] == 0 and row["condition"] == "baseline":
            attempts[row["run"]].append(row)
    for run in records(Path(sys.argv[1])):
        if run["id"] not in attempts or (wanted and not any(w in run["model"] for w in wanted)):
            continue
        counts: collections.Counter = collections.Counter()
        totals: collections.Counter = collections.Counter()
        for row in attempts[run["id"]]:
            conflict = row["conflict_type"]
            totals[conflict] += 1
            if row["passed"]:
                continue
            cause = row["failure_cause"]
            if cause == "no_committed_answer":
                kind = f"no answer, {row['limit']} limit" if row["limit"] else "no ANSWER line"
            elif cause == "refusal_where_answer_expected":
                kind = "refused"
            else:
                kind = "committed a value"
            counts[conflict, kind] += 1
        print(f"\n## {run['model']}  ({run['id']})")
        if not counts:
            print("- no failing attempt")
        for (conflict, kind), n in sorted(counts.items()):
            expected = "refuse" if conflict in REFUSE else "answer"
            print(f"- {conflict} / expected {expected}: {kind}: {n} of {totals[conflict]} attempts")


if __name__ == "__main__":
    main()
