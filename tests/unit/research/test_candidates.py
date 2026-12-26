"""M3-02 uses real M1 data structures and no market or model requests."""

from copy import deepcopy
from decimal import Decimal
from hashlib import sha256
from importlib.resources import files
from pathlib import Path

import pytest
from test_evidence import _series
from test_report import _envelope

from trade_plan_monitor.market_data.daily_data import DailySeries
from trade_plan_monitor.research.candidates import (
    TEMPLATE_HASH,
    TEMPLATE_TEXT,
    TEMPLATE_VERSION,
    build_candidates,
)
from trade_plan_monitor.research.evidence import build_evidence
from trade_plan_monitor.research.supplements import SupplementIn


def _market(*, low="950.5", high="1100.49", count=61, volume=100, old=None):
    body = _series(count, volume=volume).model_dump()
    body["provider"] = "Tushare"
    for i, bar in enumerate(body["bars"]):
        bar.update(
            open=Decimal(1020),
            # Seed RSI before the flat MA20/Bollinger window.
            close=Decimal(1019 if i == 0 else 1020),
            provider="Tushare",
            low=Decimal(old if i == 0 and old else low),
            high=Decimal(high),
        )
    series = DailySeries.model_validate(body)
    path = Path(__file__).parents[2] / "fixtures/research/supplement.json"
    snapshot = _envelope(
        build_evidence(
            series,
            retrieved_at=series.cutoff,
            identity={},
            supplement=SupplementIn.model_validate_json(path.read_text("utf-8")),
        )
    )
    report = {
        key: snapshot[key] for key in ("symbol", "tradeDate", "asOf", "snapshotId", "seriesHash")
    }
    report.update(status="SUCCEEDED", rawDecision="BUY", decision="BUY", directionalAllowed=True)
    return report, snapshot


def test_packaged_template_has_its_own_source_policy_and_digest(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    resource = files("trade_plan_monitor.research").joinpath("templates", "cn-daily-plan-v1.txt")
    assert TEMPLATE_VERSION == "cn-daily-plan-v1"
    assert TEMPLATE_TEXT == resource.read_text(encoding="utf-8")
    assert TEMPLATE_HASH == sha256(TEMPLATE_TEXT.encode("utf-8")).hexdigest()
    for token in ("东方财富", "Tushare", "MA20", "布林中轨", "A：精简提取正文", "B：人工研究附件"):
        assert token in TEMPLATE_TEXT


def test_freeze_exact_prices_ids_and_signed_rounding_delta():
    report, snapshot = _market()
    original = deepcopy(snapshot)
    position = {"currentQty": 900, "costFen": 1234}
    rules = build_candidates(report, snapshot, position)
    assert rules == build_candidates(report, snapshot, {"currentQty": 900})
    assert snapshot == original
    low, high = rules
    assert (low["purpose"], low["quantity"], low["direction"]) == ("SEVERE_EXIT", 900, "LT")
    assert (high["purpose"], high["quantity"], high["direction"]) == ("REMINDER", 0, "GT")
    assert low["volumeMultiple"] is None and high["volumeMultiple"] == "1.5"
    assert low["priceFen"] == 951 and low["roundingDeltaFen"] == "0.5"
    assert high["priceFen"] == 1100 and high["roundingDeltaFen"] == "-0.49"
    assert low["candidateId"] != high["candidateId"]
    for rule, level in zip(rules, snapshot["levels"], strict=True):
        assert "costFen" not in rule
        assert rule["levelId"] == level["levelId"]
        assert rule["windows"] == [20, 60]
        assert rule["tradeDate"] < snapshot["tradeDate"]
        assert rule["basisId"] == snapshot["basisId"]
        assert rule["support"]["evidenceClass"] == "ATR14"
        assert rule["rationale"]
        assert rule["evidenceRefs"] == [*level["evidenceRefs"], rule["support"]["evidenceId"]]


@pytest.mark.parametrize("decision", ["HOLD", "SELL", "BUY"])
def test_only_one_severe_exit_below_reminders_and_none_for_zero_balance(decision):
    report, snapshot = _market(old="870")
    report.update(decision=decision, rawDecision=decision)
    rules = build_candidates(report, snapshot, {"currentQty": 100})
    assert [row["priceFen"] for row in rules] == [870, 951, 1100]
    assert [row["purpose"] for row in rules] == ["SEVERE_EXIT", "REMINDER", "REMINDER"]
    assert [row["windows"] for row in rules] == [[60], [20], [20, 60]]
    zero = build_candidates(report, snapshot, {"currentQty": 0})
    assert len(zero) == 3 and all(c["purpose"] == "REMINDER" and not c["quantity"] for c in zero)


@pytest.mark.parametrize(
    "change",
    [
        {"decision": "HOLD"},
        {"directionalAllowed": False},
        {"decision": "HOLD", "rawDecision": "HOLD", "directionalAllowed": False},
    ],
)
def test_forced_downgrade_does_not_authorize_a_sale(change):
    report, snapshot = _market()
    rules = build_candidates({**report, **change}, snapshot, {"currentQty": 1800})
    assert [row["purpose"] for row in rules] == ["REMINDER", "REMINDER"]


def test_ma20_and_middle_band_are_a_single_offer():
    report, snapshot = _market(low="1015", high="1024")
    rules = build_candidates(report, snapshot, {"currentQty": 0})
    assert len(rules) == 2
    for row in rules:
        assert row["support"]["name"] == row["support"]["evidenceClass"] == "MA20"
    for level in snapshot["levels"]:
        level["supportingEvidence"] = [
            s for s in level["supportingEvidence"] if s["name"] == "BOLL_MIDDLE"
        ]
    alternate = build_candidates(report, snapshot, {"currentQty": 0})
    assert [c["support"]["evidenceClass"] for c in alternate] == ["MA20", "MA20"]


@pytest.mark.parametrize(
    "change",
    [
        {"basisId": "other"},
        {"rawPriceFen": "900"},
        {"tradeDate": "2026-11-06"},
        {"evidenceRefs": ["unknown"]},
        {"windows": [20]},
        {"levelId": "another"},
        {"supportingEvidence": []},
    ],
)
def test_cross_basis_forged_or_unsupported_level_is_never_a_candidate(change):
    report, snapshot = _market()
    snapshot["levels"][0].update(change)
    rules = build_candidates(report, snapshot, {"currentQty": 900})
    assert [rule["direction"] for rule in rules] == ["GT"]


def test_nearby_evidence_must_be_on_the_snapshot_and_relevant():
    report, snapshot = _market()
    first, second = snapshot["levels"]
    first["supportingEvidence"] = [s for s in first["supportingEvidence"] if s["name"] != "ATR14"]
    for option in second["supportingEvidence"]:
        if option["name"] == "ATR14":
            option["evidenceId"] = first["evidenceRefs"][0]
    assert build_candidates(report, snapshot, {"currentQty": 900}) == []


def test_insufficient_window_or_volume_blocks_dependent_candidates():
    assert not build_candidates(*_market(count=20), {"currentQty": 0})
    (low,) = build_candidates(*_market(volume=0), {"currentQty": 100})
    assert low["direction"] == "LT"


def test_do_not_mix_reports_and_snapshots_or_substitute_opaque_report_prices():
    report, snapshot = _market()
    report.update(summary="前高 999.99", priceFen=99999)
    assert all(c["priceFen"] < 99999 for c in build_candidates(report, snapshot, {"currentQty": 0}))
    with pytest.raises(ValueError, match="snapshot mismatch"):
        build_candidates(report, {**snapshot, "seriesHash": "b" * 64}, {"currentQty": 900})
