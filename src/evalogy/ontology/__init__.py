"""Typed ontologies for derived evaluation suites."""

import json
from datetime import date
from pathlib import Path

from pydantic import ValidationError

from .structure import ObjectTypeScope, Ontology, PrecedenceRule, PropertyScope, Scope, in_force_on


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"repeated identifier or field {key!r}")
        result[key] = value
    return result


def read_document(path: Path) -> object:
    try:
        if not path.is_file():
            raise ValueError("cannot read: expected a regular file")
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)
    except OSError as exc:
        raise ValueError(f"cannot read {path}: {exc.strerror}") from exc
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path}: invalid UTF-8 at byte {exc.start}") from exc
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


def load_ontology(path: Path) -> Ontology:
    documents = {name: read_document(path / f"{name}.json") for name in ("structure", "public_source_log")}
    for name in ("governance", "behaviour"):
        optional = path / f"{name}.json"
        if optional.exists():
            documents[name] = read_document(optional)
            if documents[name] is None:
                raise ValueError(f"{optional}: expected an object")
    try:
        expected = {f"{name}.json" for name in documents}
        for entry in path.iterdir():
            if entry.name not in expected:
                raise ValueError(f"unexpected file: {entry}")
    except OSError as exc:
        raise ValueError(f"cannot read {path}: {exc.strerror}") from exc
    try:
        return Ontology.model_validate(documents)
    except ValidationError as exc:
        messages = []
        for issue in exc.errors(include_input=False, include_url=False):
            loc = issue["loc"]
            location = f"{loc[0]}.json: {'.'.join(map(str, loc[1:]))}" if loc else ""
            messages.append(f"{location} {issue['msg']}".strip())
        raise ValueError("\n".join(messages)) from exc


def applicable_precedence_rule(ontology: Ontology, property_id: str, day: date) -> tuple[str, PrecedenceRule] | None:
    prop = ontology.structure.properties[property_id]
    owner = prop.owner
    if not in_force_on(prop.period or ontology.structure.object_types[owner].period, day):
        return None
    if ontology.governance is not None:
        scopes: tuple[Scope, ...] = (PropertyScope(property=property_id), ObjectTypeScope(object_type=owner), "all")
        for scope in scopes:
            for name, rule in ontology.governance.precedence_rules.items():
                if rule.scope == scope and in_force_on(rule.period, day):
                    return name, rule
    return None


def rule_context(ontology: Ontology, prop: str, winner: PrecedenceRule, day: date, first_day: date) -> tuple[bool, list[str]]:
    """Account for the other rules a reader sees on opening the winning rule's evidence."""
    if ontology.governance is None:
        return False, []
    rules = ontology.governance.precedence_rules
    scopes = [prop, ontology.structure.properties[prop].owner, None]
    applicable = {r.scope_id for r in rules.values() if r.scope_id in scopes and in_force_on(r.period, day)}
    order = len(applicable) > 1
    if not order and not in_force_on(winner.period, first_day):
        return False, []
    # Opening the initial handbook can also expose a narrower rule whose end was published separately.
    initial = {r.scope_id for r in rules.values() if in_force_on(r.period, first_day)}
    obsolete = initial.intersection(scopes[:scopes.index(winner.scope_id)]) - applicable
    if initial.intersection(scopes) - applicable - obsolete:
        order = True
    ends = [end for end in ended_rules(ontology, prop, day, first_day) if rules[end.removesuffix("@end")].scope_id in obsolete]
    return order, ends


def ended_rules(ontology: Ontology, prop: str, day: date, first_record: date) -> list[str]:
    """The last published end in each covering scope explains why no rule there still applies."""
    latest: dict[str | None, tuple[date, str]] = {}
    if ontology.governance:
        for name, rule in ontology.governance.precedence_rules.items():
            if rule.scope_id in (None, prop, ontology.structure.properties[prop].owner):
                if rule.period and rule.period.end and first_record < rule.period.end <= day:
                    end = rule.period.end
                    if rule.scope_id not in latest or latest[rule.scope_id][0] < end:
                        latest[rule.scope_id] = end, name
    return sorted(name + "@end" for _, name in latest.values())
