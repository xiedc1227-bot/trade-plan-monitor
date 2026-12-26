import hashlib
import json
from importlib.resources import files

import pytest

from trade_plan_monitor.research.adapter import prepare_research, validate_research_analysis


def test_packaged_provenance_and_license():
    package = files("trade_plan_monitor.research.qd")
    provenance = json.loads(package.joinpath("PROVENANCE.json").read_text(encoding="utf-8"))
    assert provenance["revision"] == "b7592383e8735a4c63000e33aeaf83e092b32825"
    assert len({item["path"] for item in provenance["modules"]}) == 10
    for item in provenance["modules"]:
        assert item["changes"] and len(bytes.fromhex(item["sha256"])) == 32
        path = item["path"].removeprefix("backend_api_python/app/")
        if path == "professional_report/prompt.py":
            assert item["usage"] == "reference"
            assert not package.joinpath(path).is_file()
        else:
            assert item["usage"] == "ported"
            source = package.joinpath(path).read_text(encoding="utf-8")
            assert "from app." not in source and "import app." not in source
            assert "Modified for trade-plan-monitor" in source
    license_bytes = package.joinpath("LICENSE").read_bytes()
    assert hashlib.sha256(license_bytes).hexdigest() == provenance["license"]["sha256"]
    license_text = package.joinpath("LICENSE").read_text(encoding="utf-8")
    assert "Apache License" in license_text
    assert hashlib.sha256(license_text.encode()).hexdigest() == provenance["license"]["sha256"]


@pytest.mark.parametrize("index", [0, 1, 2], ids=["complete", "technical", "prices"])
def test_three_synthetic_regressions(sample, index):
    case = sample["cases"][index]
    payload = {k: v for k, v in sample["payload"].items() if k not in case["omit"]}
    research = prepare_research(payload)
    assert research.workflow_id == "cn_equity_deep_dive_v1"
    assert research.readiness_posture == case["readiness"]
    assert research.quality.coverage_ratio == case["coverage"]
    assert len(research.quality.required_metrics) == 8
    quote = next(o for o in research.snapshot.observations if o.metric == "quote.price")
    response = sample["analysis"]
    response["evidence_claims"][0]["evidence_refs"] = [quote.evidence_id]
    result = validate_research_analysis(research, response)
    assert result["raw_decision"] == "BUY" and result["raw_confidence"] == 90
    assert result["decision"] == case["decision"] and result["confidence"] == case["confidence"]
    assert [c["evidence_refs"] for c in result["evidence_claims"]] == [[quote.evidence_id]]
    assert result["_llm_contract"]["valid"]
    assert result["_llm_contract"]["warnings"]


def test_excludes_untimed_and_future_data_before_issuing_ids(sample):
    payload = sample["payload"]
    del payload["price"]["as_of"]
    payload["indicators"]["as_of"] = "2026-11-06T15:20:00+08:00"
    del payload["fundamental"]["field_metadata"]["profit_margin"]["as_of"]
    research = prepare_research(payload)
    assert set(research.quality.missing_metrics) == {
        "quote.price",
        "indicator.rsi.value",
        "indicator.moving_averages.trend",
        "profit_margin",
    }
    metrics = {o.metric: o for o in research.snapshot.observations}
    assert research.quality.coverage_ratio == 0.5
    assert metrics["market_cap"].currency == "CNY"
    assert metrics["revenue_growth"].period == "2026Q3_YTD"
    assert metrics["revenue_growth"].period_end == "2026-09-30"
    assert metrics["revenue_growth"].as_of.date().isoformat() == "2026-10-29"


def test_friday_prices_do_not_become_fresh_on_monday(sample):
    payload = sample["payload"]
    del payload["fundamental"]
    friday = prepare_research(payload)
    payload["collected_at"] = "2026-11-09T09:00:00+08:00"
    monday = prepare_research(payload)
    assert monday.quality.coverage_ratio == 5 / 8
    assert monday.quality.freshness_ratio == 0.2
    assert monday.snapshot.snapshot_id != friday.snapshot.snapshot_id
    assert monday.evidence_ids == friday.evidence_ids
    assert not monday.quality.directional_conclusion_allowed


@pytest.mark.parametrize(
    "field,value",
    [
        ("market", "USStock"),
        ("symbol", "430001.BJ"),
        ("timeframe", "5m"),
        ("collected_at", "2026-11-06"),
        ("cutoff", "2026-11-06T16:00:00+08:00"),
    ],
)
def test_refuses_out_of_scope_inputs(sample, field, value):
    with pytest.raises(ValueError):
        prepare_research({**sample["payload"], field: value})


def _income_statement(payload):
    income = {
        "source": "fixture",
        "as_of": "2026-09-30T15:00:00+08:00",
        "period_end": "2026-09-30",
        "net_income": 25,
        "total_revenue": 100,
    }
    payload["fundamental"] = {
        "financial_statements": {"latest_report": {"income_statement": income}}
    }
    return income


@pytest.mark.parametrize("published", [None, "2026-10-10", "2026-11-20T10:00:00+08:00"])
def test_period_end_does_not_establish_derived_metric_availability(sample, published):
    payload = sample["payload"]
    income = _income_statement(payload)
    if published is not None:
        income["published_at"] = published
    prepared = prepare_research(payload)
    assert "profit_margin" in prepared.quality.missing_metrics
    assert not any(o.metric == "profit_margin" for o in prepared.snapshot.observations)


def test_profit_margin_requires_both_inputs_and_uses_the_latest_time(sample):
    payload = sample["payload"]
    income = _income_statement(payload)
    income["field_metadata"] = {
        "net_income": {"published_at": "2026-10-30T10:00:00+08:00"},
        "total_revenue": {},
    }
    assert "profit_margin" in prepare_research(payload).quality.missing_metrics
    revenue = income["field_metadata"]["total_revenue"]
    revenue["published_at"] = "2026-10-30T08:00:00+00:00"
    prepared = prepare_research(payload)
    profit = next(o for o in prepared.snapshot.observations if o.metric == "profit_margin")
    assert profit.value == 25
    assert profit.as_of.isoformat() == "2026-10-30T16:00:00+08:00"
    revenue["published_at"] = "2026-11-20T10:00:00+08:00"
    assert "profit_margin" in prepare_research(payload).quality.missing_metrics


def test_late_report_publication_takes_precedence_over_earlier_section_date(sample):
    payload = sample["payload"]
    income = _income_statement(payload)
    income["published_at"] = "2026-10-30T15:00:00+08:00"
    period = payload["fundamental"]["financial_statements"]["latest_report"]
    period["published_at"] = "2026-11-20T10:00:00+08:00"
    assert "profit_margin" in prepare_research(payload).quality.missing_metrics
