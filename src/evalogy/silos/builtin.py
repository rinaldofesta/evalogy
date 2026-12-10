"""Built-in silo types."""

from __future__ import annotations

import json
import os
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from evalogy.silos.registry import SiloType, registry

if TYPE_CHECKING:
    from evalogy.models import Claim


# --- moved from evalogy.evals.scoring (Task 4 deletes the original) ---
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
# evalogy.evals.task (now _PROMPT_TEMPLATE + _system_prompt) so that, concatenated in
# blueprint order (crm before docs), they reproduce it byte-for-byte. The split is
# impure: CRM's blurb carries the shared framing naming all tools.
CRM = SiloType(
    name="crm",
    server_module="evalogy.mcp.crm_server",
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
    server_module="evalogy.mcp.docs_server",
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
    from evalogy.ontology.formats import StructuredRecord

    try:
        record = StructuredRecord.model_validate_json(result)
    except ValidationError:
        return set()
    if record.id != args.get("identifier"):
        return set()
    units = {f"{record.id}#{field}" for field in record.fields}
    return units | {original for unit in units if (original := manifest.get(unit, {}).get("duplicate_of"))}


def _clauses_consulted(
    reader: str, tool_name: str, args: dict[str, Any], result: Any, manifest: dict[str, dict[str, Any]]
) -> set[str]:
    if tool_name != reader or not isinstance(result, str):
        return set()
    from evalogy.ontology.formats import ClauseRecord

    try:
        document = ClauseRecord.model_validate_json(result)
    except ValidationError:
        return set()
    if document.id != args.get("identifier"):
        return set()
    return {f"{document.id}#{n}" for n in range(1, len(document.clauses) + 1)}


def _build_corpus(silo: str, claims: list[Claim]) -> tuple[list[dict[str, Any]], dict[str, dict[str, str]]]:
    from evalogy.ontology.formats import ClauseRecord, StructuredRecord, canonical_bytes

    records: dict[str, dict[str, Any]] = {}
    entries = {}
    duplicates = {}
    artifact = f"{silo}/{silo}.json"
    for claim in claims:
        if claim.claim_id != f"{claim.subject}#{claim.predicate}":
            raise ValueError(f"expected one evidence unit per {silo} claim: {claim.claim_id!r}")
        if silo == "records" and claim.render.as_.value != "field":
            raise ValueError(f"records claim must represent one field: {claim.claim_id!r}")
        record = records.setdefault(claim.subject, {
            "id": claim.subject, "date": claim.asserted_at, "source": claim.source, "fields": {},
        })
        if (record["date"], record["source"]) != (claim.asserted_at, claim.source):
            raise ValueError(f"claims for {claim.subject!r} disagree on date or source")
        if silo in ("records", "messages"):
            binding = claim.binding is True
            if record.setdefault("binding", binding) != binding:
                raise ValueError(f"claims for {claim.subject!r} disagree on binding")
        record["fields"][claim.predicate] = claim.value
        entries[claim.claim_id] = {
            "silo": silo, "subject": claim.subject, "predicate": claim.predicate,
            "artifact": artifact, "locator": claim.claim_id,
        }
        if claim.duplicate_of is not None:
            original, _, selector = claim.duplicate_of.partition("#")
            if silo != "records" or selector != claim.predicate or duplicates.setdefault(claim.subject, original) != original:
                raise ValueError(f"inconsistent duplicate field: {claim.claim_id}")
            entries[claim.claim_id]["duplicate_of"] = claim.duplicate_of
    for copy, original in duplicates.items():
        row = records[copy]
        if (original in duplicates or original not in records
                or canonical_bytes({**row, "id": original}) != canonical_bytes(records[original])
                or any("duplicate_of" not in entries[f"{copy}#{f}"] for f in row["fields"])):
            raise ValueError(f"duplicate record {copy!r} must match every field of its original")
    if silo == "records":
        return [StructuredRecord.model_validate(r).model_dump(mode="json") for r in records.values()], entries
    documents = []
    for record in records.values():
        fields = record.pop("fields")
        numbers = [str(n) for n in range(1, len(fields) + 1)]
        if set(numbers) != fields.keys():
            raise ValueError(f"document {record['id']!r} needs consecutive clause numbers starting at 1")
        record["clauses"] = [fields[n] for n in numbers]
        documents.append(ClauseRecord.model_validate(record).model_dump(mode="json"))
    return documents, entries


def _write_corpus(silo: str, records: list[dict[str, Any]], out: Path) -> None:
    from evalogy.ontology.formats import canonical_bytes

    silo_dir = out / silo
    target = silo_dir / f"{silo}.json"
    if silo_dir.is_symlink() or target.is_symlink():
        raise ValueError(f"raw {silo} destination must not be a symbolic link")
    silo_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as stage:
        staged = Path(stage) / target.name
        staged.write_bytes(canonical_bytes(records))
        directory = os.open(silo_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.replace(staged, target.name, dst_dir_fd=directory)
        finally:
            os.close(directory)


RECORDS = SiloType(
    name="records",
    server_module="evalogy.mcp.records_server",
    tool_names=("list_records", "read_record"),
    prompt_blurb="Use list_records to list identifiers from a named source and read_record to read one by identifier. ",
    consulted=_records_consulted,
    build=partial(_build_corpus, "records"),
    write=partial(_write_corpus, "records"),
)


DOCUMENTS = SiloType(
    name="documents",
    server_module="evalogy.mcp.documents_server",
    tool_names=("list_documents", "read_document"),
    prompt_blurb="Use list_documents to list documents from a named source and read_document to read one by identifier. ",
    consulted=partial(_clauses_consulted, "read_document"),
    build=partial(_build_corpus, "documents"),
    write=partial(_write_corpus, "documents"),
)


MESSAGES = SiloType(
    name="messages",
    server_module="evalogy.mcp.messages_server",
    tool_names=("list_messages", "read_message"),
    prompt_blurb="Use list_messages to list messages from a named source and read_message to read one by identifier. ",
    consulted=partial(_clauses_consulted, "read_message"),
    build=partial(_build_corpus, "messages"),
    write=partial(_write_corpus, "messages"),
)


def _build_actions(claims: list[Claim]) -> tuple[list[dict[str, Any]], dict[str, dict[str, str]]]:
    from evalogy.ontology.actions import ActionTargets

    rows = []
    entries = {}
    for claim in claims:
        row = ActionTargets.model_validate(claim.value)
        if claim.subject != row.action or claim.predicate != row.object_type:
            raise ValueError(f"inconsistent action catalogue claim {claim.claim_id!r}")
        rows.append(row.model_dump())
        entries[claim.claim_id] = {"silo": "actions", "subject": claim.subject, "predicate": claim.predicate,
                                   "artifact": "actions/actions.json", "locator": claim.claim_id}
    return rows, entries


ACTIONS = SiloType(
    name="actions",
    server_module="evalogy.mcp.actions_server",
    tool_names=("list_actions", "perform_action"),
    prompt_blurb="Use list_actions to list actions and their object types and perform_action to record a call on an object key. ",
    consulted=lambda name, args, result, manifest: set(),
    build=_build_actions,
    write=partial(_write_corpus, "actions"),
)


def register_builtins() -> None:
    for st in (CRM, DOCS, RECORDS, DOCUMENTS, MESSAGES, ACTIONS):
        if not registry.is_registered(st.name):
            registry.register(st)


register_builtins()
