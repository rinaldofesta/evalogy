"""Find the public witnesses needed to join the names and keys in a probe's reads."""

from collections.abc import Iterable

from .functions import FieldRead
from .instances import CleanInstances
from .structure import Structure


def identity_witnesses(structure: Structure, clean: CleanInstances, subject: str, reads: Iterable[FieldRead],
                       *, action_key: bool = False) -> list[tuple[str, str, bool]]:
    named: set[str] = set()
    keyed = {subject} if action_key else set()
    bridged: set[str] = set()
    for origin, element, source, value in reads:
        obj = clean.instances[origin]
        identity = structure.object_types[obj.object_type]
        message = structure.sources[source].kind == "messages"
        if message:
            if identity.naming_property in obj.properties:
                named.add(origin)
            else:
                keyed.add(origin)
            if element == identity.key_property:
                bridged.add(origin)
        else:
            keyed.add(origin)
            if source in obj.name_sources(structure) and identity.naming_property in obj.properties:
                named.add(origin)
                bridged.add(origin)
        if element in structure.links:
            for target in obj.links[element]:
                other = clean.instances[target]
                far = structure.object_types[other.object_type]
                if other.properties[far.key_property] != value:
                    continue
                name = other.properties.get(far.naming_property)
                if message and name is not None and sum(
                    row.object_type == other.object_type and str(row.properties.get(far.naming_property)) == str(name)
                    for row in clean.instances.values()
                ) == 1:
                    named.add(target)
                else:
                    keyed.add(target)

    missing = ({subject} - named) | (((named | {subject}) & keyed) - bridged)
    witnesses = []
    for identifier in sorted(missing):
        obj = clean.instances[identifier]
        identity = structure.object_types[obj.object_type]
        needs_key = identifier in keyed
        if identity.key_property == identity.naming_property and identifier in named and not (action_key and identifier == subject):
            continue
        sources = obj.name_sources(structure)
        if needs_key:
            sources = {s for s in sources if structure.sources[s].kind == "records"
                       or s in structure.properties[identity.key_property].sources}
        if not sources:
            raise ValueError(f"no public evidence connects the name and key of {identifier!r}")
        witnesses.append((identifier, min(sources), needs_key))
    return witnesses
