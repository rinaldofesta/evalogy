import pytest
from tests.helpers.derived import oracle_inputs, structure_dependencies
from tests.helpers.ontology import ABSENT, BOREA, JOIN, LINKED

from evalogy.ontology import load_ontology
from evalogy.ontology.reduction import reduce_ontology, removable_elements, restrict_suite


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


def test_restriction_property(check_case, request):
    suite, org = check_case
    structure, instances, plan, _ = oracle_inputs(org)
    expected = {p.probe_id: structure_dependencies(p, structure, instances, plan)
                for p in suite.probes if p.family in (LINKED, JOIN, ABSENT)}
    ontology = load_ontology(BOREA / "ontology")
    for name in removable_elements(ontology):
        reduced = reduce_ontology(ontology, name)
        kept = restrict_suite(suite, reduced.coverage)
        assert {p.probe_id for p in kept if p.probe_id in expected} == {
            key for key, deps in expected.items() if deps.isdisjoint(reduced.removed_elements)
        }
        if name == "engagement_client":
            assert restrict_suite(suite, reduced.coverage) == [p for p in suite.probes if p.family != LINKED]
            assert any(p.family == LINKED for p in suite.probes) == (request.node.callspec.params["check_case"] != 22)
        assert restrict_suite(suite, reduced.coverage) == [
            p for p in suite.probes if reduced.removed_elements.isdisjoint(p.depends_on)
        ]


def test_worked_removals(derived):
    """The period-free reference fixture isolates source and rule removals."""
    suite, _, _ = derived
    ontology = load_ontology(BOREA / "ontology")
    erp_units = {c.claim_id for c in suite.claims if c.source == "erp"}
    for element, excluded in [
        ("R1", {"conflict_resolved.C1.client_payment_terms_days"}),
        ("engagement", {p.probe_id for p in suite.probes if "engagement named" in p.question}),
        ("erp", {p.probe_id for p in suite.probes if erp_units.intersection(p.expected_sources)}),
    ]:
        kept = restrict_suite(suite, reduce_ontology(ontology, element).coverage)
        assert {p.probe_id for p in suite.probes} - {p.probe_id for p in kept} == excluded


@pytest.mark.parametrize("dated_case", [None, 71, 22], indirect=True)
def test_projection_by_missing_dependency_for_every_element_and_stale_date(dated_case):
    from datetime import date

    from tests.helpers.ontology import DATED_BOREA

    from evalogy.ontology.reduction import stale_ontology

    suite, _, _ = dated_case
    ontology = load_ontology(DATED_BOREA / "ontology")
    projections = [reduce_ontology(ontology, name) for name in removable_elements(ontology)]
    for day in ("2025-12-31", "2026-03-01", "2026-04-01", "2026-05-01", "2026-06-30", "2026-07-01", "2026-09-01"):
        projection = stale_ontology(ontology, date.fromisoformat(day))
        missing = set()
        for _, key, element in ontology.elements():
            if element.period and element.period.start and str(element.period.start) > day:
                missing.update([key, key + "@start"])
            if element.period and element.period.end and str(element.period.end) > day:
                missing.add(key + "@end")
        assert projection.removed_elements == missing
        projections.append(projection)
    for projection in projections:
        assert restrict_suite(suite, projection.coverage) == [
            p for p in suite.probes if projection.removed_elements.isdisjoint(p.depends_on)
        ]


def test_permission_removals(dated_case):
    from tests.helpers.ontology import DATED_BOREA

    suite, _, _ = dated_case
    ontology = load_ontology(DATED_BOREA / "ontology")
    for name, removed, families in [
        ("P2", {"P2"}, {"permission_denied", "action_refused_role"}), ("consultant", {"consultant", "P2"}, {"permission_denied", "action_refused_role"}),
        ("partner", {"partner", "P1"}, {"action_performed"}), ("P1", {"P1"}, {"action_performed"}),
    ]:
        reduced = reduce_ontology(ontology, name)
        assert reduced.removed_elements == removed
        assert restrict_suite(suite, reduced.coverage) == [p for p in suite.probes if p.family not in families]
    coverage = reduce_ontology(ontology, "engagement_day_rate_eur").coverage
    assert restrict_suite(suite, coverage) == [p for p in suite.probes if "day rate eur" not in p.question]
