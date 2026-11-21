"""Built-in silo types."""

from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from tessera.silos.registry import SiloType, registry

if TYPE_CHECKING:
    from tessera.models import Claim


# --- moved from tessera.evals.scoring (Task 4 deletes the original) ---
def _crm_record_fields(result: str | None) -> frozenset[str]:
    """The field names a crm_lookup actually returned; empty for NOT_FOUND/errors."""
    if not result:
        return frozenset()
    try:
        record = json.loads(result)
    except ValueError:
        return frozenset()
    return frozenset(record) if isinstance(record, dict) else frozenset()


def _crm_consulted(
    tool_name: str, args: dict[str, Any], result: Any, manifest: dict[str, dict[str, Any]]
) -> set[str]:
    if tool_name != "crm_lookup":
        return set()
    subject = args.get("account_name")
    fields = _crm_record_fields(result)
    return {
        cid
        for cid, m in manifest.items()
        if m.get("silo") == "crm"
        and m.get("subject") == subject
        and m.get("predicate") in fields
    }


def _docs_consulted(
    tool_name: str, args: dict[str, Any], result: Any, manifest: dict[str, dict[str, Any]]
) -> set[str]:
    if tool_name != "docs_get_file":
        return set()
    path = args.get("path")
    return {cid for cid, m in manifest.items() if m.get("artifact") == path}


# The two prompt_blurbs below are cut from the single legacy literal in
# tessera.evals.task (now _PROMPT_TEMPLATE + _system_prompt) so that, concatenated in
# blueprint order (crm before docs), they reproduce it byte-for-byte. The split is
# impure: CRM's blurb carries the shared framing naming all tools.
CRM = SiloType(
    name="crm",
    server_module="tessera.mcp.crm_server",
    tool_names=("crm_lookup",),
    prompt_blurb=(
        "Use the crm_lookup, docs_search, and docs_get_file tools to gather evidence. "
        "A single system is often stale or incomplete: before you commit to an answer, "
        "consult every relevant source -- the CRM and the document store -- and reconcile "
        "them. Treat one record as a lead to corroborate, not a conclusion. "
        "When you look up a CRM account, pass the optional fields argument to fetch only "
        "the fields you need. "
    ),
    consulted=_crm_consulted,
)

DOCS = SiloType(
    name="docs",
    server_module="tessera.mcp.docs_server",
    tool_names=("docs_search", "docs_get_file"),
    prompt_blurb=(
        "When sources conflict, reconcile them: a source that declares itself binding "
        "overrides the others; otherwise prefer the most recent, and state why. "
    ),
    consulted=_docs_consulted,
)


def _records_consulted(
    tool_name: str, args: dict[str, Any], result: Any, manifest: dict[str, dict[str, Any]]
) -> set[str]:
    if tool_name != "read_record" or not isinstance(result, str):
        return set()
    from tessera.ontology.formats import StructuredRecord

    try:
        record = StructuredRecord.model_validate_json(result)
    except ValidationError:
        return set()
    if record.id != args.get("identifier"):
        return set()
    return {f"{record.id}#{field}" for field in record.fields}


def _build_records(claims: list[Claim]) -> tuple[list[dict[str, Any]], dict[str, dict[str, str]]]:
    from tessera.ontology.formats import StructuredRecord

    records: dict[str, dict[str, Any]] = {}
    entries = {}
    for claim in claims:
        if claim.claim_id != f"{claim.subject}#{claim.predicate}" or claim.render.as_.value != "field":
            raise ValueError(f"records claim must represent one field: {claim.claim_id!r}")
        record = records.setdefault(claim.subject, {
            "id": claim.subject, "date": claim.asserted_at, "source": claim.source, "fields": {},
        })
        if (record["date"], record["source"]) != (claim.asserted_at, claim.source):
            raise ValueError(f"fields of record {claim.subject!r} disagree on date or source")
        record["fields"][claim.predicate] = claim.value
        entries[claim.claim_id] = {
            "silo": claim.silo, "subject": claim.subject, "predicate": claim.predicate,
            "artifact": "records/records.json", "locator": claim.claim_id,
        }
    return [StructuredRecord.model_validate(r).model_dump(mode="json") for r in records.values()], entries


def _write_records(records: list[dict[str, Any]], out: Path) -> None:
    from tessera.ontology.formats import canonical_bytes

    records_dir = out / "records"
    target = records_dir / "records.json"
    if records_dir.is_symlink() or target.is_symlink():
        raise ValueError("raw records destination must not be a symbolic link")
    records_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as stage:
        staged = Path(stage) / target.name
        staged.write_bytes(canonical_bytes(records))
        directory = os.open(records_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.replace(staged, target.name, dst_dir_fd=directory)
        finally:
            os.close(directory)


RECORDS = SiloType(
    name="records",
    server_module="tessera.mcp.records_server",
    tool_names=("list_records", "read_record"),
    prompt_blurb="Use list_records to list identifiers from a named source and read_record to read one by identifier. ",
    consulted=_records_consulted,
    build=_build_records,
    write=_write_records,
)


def register_builtins() -> None:
    for st in (CRM, DOCS, RECORDS):
        if not registry.is_registered(st.name):
            registry.register(st)


register_builtins()
