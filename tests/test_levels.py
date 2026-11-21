import json
from hashlib import sha256
from importlib.resources import files

import pytest
from tests.helpers.ontology import invoke

from evalogy.ontology.levels import level, load_level_table

WORKED_LEVELS = [
    ("Q1", "lookup_no_link.C1.client_account_owner", 0),
    ("Q2", "lookup_over_links.E3.engagement_client.client_account_owner", 1),
    ("Q3", "conflict_resolved.C1.client_payment_terms_days", 1),
    ("Q4", "conflict_unresolved.C1.client_billing_contact", 1),
    ("Q5", "conflict_resolved.E1.engagement_day_rate_eur.2026-06-30", 1),
    ("Q6", "conflict_resolved.E1.engagement_day_rate_eur.2026-07-01", 1),
    ("Q7", "permission_denied.consultant.E1.engagement_day_rate_eur", 2),
    ("Q8", "retired_property.E1.engagement_discount_pct", 1),
    ("Q9", "lookup_no_link.E1.engagement_discount_pct.2026-03-31", 0),
    ("Q10", "absent_value.C3.client_account_owner", 0),
    ("Q11", "function_result.C1.client_total_days_sold", 2),
    ("Q12", "action_performed.partner.E1.close_engagement", 1),
    ("Q13", "action_refused_precondition.partner.E2.close_engagement", 1),
    ("Q14", "action_refused_role.consultant.E3.close_engagement", 2),
]


def test_packaged_level_table_digest():
    data = files("evalogy.data").joinpath("levels.json").read_bytes()
    assert sha256(data).hexdigest() == "87275d0033d8fdc8a642eb7e66e2733505326f5cd57a0802611efe5f9c636d89"


def test_worked_levels(dated_case):
    suite, _, _ = dated_case
    probes = {p.probe_id: p for p in suite.probes}
    table = load_level_table()
    for question, key, expected in WORKED_LEVELS:
        assert level(probes[key], table) == expected, question
    changed = table.model_copy(update={"thresholds": {**table.thresholds, "sources": 3}})
    assert any(level(probes[key], changed) != expected for _, key, expected in WORKED_LEVELS)


@pytest.mark.parametrize("dated_case", range(100), indirect=True)
def test_raising_a_factor_never_lowers_the_level(dated_case):
    suite, _, _ = dated_case
    table = load_level_table()
    for probe in suite.probes:
        original = level(probe, table)
        factors = probe.difficulty_factors or {}
        for name, threshold in table.thresholds.items():
            value = factors.get(name, 0)
            raised = max(value + 1, threshold)
            changed = probe.model_copy(update={"difficulty_factors": {**factors, name: raised}})
            assert level(changed, table) == original + (value < threshold), (probe.probe_id, name)


@pytest.mark.parametrize(("name", "value"), [("unlisted", 1), ("sources", "two"), ("sources", True)])
def test_invalid_factor_names_its_location(dated_case, name, value):
    probe = dated_case[0].probes[0].model_copy(update={"difficulty_factors": {name: value}})
    with pytest.raises(ValueError) as error:
        level(probe, load_level_table())
    assert probe.probe_id in str(error.value) and name in str(error.value)


@pytest.mark.parametrize(("factor", "value"), [("unknown", 1), ("sources", "2"), ("sources", True)])
def test_baselines_reject_invalid_stored_factors(derived, factor, value):
    _, path, _ = derived
    suite = json.loads(path.read_bytes())
    suite["probes"][0]["difficulty_factors"] = {factor: value}
    path.write_text(json.dumps(suite))
    result = invoke("baselines", path)
    assert result.exit_code == 3
    assert f"difficulty_factors.{factor}" in json.loads(result.stdout)["error"]["message"]
