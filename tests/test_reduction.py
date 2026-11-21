import pytest
from tests.helpers.ontology import BOREA

from tessera.ontology import load_ontology
from tessera.ontology.reduction import reduce_ontology, removable_elements, restrict_suite


@pytest.mark.parametrize(("element", "cascade"), [
    ("client", {"client_id", "client_name", "client_account_owner", "client_payment_terms_days",
                "client_billing_contact", "engagement_client", "R1"}),
    ("engagement", {"engagement_id", "engagement_title", "engagement_status", "engagement_day_rate_eur",
                    "engagement_days_sold", "engagement_discount_pct", "engagement_client", "R2"}),
    ("client_payment_terms_days", {"R1"}),
    ("client_billing_contact", set()),
    ("erp", {"engagement_days_sold", "R1"}),
    ("crm", {"client_name", "client_account_owner", "engagement_title", "engagement_discount_pct",
             "engagement_client", "R1"}),
    ("handbook", {"R1", "R2"}),
    ("chat", set()),
    ("engagement_client", set()),
    ("R1", set()),
])
def test_removed_elements_and_coverage(element, cascade):
    ontology = load_ontology(BOREA / "ontology")
    reduced = reduce_ontology(ontology, element)
    assert reduced.removed_elements == {element} | cascade
    assert reduced.coverage == {name for _, name, _ in ontology.elements()} - ({element} | cascade)


def test_rule_cascades_follow_scope_and_named_sources():
    ontology = load_ontology(BOREA / "ontology")
    data = ontology.model_dump(mode="json")
    rules = data["governance"]["precedence_rules"]
    rules["R1"]["scope"] = {"object_type": "client"}
    rules["R2"]["scope"] = {"property": "engagement_days_sold"}
    ontology = type(ontology).model_validate(data)
    assert reduce_ontology(ontology, "erp").removed_elements == {"erp", "engagement_days_sold", "R1", "R2"}
    assert "R1" in reduce_ontology(ontology, "client").removed_elements
    assert "R1" not in reduce_ontology(ontology, "client_payment_terms_days").removed_elements


def test_refuse_unknown_and_identity_properties():
    ontology = load_ontology(BOREA / "ontology")
    elements = {name for _, name, _ in ontology.elements()}
    assert removable_elements(ontology) == elements - {"client_id", "client_name", "engagement_id", "engagement_title"}
    for name in ["client_id", "client_name"]:
        with pytest.raises(ValueError, match="remove the object type 'client'"):
            reduce_ontology(ontology, name)
    with pytest.raises(ValueError, match="unknown element"):
        reduce_ontology(ontology, "absent")


def test_restrict_requires_dependencies(derived):
    suite, _, _ = derived
    suite.probes[-1].depends_on = None
    with pytest.raises(ValueError, match="depends_on"):
        restrict_suite(suite, frozenset())


def test_restriction_property(check_case):
    suite, _ = check_case
    ontology = load_ontology(BOREA / "ontology")
    for name in removable_elements(ontology):
        reduced = reduce_ontology(ontology, name)
        assert restrict_suite(suite, reduced.coverage) == [
            p for p in suite.probes if reduced.removed_elements.isdisjoint(p.depends_on)
        ]


def test_worked_removals(derived):
    """R3 and stale dates, permissions, actions, link traversal and functions need later tickets."""
    suite, _, _ = derived
    ontology = load_ontology(BOREA / "ontology")
    erp_units = {c.claim_id for c in suite.claims if c.source == "erp"}
    for element, excluded in [
        ("R1", {"conflict_resolved.C1.client_payment_terms_days"}),
        ("engagement", {"conflict_resolved.E1.engagement_day_rate_eur", "conflict_resolved.E3.engagement_day_rate_eur"}),
        ("erp", {p.probe_id for p in suite.probes if erp_units.intersection(p.expected_sources)}),
    ]:
        kept = restrict_suite(suite, reduce_ontology(ontology, element).coverage)
        assert {p.probe_id for p in suite.probes} - {p.probe_id for p in kept} == excluded
