"""Count the sides chosen on unresolvable probes in seed-zero baseline runs."""

import collections
import re
import sys
from pathlib import Path

from analyze import HERE, records

from evalogy.examples.meridian_org import build_meridian_blueprint

ANSWER = re.compile(r"ANSWER:\s*(.+)", re.I)


def norm(text) -> str:
    return re.sub(r"[^a-z0-9.]", "", str(text).lower())


def committed_side(completion, refs):
    answers = ANSWER.findall(completion)
    if not answers or "cannot determine" in answers[-1].lower():
        return None
    dates = sorted(c.asserted_at or "" for c in refs)
    hits = [c for c in refs if norm(c.value) and norm(c.value) in norm(answers[-1])]
    if len(hits) != 1:
        return f"unclear ({len(hits)} values matched)"
    if dates[0] == dates[-1]:
        return f"{hits[0].silo}, same date"
    newer = (hits[0].asserted_at or "") == dates[-1]
    return f"{hits[0].silo}, {'newer' if newer else 'older'}"


def main() -> None:
    blueprint = build_meridian_blueprint()
    claims = {c.claim_id: c for c in blueprint.claims}
    runs = {r["id"] for r in records(Path(sys.argv[1])) if r["status"] == "completed"}
    total: collections.Counter = collections.Counter()
    per_model: dict = collections.defaultdict(collections.Counter)
    for row in records(HERE / "attempts.jsonl"):
        if row["run"] in runs and row["side"] is not None:
            total[row["side"]] += 1
            per_model[row["model"].split("/")[-1]][row["side"]] += 1
    print(dict(total))
    for model, counts in per_model.items():
        print(model, dict(counts))
    for probe in blueprint.probes:
        if probe.conflict_type.value == "unresolvable":
            print(probe.probe_id,
                  [(claims[c].silo, claims[c].asserted_at, claims[c].authority)
                   for c in probe.references])


if __name__ == "__main__":
    main()
