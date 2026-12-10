import json
from datetime import date

import pytest
from pydantic import TypeAdapter, ValidationError

from evalogy.ontology.formats import EvidenceUnit, LineageEntry, RawRecord


@pytest.mark.parametrize(("source", "payload"), [
    ("crm", {"fields": {"engagement_id": "E1", "status": "delivered", "day_rate_eur": 1200}}),
    ("handbook", {"clauses": ["The ERP is authoritative.", "Use the most recent day rate."]}),
    ("chat", {"clauses": ["Route study is delivered."]}),
])
def test_raw_record_round_trips_with_an_opaque_id_and_one_date(source, payload):
    raw = {"id": "7g", "date": "2024-02-29", "source": source, **payload}
    adapter = TypeAdapter(RawRecord)
    record = adapter.validate_json(json.dumps(raw))
    assert record.id == "7g"
    assert record.date == date(2024, 2, 29)
    assert json.loads(adapter.dump_json(record)) == raw


@pytest.mark.parametrize("value", ["2026-02-29", "2024-2-29", "20240229", "2024-02-29T00:00:00", 0])
def test_raw_record_requires_a_calendar_day(value):
    with pytest.raises(ValidationError, match="date"):
        TypeAdapter(RawRecord).validate_json(json.dumps({
            "id": "r-04", "source": "crm", "date": value, "fields": {"status": "delivered"},
        }))


@pytest.mark.parametrize("change", [
    {"id": "../r"}, {"source": "c/r"}, {"second_date": "2024-01-01"},
    {"clauses": ["also a document"]}, {"fields": {"invalid#name": 3}}, {"fields": {"2": 3}},
])
def test_raw_record_rejects_ambiguous_fields_or_invalid_identifiers(change):
    raw = {"id": "r-04", "source": "crm", "date": "2024-02-29", "fields": {"status": "delivered"}}
    with pytest.raises(ValidationError):
        TypeAdapter(RawRecord).validate_json(json.dumps(raw | change))


@pytest.mark.parametrize("unit", ["r-04#status", "d-01#2", "m-01#1"])
def test_lineage_names_one_evidence_unit_and_element(unit):
    entry = {"evidence_unit": unit, "element": "engagement_status", "clean_record": "c-01"}
    assert LineageEntry.model_validate(entry).model_dump() == entry
    assert LineageEntry.model_validate({"evidence_unit": unit, "element": "R1"}).clean_record is None


@pytest.mark.parametrize("unit", ["r-04", "#status", "r-04#", "r#f#x", "d/1#2", "d#0", "d#02", "d#-1"])
def test_evidence_unit_requires_a_field_or_positive_clause_number(unit):
    with pytest.raises(ValidationError):
        TypeAdapter(EvidenceUnit).validate_python(unit)


@pytest.mark.parametrize("element", ["R2@end", "R3@start", "engagement_discount_pct@end"])
def test_lineage_accepts_a_period_boundary(element):
    assert LineageEntry(evidence_unit="d-05#1", element=element).element == element


@pytest.mark.parametrize("element", ["R2@until", "@end", "R2@start@end", "../R2@end", "R2@"])
def test_lineage_rejects_malformed_boundary(element):
    with pytest.raises(ValidationError, match="element"):
        LineageEntry(evidence_unit="d-05#1", element=element)


@pytest.mark.parametrize("binding", [False, True])
def test_raw_binding_flag_is_serialized_only_when_true(binding):
    raw = {"id": "r", "source": "crm", "date": "2026-01-01", "fields": {"price": 30}}
    record = TypeAdapter(RawRecord).validate_python({**raw, "binding": binding})
    assert record.model_dump(mode="json") == (raw | {"binding": True} if binding else raw)
