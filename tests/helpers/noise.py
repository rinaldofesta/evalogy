from collections import Counter, defaultdict
from datetime import date, timedelta

from tests.helpers.ontology import DATED_BOREA, read

from evalogy.evals.baselines import record_call
from evalogy.evals.dataset import ProbeMeta
from evalogy.evals.scoring import score_attempt
from evalogy.models import AnswerContract
from evalogy.ontology.formats import canonical_bytes
from evalogy.silos.builtin import RECORDS


def borea_inputs(seed):
    if seed is not None:
        return ["--seed", seed]
    return ["--clean-instances", DATED_BOREA / "clean-instances.json", "--conflict-plan", DATED_BOREA / "conflict-plan.json"]


def check_raw_noise(org, reference, inputs, level, manifest):
    structure, instances, _, _ = inputs
    source_path = "raw/records/records.json"
    clean_rows = read(reference / source_path)
    rows = {r["id"]: r for r in read(org / source_path)}
    by_key = {(obj["object_type"], obj["properties"][structure["object_types"][obj["object_type"]]["key_property"]]): key
              for key, obj in instances.items()}
    identity = {str(v).casefold() for obj in instances.values() for p, v in obj["properties"].items()
                if p in structure["object_types"][obj["object_type"]].values()}
    unrelated_sources = Counter()
    stale = defaultdict(set)
    originals = {}
    counts = dict.fromkeys(["fields", "copies", "stale", "unrelated"], 0)
    for before in clean_rows:
        after = rows[before["id"]]
        owner, = [o for o, decl in structure["object_types"].items() if decl["key_property"] in before["fields"]]
        key = structure["object_types"][owner]["key_property"]
        obj = by_key[owner, before["fields"][key]]
        originals[obj, after["source"], after["date"]] = after
        for field, canonical in before["fields"].items():
            form = after["fields"][field]
            if form == canonical:
                continue
            counts["fields"] += 1
            prop, = [p for p, decl in structure["properties"].items() if decl["owner"] == owner
                     and p.removeprefix(owner + "_") == field]
            assert prop not in (key, structure["object_types"][owner]["naming_property"])
            kind = structure["properties"][prop]["value_type"]
            contract = AnswerContract(value_type=kind if isinstance(kind, str) else "one_of", allowed_words=field.split("_"))
            meta = ProbeMeta(probe_id="copy-field", conflict_type="none", resolution_rule=None, expected_behavior="answer",
                             expected_answer=str(canonical), expected_sources=[f"{after['id']}#{field}"], derived=True,
                             answer_contract=contract)
            messages = []
            record_call(messages, "read_record", {"identifier": after["id"]}, canonical_bytes(after).decode())
            grade = score_attempt(messages=messages, completion=f"ANSWER: {form}", meta=meta, manifest={})
            assert grade.metadata["passed"], (canonical, form, grade.metadata)
    original_ids = {r["id"] for r in clean_rows}
    for row in rows.values():
        if row["id"] in original_ids:
            continue
        owner, = [o for o, decl in structure["object_types"].items() if decl["key_property"] in row["fields"]]
        key = structure["object_types"][owner]["key_property"]
        obj = by_key.get((owner, row["fields"][key]))
        if obj is None:
            assert all(name.removeprefix(owner + "_") not in row["fields"] for name in structure["links"])
            assert not identity.intersection(str(v).casefold() for v in row["fields"].values())
            identity.update(str(v).casefold() for v in row["fields"].values())
            unrelated_sources[row["source"]] += 1
            counts["unrelated"] += 1
            continue
        current = originals.get((obj, row["source"], row["date"]))
        if current is not None:
            assert {**row, "id": current["id"]} == current
            units = {f"{rid}#{f}" for f in row["fields"] for rid in (row["id"], current["id"])}
            assert RECORDS.consulted("read_record", {"identifier": row["id"]}, canonical_bytes(row).decode(), manifest) == units
            counts["copies"] += 1
        else:
            next_day = date.fromisoformat(row["date"]) + timedelta(days=1)
            current = originals.get((obj, row["source"], str(next_day)))
            assert current is not None, "stale copy must precede its original by one day"
            field, = [f for f, v in row["fields"].items() if v != current["fields"][f]]
            stale[obj, owner + "_" + field].add((row["date"], str(row["fields"][field])))
            counts["stale"] += 1
    record_sources = {name for name, source in structure["sources"].items() if source["kind"] == "records"}
    assert unrelated_sources == (dict.fromkeys(record_sources, 1) if level == 3 else {})
    return stale, counts
