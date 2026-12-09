import json
from datetime import date
from hashlib import sha256

import pytest
from tests.unit.test_unified_plan_domain import _assert_x09_truth_source, _schema11_x09, _x09_truth

from trade_plan_monitor.ai import source_coverage
from trade_plan_monitor.domain import market_quantity_rules
from trade_plan_monitor.domain.daily_plan_validation import load_schema11_draft_json

_GRID_SPAN = (180, 219)
_RULE_DATE = date(2026, 11, 2)
_CANDIDATE_HASH = "226c133fbe45b1328461dad7025bedc6d5aeb1ed4271299e4996b32a6a5a35c7"


def _analyze(raw, source, *, grid_span=_GRID_SPAN, rule_date=_RULE_DATE):
    return source_coverage.analyze_x09_buy_grid_offline(
        load_schema11_draft_json(json.dumps(raw)), source,
        source_sha256=sha256(source).hexdigest(), grid_span=grid_span, rule_date=rule_date,
    )


def test_x09_buy_grid_binds_the_fixed_quantity_and_dated_rule():
    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    obligation, = (row for row in truth["obligations"] if row["id"] == "P-GRID")
    span = tuple(obligation["span"])
    assert span == _GRID_SPAN and obligation["candidate_fields"] == {}
    assert source.decode("utf-8")[slice(*span)] == obligation["quote"]

    result = _analyze(_schema11_x09(), source, grid_span=span)

    assert (result.grid_span, result.rule_date) == (span, _RULE_DATE)
    assert result.source_sha256 == truth["source"]["sha256"]
    assert result.candidate_content_hash == _CANDIDATE_HASH
    assert (result.planned_quantity, result.outcome) == (100, "SATISFIED")
    assert (result.market_rules.minimum, result.market_rules.increment) == (100, 100)
    assert result.market_rules.version == "cn-equity-buy-grid-2026-07-06"
    assert result.market_rules.content_hash == (
        "1d876e3d60ce25581263c35e9a5037933eff827943b553942aa14dfa3327daf4"
    )
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False


@pytest.mark.parametrize(("minimum", "increment"), [(200, 100), (50, 150)],
                         ids=["below-minimum", "outside-official-increments"])
def test_x09_buy_grid_rejects_each_official_constraint_without_resizing(
    monkeypatch, minimum, increment,
):
    _, source = _x09_truth()
    retained = market_quantity_rules.official_buy_grid("600000.SH", _RULE_DATE)
    synthetic = retained.model_copy(update={"minimum": minimum, "increment": increment})
    monkeypatch.setattr(market_quantity_rules, "official_buy_grid", lambda *_: synthetic)

    result = _analyze(_schema11_x09(), source)

    assert result.market_rules == synthetic
    assert (result.planned_quantity, result.outcome) == (100, "UNSATISFIED")
    assert result.authority_granted is False


def test_x09_buy_grid_preserves_unknown_when_the_dated_rule_is_unavailable(monkeypatch):
    _, source = _x09_truth()
    raw = _schema11_x09()
    earlier = _analyze(raw, source, rule_date=date(2026, 7, 3))
    monkeypatch.setattr(market_quantity_rules, "official_buy_grid", lambda *_: None)
    missing = _analyze(raw, source)

    for result in (earlier, missing):
        assert result.market_rules is None
        assert (result.planned_quantity, result.outcome) == (100, "MISSING_INPUT")
        assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False


@pytest.mark.parametrize("span", [(167, 179), (219, 226), (180.0, 219)])
def test_x09_buy_grid_rejects_wrong_source_span(span):
    _, source = _x09_truth()
    with pytest.raises(ValueError, match="exact retained X09 buy grid span"):
        _analyze(_schema11_x09(), source, grid_span=span)


def test_x09_buy_grid_rejects_the_new_hash_of_an_altered_source():
    _, source = _x09_truth()
    altered = source.replace("相交".encode(), "任选".encode(), 1)
    assert altered != source and len(altered) == len(source)
    with pytest.raises(ValueError, match="retained X09 UTF-8 source and SHA-256"):
        _analyze(_schema11_x09(), altered)


def test_x09_buy_grid_rejects_a_changed_candidate_quantity():
    _, source = _x09_truth()
    raw = _schema11_x09()
    raw["ordinary_rules"][0]["quantity"] = 200
    with pytest.raises(ValueError, match="retained X09 buy policy declarations"):
        _analyze(raw, source)


def test_x09_buy_grid_rejects_a_different_candidate_content_hash():
    _, source = _x09_truth()
    raw = _schema11_x09()
    raw["alert_rules"][0]["condition"]["reference"]["value"] = "901"
    with pytest.raises(ValueError, match="exact retained X09 candidate content hash"):
        _analyze(raw, source)
