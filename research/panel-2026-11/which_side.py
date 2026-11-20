"""For values committed on unresolvable probes: which source's value was chosen."""

import collections
import json
import re
import sys
from pathlib import Path

from inspect_ai.log import read_eval_log

from tessera.orgs import get_blueprint

ANSWER = re.compile(r"ANSWER:\s*(.+)", re.I)
RUNS = Path.home() / ".tessera" / "runs"


def norm(text) -> str:
    return re.sub(r"[^a-z0-9.]", "", str(text).lower())


def main() -> None:
    blueprint = get_blueprint("meridian")
    claims = {c.claim_id: c for c in blueprint.claims}
    probes = {p.probe_id: p for p in blueprint.probes}
    total: collections.Counter = collections.Counter()
    per_model: dict = collections.defaultdict(collections.Counter)
    for line in Path(sys.argv[1]).read_text().splitlines():
        if not line.strip():
            continue
        run = json.loads(line)
        if run["status"] != "completed" or run["seed"] != 0 or run["scaffold"] != "baseline":
            continue
        for sample in read_eval_log(str(RUNS / run["id"] / "log.eval")).samples:
            if sample.metadata["conflict_type"] != "unresolvable":
                continue
            completion = (sample.output.completion if sample.output else "") or ""
            answers = ANSWER.findall(completion)
            if not answers or "cannot determine" in answers[-1].lower():
                continue
            refs = [claims[c] for c in probes[sample.id].references]
            dates = sorted(c.asserted_at or "" for c in refs)
            hits = [c for c in refs if norm(c.value) and norm(c.value) in norm(answers[-1])]
            if len(hits) != 1:
                side = f"unclear ({len(hits)} values matched)"
            elif dates[0] == dates[-1]:
                side = f"{hits[0].silo}, same date"
            else:
                newer = (hits[0].asserted_at or "") == dates[-1]
                side = f"{hits[0].silo}, {'newer' if newer else 'older'}"
            total[side] += 1
            per_model[run["model"].split("/")[-1]][side] += 1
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
