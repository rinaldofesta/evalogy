import json

from tests.helpers.ontology import BOREA, FAMILY, RESOLVED, UNRESOLVED, oracle_value

from tessera.evals.task import _prompt_for
from tessera.mcp.documents_server import list_documents, read_document
from tessera.mcp.records_server import list_records, read_record
from tessera.ontology.formats import ClauseRecord, StructuredRecord
from tessera.ontology.strategies import (
    public_sources,
    question_evidence,
    question_parts,
    rule_decision,
)


def oracle_inputs(org, ontology=BOREA / "ontology"):
    structure = json.loads((ontology / "structure.json").read_bytes())
    rules = json.loads((ontology / "governance.json").read_bytes())["precedence_rules"]
    instances = json.loads((org / "clean/instances.json").read_bytes())["instances"]
    plan = json.loads((org / "private/conflict-plan.json").read_bytes())["conflicts"]
    return structure, instances, plan, rules


def check_outcome(probe, value):
    assert probe.expected_answer == (None if value is None else str(value)), probe.question
    assert probe.expected_behavior == ("refuse" if value is None else "answer"), probe.question


def check_truth(probes, structure, instances, plan, rules):
    for probe in probes:
        owner, name, label = question_parts(probe.question)
        obj_type = structure["object_types"][owner]
        naming = obj_type.get("naming_property", obj_type["key_property"])
        (identifier, obj), = [(i, obj) for i, obj in instances.items()
                              if obj["object_type"] == owner and naming in obj["properties"] and str(obj["properties"][naming]) == name]
        prop, = [p for p, declaration in structure["properties"].items() if declaration["owner"] == owner
                 and p.removeprefix(owner + "_").replace("_", " ") == label]
        distractors = None
        if prop in obj["properties"]:
            value = obj["properties"][prop]
        else:
            values = plan[identifier][prop]
            value = oracle_value(owner, prop, values, obj["dates"], rules)
            distractors = sorted({str(candidate) for candidate in values.values() if candidate != value})
        check_outcome(probe, value)
        assert probe.distractor_values == distractors, probe.question


def check_inventory(probes, structure, instances, plan, rules):
    required = set()
    names = []
    for obj in instances.values():
        obj_type = structure["object_types"][obj["object_type"]]
        value = obj["properties"].get(obj_type.get("naming_property", obj_type["key_property"]))
        if value is not None:
            names.append(str(value))
    for prop, declaration in structure["properties"].items():
        owner = declaration["owner"]
        obj_type = structure["object_types"][owner]
        naming = obj_type.get("naming_property", obj_type["key_property"])
        if prop in (naming, obj_type["key_property"]):
            continue
        rows = {i: obj for i, obj in instances.items() if obj["object_type"] == owner}
        for identifier, row in rows.items():
            name = row["properties"].get(naming)
            if name is None or names.count(str(name)) != 1:
                continue
            if prop in plan.get(identifier, {}):
                if naming != obj_type["key_property"] and not any(
                    structure["sources"][s]["kind"] == "records" for s in structure["properties"][naming]["sources"]
                ):
                    continue
                value = oracle_value(owner, prop, plan[identifier][prop], row["dates"], rules)
                family = UNRESOLVED if value is None else RESOLVED
            else:
                sources = declaration["sources"]
                if prop not in row["properties"] or len(sources) != 1 or structure["sources"][sources[0]]["kind"] != "records":
                    continue
                if naming != obj_type["key_property"] and sources[0] not in structure["properties"][naming]["sources"]:
                    continue
                family = FAMILY
            required.add((owner, str(name), prop.removeprefix(owner + "_").replace("_", " "), family))
    observed = [(*question_parts(p.question), p.family) for p in probes]
    assert len(observed) == len(set(observed))
    assert set(observed) == required


def check_reachable(suite):
    prompt = _prompt_for(suite, "baseline")
    sources = public_sources(prompt)
    records = [StructuredRecord.model_validate_json(read_record(i)) for source in sources["structured records"]
               for i in json.loads(list_records(source))]
    documents = [ClauseRecord.model_validate_json(read_document(i)) for source in sources.get("documents", [])
                 for i in json.loads(list_documents(source))]
    for probe in suite.probes:
        try:
            evidence = question_evidence(probe.question, records, documents)
            value, clause = rule_decision(evidence)
        except ValueError as exc:
            raise AssertionError(str(exc)) from exc
        assert evidence.rows, probe.question
        if len({evidence.value(source) for source in evidence.rows}) == 1:
            row, = evidence.rows.values()
            _, name, _ = question_parts(probe.question)
            assert name in map(str, row.fields.values()), probe.question
        units = {f"{r.id}#{evidence.field}" for r in evidence.rows.values()}
        if clause is not None:
            units.add(clause)
        assert sorted(probe.references) == sorted(probe.expected_sources) == sorted(units)
        check_outcome(probe, value)
