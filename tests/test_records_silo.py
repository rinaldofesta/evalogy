import asyncio
import importlib
import json

import pytest

from evalogy.silos.registry import registry


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    (raw / "records").mkdir(parents=True)
    monkeypatch.setenv("EVALOGY_OUT", str(raw))
    records = [{"id": "a", "source": "crm", "date": "2026-01-01", "fields": {"key": 2, "name": "Hi"}},
               {"id": "b", "source": "erp", "date": "2026-01-02", "fields": {"key": 2}}]
    (raw / "records/records.json").write_text(json.dumps(records))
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


@pytest.mark.parametrize("linked", [".", "records", "records/records.json"])
def test_tools_refuse_symlinks_in_corpus_path(corpus, linked):
    raw, _, _, server = corpus
    link = raw / linked
    target = link.with_name("other")
    link.rename(target)
    link.symlink_to(target)
    for tool, arg in [(server.list_records, "crm"), (server.read_record, "a")]:
        with pytest.raises(ValueError, match="raw"):
            tool(arg)


def record_claims(records):
    return [
        {"claim_id": f"{record['id']}#{field}", "subject": record["id"], "predicate": field,
         "value": value, "source": record["source"], "silo": "records", "asserted_at": record["date"],
         "render": {"as": "field"}}
        for record in records for field, value in record["fields"].items()
    ]


def test_records_compile_to_tool_input_and_return_manifest(corpus, tmp_path, monkeypatch):
    from evalogy.compiler import compile_blueprint
    from evalogy.models import Blueprint

    _, records, _, server = corpus
    out = tmp_path / "compiled"
    claims = record_claims(records)
    manifest = compile_blueprint(Blueprint.model_validate({"claims": claims}), out)
    assert {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()} == {"records/records.json", "manifest.json"}
    assert json.loads((out / "manifest.json").read_bytes()) == manifest
    monkeypatch.setenv("EVALOGY_OUT", str(out))
    assert [json.loads(server.read_record(row["id"])) for row in records] == records
    assert {c["claim_id"] for c in claims} == manifest.keys()
    for claim in claims:
        assert manifest[claim["claim_id"]] == {
            "silo": "records", "subject": claim["subject"], "predicate": claim["predicate"],
            "artifact": "records/records.json", "locator": claim["claim_id"],
        }


@pytest.mark.parametrize("change", [{"source": "erp"}, {"asserted_at": "2026-02-02"},
                                    {"claim_id": "other#field"}, {"value": []}, {"source": None}])
def test_invalid_record_claims_write_nothing(corpus, tmp_path, change):
    from evalogy.compiler import compile_blueprint
    from evalogy.models import Blueprint

    _, records, _, _ = corpus
    claims = record_claims(records)
    claims[1].update(change)
    out = tmp_path / "compiled"
    with pytest.raises(ValueError):
        compile_blueprint(Blueprint.model_validate({"claims": claims}), out)
    assert not out.exists()


@pytest.mark.parametrize("linked", ["records", "records/records.json"])
def test_compiler_checks_the_raw_destination(corpus, tmp_path, linked):
    from evalogy.compiler import compile_blueprint
    from evalogy.models import Blueprint

    raw, records, _, _ = corpus
    before = (raw / "records/records.json").read_bytes()
    out = tmp_path / "compiled"
    link = out / linked
    link.parent.mkdir(parents=True)
    link.symlink_to(raw / linked)
    with pytest.raises(ValueError):
        compile_blueprint(Blueprint.model_validate({"claims": record_claims(records)}), out)
    assert (raw / "records/records.json").read_bytes() == before


def test_records_destination_is_checked_before_writing_other_silos(corpus, tmp_path):
    from evalogy.compiler import compile_blueprint
    from evalogy.models import Blueprint

    raw, records, _, _ = corpus
    out = tmp_path / "compiled"
    out.mkdir()
    (out / "records").symlink_to(raw / "records")
    claims = record_claims(records)
    claims.append(dict(claims[0], claim_id="crm.tier", silo="crm"))
    with pytest.raises(ValueError):
        compile_blueprint(Blueprint.model_validate({"claims": claims}), out)
    assert list(out.iterdir()) == [out / "records"]
