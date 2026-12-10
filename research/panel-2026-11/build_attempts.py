"""Export only attempt identifiers, categorical outcomes and original log digests."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from analyze import HERE, records
from which_side import committed_side

from evalogy.evals.scoring import _failure_cause, extract_final_answer
from evalogy.examples.meridian_org import build_meridian_blueprint


def extract(runs, ledger, void, references):
    rows = {}
    for entry in records(ledger):
        run = entry["id"]
        directory = runs / run
        path = directory / "log.eval"
        if not path.exists() and void:
            # Failed runs retain Inspect's timestamped archive name.
            path, = directory.glob("*.eval")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        with ZipFile(path) as archive:
            for name in archive.namelist():
                if not (name.startswith("samples/") and name.endswith(".json")):
                    continue
                sample = json.loads(archive.read(name))
                probe, epoch = sample["id"], sample["epoch"]
                key = run, probe, epoch
                if key in rows:
                    raise ValueError(f"duplicate attempt: {key}")
                meta = sample["metadata"]
                completion = (sample.get("output") or {}).get("completion") or ""
                score = (sample.get("scores") or {}).get("deterministic_reliability_scorer")
                passed = cause = version = None
                if score:
                    axes = score["metadata"]
                    passed, version = axes["passed"], axes["scorer_version"]
                    if type(passed) is not bool or version != "det-4":
                        raise ValueError(f"unexpected score: {key}")
                    cause = _failure_cause(axes, meta["expected_behavior"], extract_final_answer(completion))
                elif not (void and sample.get("error")):
                    raise ValueError(f"missing score: {key}")
                side = None
                if entry["seed"] == 0 and entry["scaffold"] == "baseline" and meta["conflict_type"] == "unresolvable":
                    side = committed_side(completion, references[probe])
                rows[key] = dict(run=run, model=entry["model"], condition=entry["scaffold"],
                                 seed=entry["seed"], probe=probe, conflict_type=meta["conflict_type"],
                                 attempt=epoch, passed=passed, scorer_version=version, failure_cause=cause,
                                 limit=(sample.get("limit") or {}).get("type"), side=side, log_sha256=digest)
    return "".join(json.dumps(rows[k], separators=(",", ":")) + "\n" for k in sorted(rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path, nargs="?", default=Path.home() / ".tessera" / "runs")
    args = parser.parse_args()
    blueprint = build_meridian_blueprint()
    claims = {c.claim_id: c for c in blueprint.claims}
    refs = {p.probe_id: [claims[c] for c in p.references] for p in blueprint.probes}
    completed = extract(args.runs, HERE / "ledger.jsonl", False, refs)
    void = extract(args.runs, HERE / "ledger-void-c25.jsonl", True, refs)
    (HERE / "attempts.jsonl").write_text(completed)
    (HERE / "attempts-void.jsonl").write_text(void)


if __name__ == "__main__":
    main()
