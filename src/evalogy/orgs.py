"""Resolve an org name (and optional factory seed) to a Blueprint.

Sits above `examples` (the authored registry) and `factory` (the seeded generator), so
imports flow one way: this module imports both; `factory` imports `examples`;
`examples` imports neither. The task and the API select an org by name here.
"""

from __future__ import annotations

import os
from pathlib import Path

from evalogy import paths
from evalogy.examples import ORGS
from evalogy.factory.generate import generate_variant
from evalogy.models import SAFE_NAME, Blueprint
from evalogy.sealing import check_suite_read


class DerivedRunError(ValueError):
    """The requested run is incompatible with a derived suite."""


def validate_derived_run(blueprint: Blueprint, *, seed: int = 0, scaffold: str = "baseline",
                         judge: str = "deterministic") -> None:
    if blueprint.derivation is None:
        return
    if seed:
        raise DerivedRunError("use seed 0: the organisation's seed was fixed at generation")
    if scaffold != "baseline":
        raise DerivedRunError(f"scaffold {scaffold!r} is unavailable for derived suites; use baseline")
    if any(claim.silo == "docs" for claim in blueprint.claims):
        raise DerivedRunError("the docs silo prompt states a precedence policy and cannot run in a derived suite")
    if judge != "deterministic":
        raise DerivedRunError("derived suites require the deterministic scorer")
    if any(p.expected_behavior == "answer" and p.answer_contract is None for p in blueprint.probes):
        raise DerivedRunError("missing answer contract: derive the suite again before running it")


def _store_dir() -> Path:
    if "EVALOGY_BLUEPRINT_DIR" in os.environ:
        return Path(os.environ["EVALOGY_BLUEPRINT_DIR"])
    return paths.suites_dir()


def org_names() -> list[str]:
    return sorted(ORGS)


def get_blueprint(name: str, seed: int = 0, *, store_dir: Path | None = None) -> Blueprint:
    """Resolve an org name to a Blueprint: a saved JSON blueprint first, else a built-in
    ORGS builder. `seed` selects a scenario-factory variant of the meridian family
    (seed 0 = the editable/canonical org); a non-zero seed is only valid for `meridian`
    and deliberately bypasses the store. `store_dir` overrides the store location for
    callers that already resolved one (e.g. app.state.blueprint_dir) instead of
    silently falling back to the process-wide EVALOGY_BLUEPRINT_DIR/EVALOGY_HOME —
    the two can disagree, and this is the only lookup path that would otherwise ignore
    an explicitly injected store."""
    if seed != 0 and name == "meridian":
        return generate_variant(seed)
    if not SAFE_NAME.fullmatch(name or ""):
        raise ValueError(f"invalid org name {name!r}")
    base = (store_dir if store_dir is not None else _store_dir()).resolve()
    path = (base / f"{name}.json").resolve()
    if base not in path.parents:                     # defense in depth: stay inside the store
        raise ValueError(f"invalid org name {name!r}")
    if path.exists():
        content = path.read_bytes()
        check_suite_read(content)
        blueprint = Blueprint.model_validate_json(content)
        if not seed:
            return blueprint
        validate_derived_run(blueprint, seed=seed)
    if seed:
        raise ValueError(f"seed addressing is only supported for 'meridian', not {name!r}")
    builder = ORGS.get(name)
    if builder is not None:
        return builder()
    raise ValueError(f"unknown org {name!r}; choose from {org_names()} or a saved blueprint")
