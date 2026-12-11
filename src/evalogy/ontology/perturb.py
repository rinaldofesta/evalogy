"""Controlled perturbations of a reference ontology into built ontologies with lineage."""

import json
from collections import defaultdict
from collections.abc import Iterable
from copy import deepcopy
from pathlib import Path

_REFERENCE_FIELDS = {
    "owner", "role", "from_type", "to_type", "key_property", "naming_property", "property",
    "link", "sources", "except_properties", "actions", "object_type", "documents_source",
}


class ReferenceBuilder:
    """A submission that cites exactly the reference evidence, until a perturbation changes it."""

    def __init__(self, reference: Path, lineage: Iterable[tuple[str, str]]):
        self.files = {p.stem: json.loads(p.read_bytes()) for p in reference.glob("*.json")}
        self.files["public_source_log"] = {"public_sources": {}, "modelling_choices": []}
        self.groups = {
            group: members for layer in ("structure", "behaviour", "governance")
            for group, members in self.files.get(layer, {}).items() if isinstance(members, dict)
        }
        for members in self.groups.values():
            for element in members.values():
                element.pop("public_source", None)
        self.evidence: defaultdict[str, set[str]] = defaultdict(set)
        for element, unit in lineage:
            self.evidence[element].add(unit)

    def subset(self, element: str, size: int) -> None:
        self.evidence[element] = set(sorted(self.evidence[element])[:size])

    def split(self, element: str, other: str) -> None:
        self.groups["properties"][other] = deepcopy(self.groups["properties"][element])
        self.evidence[other] = set(sorted(self.evidence[element])[::2])
        self.evidence[element] -= self.evidence[other]

    def merge(self, element: str, other: str) -> None:
        self.evidence[element].update(self.evidence.pop(other))
        for bound in ("@start", "@end"):
            self.evidence.pop(other + bound, None)
        del self.groups["properties"][other]

    def unreferenced(self, name: str) -> bool:
        """True when no declaration mentions the name except the one that declares it."""
        return json.dumps(self.files).count(f'"{name}"') == 1

    def write(self, directory: Path, *, rename: bool = False, reorder: bool = False) -> dict[str, str]:
        directory.mkdir(exist_ok=True, parents=True)
        ids = sorted(name for members in self.groups.values() for name in members)
        mapping = {name: f"id{len(ids)-i}" if rename else name for i, name in enumerate(ids)}

        def translate(value: object, field: str = "") -> object:
            if isinstance(value, dict):
                items = list(value.items())
                if reorder:
                    items.reverse()
                return {(mapping.get(k, k) if field in self.groups else k): translate(v, k) for k, v in items}
            if isinstance(value, list):
                return [translate(v, "sources" if field == "criterion" else field) for v in value]
            if isinstance(value, str) and field in _REFERENCE_FIELDS:
                return mapping.get(value, value)
            return value

        files = translate(self.files)
        assert isinstance(files, dict)
        files["lineage"] = [{"element": mapping[name] + at + bound, "evidence_unit": unit}
                            for element, units in sorted(self.evidence.items())
                            for name, at, bound in [element.partition("@")]
                            for unit in sorted(units)]
        if reorder:
            files["lineage"].reverse()
        for name, data in files.items():
            (directory / f"{name}.json").write_text(json.dumps(data))
        return mapping
