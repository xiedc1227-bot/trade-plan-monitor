"""Offline evidence for the retained X05 daily data declaration."""

import json
from decimal import Decimal

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_broken_source import _DAYS
from tests.unit.test_pma_x05_session_alignment import _CUTOFF, _D, _stock
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_daily_source_offline
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json
from trade_plan_monitor.market_data.daily_data import DailyAdmissionError, admit_qfq_daily
from trade_plan_monitor.market_data.models import DailyBar

_SPAN = (85, 114)
_SESSIONS = _DAYS[-3:]
_PROVIDER = "x05-local-synthetic"


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _analyze(plan, source, **changes):
    inputs = {"daily_span": _SPAN, "official_completed_daily": True}
    return analyze_x05_daily_source_offline(plan, source, **(inputs | changes))


def _daily_inputs():
    return {
        "raw_bars": tuple(
            DailyBar(
                symbol="600000.SH", trade_date=day, open_fen=1001, high_fen=1002,
                low_fen=1000, close_fen=1001, volume_shares=100, amount_yuan=Decimal(1001),
                is_official=True, received_at=_stock(day).received_at,
            )
            for day in _SESSIONS
        ),
        "factors": dict(zip(_SESSIONS, (Decimal(1), Decimal(1), Decimal(2)), strict=True)),
        "adjustment_as_of": _D,
        "quote_basis_factor": Decimal(2),
        "provider": _PROVIDER,
        "session_dates": _SESSIONS,
        "suspended_dates": (),
        "cutoff": _CUTOFF,
    }


def test_x05_daily_declaration_binds_the_existing_monitoring_policy(schema12_plan, retained_source):
    truth = json.loads((FIXTURES / "pma-x05-daily-source-truth.json").read_bytes())
    span = truth["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]

    result = _analyze(schema12_plan, retained_source)
    assert result.relation_id == truth["atom_id"] == "X05-R-DATA-COMPLETE"
    assert result.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    terms = truth["semantic_assertion"]
    assert result.price_basis == schema12_plan.monitoring.price_basis == terms["price_basis"]
    assert result.source_requirement == terms["source_requirement"] == "ONE_VERIFIED_PROVIDER"
    assert result.comparability_requirement == terms["comparability_requirement"]
    assert result.official_completed_daily is terms["official_completed_daily"] is True
    assert terms["already_available"] is False
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is truth["authority_granted"] is False


@pytest.mark.parametrize(("field", "changed"), [
    ("price_basis", "RAW"),
    ("source_requirement", "ONE_UNVERIFIED_PROVIDER"),
    ("comparability_requirement", "UNCHECKED_QUOTE_BASIS"),
])
def test_x05_daily_declaration_rejects_changed_monitoring_fields(schema12_payload, field, changed):
    schema12_payload["monitoring"][field] = changed
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"


@pytest.mark.parametrize(("original", "replacement"), [
    ("前复权", "未复权"),
    ("已核实", "未核实"),
    ("完整官方", "部分官方"),
    ("完整官方", "完整非官方"),
], ids=["unadjusted", "unverified", "incomplete", "unofficial"])
def test_x05_daily_declaration_rejects_source_rewrites(
    schema12_plan, retained_source, original, replacement,
):
    changed = retained_source.replace(original.encode(), replacement.encode(), 1)
    assert changed != retained_source
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        _analyze(schema12_plan, changed)


def test_x05_daily_declaration_requires_complete_official_bars(schema12_plan, retained_source):
    with pytest.raises(ValueError, match="complete official daily bars"):
        _analyze(schema12_plan, retained_source, official_completed_daily=False)


@pytest.mark.parametrize("span", [(115, 126), (85, 126), (85, 113), (986, 998), (85.0, 114)])
def test_x05_daily_declaration_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 daily source span"):
        _analyze(schema12_plan, retained_source, daily_span=span)


def test_x05_existing_offline_admission_builds_comparable_official_qfq():
    series = admit_qfq_daily(**_daily_inputs())
    assert series.symbol == "600000.SH" and series.provider == _PROVIDER
    assert tuple(bar.trade_date for bar in series.bars) == _SESSIONS
    assert all(bar.official and bar.price_basis == "QFQ" for bar in series.bars)
    assert {bar.basis_id for bar in series.bars} == {series.basis_id}
    assert series.quote_comparable is True
    assert (series.bars[0].close, series.bars[-1].close) == (Decimal("500.5"), Decimal(1001))


@pytest.mark.parametrize("change", [
    "missing-factor", "quote-mismatch", "provisional", "incomplete",
])
def test_x05_existing_offline_admission_rejects_unverifiable_or_incomplete_data(change):
    inputs = _daily_inputs()
    first, middle, last = inputs["raw_bars"]
    error_code = "PRICE_BASIS_UNVERIFIED"
    if change == "missing-factor":
        del inputs["factors"][middle.trade_date]
    elif change == "quote-mismatch":
        inputs["quote_basis_factor"] = Decimal(1)
    elif change == "provisional":
        inputs["raw_bars"] = (first, middle.model_copy(update={"is_official": False}), last)
    else:
        inputs["raw_bars"] = (first, last)
        error_code = "DAILY_SESSION_OR_BASIS_UNVERIFIED"

    with pytest.raises(DailyAdmissionError) as error:
        admit_qfq_daily(**inputs)
    assert error.value.code == error_code
