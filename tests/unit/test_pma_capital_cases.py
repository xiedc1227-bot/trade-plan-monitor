"""Check the retained X07 and X08 capital policies against their exact sources."""

import json
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest
from pydantic import ValidationError
from tests.unit.test_market_regime import index_fixture
from tests.unit.test_relative_strength import stock_fixture

from trade_plan_monitor.decision.p3_basis import CapitalLot, release_basis
from trade_plan_monitor.decision.p3_capital import assess_capital
from trade_plan_monitor.decision.p3_composition import evaluate_p3_market
from trade_plan_monitor.decision.unified_lifecycle import check_execution, confirm_signal
from trade_plan_monitor.domain.daily_plan_validation import (
    daily_draft_content_sha256,
    load_daily_draft_json,
)
from trade_plan_monitor.domain.market_linkage_models import legal_quantity_floor
from trade_plan_monitor.domain.market_quantity_rules import official_buy_grid

FIXTURES = Path(__file__).parents[1] / "fixtures/plan_assurance"
SOURCE_HASHES = {
    "x07": "73319a78f89b104251f58e76029189bed62564b4031ec73c5b6951fd313b8884",
    "x08": "ce9f24c5870c4310b4b28513b3ac269ece2cb1b501811964d7af796eb4633d47",
}
CONTENT_HASHES = {
    "x07": "0ac632064f022b642214ea237d299750614028ce2416cf99605240029ee455f1",
    "x08": "200b2966cefefe0ca7d2e911574bfdd09c2ef8a1648dbcf437e8e91a9b0d29dc",
}


def capital_case(case_id):
    data = json.loads((FIXTURES / f"pma-{case_id}-capital-case.json").read_bytes())
    source = data["source"]
    assert sha256(source.encode()).hexdigest() == SOURCE_HASHES[case_id]
    assert data["expected_case"] == "PASS_FOR_HUMAN_REVIEW"
    assert data["manifest_frozen"] is data["relation"]["authority_granted"] is False
    for row in data["relation"]["evidence_spans"]:
        assert row["source_sha256"] == SOURCE_HASHES[case_id]
        assert source[row["start"]:row["end"]] == row["quote"]
    draft = load_daily_draft_json(json.dumps(data["engineering_witness"], ensure_ascii=False))
    assert daily_draft_content_sha256(draft) == CONTENT_HASHES[case_id]
    plan = draft.to_executable()
    assert plan is not None and plan.schema_version == 9
    assert plan.position.limit.mode == data["relation"]["position_policy"]
    assert plan.position.limit.capital_policy.mode == data["relation"]["budget_policy"]
    return plan


@pytest.mark.parametrize(("quote", "basis", "state", "after", "blockers"), [
    (1000, 899398, "PASS", 1000000, ()),
    (1001, 899398, "FAIL", 1000100, ("CAPITAL_LIMIT_EXCEEDED",)),
    (1000, None, "UNKNOWN", None, ("CAPITAL_BASE_UNKNOWN",)),
])
def test_x07_open_cost_cap_is_inclusive_and_never_resizes(quote, basis, state, after, blockers):
    plan = capital_case("x07")
    rule, = plan.ordinary_rules
    assert rule.pretrade_policy.economics.mode == "NONE"
    assert rule.quantity_policy.base_quantity == 100
    result = assess_capital(
        plan.position, quantity=100, price_fen=quote, total_qty=400,
        retained_basis_fen=basis, symbol=plan.symbol, session=date(2026, 11, 13),
    )
    assert result.quantity == 100 and result.share_capacity.mode == "UNBOUNDED"
    assert (result.outcome, result.after_fen, result.blockers) == (state, after, blockers)
    if result.buy_debit is not None:
        assert result.buy_debit.fees == {"COMMISSION": 500, "TRANSFER": 2}
        assert result.buy_debit.debit_fen == (quote + 1) * 100 + 502


def _assert_x07_fee_application(plan, expected_schedule):
    rule, = plan.ordinary_rules
    assert rule.pretrade_policy.economics.mode == "NONE"
    policy = plan.position.limit.capital_policy
    assert policy.mode == "OPEN_COST_CAP"
    assert policy.buy_cost_schedule.model_dump(mode="json") == expected_schedule, (
        "X07 fee schedule differs from independent source evidence"
    )


def test_x07_open_cost_cap_binds_complete_fee_schedule():
    original = capital_case("x07")
    data = json.loads((FIXTURES / "pma-x07-capital-case.json").read_bytes())
    fee_application = data["fee_application"]
    assert fee_application["relation_id"] == "X07-REL-FEE-APPLICATION"
    assert fee_application["operator"] == "COMPLETE_APPLICABLE_SCHEDULE"
    assert fee_application["purpose"] == "BUY_COST_SCHEDULE"
    assert fee_application["authority_granted"] is False
    assert data["source"][1287:1315] == "即使经济性NONE，预算也必须使用下面完整适用买入费用表"
    spans = fee_application["evidence_spans"]
    assert [(row["start"], row["end"]) for row in spans] == [(1359, 1474), (1476, 1600)]
    for row in spans:
        assert row["source_sha256"] == SOURCE_HASHES["x07"]
        assert data["source"][row["start"]:row["end"]] == row["quote"]

    expected_schedule = fee_application["schedule"]
    _assert_x07_fee_application(original, expected_schedule)

    raw = data["engineering_witness"]
    schedule = raw["position"]["limit"]["capital_policy"]["buy_cost_schedule"]
    stamp, = (component for component in schedule["components"] if component["id"] == "STAMP")
    assert (stamp["side"], stamp["rate"]) == ("SELL", "0.0005")
    stamp["rate"] = "0.0006"
    changed = load_daily_draft_json(json.dumps(raw)).to_executable()
    assert changed is not None

    for plan in (original, changed):
        result = assess_capital(
            plan.position, quantity=100, price_fen=1000, total_qty=400,
            retained_basis_fen=899398, symbol=plan.symbol, session=date(2026, 11, 13),
        )
        assert result.outcome == "PASS"
        assert result.buy_debit is not None
        assert result.buy_debit.debit_fen == 100602

    with pytest.raises(AssertionError, match="X07 fee schedule differs from independent source"):
        _assert_x07_fee_application(changed, expected_schedule)


def test_x07_partial_sale_releases_only_its_retained_cost():
    capital_case("x07")
    opening = CapitalLot(lot_id="synthetic", bucket="TACTICAL", quantity=400,
                         retained_basis_fen=450001)
    result = release_basis((opening,), ({"id": opening.lot_id, "bucket": "TACTICAL",
                                        "quantity": 100},))
    remainder, = result.lots
    assert (result.released_fen, remainder.quantity, remainder.retained_basis_fen) == (
        112500, 300, 337501,
    )


def _confirm_x08_signal(plan, inventory, *, previous=()):
    rule, = plan.ordinary_rules
    day, next_day = date(2026, 11, 13), date(2026, 11, 16)
    history = (day - timedelta(days=offset) for offset in range(83, -1, -1))
    days = tuple(session for session in history if session.weekday() < 5)
    _, _, bars, template_cutoff = index_fixture(len(days))
    tz = template_cutoff.tzinfo
    index_bars = tuple(bar.model_copy(update={
        "bar_at": datetime.combine(session, time(15), tz),
        "observed_at": datetime.combine(session, time(16), tz),
    }) for session, bar in zip(days, bars, strict=True))
    cutoff = datetime.combine(day, time(17), tz)
    stock = stock_fixture(days, cutoff)
    stock = stock.model_copy(update={"bars": tuple(bar.model_copy(update={
        "open": Decimal(1000), "close": Decimal(1000),
        "high": Decimal(1001), "low": Decimal(999),
    }) for bar in stock.bars)})
    dates = (*days, next_day)
    result = evaluate_p3_market(
        plan, rule, series=stock, index_bars=index_bars, session_dates=dates,
        decision_session=day, cutoff=cutoff, inventory=inventory, risk="UNSATISFIED",
    )
    signal = confirm_signal(
        plan, rule, series=stock, facts=(), previous=previous, session_dates=dates,
        plan_version_id="synthetic-x08", review_id="synthetic-x08-review", linkage=result.decision,
    )
    return signal, datetime.combine(next_day, time(10), tz)


def test_x08_only_admitted_quote_changes_execution_of_same_frozen_signal():
    data = json.loads((FIXTURES / "pma-x08-capital-case.json").read_bytes())
    relation = data["relation"]
    assert relation["occurrence_reset_on_quote"] is False
    assert (1259, 1276, "更新报价不重置机会，不改变冻结数量") in {
        (row["start"], row["end"], row["quote"]) for row in relation["evidence_spans"]
    }

    plan = capital_case("x08")
    inventory = {"known": True, "total_qty": 900, "revision": 1}
    signal, evaluated_at = _confirm_x08_signal(plan, inventory)
    assert signal["planned_qty"] == 100
    signal_id = signal["signal_id"]
    quotes = ((1000, "READY", 100), (1001, "CONFIRMED", 0), (999, "READY", 100))
    for quote, state, quantity in quotes:
        signal = check_execution(
            plan, signal, inventory=inventory, quote_fen=quote,
            evaluated_at=evaluated_at,
            tradable=True, risk_blocked=False, risk_known=True,
        )
        assert (signal["signal_id"], signal["planned_qty"], signal["state"]) == (
            signal_id, 100, state,
        )
        assert signal["executable_qty"] == quantity
        assert signal["capital_execution"]["after_fen"] == quote * 1000
        assert ("CAPITAL_LIMIT_EXCEEDED" in signal["blockers"]) == (quote == 1001)
        if quote in (1001, 999):
            repeated, _ = _confirm_x08_signal(plan, inventory, previous=(signal,))
            assert repeated is None, f"quote {quote} reopened the same opportunity"


def test_x08_does_not_derive_quantity_from_market_value_capacity():
    data = json.loads((FIXTURES / "pma-x08-capital-case.json").read_bytes())
    relation = data["relation"]
    assert relation["quantity_from_money"] is False
    assert (1226, 1235, "也不按金额反推数量") in {
        (row["start"], row["end"], row["quote"]) for row in relation["evidence_spans"]
    }

    plan = capital_case("x08")
    rule, = plan.ordinary_rules
    assert rule.pretrade_policy.sizing.mode == "FIXED_Q0"
    inventory = {"known": True, "total_qty": 400, "revision": 1}
    signal, evaluated_at = _confirm_x08_signal(plan, inventory)
    assert signal["planned_qty"] == 100
    signal_id = signal["signal_id"]

    grid = official_buy_grid(plan.symbol, evaluated_at.date())
    assert grid is not None and (grid.minimum, grid.increment) == (100, 100)
    limit = plan.position.limit
    for quote, expected_capacity in ((1000, 600), (1001, 500)):
        amount_room = limit.capital_policy.cap_fen // quote - inventory["total_qty"]
        assert legal_quantity_floor(
            amount_room, minimum=grid.minimum, increment=grid.increment,
        ) == expected_capacity
        assert limit.max_qty - inventory["total_qty"] >= expected_capacity
        signal = check_execution(
            plan, signal, inventory=inventory, quote_fen=quote,
            evaluated_at=evaluated_at, tradable=True, risk_blocked=False, risk_known=True,
        )
        assert signal["signal_id"] == signal_id
        assert signal["state"] == "READY"
        assert signal["planned_qty"] == signal["executable_qty"] == 100
        assert signal["capital_execution"]["after_fen"] == 500 * quote


def test_x08_market_value_cap_does_not_use_historical_cost_or_fee_schedule():
    data = json.loads((FIXTURES / "pma-x08-capital-case.json").read_bytes())
    relation = data["relation"]
    assert relation["historical_cost_required"] is relation["buy_cost_schedule_required"] is False
    assert (1200, 1225, "不要求历史成本，不提供预算费用表、现金或成本初始化") in {
        (row["start"], row["end"], row["quote"]) for row in relation["evidence_spans"]
    }

    plan = capital_case("x08")
    rule, = plan.ordinary_rules
    without_cost, with_cost = (
        assess_capital(
            plan.position, quantity=rule.quantity_policy.base_quantity, price_fen=1000,
            total_qty=900, retained_basis_fen=cost, symbol=plan.symbol,
            session=date(2026, 11, 13),
        )
        for cost in (None, 2_000_000)
    )
    assert without_cost == with_cost
    assert without_cost.outcome == "PASS"
    assert without_cost.quantity == 100
    assert without_cost.after_fen == 1_000_000
    assert without_cost.buy_debit is None

    x07_policy = capital_case("x07").position.limit.capital_policy
    raw = data["engineering_witness"]
    cap = raw["position"]["limit"]["capital_policy"]
    cap["buy_cost_schedule"] = x07_policy.buy_cost_schedule.model_dump(mode="json")
    with pytest.raises(ValidationError) as rejected:
        load_daily_draft_json(json.dumps(raw))
    fee_location = (
        "position", "limit", "DraftCombinedCapitalLimit", "capital_policy",
        "DraftMarketValueCap", "buy_cost_schedule",
    )
    assert any(
        issue["type"] == "extra_forbidden" and issue["loc"][-len(fee_location):] == fee_location
        for issue in rejected.value.errors()
    )


@pytest.mark.parametrize(("total_qty", "price_fen", "expected"), [
    (0, 1000, ("PASS", 0, 100000, 900000, ())),
    (None, 1000, ("UNKNOWN", None, None, None, ("CAPITAL_POSITION_UNKNOWN",))),
    (900, None, ("UNKNOWN", None, None, None, ("CAPITAL_QUOTE_UNKNOWN",))),
], ids=["confirmed_empty_inventory", "unknown_inventory", "unknown_quote"])
def test_x08_unknown_inventory_or_quote_is_not_zero(total_qty, price_fen, expected):
    data = json.loads((FIXTURES / "pma-x08-capital-case.json").read_bytes())
    relation = data["relation"]
    assert relation["unknown_inventory_or_quote_is_zero"] is False
    assert (1236, 1247, "未知库存/报价不能当0") in {
        (row["start"], row["end"], row["quote"]) for row in relation["evidence_spans"]
    }

    plan = capital_case("x08")
    rule, = plan.ordinary_rules
    result = assess_capital(
        plan.position, quantity=rule.quantity_policy.base_quantity,
        price_fen=price_fen, total_qty=total_qty, retained_basis_fen=None,
        symbol=plan.symbol, session=date(2026, 11, 13),
    )

    assert result.quantity == 100
    assert (result.total_qty, result.price_fen) == (total_qty, price_fen)
    assert (
        result.outcome, result.before_fen, result.after_fen, result.remaining_fen, result.blockers
    ) == expected


def test_x08_simulation_account_scope_is_explicit():
    data = json.loads((FIXTURES / "pma-x08-capital-case.json").read_bytes())
    relation = data["relation"]
    assert (1067, 1079, "范围SIMULATION") in {
        (row["start"], row["end"], row["quote"]) for row in relation["evidence_spans"]
    }

    plan = capital_case("x08")
    account_scope = plan.position.limit.capital_policy.account_scope
    assert account_scope == relation["account_scope"] == "SIMULATION"

    raw = data["engineering_witness"]
    raw["position"]["limit"]["capital_policy"]["account_scope"] = None
    draft = load_daily_draft_json(json.dumps(raw))
    assert draft.position.limit.capital_policy.account_scope is None
    assert draft.to_executable() is None


def test_x08_share_cap_can_block_even_when_market_value_fits():
    plan = capital_case("x08")
    result = assess_capital(
        plan.position, quantity=100, price_fen=900, total_qty=1000,
        retained_basis_fen=None, symbol=plan.symbol, session=date(2026, 11, 13),
    )
    assert result.outcome == "FAIL" and result.quantity == 100
    assert result.after_fen == 990000 and result.buy_debit is None
    assert result.blockers == ("MAX_QUANTITY_CAPACITY",)
