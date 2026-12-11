"""Folder-backed live run routes."""

from __future__ import annotations

import asyncio
import hashlib
import json
import secrets
from functools import partial

import anyio
from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from pydantic import Field

from evalogy import organisations, paths
from evalogy.api.responses import refuse_sealed
from evalogy.api.schemas import ArchiveRequest
from evalogy.api.scrub import scrub_error
from evalogy.catalog import sealed_suite
from evalogy.contract import Condition, Run, RunSpec
from evalogy.errors import SpecError
from evalogy.runner import execute, plan, run_result_payload
from evalogy.sealing import SealedSuiteError, sealed_ontology

router = APIRouter()


class RunRequest(RunSpec):
    """A run, or with `conditions` a launch: one run per condition, same model, seed, k and suite."""

    conditions: list[Condition] | None = Field(None, min_length=1, max_length=3)


@router.post("/api/runs", response_model=Run)
async def start_run(body: RunRequest, request: Request):
    spec = RunSpec(**body.model_dump(exclude={"conditions"}, exclude_none=True))
    if sealed_ontology(spec.ontology) or sealed_suite(spec.suite, request.app.state.blueprint_dir):
        refuse_sealed()
    if body.conditions:
        return await _start_launch(spec, body.conditions, request)
    planned = plan(spec, suites_dir=request.app.state.blueprint_dir)
    if not planned["ready"]:
        raise HTTPException(422, detail=planned["blockers"])

    store = request.app.state.runs
    record = store.create(planned["request"])
    job = partial(
        execute,
        record,
        planned["request"],
        store=store,
        suites_dir=request.app.state.blueprint_dir,
        eval_fn=request.app.state.folder_eval_runner,
    )
    queued = run_result_payload(record)
    await request.app.state.schedule(
        anyio.to_thread.run_sync(job)
    )
    # An inline test scheduler may already have completed the store; the launch response
    # remains the coherent queued snapshot captured before scheduling.
    return queued


async def _start_launch(spec: RunSpec, conditions: list[Condition], request: Request) -> dict:
    """Plan every condition before creating any run, then execute them one after another so
    two runs of a launch never compete for the provider. Returns the first queued run."""
    if len(set(conditions)) != len(conditions):
        raise HTTPException(422, "each condition at most once")
    launch = secrets.token_hex(6)
    base = spec.model_dump(exclude={"condition", "launch", "ontology"}, exclude_none=True)
    planned = []
    for condition in conditions:
        result = plan(RunSpec(**base, condition=condition, launch=launch), suites_dir=request.app.state.blueprint_dir)
        if not result["ready"]:
            raise HTTPException(422, detail=result["blockers"])
        planned.append(result["request"])
    store = request.app.state.runs
    records = [store.create(item) for item in planned]
    queued = run_result_payload(records[0])

    def run_all() -> None:
        for record, item in zip(records, planned, strict=True):
            try:
                execute(record, item, store=store, suites_dir=request.app.state.blueprint_dir,
                        eval_fn=request.app.state.folder_eval_runner)
            except Exception:  # noqa: BLE001 - execute records the failure; the next condition still runs
                continue

    await request.app.state.schedule(anyio.to_thread.run_sync(run_all))
    return queued


def _breakdown(record, suites_dir) -> dict | None:
    """Per family and level, for a completed run on an organisation whose stored suite is the one it ran."""
    report = record.report()
    expected = (report or {}).get("header", {}).get("blueprint_sha256")
    if report is None or not expected:
        return None
    path = (suites_dir or paths.suites_dir()) / f"{record.data['request']['suite']}.json"
    data = path.read_bytes() if path.is_file() else b""
    if hashlib.sha256(data).hexdigest() != expected:
        return None
    suite = json.loads(data)
    try:
        ontology = organisations.reference_ontology(record.data["request"]["suite"])
    except SpecError:
        ontology = None
    try:
        return organisations.breakdown(report, suite, ontology)
    except ValueError:
        # A suite derived from another ontology keeps its breakdown but has no coverage.
        return organisations.breakdown(report, suite)


@router.get("/api/runs", response_model=list[Run])
def list_runs(request: Request, include_archived: bool = False):
    """Run history with verdicts but without heavyweight reports and receipts."""
    return [
        run_result_payload(record, include_report=False)
        for record in request.app.state.runs.list(include_archived=include_archived) if not record.sealed
    ]


@router.post("/api/runs/import", response_model=Run)
async def import_run(request: Request, file: UploadFile = File(...)):
    data = await file.read()
    try:
        record = request.app.state.runs.import_log(data, allow_sealed=False)
        return run_result_payload(record)
    except SealedSuiteError:
        refuse_sealed()
    except Exception as exc:  # noqa: BLE001 — malformed uploads fail at several layers
        raise HTTPException(
            400, detail=scrub_error(f"cannot read log: {type(exc).__name__}: {exc}"),
        ) from exc


@router.post("/api/runs/{run_id}/archive", response_model=Run)
def archive_run(run_id: str, request: Request, req: ArchiveRequest = ArchiveRequest()):
    store = request.app.state.runs
    try:
        record = store.get(run_id)
    except SpecError as exc:
        raise HTTPException(404, detail=str(exc)) from exc
    if record.sealed:
        refuse_sealed(record.data.get("counts"))
    if record.data["status"] == "running":
        raise HTTPException(409, "a running evaluation cannot be archived")
    try:
        return run_result_payload(store.set_archived(run_id, req.archived))
    except SpecError as exc:
        raise HTTPException(409, detail=str(exc)) from exc


@router.get("/api/runs/{run_id}", response_model=Run)
def get_run(run_id: str, request: Request):
    try:
        record = request.app.state.runs.get(run_id)
        if record.sealed:
            refuse_sealed(record.data.get("counts"))
        payload = run_result_payload(record)
        if payload["status"] == "completed":
            payload["breakdown"] = _breakdown(record, request.app.state.blueprint_dir)
        return payload
    except SpecError as exc:
        raise HTTPException(404, detail=str(exc)) from exc


@router.get("/api/runs/{run_id}/events")
async def run_events(run_id: str, request: Request):
    """Server-Sent Events stream of run status until terminal. SSE (not WebSocket) is
    simpler and more air-gap-friendly; the FE shows live status off this."""
    from fastapi.responses import StreamingResponse

    try:
        record = request.app.state.runs.get(run_id)
        if record.sealed:
            refuse_sealed(record.data.get("counts"))
    except SpecError as exc:
        raise HTTPException(404, detail=str(exc)) from exc

    async def gen():
        for _ in range(600):  # ~10 min ceiling
            try:
                record = request.app.state.runs.get(run_id)
            except SpecError:
                yield f"event: error\ndata: {json.dumps({'error': 'unknown run'})}\n\n"
                return
            if record.sealed:
                yield 'event: error\ndata: {"error":"Organisation is sealed."}\n\n'
                return
            status = record.data["status"]
            yield f"data: {json.dumps({'status': status, 'error': record.data['error']})}\n\n"
            if status not in {"queued", "running"}:
                return
            await asyncio.sleep(1)
    return StreamingResponse(gen(), media_type="text/event-stream")
