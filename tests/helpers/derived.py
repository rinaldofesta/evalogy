import json
import re

from tests.helpers.ontology import BOREA, FAMILY, RESOLVED, UNRESOLVED, oracle_value, question_parts

from tessera.evals.task import _prompt_for
from tessera.mcp.documents_server import list_documents, read_document
from tessera.mcp.records_server import list_records, read_record


def read_precedence(clauses, owner, label, records, field):
    article = "an" if owner[0] in "aeiou" else "a"
    for scope in (f"the {label} of {article} {owner}", f"every property of {article} {owner}", "every property"):
        for unit, text in clauses.items():
            prefix = f"For {scope}, when sources disagree, "
            if not text.startswith(prefix):
                continue
            criterion = text.removeprefix(prefix)
            if criterion == ("the most recently recorded value holds. "
                             "If the latest date is shared by sources with different values, no value holds."):
                day = max(r["date"] for r in records.values())
                values = {r["fields"][field] for r in records.values() if r["date"] == day}
                return (values.pop() if len(values) == 1 else None), unit
            match = re.fullmatch(
                r"take the value of the first of these sources that records one, in this order: (.+)\. "
                r"A source that is not in this list never decides\.", criterion,
            )
            assert match, criterion
            for source in match[1].split(", "):
                if source in records:
                    return records[source]["fields"][field], unit
            return None, unit
    return None, None


def solve_from_tools(prompt, question, list_records, read_record, list_documents, read_document):
    inventory = re.search(r"The sources are: ([^.]+)\.", prompt)
    assert inventory, "missing source inventory"
    groups = dict(group.split(": ") for group in inventory[1].split("; "))
    records = [json.loads(read_record(i)) for source in groups["structured records"].split(", ")
               for i in json.loads(list_records(source))]
    documents = [json.loads(read_document(i)) for source in groups.get("documents", "").split(", ") if source
                 for i in json.loads(list_documents(source))]
    owner, name, label = question_parts(question)
    field = label.replace(" ", "_")
    named = [r for r in records if name in map(str, r["fields"].values())]
    targets = [r for r in records if field in r["fields"]]
    assert named and targets, question

    # A public join column must identify at most one row per source.
    joins = [{r["id"] for r in named if field in r["fields"]}]
    for column in set.intersection(*(set(r["fields"]) for r in named + targets)) - {field}:
        identities = [(r["source"], r["fields"][column]) for r in records if column in r["fields"]]
        if len(identities) != len(set(identities)):
            continue
        keys = {r["fields"][column] for r in named}
        if len(keys) == 1:
            joins.append({r["id"] for r in targets if r["fields"][column] in keys})
    linked = max(joins, key=len)
    assert linked and all(rows <= linked for rows in joins), question
    rows = {r["source"]: r for r in targets if r["id"] in linked}
    units = {f"{r['id']}#{field}" for r in rows.values()}
    values = {r["fields"][field] for r in rows.values()}
    if len(values) == 1:
        row, = rows.values()
        assert row in named, question
        value, = values
        return value, units
    clauses = {f"{doc['id']}#{n}": text for doc in documents for n, text in enumerate(doc["clauses"], 1)}
    if clauses:
        assert ("A rule about one property applies before a rule about every property of an object type, "
                "which applies before a rule about every property. When no rule applies to a property, "
                "no source decides.") in clauses.values()
    value, clause = read_precedence(clauses, owner, label, rows, field)
    if clause is not None:
        units.add(clause)
    return value, units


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
            if value is not None:
                distractors = sorted(set(map(str, values.values())) - {str(value)})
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
    for probe in suite.probes:
        value, units = solve_from_tools(prompt, probe.question, list_records, read_record, list_documents, read_document)
        assert sorted(probe.references) == sorted(probe.expected_sources) == sorted(units)
        check_outcome(probe, value)
