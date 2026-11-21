import hashlib
import json
import re
from pathlib import Path

from tests.helpers.cli import cli

BOREA = Path(__file__).parents[1] / "fixtures" / "borea"
FAMILY = "lookup_no_link"
RESOLVED = "conflict_resolved"
UNRESOLVED = "conflict_unresolved"


def invoke(*args):
    return cli("ontology", *args, "--json")


def success(result):
    assert result.exit_code == 0, result.output
    return json.loads(result.output)


def derive(ontology, organisation, suite):
    return invoke("derive", ontology, organisation, "--out", suite)


def question_parts(question):
    match = re.fullmatch(r'What is the (.+?) of the (.+?) named (".*")\?', question)
    assert match, question
    label, owner, name = match.groups()
    return owner, json.loads(name), label


def oracle_value(owner, prop, values, dates, rules):
    for scope in ({"property": prop}, {"object_type": owner}, "all"):
        for rule in rules.values():
            if rule["scope"] != scope:
                continue
            criterion = rule["criterion"]
            if isinstance(criterion, list):
                return next((values[source] for source in criterion if source in values), None)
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
