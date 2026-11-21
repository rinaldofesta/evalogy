import json
from collections import Counter, defaultdict

from tests.helpers.ontology import (
    ABSENT,
    BOREA,
    FAMILY,
    JOIN,
    LINKED,
    RESOLVED,
    UNRESOLVED,
    oracle_value,
)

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
        types = [t.replace(" ", "_") for t in reversed(owner.split(" linked to the "))]
        owner = types[0]
        obj_type = structure["object_types"][owner]
        naming = obj_type.get("naming_property", obj_type["key_property"])
        (identifier, obj), = [(i, obj) for i, obj in instances.items()
                              if obj["object_type"] == owner and naming in obj["properties"] and str(obj["properties"][naming]) == name]
        for owner in types[1:]:
            identifier, = [dst for link, targets in obj["links"].items() for dst in targets
                           if structure["links"][link]["to_type"] == owner
                           and set(structure["links"][link]["sources"]).intersection(obj["dates"])]
            obj = instances[identifier]
        prop, = [p for p, declaration in structure["properties"].items() if declaration["owner"] == owner
                 and p.removeprefix(owner + "_").replace("_", " ") == label]
        distractors = None
        if prop in obj["properties"]:
            value = obj["properties"][prop]
        elif prop in plan.get(identifier, {}):
            values = plan[identifier][prop]
            value = oracle_value(owner, prop, values, obj["dates"], rules)
            distractors = sorted({str(candidate) for candidate in values.values() if candidate != value})
        else:
            value = None
        check_outcome(probe, value)
        assert probe.distractor_values == distractors, probe.question


def check_inventory(probes, structure, instances, plan, rules):
    required = set()
    names = {}
    name_sources = {}
    incoming = defaultdict(list)
    for identifier, obj in instances.items():
        obj_type = structure["object_types"][obj["object_type"]]
        naming = obj_type.get("naming_property", obj_type["key_property"])
        if naming in obj["properties"]:
            names[identifier] = str(obj["properties"][naming])
        name_sources[identifier] = set(obj["dates"])
        if naming != obj_type["key_property"]:
            name_sources[identifier].intersection_update(structure["properties"][naming]["sources"])
        public_links = [k for k in obj.get("links", {}) if set(structure["links"][k]["sources"]).intersection(obj["dates"])]
        ends = Counter(structure["links"][k]["to_type"] for k in public_links)
        for link in public_links:
            targets = obj["links"][link]
            decl = structure["links"][link]
            if decl["cardinality"] in ("one_to_one", "many_to_one") and ends[decl["to_type"]] == 1:
                target, = targets
                incoming[target].append(identifier)
    copies = Counter(names.values())

    def require(path, label, family):
        start = path[-1]
        if start not in names or copies[names[start]] != 1 or not name_sources[start]:
            return
        types = [instances[i]["object_type"] for i in path]
        if len(set(types)) == len(types):
            required.add((" linked to the ".join(t.replace("_", " ") for t in types), names[start], label, family))

    for identifier, row in instances.items():
        owner = row["object_type"]
        identity = structure["object_types"][owner]
        for prop, declaration in structure["properties"].items():
            if declaration["owner"] != owner or prop in (identity["key_property"], identity.get("naming_property")):
                continue
            label = prop.removeprefix(owner + "_").replace("_", " ")
            if prop in plan.get(identifier, {}):
                value = oracle_value(owner, prop, plan[identifier][prop], row["dates"], rules)
                require([identifier], label, UNRESOLVED if value is None else RESOLVED)
            elif len(declaration["sources"]) == 1 and structure["sources"][declaration["sources"][0]]["kind"] == "records":
                if prop not in row["properties"]:
                    require([identifier], label, ABSENT)
                    continue
                require([identifier], label, FAMILY if declaration["sources"][0] in name_sources[identifier] else JOIN)
                for middle in incoming[identifier]:
                    require([identifier, middle], label, LINKED)
                    for start in incoming[middle]:
                        require([identifier, middle, start], label, LINKED)
    observed = [(*question_parts(p.question), p.family) for p in probes]
    assert len(observed) == len(set(observed))
    assert set(observed) == required


def structure_dependencies(probe, structure, instances):
    family, start, *path, prop = probe.probe_id.split(".")
    current = instances[start]
    owner = current["object_type"]
    identity = structure["object_types"][owner]
    naming = identity.get("naming_property", identity["key_property"])
    names = set(current["dates"])
    if naming != identity["key_property"]:
        names.intersection_update(structure["properties"][naming]["sources"])
    dependencies = {owner, naming, prop}
    if len(names) == 1:
        dependencies.update(names)
    for step in path:
        link = structure["links"][step]
        dependencies.update([step, link["to_type"], min(set(link["sources"]).intersection(current["dates"]))])
        target, = current["links"][step]
        current = instances[target]
    source, = structure["properties"][prop]["sources"]
    if family != ABSENT or source in current["dates"]:
        dependencies.add(source)
    if family == JOIN or (family == ABSENT and source not in names):
        dependencies.add(min(names))
    return dependencies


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
        _, name, _ = question_parts(probe.question)
        named = sorted((r for r in records if name in map(str, r.fields.values())), key=lambda r: r.source)
        assert named, probe.question
        check_outcome(probe, value)
        if not evidence.rows:
            assert probe.family == ABSENT and not probe.references, probe.question
            opened = {f"{r.id}#{field}": v for r in records for field, v in r.fields.items()}
            assert probe.expected_sources and all(u in opened for u in probe.expected_sources)
            assert any(str(opened[u]) == name for u in probe.expected_sources)
            continue
        units = {f"{r.id}#{evidence.field}" for r in evidence.rows.values()} | set(evidence.link_units)
        if probe.family == FAMILY:
            row, = evidence.rows.values()
            assert row in named, probe.question
        if probe.family == JOIN:
            row = named[0]
            field, = [k for k, v in row.fields.items() if str(v) == name]
            units.add(f"{row.id}#{field}")
        if clause is not None:
            units.add(clause)
        assert sorted(probe.references) == sorted(probe.expected_sources) == sorted(units)
