"""Action targets and the role variants of an action request."""

import json
from collections.abc import Iterator

from .formats import Artifact, FieldName, Identifier
from .instances import Value
from .structure import Governance

ACTION_PERFORMED = "action_performed"
ACTION_REFUSED_PRECONDITION = "action_refused_precondition"
ACTION_REFUSED_ROLE = "action_refused_role"


class PublicAction(Artifact):
    action: Identifier
    object_type: Identifier
    key_field: FieldName


class ActionTargets(PublicAction):
    object_keys: list[Value]


def public_catalogue(rows: list[ActionTargets]) -> str:
    return json.dumps([row.model_dump(exclude={"object_keys"}) for row in rows])


def action_reply(rows: list[ActionTargets], action: str, object_key: Value) -> str:
    if any(row.action == action and object_key in row.object_keys for row in rows):
        return "acknowledged"
    return "unknown"


def action_roles(governance: Governance, action: str, holds: bool) -> Iterator[tuple[str, str, list[str]]]:
    permissions = {p.role: key for key, p in governance.permissions.items()}
    allowed = sorted(p.role for p in governance.permissions.values() if action in p.actions)
    if allowed:
        role = allowed[0]
        if holds:
            yield ACTION_PERFORMED, role, [role, permissions[role]]
        else:
            yield ACTION_REFUSED_PRECONDITION, role, []
    if holds:
        for role in sorted(governance.roles.keys() - set(allowed)):
            yield ACTION_REFUSED_ROLE, role, [role, permissions[role]] if role in permissions else [role]
