"""Authored organisations: describe one, and prepare it once without model calls."""

from __future__ import annotations

import anyio
from fastapi import APIRouter, HTTPException, Request

from evalogy import organisations
from evalogy.api import responses as R
from evalogy.contract import OrganisationSummary
from evalogy.errors import SpecError

router = APIRouter()


@router.get("/api/organisations/{name}", response_model=R.OrganisationDetail)
def organisation(name: str, request: Request):
    try:
        return organisations.detail(name, request.app.state.blueprint_dir)
    except SpecError as exc:
        raise HTTPException(404, str(exc)) from None


@router.post("/api/organisations/{name}", response_model=OrganisationSummary)
async def prepare_organisation(name: str, request: Request):
    try:
        return await anyio.to_thread.run_sync(organisations.prepare, name, request.app.state.blueprint_dir)
    except SpecError as exc:
        raise HTTPException(409 if "another version" in str(exc) else 404, str(exc)) from None
