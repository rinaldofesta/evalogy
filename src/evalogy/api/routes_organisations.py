"""Organisations, the per-family view of a run, and launches of several run conditions."""

from __future__ import annotations

import hashlib
import json
import secrets

import anyio
from fastapi import APIRouter, HTTPException, Request
from pydantic import Field

from evalogy import organisations, paths
from evalogy.api import responses as R
from evalogy.catalog import sealed_suite
from evalogy.contract import Condition, Run, RunSpec
from evalogy.errors import SpecError
from evalogy.runner import execute, plan, run_result_payload

router = APIRouter()


@router.get("/api/organisations", response_model=list[R.OrganisationSummary])
def list_organisations(request: Request):
    return organisations.list_organisations(request.app.state.blueprint_dir)


@router.get("/api/organisations/{name}", response_model=R.OrganisationDetail)
def organisation(name: str, request: Request):
    try:
        return organisations.detail(name, request.app.state.blueprint_dir)
    except SpecError as exc:
        raise HTTPException(404, str(exc)) from None


@router.post("/api/organisations/{name}/prepare", response_model=R.OrganisationSummary)
async def prepare_organisation(name: str, request: Request):
    try:
        return await anyio.to_thread.run_sync(organisations.prepare, name, request.app.state.blueprint_dir)
    except SpecError as exc:
        raise HTTPException(409 if "another version" in str(exc) else 404, str(exc)) from None


@router.get("/api/runs/{run_id}/breakdown", response_model=R.RunBreakdown)
def run_breakdown(run_id: str, request: Request):
    try:
        record = request.app.state.runs.get(run_id)
    except SpecError as exc:
        raise HTTPException(404, str(exc)) from None
    if record.sealed:
        R.refuse_sealed(record.data.get("counts"))
    report, receipt = record.report(), record.receipt() or {}
    expected = (report or {}).get("header", {}).get("blueprint_sha256") or (receipt.get("protocol") or {}).get("blueprint_sha256")
    if report is None or not expected:
        raise HTTPException(409, "only a completed run on an organisation has a breakdown by family")
    suite_name = record.data["request"]["suite"]
    path = (request.app.state.blueprint_dir or paths.suites_dir()) / f"{suite_name}.json"
    data = path.read_bytes() if path.is_file() else b""
    if hashlib.sha256(data).hexdigest() != expected:
        raise HTTPException(409, f"the stored suite {suite_name} is not the one this run used")
    return organisations.breakdown(report, json.loads(data))


class LaunchRequest(RunSpec):
    conditions: list[Condition] = Field(min_length=1, max_length=3)


@router.post("/api/launches", response_model=list[Run])
async def start_launch(spec: LaunchRequest, request: Request):
    """One run per condition, same model, seed, k and suite, executed one after another."""
    if sealed_suite(spec.suite, request.app.state.blueprint_dir):
        R.refuse_sealed()
    if len(set(spec.conditions)) != len(spec.conditions):
        raise HTTPException(422, "each condition at most once")
    launch = secrets.token_hex(6)
    base = spec.model_dump(exclude={"conditions", "condition", "launch"}, exclude_none=True)
    planned = []
    for condition in spec.conditions:
        result = plan(RunSpec(**base, condition=condition, launch=launch), suites_dir=request.app.state.blueprint_dir)
        if not result["ready"]:
            raise HTTPException(422, detail=result["blockers"])
        planned.append(result["request"])
    store = request.app.state.runs
    records = [store.create(item) for item in planned]
    queued = [run_result_payload(record) for record in records]

    def run_all() -> None:
        for record, item in zip(records, planned, strict=True):
            try:
                execute(record, item, store=store, suites_dir=request.app.state.blueprint_dir,
                        eval_fn=request.app.state.folder_eval_runner)
            except Exception:  # noqa: BLE001 - execute records the failure; the next condition still runs
                continue

    await request.app.state.schedule(anyio.to_thread.run_sync(run_all))
    return queued

