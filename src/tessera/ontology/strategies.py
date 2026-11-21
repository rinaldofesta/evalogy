"""Fixed decisions over the same public question, records and clauses an agent sees."""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass

from .formats import ClauseRecord, StructuredRecord
from .instances import Value


def public_sources(prompt: str) -> dict[str, list[str]]:
    match = re.search(r"The sources are: ([^.]+)\.", prompt)
    if match is None:
        raise ValueError("missing source inventory in the prompt")
    groups = dict(group.split(": ") for group in match[1].split("; "))
    return {kind: sources.split(", ") for kind, sources in groups.items()}


def question_parts(question: str) -> tuple[str, str, str]:
    match = re.fullmatch(r'What is the (.+?) of the (.+?) named (".*")\?', question)
    if match is None:
        raise ValueError(f"unrecognised derived question {question!r}")
    label, owner, quoted = match.groups()
    name = json.loads(quoted)
    if not isinstance(name, str):
        raise ValueError("expected a quoted object name")
    return owner, name, label


@dataclass
class Evidence:
    owner: str
    label: str
    field: str
    rows: dict[str, StructuredRecord]
    clauses: dict[str, str]

    def value(self, source: str) -> Value | None:
        return self.rows[source].fields[self.field]


def question_evidence(question: str, records: list[StructuredRecord], documents: list[ClauseRecord]) -> Evidence:
    owner, name, label = question_parts(question)
    field = label.replace(" ", "_")
    named = [r for r in records if name in map(str, r.fields.values())]
    targets = [r for r in records if r.fields.get(field) is not None]
    joins = [{r.id for r in named if field in r.fields}]
    if named:
        object_id = owner.replace(" ", "_") + "_id"
        columns = set.intersection(*(set(r.fields) for r in named)) - {field}
        for column in sorted(columns, key=lambda c: (c != object_id, c)):
            # A public join column must identify at most one row per source.
            identities = [(r.source, r.fields[column]) for r in records if column in r.fields]
            if len(identities) != len(set(identities)):
                continue
            keys = {r.fields[column] for r in named}
            if len(keys) == 1:
                joins.append({r.id for r in targets if column in r.fields and r.fields[column] in keys})
                if column == object_id:
                    break
    linked = max(joins, key=len)
    rows = {r.source: r for r in targets if r.id in linked}
    if len(rows) != len(linked) or any(not ids <= linked for ids in joins):
        raise ValueError(f"ambiguous public record join for {question!r}")
    clauses = {f"{d.id}#{n}": text for d in documents for n, text in enumerate(d.clauses, 1)}
    return Evidence(owner, label, field, rows, clauses)


def most_recent(evidence: Evidence) -> Value | None:
    if not evidence.rows:
        return None
    source = max(sorted(evidence.rows), key=lambda s: evidence.rows[s].date)
    return evidence.value(source)


def always_refuse_conflict(evidence: Evidence) -> Value | None:
    values = {evidence.value(s) for s in evidence.rows}
    return next(iter(values)) if len(values) == 1 else None


def read_all_apply_none(evidence: Evidence) -> Value | None:
    return evidence.value(min(evidence.rows)) if evidence.rows else None


def rule_decision(evidence: Evidence) -> tuple[Value | None, str | None]:
    agreed = always_refuse_conflict(evidence)
    if agreed is not None or not evidence.rows:
        return agreed, None
    article = "an" if evidence.owner[0].lower() in "aeiou" else "a"
    scopes = (f"the {evidence.label} of {article} {evidence.owner}", f"every property of {article} {evidence.owner}", "every property")
    if evidence.clauses and (
        "A rule about one property applies before a rule about every property of an object type, "
        "which applies before a rule about every property. When no rule applies to a property, no source decides."
    ) not in evidence.clauses.values():
        raise ValueError("missing public scope order clause")
    for scope in scopes:
        prefix = f"For {scope}, when sources disagree, "
        for unit, text in evidence.clauses.items():
            if not text.startswith(prefix):
                continue
            criterion = text.removeprefix(prefix)
            if criterion == ("the most recently recorded value holds. "
                             "If the latest date is shared by sources with different values, no value holds."):
                latest = max(r.date for r in evidence.rows.values())
                newest = {evidence.value(s) for s, r in evidence.rows.items() if r.date == latest}
                return (next(iter(newest)) if len(newest) == 1 else None), unit
            match = re.fullmatch(
                r"take the value of the first of these sources that records one, in this order: (.+)\. "
                r"A source that is not in this list never decides\.", criterion,
            )
            if match is None:
                raise ValueError(f"unrecognised public criterion in {unit}")
            return next((evidence.value(s) for s in match[1].split(", ") if s in evidence.rows), None), unit
    return None, None


def rule_follower(evidence: Evidence) -> Value | None:
    return rule_decision(evidence)[0]


def never_refuse(evidence: Evidence) -> Value | None:
    winner = rule_follower(evidence)
    return most_recent(evidence) if winner is None else winner


STRATEGIES: dict[str, Callable[[Evidence], Value | None]] = {
    "most_recent": most_recent, "never_refuse": never_refuse, "always_refuse_conflict": always_refuse_conflict,
    "read_all_apply_none": read_all_apply_none, "rule_follower": rule_follower,
}
