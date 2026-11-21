import asyncio
import importlib
import json

import pytest

from tessera.silos.registry import registry


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    monkeypatch.setenv("TESSERA_OUT", str(raw))
    records = [{"id": "a", "source": "crm", "date": "2026-01-01", "fields": {"key": 2, "name": "Hi"}},
               {"id": "b", "source": "erp", "date": "2026-01-02", "fields": {"key": 2}}]
    (raw / "records.json").write_text(json.dumps(records))
    silo = registry.get("records")
    return raw, records, silo, importlib.import_module(silo.server_module)


def test_tools_read_only_named_records_and_credit_returned_fields(corpus):
    raw, records, silo, server = corpus
    assert silo.tool_names == ("list_records", "read_record")
    assert {tool.name for tool in asyncio.run(server.mcp.list_tools())} == set(silo.tool_names)
    assert json.loads(server.list_records("crm")) == ["a"]
    assert json.loads(server.list_records("erp")) == ["b"]
    result = server.read_record("a")
    assert json.loads(result) == records[0]
    assert silo.consulted("read_record", {"identifier": "a"}, result, {}) == {"a#key", "a#name"}
    assert silo.consulted("list_records", {"source": "crm"}, server.list_records("crm"), {}) == set()
    assert silo.consulted("read_record", {"identifier": "b"}, result, {}) == set()
    for bad in ["absent", "../private/manifest", str(raw.parent / "clean/instances.json")]:
        assert json.loads(server.list_records(bad)) == []
        assert server.read_record(bad) == "NOT_FOUND"
        assert silo.consulted("read_record", {"identifier": bad}, "NOT_FOUND", {}) == set()


@pytest.mark.parametrize("linked", ["file", "directory"])
def test_tools_refuse_symlinks_to_another_corpus(corpus, linked):
    raw, records, silo, server = corpus
    private = raw.parent / "private"
    private.mkdir()
    (private / "records.json").write_text(json.dumps(records))
    (raw / "records.json").unlink()
    if linked == "directory":
        raw.rmdir()
        raw.symlink_to(private)
    else:
        (raw / "records.json").symlink_to(private / "records.json")
    for tool, arg in [(server.list_records, "crm"), (server.read_record, "a")]:
        with pytest.raises(ValueError, match="raw"):
            tool(arg)
