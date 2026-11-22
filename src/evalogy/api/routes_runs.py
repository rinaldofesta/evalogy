"""Folder-backed live run routes."""

from __future__ import annotations

import asyncio
import json
from functools import partial

import anyio
from fastapi import APIRouter, File, HTTPException, Request, UploadFile

from evalogy.api.responses import refuse_sealed
from evalogy.api.schemas import ArchiveRequest
from evalogy.api.scrub import scrub_error
from evalogy.catalog import sealed_suite
from evalogy.contract import Run, RunSpec
from evalogy.errors import SpecError
from evalogy.runner import execute, plan, run_result_payload
from evalogy.sealing import SealedSuiteError, sealed_ontology

router = APIRouter()


@router.post("/api/runs", response_model=Run)
async def start_run(spec: RunSpec, request: Request):
    if sealed_ontology(spec.ontology) or sealed_suite(spec.suite, request.app.state.blueprint_dir):
        refuse_sealed()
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
        return run_result_payload(record)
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
