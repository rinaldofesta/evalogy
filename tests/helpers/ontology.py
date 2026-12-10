import hashlib
import json
from pathlib import Path

from tests.helpers.cli import cli

DATED_BOREA = Path(__file__).parents[1] / "fixtures" / "borea"
BOREA = DATED_BOREA.with_name("borea-without-periods")
FAMILY = "lookup_no_link"
LINKED = "lookup_over_links"
JOIN = "join_across_sources"
ABSENT = "absent_value"
RESOLVED = "conflict_resolved"
UNRESOLVED = "conflict_unresolved"


def invoke(*args):
    return cli("ontology", *args, "--json")


def success(result):
    assert result.exit_code == 0, result.output
    return json.loads(result.output)


def generate(out, *options, ontology=BOREA / "ontology"):
    return invoke("generate", ontology, "--out", out, *options)


def read(path):
    return json.loads(path.read_bytes())


def write_ontology(directory, structure, log=None):
    directory.mkdir()
    (directory / "structure.json").write_text(json.dumps(structure))
    if log is None:
        log = read(BOREA / "structure-only/public_source_log.json")
    (directory / "public_source_log.json").write_text(json.dumps(log))
    return directory


def derive(ontology, organisation, suite):
    return invoke("derive", ontology, organisation, "--out", suite)


def oracle_value(owner, prop, values, dates, rules, entries):
    for scope in ({"property": prop}, {"object_type": owner}, "all"):
        for rule in rules.values():
            if rule["scope"] != scope:
                continue
            criterion = rule["criterion"]
            if isinstance(criterion, list):
                return next((values[source] for source in criterion if source in values), None)
            if criterion == "declared_authority":
                marked = {v for s, v in values.items() if any(isinstance(row.get(s), dict) for row in entries.values())}
                return marked.pop() if len(marked) == 1 else None
            newest = max(dates[source] for source in values)
            candidates = {value for source, value in values.items() if dates[source] == newest}
            return candidates.pop() if len(candidates) == 1 else None
    return None


def rewrite_receipt(org, changed):
    path = org / "private/digests.json"
    receipt = json.loads(path.read_bytes())
    digests = receipt["digests"]
    del digests["organisation"]
    for name, value in changed.items():
        data = value if isinstance(value, bytes) else (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()
        (org / name).write_bytes(data)
        digests[name] = hashlib.sha256(data).hexdigest()
    encoded = (json.dumps(digests, sort_keys=True, separators=(",", ":")) + "\n").encode()
    digests["organisation"] = hashlib.sha256(encoded).hexdigest()
    path.write_text(json.dumps(receipt))


def recording_dates(obj, day):
    result = {}
    for source, current in obj["dates"].items():
        days = {current} | {entry["date"] for entries in obj.get("history", {}).get(source, {}).values() for entry in entries}
        available = [d for d in days if d <= day]
        if available:
            result[source] = max(available)
    return result


def field_value(obj, plan, identifier, prop, source, day):
    current = plan.get(identifier, {}).get(prop, {}).get(source, obj["properties"].get(prop))
    if isinstance(current, dict):
        current = current["binding"]
    entries = obj.get("history", {}).get(source, {}).get(prop)
    if not entries or obj["dates"][source] <= day:
        return current
    eligible = {entry["date"]: entry["value"] for entry in entries if entry["date"] <= day}
    return eligible[max(eligible)] if eligible else None
