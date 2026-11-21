import asyncio
import importlib
import json

import pytest

from tessera.compiler import compile_blueprint
from tessera.models import Blueprint
from tessera.ontology.formats import canonical_bytes
from tessera.silos.registry import registry


@pytest.fixture
def document():
    return {"id": "d", "source": "handbook", "date": "2026-01-10", "clauses": [f"Clause {i}." for i in range(1, 13)]}


def claims(document):
    return [{"claim_id": f"d#{i}", "predicate": str(i), "value": clause, "silo": "documents",
             "subject": "d", "source": document["source"], "asserted_at": document["date"],
             "render": {"as": "prose", "template": "{value}"}}
            for i, clause in enumerate(document["clauses"], 1)]


def test_documents_compile_in_clause_order_and_credit_reads(tmp_path, monkeypatch, document):
    silo = registry.get("documents")
    server = importlib.import_module(silo.server_module)
    assert {tool.name for tool in asyncio.run(server.mcp.list_tools())} == set(silo.tool_names) == {
        "list_documents", "read_document"}
    manifest = compile_blueprint(Blueprint.model_validate({"claims": claims(document)[::-1]}), tmp_path)
    assert (tmp_path / "documents/documents.json").read_bytes() == canonical_bytes([document])
    monkeypatch.setenv("TESSERA_OUT", str(tmp_path))
    assert json.loads(server.list_documents("handbook")) == ["d"]
    assert json.loads(server.list_documents("other")) == []
    assert server.read_document("../private/manifest.json") == "NOT_FOUND"
    result = server.read_document("d")
    assert json.loads(result) == document
    assert silo.consulted("read_document", {"identifier": "d"}, result, {}) == manifest.keys() == {
        f"d#{i}" for i in range(1, 13)}
    assert not silo.consulted("list_documents", {"source": "handbook"}, '["d"]', {})
    assert not silo.consulted("read_document", {"identifier": "other"}, result, {})
    assert not silo.consulted("read_document", {"identifier": "d"}, "NOT_FOUND", {})


@pytest.mark.parametrize("linked", [".", "documents", "documents/documents.json"])
def test_documents_tools_refuse_linked_paths(tmp_path, monkeypatch, linked, document):
    raw = tmp_path / "raw"
    (raw / "documents").mkdir(parents=True)
    (raw / "documents/documents.json").write_bytes(canonical_bytes([document]))
    link = raw / linked
    other = link.with_name("other")
    link.rename(other)
    link.symlink_to(other)
    monkeypatch.setenv("TESSERA_OUT", str(raw))
    server = importlib.import_module(registry.get("documents").server_module)
    with pytest.raises(ValueError, match="raw documents"):
        server.read_document("d")


@pytest.mark.parametrize("change", [
    {"claim_id": "x#1"}, {"predicate": "01", "claim_id": "d#01"}, {"predicate": "13", "claim_id": "d#13"},
    {"value": 2}, {"source": "other"}, {"asserted_at": "2026-01-01"},
])
def test_invalid_clause_claims_write_nothing(tmp_path, document, change):
    rows = claims(document)
    rows[0].update(change)
    with pytest.raises(ValueError):
        compile_blueprint(Blueprint.model_validate({"claims": rows}), tmp_path)
    assert not list(tmp_path.iterdir())
