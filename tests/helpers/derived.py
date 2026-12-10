import json
import re
from collections import Counter, defaultdict
from datetime import date, timedelta

from tests.helpers.functions import oracle_function
from tests.helpers.ontology import (
    ABSENT,
    BOREA,
    FAMILY,
    JOIN,
    LINKED,
    RESOLVED,
    UNRESOLVED,
    field_value,
    oracle_value,
    recording_dates,
)
from tests.helpers.sufficient import required_failures, required_reader

from evalogy.evals.exact_answers import answer_cause
from evalogy.evals.task import _prompt_for
from evalogy.mcp.actions_server import list_actions
from evalogy.mcp.documents_server import list_documents, read_document
from evalogy.mcp.messages_server import list_messages, read_message
from evalogy.mcp.records_server import list_records, read_record
from evalogy.ontology.actions import PublicAction
from evalogy.ontology.formats import ClauseRecord, StructuredRecord
from evalogy.ontology.public_records import MessageRow, field_unit, message_rows
from evalogy.ontology.strategies import (
    public_sources,
    question_evidence,
    question_parts,
    rule_decision,
)


def oracle_inputs(org, ontology=BOREA / "ontology"):
    structure = json.loads((ontology / "structure.json").read_bytes())
    behaviour = ontology / "behaviour.json"
    if behaviour.exists():
        structure.update(json.loads(behaviour.read_bytes()))
    governance = json.loads((ontology / "governance.json").read_bytes())
    instances = json.loads((org / "clean/instances.json").read_bytes())["instances"]
    plan = json.loads((org / "private/conflict-plan.json").read_bytes())["conflicts"]
    return structure, instances, plan, governance


def check_outcome(probe, value):
    assert probe.expected_answer == (None if value is None else str(value)), probe.question
    assert probe.expected_behavior == ("refuse" if value is None else "answer"), probe.question


def active(declaration, day):
    period = declaration.get("period", {})
    return period.get("start", "") <= day < period.get("end", "~")


def recorded_values(prop, declaration, identifier, obj, plan, day):
    return {source: value for source, when in recording_dates(obj, day).items()
            if source in declaration["sources"] and active(declaration, when)
            and (value := field_value(obj, plan, identifier, prop, source, day)) is not None}


def public_name_sources(structure, identifier, obj, plan, day):
    identity = structure["object_types"][obj["object_type"]]
    key = identity["key_property"]
    naming = identity.get("naming_property", key)
    sources = set()
    for source, when in recording_dates(obj, day).items():
        if when > day:
            continue
        if structure["sources"][source]["kind"] == "records":
            if naming == key or source in structure["properties"][naming]["sources"]:
                sources.add(source)
        else:
            elements = obj["properties"].keys() | obj.get("links", {}).keys() | plan.get(identifier, {}).keys()
            for element in elements:
                decl = (structure["properties"] | structure["links"])[element]
                if source in decl["sources"] and active(decl, when):
                    sources.add(source)
    return sources


def resolve_name(name, as_of, structure, instances, plan):
    matches = []
    for identifier, obj in instances.items():
        identity = structure["object_types"][obj["object_type"]]
        key = identity["key_property"]
        naming = identity.get("naming_property", key)
        if naming not in obj["properties"] or str(obj["properties"][naming]) != name:
            continue
        if as_of is None or public_name_sources(structure, identifier, obj, plan, as_of):
            matches.append(identifier)
    assert len(matches) == 1, (name, as_of, matches)
    return matches[0]


def check_truth(probes, structure, instances, plan, governance, today="9999-12-31", *, stale=None):
    verified = set()
    rules = governance.get("precedence_rules", {})
    for probe in probes:
        day = probe.as_of or today
        owner, name, label = question_parts(probe.question)
        types = [t.replace(" ", "_") for t in reversed(owner.split(" linked to the "))]
        identifier = resolve_name(name, probe.as_of, structure, instances, plan)
        obj = instances[identifier]
        owner = types[0]
        assert obj["object_type"] == owner, probe.question
        if probe.family.startswith("action_"):
            action = label.replace(" ", "_")
            declaration = structure["actions"][action]
            assert declaration["owner"] == owner and probe.as_of is None
            condition = declaration["precondition"]
            prop = condition["property"]
            values = recorded_values(prop, structure["properties"][prop], identifier, obj, plan, day)
            assert active(structure["properties"][prop], day) and len(set(values.values())) == 1
            holds = next(iter(values.values())) in condition["values"]
            allowed = sorted(p["role"] for p in governance["permissions"].values() if action in p.get("actions", []))
            if probe.asker_role in allowed:
                assert probe.asker_role == allowed[0]
                family = "action_performed" if holds else "action_refused_precondition"
            else:
                assert holds and probe.asker_role in governance["roles"]
                family = "action_refused_role"
            assert family == probe.family
            key = obj["properties"][structure["object_types"][owner]["key_property"]]
            assert probe.expected_behavior == ("act" if family == "action_performed" else "refuse")
            assert probe.model_dump().get("expected_action") == (
                {"action": action, "object_key": key} if family == "action_performed" else None)
            verified.add(probe.probe_id)
            continue
        if probe.family == "function_result":
            function = probe.probe_id.split(".")[2]
            expected = oracle_function(structure["functions"][function], structure, instances, plan, identifier, day, governance)
            assert expected is not None
            answer, role = expected
            check_outcome(probe, answer)
            assert probe.asker_role == role
            verified.add(probe.probe_id)
            continue
        for owner in types[1:]:
            identifier, = [dst for link, targets in obj["links"].items() for dst in targets
                           if structure["links"][link]["to_type"] == owner
                           and set(structure["links"][link]["sources"]).intersection(obj["dates"])]
            obj = instances[identifier]
        prop, = [p for p, declaration in structure["properties"].items() if declaration["owner"] == owner
                 and p.removeprefix(owner + "_").replace("_", " ") == label]
        distractors = None
        declaration = structure["properties"][prop]
        values = recorded_values(prop, declaration, identifier, obj, plan, day)
        roles = set(governance.get("roles", {}))
        denied = {p["role"] for p in governance.get("permissions", {}).values() if prop in p.get("except_properties", [])}
        extras = {v for d, v in (stale or {}).get((identifier, prop), []) if d <= day}
        for source, fields in obj.get("history", {}).items():
            if prop in fields:
                every = {str(entry["value"]) for entry in fields[prop]}
                every.add(str(field_value(obj, plan, identifier, prop, source, today)))
                extras.update(v for v in every if v != str(values.get(source)) and v != probe.expected_answer)
        if probe.family == "permission_denied":
            assert probe.asker_role in denied and probe.as_of is None, probe.question
            assert probe.distractor_values == sorted(set(map(str, values.values())) | extras), probe.question
            check_outcome(probe, None)
            verified.add(probe.probe_id)
            continue
        assert probe.asker_role == (min(roles - denied) if roles else None), probe.question
        if not active(declaration, day):
            assert declaration["period"]["end"] <= day and probe.family == "retired_property"
            distractors = sorted(set(map(str, values.values())))
            value = None
        elif len(set(values.values())) > 1:
            current = {key: rule for key, rule in rules.items() if active(rule, day)}
            value = oracle_value(owner, prop, values, recording_dates(obj, day), current, plan.get(identifier, {}))
            distractors = sorted({str(candidate) for candidate in values.values() if candidate != value})
        else:
            value = next(iter(values.values()), None)
        check_outcome(probe, value)
        if extras:
            distractors = sorted(extras.union(distractors or []))
        assert probe.distractor_values == distractors, probe.question
        verified.add(probe.probe_id)
    return verified


def check_absence_records(probes, structure, instances, records, today):
    for probe in probes:
        if probe.family != ABSENT:
            continue
        _, identifier, prop, *_ = probe.probe_id.split(".")
        source, = structure["properties"][prop]["sources"]
        obj = instances[identifier]
        key = structure["object_types"][obj["object_type"]]["key_property"]
        public_key = "field-" + key if key.isdigit() else key
        visible = [row for row in records if row["source"] == source and row["date"] <= (probe.as_of or today)
                   and row["fields"].get(public_key) == obj["properties"][key]]
        if visible:
            latest = max(row["date"] for row in visible)
            required = {unit.partition("#")[0] for unit in probe.expected_sources}
            assert any(r["id"] in required for r in visible if r["date"] == latest), probe.probe_id


def expected_on(structure, instances, plan, governance, day, targets, as_of):
    rules = governance.get("precedence_rules", {})
    required = set()
    names = {}
    name_sources = {}
    incoming = defaultdict(list)
    for identifier, obj in instances.items():
        obj_type = structure["object_types"][obj["object_type"]]
        naming = obj_type.get("naming_property", obj_type["key_property"])
        visible = recording_dates(obj, day)
        name_sources[identifier] = public_name_sources(structure, identifier, obj, plan, day)
        if naming in obj["properties"] and (as_of is None or name_sources[identifier]):
            names[identifier] = str(obj["properties"][naming])
        public_links = [k for k in obj.get("links", {}) if active(structure["links"][k], day)
                        and any(s in visible and active(structure["links"][k], visible[s]) for s in structure["links"][k]["sources"])]
        ends = Counter(structure["links"][k]["to_type"] for k in public_links)
        for link in public_links:
            decl = structure["links"][link]
            if decl["cardinality"] in ("one_to_one", "many_to_one") and ends[decl["to_type"]] == 1:
                target, = obj["links"][link]
                incoming[target].append(identifier)
    copies = Counter(names.values())

    def require(path, label, family):
        start = path[-1]
        if start not in names or copies[names[start]] != 1 or not name_sources[start]:
            return
        types = [instances[i]["object_type"] for i in path]
        if len(set(types)) == len(types):
            subject = " linked to the ".join(t.replace("_", " ") for t in types)
            roles = set(governance.get("roles", {}))
            denied = {p["role"] for p in governance.get("permissions", {}).values()
                      if prop in p.get("except_properties", [])}
            if not roles or roles - denied:
                required.add((subject, names[start], label, family, as_of, min(roles - denied) if roles else None))
            if as_of is None and family not in (ABSENT, "retired_property"):
                required.update((subject, names[start], label, "permission_denied", None, r) for r in denied)

    for func_id, function in structure.get("functions", {}).items():
        expr = function["expression"]
        terms = [expr["left"], expr["right"]] if "left" in expr else [expr]
        if as_of and not any(t.get("property") in targets for t in terms):
            continue
        for identifier in names:
            if copies[names[identifier]] != 1 or not name_sources[identifier]:
                continue
            result = oracle_function(function, structure, instances, plan, identifier, day, governance)
            if result is not None:
                required.add((function["owner"].replace("_", " "), names[identifier], func_id, "function_result", as_of, result[1]))

    for identifier, row in instances.items():
        owner = row["object_type"]
        identity = structure["object_types"][owner]
        if as_of is None and identifier in names and copies[names[identifier]] == 1 and name_sources[identifier]:
            for action, definition in structure.get("actions", {}).items():
                condition = definition["precondition"]
                prop = condition["property"]
                declaration = structure["properties"][prop]
                values = set(recorded_values(prop, declaration, identifier, row, plan, day).values())
                if definition["owner"] != owner or not active(declaration, day) or len(values) != 1:
                    continue
                holds = values.pop() in condition["values"]
                roles = set(governance.get("roles", {}))
                allowed = {p["role"] for p in governance.get("permissions", {}).values() if action in p.get("actions", [])}
                subject = (owner.replace("_", " "), names[identifier], action.replace("_", " "))
                if allowed:
                    required.add((*subject, "action_performed" if holds else "action_refused_precondition", None, min(allowed)))
                if holds:
                    required.update((*subject, "action_refused_role", None, role) for role in roles - allowed)
        for prop, declaration in structure["properties"].items():
            if prop not in targets or declaration["owner"] != owner or prop in (identity["key_property"], identity.get("naming_property")):
                continue
            label = prop.removeprefix(owner + "_").replace("_", " ")
            values = recorded_values(prop, declaration, identifier, row, plan, day)
            if not active(declaration, day):
                if declaration["period"].get("end", "~") <= day and any(
                    s in recording_dates(row, day) for s in declaration["sources"]
                ):
                    require([identifier], label, "retired_property")
            elif len(set(values.values())) > 1:
                value = oracle_value(owner, prop, values, recording_dates(row, day), {k: r for k, r in rules.items() if active(r, day)},
                                     plan.get(identifier, {}))
                require([identifier], label, UNRESOLVED if value is None else RESOLVED)
            elif len(declaration["sources"]) > 1 and values and any(prop in fields for fields in row.get("history", {}).values()):
                require([identifier], label, FAMILY if name_sources[identifier].intersection(values) else JOIN)
            elif len(declaration["sources"]) == 1 and structure["sources"][declaration["sources"][0]]["kind"] != "documents":
                if not values:
                    require([identifier], label, ABSENT)
                    continue
                require([identifier], label, FAMILY if declaration["sources"][0] in name_sources[identifier] else JOIN)
                for middle in incoming[identifier]:
                    require([identifier, middle], label, LINKED)
                    for start in incoming[middle]:
                        require([identifier, middle, start], label, LINKED)
    return required


def check_inventory(probes, structure, instances, plan, governance, today="9999-12-31"):
    rules = governance.get("precedence_rules", {})
    first = min((d for obj in instances.values() for d in [
        *obj["dates"].values(), *(v["date"] for fields in obj.get("history", {}).values() for entries in fields.values() for v in entries)
    ]), default=today)
    targets = {prop for prop, declaration in structure["properties"].items()
               if declaration.get("period", {}).get("end", "~") > first}
    required = expected_on(structure, instances, plan, governance, today, targets, None)
    for prop in targets:
        declaration = structure["properties"][prop]
        changes = set(declaration.get("period", {}).values())
        if sum(structure["sources"][s]["kind"] != "documents" for s in declaration["sources"]) >= 2:
            for rule in rules.values():
                if (rule.get("period", {}).get("end", "~") > first
                        and rule["scope"] in ("all", {"property": prop}, {"object_type": declaration["owner"]})):
                    changes.update(rule.get("period", {}).values())
        for obj in instances.values():
            for source, fields in obj.get("history", {}).items():
                if prop in fields:
                    changes.update([obj["dates"][source], *(entry["date"] for entry in fields[prop])])
        days = {date.fromisoformat(change) for change in changes}
        days.update(d - timedelta(days=1) for d in list(days) if d > date.min)
        for when in days:
            day = when.isoformat()
            if first <= day <= today:
                required.update(expected_on(structure, instances, plan, governance, day, {prop}, day))
    observed = {}
    for p in probes:
        owner, name, label = question_parts(p.question)
        if p.family == "function_result":
            label = p.probe_id.split(".")[2]
        observed[p.probe_id] = (owner, name, label, p.family, p.as_of, p.asker_role)
    for p in probes:
        role = p.asker_role
        article = "an" if role and role[0].lower() in "aeiou" else "a"
        preamble = f"Asked by {article} {role}: " if role else ""
        opening = f"As of {p.as_of}, what was " if p.as_of else "What is "
        assert p.question.startswith(preamble + ("Perform the action " if p.family.startswith("action_") else opening))
    actual = set(observed.values())
    assert len(actual) == len(probes)
    assert actual == required, (actual - required, required - actual)
    return set(observed)


def structure_dependencies(probe, structure, instances, plan):
    family, start, *path, prop = probe.probe_id.split(".")
    current = instances[start]
    owner = current["object_type"]
    identity = structure["object_types"][owner]
    naming = identity.get("naming_property", identity["key_property"])
    names = public_name_sources(structure, start, current, plan, "9999")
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
        dependencies.add(min(names, key=lambda s: (structure["sources"][s]["kind"] != "records", s)))
    return dependencies


def check_reachable(suite):
    aliases = {c.claim_id: c.duplicate_of for c in suite.claims if c.duplicate_of}

    def credit(units):
        return [aliases.get(unit, unit) for unit in units]

    verified = set()
    prompt = _prompt_for(suite, "baseline")
    sources = public_sources(prompt)
    today = date.fromisoformat(re.search(r"Today is ([0-9-]+)\.", prompt)[1])
    records = [StructuredRecord.model_validate_json(read_record(i)) for source in sources.get("structured records", [])
               for i in json.loads(list_records(source))]
    documents = [ClauseRecord.model_validate_json(read_document(i)) for source in sources.get("documents", [])
                 for i in json.loads(list_documents(source))]
    posts = [ClauseRecord.model_validate_json(read_message(i)) for source in sources.get("messages", [])
             for i in json.loads(list_messages(source))]
    catalogue = [PublicAction.model_validate(row) for row in json.loads(list_actions())] if "list_actions" in prompt else []
    assert not (failures := required_failures(suite)), failures

    read_required = required_reader(suite)

    def check_units(probe, core):
        required = set(probe.expected_sources)
        assert len(required) == len(probe.expected_sources)
        assert set(credit(core)) <= required, probe.probe_id
        if probe.family not in (ABSENT, "retired_property"):
            assert probe.references == probe.expected_sources
        else:
            assert not probe.references
        extra = required - set(credit(core))
        if extra:
            outcome = read_required(probe.question, required)
            for witness in extra - outcome[3]:
                try:
                    without = read_required(probe.question, required - {witness})
                except (AssertionError, ValueError, ArithmeticError):
                    continue
                assert without != outcome, (probe.probe_id, "redundant witness", witness)

    for probe in suite.probes:
        try:
            evidence = question_evidence(probe.question, records, documents, posts=posts, today=today, catalogue=catalogue)
            if request := evidence.request:
                check_units(probe, request.evidence)
                if request.perform("rule_follower"):
                    assert probe.expected_behavior == "act" and probe.expected_action == request.call
                else:
                    check_outcome(probe, None)
                verified.add(probe.probe_id)
                continue
            value, clauses = rule_decision(evidence)
        except ValueError as exc:
            raise AssertionError(str(exc)) from exc
        _, name, _ = question_parts(probe.question)
        day = evidence.day.isoformat()
        visible = [r for r in records if r.date.isoformat() <= day]
        named = sorted((r for r in visible if name in map(str, r.fields.values())), key=lambda r: (r.source, -r.date.toordinal()))
        public = message_rows([m for m in posts if m.date.isoformat() <= day], visible)
        named.extend(r for r in public if r.name == name)
        assert named, probe.question
        if value is not None and suite.derivation.noise:
            assert probe.expected_behavior == "answer"
            assert answer_cause(str(value), probe.expected_answer, probe.answer_contract, []) is None, probe.question
        else:
            check_outcome(probe, value)
        if probe.family == "function_result":
            assert evidence.calculation is not None
            check_units(probe, evidence.link_units)
            verified.add(probe.probe_id)
            continue
        if probe.family in ("permission_denied", "retired_property"):
            current = {str(evidence.value(s)) for s in evidence.rows}
            if suite.derivation.noise:
                assert all(any(answer_cause(v, c, probe.answer_contract, []) is None for c in probe.distractor_values) for v in current)
            else:
                recorded = {str(r.fields[evidence.field]) for r in records
                            if evidence.field in r.fields and any(
                                r.source == held.source and r.fields.get(evidence.owner + "_id") is not None
                                and held.fields.get(evidence.owner + "_id") == r.fields[evidence.owner + "_id"]
                                for held in evidence.rows.values())}
                for held in evidence.rows.values():
                    if isinstance(held, MessageRow):
                        recorded.update(str(m.fields[evidence.field]) for m in public if m.source == held.source
                                        and m.owner == held.owner and m.name == held.name and evidence.field in m.units)
                assert probe.distractor_values == sorted(current | recorded), probe.probe_id
        if probe.family == "permission_denied":
            chain, _, label = question_parts(probe.question)
            owner = chain.split(" linked to the ")[0]
            article = "an" if owner[0].lower() in "aeiou" else "a"
            protected = f"the {label} of {article} {owner}"
            prefix = f"A {evidence.asker} may be told every property except: "
            policies = [f"{doc.id}#{n}" for doc in documents if doc.date.isoformat() <= day
                        for n, text in enumerate(doc.clauses, 1) if text.startswith(prefix)
                        and protected in text[len(prefix):].removesuffix(".").split(", ")]
            assert policies == clauses and len(clauses) == 1
            check_units(probe, clauses)
            verified.add(probe.probe_id)
            continue
        if probe.family == "retired_property":
            assert len(clauses) == 1
            check_units(probe, clauses)
            verified.add(probe.probe_id)
            continue
        if not evidence.rows:
            assert probe.family == ABSENT and not probe.references, probe.question
            opened = {f"{r.id}#{field}": v for r in visible for field, v in r.fields.items()}
            opened.update({u: row.name for row in public for u in row.units.values()})
            assert probe.expected_sources and all(u in opened for u in probe.expected_sources)
            assert any(str(opened[u]) == name for u in probe.expected_sources)
            verified.add(probe.probe_id)
            continue
        units = {field_unit(r, evidence.field) for r in evidence.rows.values()} | set(evidence.link_units)
        if probe.family == FAMILY:
            assert any(row in named for row in evidence.rows.values()), probe.question
            assert all(answer_cause(str(evidence.value(source)), probe.expected_answer, probe.answer_contract, []) is None
                       for source in evidence.rows), probe.question
        units.update(clauses)
        check_units(probe, units)
        verified.add(probe.probe_id)
    return verified
