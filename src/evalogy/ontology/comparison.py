"""Measure recovered reference elements from evidence and translated declarations."""

from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, replace
from fractions import Fraction

from .alignment import Evidence, Match, align
from .built import BuiltOntology
from .formats import Artifact
from .organisation import VerifiedOrganisation
from .structure import (
    Action,
    Binary,
    Count,
    Element,
    Function,
    Link,
    ObjectType,
    ObjectTypeScope,
    OneOf,
    Ontology,
    Permission,
    PrecedenceRule,
    Property,
    PropertyScope,
    Source,
    Term,
    Traversal,
    normal_form,
)

_LAYERS = {"sources": "structure", "object_types": "structure", "properties": "structure", "links": "structure",
           "functions": "behaviour", "actions": "behaviour", "roles": "governance", "permissions": "governance",
           "precedence_rules": "governance", "period_boundaries": "governance"}
_OUTCOMES = ("found", "aligned_different", "ambiguous", "split", "merged", "missed")
Translate = Callable[[str], str]


def _groups(ontology: Ontology) -> dict[str, Mapping[str, Element]]:
    structure, behaviour, governance = ontology.structure, ontology.behaviour, ontology.governance
    return {
        "sources": structure.sources, "object_types": structure.object_types,
        "properties": structure.properties, "links": structure.links,
        "actions": behaviour.actions if behaviour else {}, "functions": behaviour.functions if behaviour else {},
        "roles": governance.roles if governance else {}, "permissions": governance.permissions if governance else {},
        "precedence_rules": governance.precedence_rules if governance else {}, "period_boundaries": {},
    }


def _expression(fn: Function, translate: Translate) -> str:
    def term(t: Term) -> Term:
        fields: dict[str, str] = {}
        if isinstance(t, Traversal):
            fields["link"] = translate(t.link)
        if not isinstance(t, Count):
            fields["property"] = translate(t.property)
        return t.model_copy(update=fields)

    expr = fn.expression
    if isinstance(expr, Binary):
        return normal_form(expr.model_copy(update={"left": term(expr.left), "right": term(expr.right)}))
    return normal_form(term(expr))


def _fields(element: Element, translate: Translate) -> dict[str, object]:
    period = element.period
    fields: dict[str, object] = {"period.start": period.start if period else None,
                                 "period.end": period.end if period else None}
    if isinstance(element, Property):
        fields.update(owner=translate(element.owner), value_type=(
            frozenset(element.value_type.one_of) if isinstance(element.value_type, OneOf) else element.value_type))
    elif isinstance(element, Link):
        fields.update(from_type=translate(element.from_type), to_type=translate(element.to_type),
                      cardinality=element.cardinality)
    elif isinstance(element, ObjectType):
        fields.update(key_property=translate(element.key_property), naming_property=translate(element.naming_property))
    elif isinstance(element, Source):
        fields["kind"] = element.kind
    elif isinstance(element, Action):
        fields.update(owner=translate(element.owner))
        fields["precondition.property"] = translate(element.precondition.property)
        fields["precondition.values"] = frozenset(element.precondition.values)
    elif isinstance(element, Permission):
        fields.update(role=translate(element.role), except_properties=frozenset(map(translate, element.except_properties)),
                      actions=frozenset(map(translate, element.actions)))
    elif isinstance(element, PrecedenceRule):
        scope = element.scope
        fields["scope"] = (("property", translate(scope.property)) if isinstance(scope, PropertyScope) else
                           ("object_type", translate(scope.object_type)) if isinstance(scope, ObjectTypeScope) else scope)
        criterion = element.criterion
        fields["criterion"] = tuple(map(translate, criterion)) if isinstance(criterion, list) else criterion
    elif isinstance(element, Function):
        fields.update(owner=translate(element.owner), value_type=element.value_type,
                      expression=_expression(element, translate))
    return fields


def _operands(fn: Function, translate: Translate) -> tuple[str, frozenset[str], frozenset[str]]:
    links = {t.link for t in fn.terms() if isinstance(t, Traversal)}
    return translate(fn.owner), frozenset(map(translate, links)), frozenset(map(translate, fn.properties_read()))


def _functions(reference: dict[str, Function], built: dict[str, Function], translate: Translate) -> dict[str, Match]:
    matches: dict[str, Match] = {}
    available = set(built)
    for signature in (_expression, _operands):
        exact = signature is _expression
        refs: dict[object, list[str]] = defaultdict(list)
        builds: dict[object, list[str]] = defaultdict(list)
        for r in reference.keys() - matches.keys():
            refs[signature(reference[r], str)].append(r)
        for b in available:
            builds[signature(built[b], translate)].append(b)
        for key, names in refs.items():
            choices = sorted(builds[key])
            if not choices:
                continue
            available.difference_update(choices)
            for r in names:
                if len(choices) == len(names) == 1:
                    matches[r] = Match("found" if exact else "aligned_different",
                                       "Equal normal form" if exact else "Same operands, different expression",
                                       partner=choices[0])
                else:
                    matches[r] = Match("ambiguous", "Function content has multiple possible partners", candidates=choices)
    return {r: matches.get(r, Match("missed", "No matching translated function")) for r in reference}


@dataclass(kw_only=True)
class ElementResult(Match):
    kind: str
    layer: str


class Unmatched(Artifact):
    kind: str
    layer: str
    evidence: list[str]


class Comparison(Artifact):
    ok: bool = True
    reference_digest: str
    organisation_digest: str
    threshold: str
    margin: str
    layers: dict[str, dict[str, int]]
    kinds: dict[str, dict[str, int]]
    elements: dict[str, ElementResult]
    unmatched: dict[str, Unmatched]
    unknown_units: dict[str, list[str]]
    coverage: list[str]

    def render(self) -> str:
        lines = [f"Evidence threshold {self.threshold}, ambiguity margin {self.margin}",
                 "group reference built " + " ".join(_OUTCOMES) + " unmatched"]
        for groups in (self.layers, self.kinds):
            for name, counts in groups.items():
                lines.append(name + " " + " ".join(str(counts[k]) for k in ("reference", "built", *_OUTCOMES, "unmatched")))
        for name, row in self.elements.items():
            detail = ", ".join(row.differences or row.candidates)
            partner = f" -> {row.partner}" if row.partner else ""
            lines.append(f"{name}{partner}: {row.outcome} ({row.reason}{', ' + detail if detail else ''})")
        for name, item in self.unmatched.items():
            lines.append(f"{name}: unmatched ({', '.join(item.evidence)})")
        for name, units in self.unknown_units.items():
            lines.append(f"{name}: unknown units ({', '.join(units)})")
        lines.append("Coverage: " + ", ".join(self.coverage))
        return "\n".join(lines)


def check_thresholds(threshold: Fraction, margin: Fraction) -> None:
    if not 0 < threshold <= 1 or not 0 <= margin <= 1:
        raise ValueError("threshold must be in (0, 1] and margin in [0, 1]")


@dataclass
class EvidenceView:
    """Reference and built evidence per alignable kind, canonicalised for exact noise copies."""

    refs: dict[str, Mapping[str, Element]]
    builds: dict[str, Mapping[str, Element]]
    evidence: Evidence
    submitted: Evidence
    unknown: dict[str, list[str]]


def canonical_unit(organisation: VerifiedOrganisation) -> Callable[[str], str]:
    original = organisation.effects.duplicates

    def canonical(unit: str) -> str:
        record, _, field = unit.partition("#")
        return original.get(record, record) + "#" + field

    return canonical


def evidence_view(reference: Ontology, organisation: VerifiedOrganisation, built: BuiltOntology) -> EvidenceView:
    canonical = canonical_unit(organisation)
    evidence: Evidence = defaultdict(set)
    known = set()
    for entry in organisation.manifest.lineage:
        evidence[entry.element].add(canonical(entry.evidence_unit))
        known.add(entry.evidence_unit)
    unknown = {name: sorted(units - known) for name, units in built.evidence.items() if units - known}
    submitted = {name: {canonical(unit) if unit in known else unit for unit in units} for name, units in built.evidence.items()}
    for name, units in unknown.items():
        owner, boundary, _ = name.partition("@")
        if boundary:
            submitted[owner].update(units)
    return EvidenceView(_groups(reference), _groups(built.ontology), evidence, submitted, unknown)


def align_evidence(view: EvidenceView, threshold: Fraction, margin: Fraction) -> dict[str, Match]:
    matches: dict[str, Match] = {}
    for kind in _LAYERS.keys() - {"functions", "period_boundaries"}:
        matches.update(align({r: view.evidence[r] for r in view.refs[kind]},
                             {b: view.submitted[b] for b in view.builds[kind]}, threshold, margin))
    return matches


def compare_ontologies(reference: Ontology, organisation: VerifiedOrganisation, built: BuiltOntology, *,
                       threshold: Fraction, margin: Fraction) -> Comparison:
    check_thresholds(threshold, margin)
    view = evidence_view(reference, organisation, built)
    refs, builds, submitted, unknown = view.refs, view.builds, view.submitted, view.unknown
    matches = align_evidence(view, threshold, margin)
    translation = {m.partner: r for r, m in matches.items() if m.partner is not None}

    def translate(identifier: str) -> str:
        return translation.get(identifier, "#" + identifier)

    ref_functions = reference.behaviour.functions if reference.behaviour else {}
    built_functions = built.ontology.behaviour.functions if built.ontology.behaviour else {}
    matches.update(_functions(ref_functions, built_functions, translate))
    elements = {}
    for kind, declarations in refs.items():
        if kind == "period_boundaries":
            continue
        for r, element in declarations.items():
            match = matches[r]
            b = match.partner
            if b is not None:
                expected, actual = _fields(element, str), _fields(builds[kind][b], translate)
                differences = sorted(k for k in expected if expected[k] != actual[k])
                if isinstance(element, Link) and expected["from_type"] != expected["to_type"] and (
                    expected["from_type"], expected["to_type"]) == (actual["to_type"], actual["from_type"]):
                    differences.append("direction")
                if differences:
                    match = replace(match, outcome="aligned_different", reason="Typed content differs", differences=differences)
            elements[r] = ElementResult(**asdict(match), kind=kind, layer=_LAYERS[kind])
            for bound in ("start", "end"):
                if element.period and getattr(element.period, bound):
                    boundary = f"{r}@{bound}"
                    partner = f"{b}@{bound}" if b is not None and f"{b}@{bound}" in submitted else None
                    elements[boundary] = ElementResult(**asdict(replace(match, partner=partner,
                        reason=f"Follows {r} and its {bound} date")), kind="period_boundaries", layer="governance")
    assigned = {row.partner for row in elements.values() if row.partner is not None}
    unmatched = {}
    counts = {kind: dict.fromkeys(("reference", "built", *_OUTCOMES, "unmatched"), 0) for kind in _LAYERS}
    for row in elements.values():
        counts[row.kind]["reference"] += 1
        counts[row.kind][row.outcome] += 1
    for kind, declarations in builds.items():
        names = declarations.keys() if kind != "period_boundaries" else {b for b in submitted if "@" in b}
        for b in names:
            counts[kind]["built"] += 1
            if b not in assigned:
                unmatched[b] = Unmatched(kind=kind, layer=_LAYERS[kind], evidence=sorted(built.evidence[b]))
                counts[kind]["unmatched"] += 1
    layers = {layer: {k: sum(c[k] for kind, c in counts.items() if _LAYERS[kind] == layer)
                      for k in counts["sources"]} for layer in ("structure", "behaviour", "governance")}
    return Comparison(reference_digest=reference.digest(), organisation_digest=organisation.digest,
                      threshold=str(threshold), margin=str(margin), layers=layers, kinds=counts,
                      elements=dict(sorted(elements.items())), unmatched=dict(sorted(unmatched.items())),
                      unknown_units=dict(sorted(unknown.items())), coverage=sorted(r for r, m in elements.items() if m.outcome == "found"))
