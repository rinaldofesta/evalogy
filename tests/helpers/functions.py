"""Independent truth and eligibility for a function, using the authored JSON language."""

import json
from decimal import Decimal
from shutil import copytree

from tests.helpers.ontology import DATED_BOREA, derive, invoke, read, success

from evalogy.models import Blueprint


def oracle_function(function, structure, instances, plan, identifier, day, governance):
    owner = function["owner"]
    obj = instances[identifier]
    if obj["object_type"] != owner:
        return None

    def recorded(element, instance):
        period = element.get("period", {})
        dates = instances[instance]["dates"]
        return (period.get("start", "") <= day < period.get("end", "~")
                and any(period.get("start", "") <= when < period.get("end", "~") and when <= day
                        for source, when in dates.items() if source in element["sources"]
                        and structure["sources"][source]["kind"] != "documents"))

    read = set()

    def evaluate(expr):
        op = expr["op"]
        if op in ("difference", "ratio"):
            left, right = evaluate(expr["left"]), evaluate(expr["right"])
            if left is None or right is None or (op == "ratio" and right == 0):
                return None
            return left - right if op == "difference" else round(left / right, 6)
        targets = [identifier]
        if op != "lookup":
            link = expr["link"]
            forward = expr["direction"] == "forward"
            pairs = [(src, dst) for src, row in instances.items() for dst in row.get("links", {}).get(link, [])
                     if (src if forward else dst) == identifier]
            if not pairs or not all(recorded(structure["links"][link], src) for src, _ in pairs):
                return None
            endpoints = structure["links"][link]
            target_key = structure["object_types"][endpoints["to_type"]]["key_property"]
            target_values = {row["properties"][target_key] for dst, row in instances.items()
                             if row["object_type"] == endpoints["to_type"] and (forward or dst == identifier)
                             and any(when <= day for when in row["dates"].values())}
            for src, row in instances.items():
                if row["object_type"] != endpoints["from_type"] or (forward and src != identifier):
                    continue
                for step, ends in row.get("links", {}).items():
                    other = structure["links"][step]
                    if (step != link and other["to_type"] == endpoints["to_type"] and (forward or identifier in ends)
                            and recorded(other, src)):
                        return None
                key = structure["object_types"][row["object_type"]]["key_property"]
                for field in (row["properties"].keys() | plan.get(src, {}).keys()) - {key}:
                    prop = structure["properties"][field]
                    period = prop.get("period", {})
                    for source in prop["sources"]:
                        when = row["dates"].get(source)
                        if when is None or when > day or not period.get("start", "") <= when < period.get("end", "~"):
                            continue
                        field_value = plan.get(src, {}).get(field, {}).get(source, row["properties"].get(field))
                        if isinstance(field_value, dict):
                            field_value = field_value["binding"]
                        if field_value in target_values:
                            return None
            targets = [dst if forward else src for src, dst in pairs]
        if op == "count":
            return Decimal(len(targets))
        prop = expr["property"]
        read.add(prop)
        values = []
        for target in targets:
            row = instances[target]
            decl = structure["properties"][prop]
            if structure["object_types"][row["object_type"]]["key_property"] == prop:
                decl = {**decl, "sources": row["dates"]}
            if prop in plan.get(target, {}) or prop not in row["properties"] or not recorded(decl, target):
                return None
            values.append(Decimal(str(row["properties"][prop])))
        return {"lookup": lambda x: x[0], "sum": sum, "minimum": min, "maximum": max}[op](values)

    result = evaluate(function["expression"])
    if result is None:
        return None
    roles = set(governance.get("roles", {}))
    denied = {p["role"] for p in governance.get("permissions", {}).values() if read.intersection(p.get("except_properties", []))}
    if roles and not roles - denied:
        return None
    return format(result.normalize(), "f"), min(roles - denied) if roles else None


def build_function_case(tmp_path, functions, *, change=None, noise=0):
    ontology = copytree(DATED_BOREA / "ontology", tmp_path / "ontology")
    structure = read(ontology / "structure.json")
    governance = read(ontology / "governance.json")
    log = read(ontology / "public_source_log.json")
    clean = read(DATED_BOREA / "clean-instances.json")
    plan = read(DATED_BOREA / "conflict-plan.json")
    governance["permissions"]["P1"].pop("actions")
    log["modelling_choices"].remove("close_engagement")
    log["modelling_choices"].remove("client_total_days_sold")
    log["modelling_choices"].extend(functions)
    if change:
        before = {name for group in structure.values() for name in group}
        change(structure, governance, clean["instances"], plan["conflicts"])
        after = {name for group in structure.values() for name in group}
        log["modelling_choices"] = sorted(set(log["modelling_choices"]) - (before - after) | (after - before))
    for name, data in (("structure", structure), ("governance", governance), ("public_source_log", log),
                       ("behaviour", {"functions": functions})):
        (ontology / f"{name}.json").write_text(json.dumps(data))
    clean_file, plan_file = tmp_path / "clean.json", tmp_path / "plan.json"
    clean_file.write_text(json.dumps(clean))
    plan_file.write_text(json.dumps(plan))
    org, suite = tmp_path / "org", tmp_path / "suite.json"
    success(invoke("generate", ontology, "--clean-instances", clean_file, "--conflict-plan", plan_file, "--noise", noise, "--out", org))
    inventory = success(derive(ontology, org, suite))["inventory"]
    return Blueprint.model_validate_json(suite.read_bytes()), inventory["elements"], ontology, org
