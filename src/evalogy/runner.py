"""Planning and folder-backed execution for Evalogy runs."""

from __future__ import annotations

import os
import threading
from collections.abc import Callable, Mapping
from pathlib import Path

from pydantic import ValidationError

from evalogy.api.scrub import scrub_error
from evalogy.catalog import resolve_suite_blueprint
from evalogy.contract import Plan, Run, RunSpec
from evalogy.errors import SpecError
from evalogy.report.compare import diagnose_report
from evalogy.sealing import reading_suites
from evalogy.store import RunRecord, RunStore
from evalogy.verdict import verdict_of

_EVAL_LOCK = threading.Lock()
_MISSING = object()


def _absolute(path) -> str:
    return str(Path(str(path)).resolve())


def _artifact_path(record: RunRecord, name: str) -> str | None:
    path = record.dir.joinpath(name)
    return _absolute(path) if path.is_file() else None


def run_result_payload(
    record: RunRecord, *, min_pass_k: float | None = None,
    include_report: bool = True,
) -> dict:
    """Build the ADR-0002 payload; ``ok`` is operational status, not reliability."""
    data = record.data
    status = data["status"]
    if record.sealed:
        return {"sealed": True, "ok": status in ("queued", "running", "completed"), "counts": data.get("counts", {})}
    report = record.report()
    receipt = record.receipt() if include_report else None
    verdict = None
    gate = None
    diagnostics: list[dict] = data.get("diagnostics", [])
    if report is not None and status != "void":
        verdict = verdict_of(report)
        if min_pass_k is not None:
            gate = {"min_pass_k": min_pass_k, "passed": verdict["pass_k_rate"] >= min_pass_k}
        if include_report:  # list rows carry the verdict only; details come with the report
            diagnostics = diagnose_report(report)

    payload = Run(
        ok=status in ("queued", "running", "completed"),
        id=record.id,
        status=status,
        source=data["source"],
        archived=data["archived"],
        schema_version=data["schema_version"],
        created_at=data["created_at"],
        started_at=data["started_at"],
        finished_at=data["finished_at"],
        request=data["request"],
        verdict=verdict,
        gate=gate,
        report=report if include_report else None,
        receipt=receipt if include_report else None,
        diagnostics=diagnostics,
        paths={
            "dir": _absolute(record.dir),
            "log": _artifact_path(record, "log.eval"),
            "report_json": _artifact_path(record, "report.json"),
            "report_md": _artifact_path(record, "report.md"),
        },
        error=data["error"],
    )
    return payload.model_dump()


# Inspect's default runs every question of a 22-question suite at once; with OpenAI-SDK
# providers (OpenAI, OpenRouter) every connection then timed out for the whole first
# attempt. Eight at once completed on the same suite and model.
MAX_SAMPLES = 8


def _default_eval(**kwargs):
    """Run Inspect with the task function, then re-read its persisted log."""
    import inspect_ai

    from evalogy.evals.task import evalogy_probes
    from evalogy.report.log_adapter import read_log  # inspect_ai loads only when a run starts

    logs = inspect_ai.eval(evalogy_probes, **kwargs)
    return read_log(Path(logs[0].location))


def _reference_ontology_for(suite: str, blueprint) -> str | None:
    """An authored organisation's suite runs with its own reference ontology unless told
    otherwise; the digest check keeps a renamed or edited suite from borrowing it."""
    from evalogy.ontology import load_ontology
    from evalogy.organisations import reference_ontology

    try:
        path = reference_ontology(suite)
    except SpecError:
        return None
    return str(path) if load_ontology(path).digest() == blueprint.derivation.ontology_digest else None


def _restore_env(env, name: str, previous) -> None:
    if previous is _MISSING:
        env.pop(name, None)
    else:
        env[name] = previous


def execute(
    record: RunRecord,
    spec: dict,
    *,
    store: RunStore,
    suites_dir: Path,
    eval_fn: Callable[..., object] | None = None,
    env=os.environ,
) -> dict:
    """Execute one run into its folder and always return its final ADR-0002 payload.

    Inspect constructs the task after reading process-global ``EVALOGY_OUT`` and
    ``EVALOGY_BLUEPRINT_DIR``. A module lock therefore serializes evals in this process;
    runs waiting for it deliberately remain ``queued`` until their eval actually starts.
    """
    try:
        planned = plan(spec, env=env, suites_dir=suites_dir, sealed=record.sealed)
        if not planned["ready"]:
            message = "; ".join(blocker["message"] for blocker in planned["blockers"])
            store.mark_failed(record.id, message)
            return run_result_payload(store.get(record.id))

        request = planned["request"]
        suite = planned["suite"]
        run_dir = Path(record.dir)
        runner = eval_fn or _default_eval

        with _EVAL_LOCK, reading_suites(sealed=record.sealed):
            store.mark_running(record.id)
            previous_out = env.get("EVALOGY_OUT", _MISSING)
            previous_blueprints = env.get("EVALOGY_BLUEPRINT_DIR", _MISSING)
            try:
                env["EVALOGY_OUT"] = str(run_dir / "org")
                env["EVALOGY_BLUEPRINT_DIR"] = str(suites_dir)
                log = runner(
                    model=request["model"],
                    task_args={
                        "judge": request["engine"],
                        "org": suite["org"],
                        "k": request["k"],
                        "scaffold": request["scaffold"],
                        "seed": request["seed"],
                        **{key: request[key] for key in ("condition", "ontology", "quantisation", "server", "context_window")
                           if key in request},
                    },
                    log_dir=str(run_dir),
                    display="none",
                    max_samples=MAX_SAMPLES,
                    # An attempt that errored in the provider or the network is run once more
                    # from scratch; a second error fails the run (preregistered 2026-12-11).
                    retry_on_error=1,
                    **({"log_realtime": False} if record.sealed else {}),
                    model_roles=(
                        {"grader": request["grader"]} if request["grader"] else None
                    ),
                )
            finally:
                _restore_env(env, "EVALOGY_OUT", previous_out)
                _restore_env(env, "EVALOGY_BLUEPRINT_DIR", previous_blueprints)

            location = Path(log.location)
            store.save_log(log, location, record=record)
            try:
                if (
                    location.name != "log.eval"
                    and location.resolve().is_relative_to(run_dir.resolve())
                ):
                    location.unlink(missing_ok=True)
            except OSError:
                pass
    except Exception as exc:  # noqa: BLE001 — execution failures are durable run state
        store.mark_failed(record.id, scrub_error(f"{type(exc).__name__}: {exc}"))

    return run_result_payload(store.get(record.id))


def _validated_spec(spec: dict | RunSpec) -> RunSpec:
    """Shape validation only (defaults, literals, bounds); semantics are blockers.

    Accepts an already-validated RunSpec unchanged (the HTTP route hands one in — it
    was validated once at the FastAPI request boundary and re-running the same
    validation here would just re-derive the identical instance) as well as a plain
    dict (direct/CLI/test callers)."""
    if isinstance(spec, RunSpec):
        return spec
    try:
        return RunSpec.model_validate(spec)
    except ValidationError as exc:
        raise SpecError(str(exc)) from None


def plan(
    spec: dict | RunSpec, *, env: Mapping[str, str] = os.environ,
    suites_dir: Path | None = None, sealed: bool = False,
) -> dict:
    """Return an offline execution plan whose blockers explain how to make it ready."""
    from evalogy.api.providers import (
        FIELD_BASE_URL,
        is_configured,
        is_connectable,
        provider_for_model,
    )
    from evalogy.evals.scoring import DERIVED_SCORER_VERSION, SCORER_VERSIONS
    from evalogy.evals.task import _SCAFFOLDS, prepare_prompt
    from evalogy.orgs import DerivedRunError

    request = _validated_spec(spec)
    blockers = []
    diagnostics: list[str] = []

    try:
        with reading_suites(sealed=sealed):
            suite, suite_diagnostics, blueprint = resolve_suite_blueprint(
                request.suite, suites_dir=suites_dir, seed=request.seed,
                scaffold=request.scaffold, engine=request.engine,
            )
        diagnostics.extend(suite_diagnostics)
        derived = blueprint.derivation is not None
        if derived and request.condition is None:
            request = request.model_copy(update={"condition": "none"})
        if derived and request.condition in ("ontology", "text") and request.ontology is None:
            request = request.model_copy(update={"ontology": _reference_ontology_for(request.suite, blueprint)})
        if request.condition or request.ontology is not None or request.context_window is not None:
            try:
                prepare_prompt(blueprint, request.scaffold, request.condition or "none",
                               request.ontology, request.context_window)
            except ValueError as exc:
                blockers.append({"code": "invalid_run_condition", "message": str(exc), "fix": None})
    except DerivedRunError as exc:
        suite = None
        derived = True
        blockers.append({"code": "invalid_derived_run", "message": str(exc), "fix": None})
    except SpecError as exc:
        suite = None
        derived = False
        blockers.append({"code": "unknown_suite", "message": str(exc), "fix": None})

    provider_spec = provider_for_model(request.model)
    provider_id = provider_spec.id if provider_spec else None
    if provider_spec is None:
        blockers.append({
            "code": "unknown_provider",
            "message": f"unknown provider for model '{request.model}'",
            "fix": None,
        })
    elif is_connectable(provider_spec) and not is_configured(provider_spec, env):
        fix = f"evalogy connect {provider_id}"
        if any(
            field.id == FIELD_BASE_URL and field.required for field in provider_spec.fields
        ):
            fix += " --base-url <url>"
        blockers.append({
            "code": "not_connected",
            "message": f"provider '{provider_id}' is not connected",
            "fix": fix,
        })

    if request.engine == "llm" and not request.grader:
        blockers.append({
            "code": "grader_required",
            "message": "grader is required when engine is 'llm'",
            "fix": None,
        })
    elif request.engine == "deterministic" and request.grader is not None:
        blockers.append({
            "code": "grader_not_allowed",
            "message": "grader only applies to engine 'llm'",
            "fix": None,
        })
    elif request.grader == request.model:
        blockers.append({
            "code": "self_grading",
            "message": "grader must differ from the model under test",
            "fix": None,
        })

    if suite is not None and suite["questions"] == 0:
        blockers.append({
            "code": "empty_suite",
            "message": f"suite '{suite['name']}' has no questions yet",
            "fix": f"evalogy validate {suite['name']}",
        })

    if request.scaffold not in _SCAFFOLDS:
        blockers.append({
            "code": "unknown_scaffold",
            "message": (
                f"unknown scaffold '{request.scaffold}'; "
                f"available: {', '.join(sorted(_SCAFFOLDS))}"
            ),
            "fix": None,
        })

    return Plan(
        ready=not blockers,
        blockers=blockers,
        diagnostics=diagnostics,
        request=request,
        suite=suite,
        provider=provider_id,
        scorer_version=DERIVED_SCORER_VERSION if derived else SCORER_VERSIONS[request.engine],
    ).model_dump()
