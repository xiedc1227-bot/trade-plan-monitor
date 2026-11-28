"""Independent source and retained engineering witness for the unfrozen X03 case."""

import json
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from tests.unit.test_confirmation_selection import confirmation_fixture

from trade_plan_monitor.ai.plan_extraction import build_current_plan_prompt
from trade_plan_monitor.decision.confirmation_selection import (
    evaluate_confirmation,
    select_confirmation,
)
from trade_plan_monitor.decision.market_regime import classify_market_regime
from trade_plan_monitor.decision.quantity_policy import calculate_quantity
from trade_plan_monitor.domain.daily_plan_validation import (
    daily_draft_content_sha256,
    daily_draft_json,
    load_daily_draft_json,
)
from trade_plan_monitor.market_index.models import LinkedIndexFacts

FIXTURES = Path(__file__).parents[1] / "fixtures/plan_assurance"
SOURCE_SHA256 = "de27c66ccb665a8b240acef05aa7e657c7010f2e943fb17ae838ce463c3fcea7"
WITNESS_CONTENT_SHA256 = "1f7598fda95bdf93f5b03d7153cfa4007ca09438a0812d8a242135a71f8bee99"


@pytest.fixture(scope="module")
def x03():
    original = (FIXTURES / "pma-x03-source.txt").read_bytes()
    assert sha256(original).hexdigest() == SOURCE_SHA256
    truth = json.loads((FIXTURES / "pma-x03-truth.json").read_bytes())
    content = (FIXTURES / "pma-x03-witness.json").read_text(encoding="utf-8")
    draft = load_daily_draft_json(content)
    assert daily_draft_content_sha256(draft) == WITNESS_CONTENT_SHA256
    return original.decode(), truth, draft


def test_x03_independent_anchors_and_relations_match_unfrozen_source(x03):
    source, truth, _ = x03
    assert len(source) == 990 and len(source.encode()) == 2346
    assert truth["expected_case"] == "PASS_FOR_HUMAN_REVIEW"
    assert truth["origin"] == "CONSTRUCTED_NATURAL_LANGUAGE"
    assert truth["manifest_frozen"] is truth["authority_granted"] is False
    atoms = {row["atom_id"]: row for row in truth["obligations"]}
    assert len(atoms) == len(truth["obligations"]) == 53
    relations = {row["relation_id"]: row for row in truth["relations"]}
    assert set(relations) == {"X03-REL-DATE-AND-HUMAN", "X03-REL-COMPLETE-P0"}
    for relation in relations.values():
        assert relation["authority_granted"] is False
        assert set(relation["inputs"]) <= atoms.keys()
    for row in (*atoms.values(), *(s for r in relations.values() for s in r["evidence_spans"])):
        assert row["source_ref"] == "MAIN-X03" and row["source_sha256"] == SOURCE_SHA256
        assert 0 <= row["start"] < row["end"] <= len(source)
        assert source[row["start"]:row["end"]] == row["quote"]


def test_x03_witness_reuses_exact_s0_and_keeps_activation_separate(x03):
    _, truth, draft = x03
    assert load_daily_draft_json(daily_draft_json(draft)) == draft
    plan = draft.to_executable()
    assert plan is not None
    assert (plan.schema_version, plan.execution_version) == (6, "condition-plan-v2")
    assert plan.activation.model_dump(mode="json") == truth["activation_oracle"]["activation"]
    assert truth["activation_oracle"]["human_enable_required"] is True
    assert (plan.symbol, plan.market, plan.reference_market.index_code) == (
        "600000.SH", "SSE", "000001.SH",
    )
    assert plan.position.max_qty == 3000
    assert plan.position.core_target_qty is plan.position.tactical_target_qty is None
    assert not plan.alert_rules and not plan.risk_branches
    rule, = plan.ordinary_rules
    assert (rule.side, rule.bucket, rule.confirmation.kind) == (
        "BUY", "TACTICAL", "OFFICIAL_DAILY_CLOSE",
    )
    assert rule.market_policy.exception_policy == "BLOCK_P1"
    assert rule.quantity_policy.base_quantity == 1000
    assert rule.quantity_policy.signal_quantity_policy == "FREEZE"
    assert rule.independent_signal.mode == "ONCE_PER_RULE"
    assert rule.execution_window == "NEXT_EXCHANGE_SESSION_ONLY"
    assert rule.condition.type == "ALL"
    price, average = rule.condition.conditions
    assert (price.type, price.field, price.offset, price.range.model_dump()) == (
        "DAILY_PRICE_IN_RANGE", "close", 0,
        {"low_fen": 980, "high_fen": 1020, "include_low": True, "include_high": True},
    )
    assert (average.type, average.field, average.offset, average.comparator) == (
        "DAILY_PRICE_COMPARE", "close", 0, "GTE",
    )
    assert (average.reference.indicator, average.reference.offset) == ("MA20", 0)
    assert average.reference.parameters == {"period": 20}


@pytest.mark.parametrize(("index_values", "regime", "group", "candidate", "blocker"), [
    ((100, 100, 90, 110, 95), "NORMAL_TRANSITION", "S0", 1000, None),
    ((95, 100, 90, 110, 95), "WEAK", "S1", 500, None),
    ((90, 100, 100, 110, 95), "BROKEN", "S2", None, "P1_EXCEPTION_REQUIRED"),
    ((90, 100, None, 110, 95), "UNKNOWN", None, None, "MARKET_INPUT_UNKNOWN"),
])
def test_x03_market_routes_with_synthetic_index_operands(
    x03, index_values, regime, group, candidate, blocker,
):
    _, _, draft = x03
    day = date(2026, 11, 6)
    facts = LinkedIndexFacts(
        reference_market=draft.reference_market,
        decision_session=day,
        evidence_cutoff=datetime(2026, 11, 6, 16, tzinfo=ZoneInfo("Asia/Shanghai")),
        **dict(zip(
            ("close", "ma20", "ma60", "ma20_5", "low20"),
            (None if value is None else Decimal(value) for value in index_values),
            strict=True,
        )),
    )
    observed = classify_market_regime(facts).regime
    assert observed == regime
    rule, = draft.ordinary_rules
    selection = select_confirmation(regime=observed, ordinary_quantity_available=True,
                                    strength="STRONG" if regime == "BROKEN" else "UNKNOWN")
    assert (selection.group, selection.blocker) == (group, blocker)
    assert selection.needs_strength == (regime == "BROKEN")
    result = calculate_quantity(
        base_quantity=rule.quantity_policy.base_quantity, regime=observed,
        minimum=100, increment=100, capacity=3000,
        condition="SATISFIED", risk="UNSATISFIED", route_blocker=selection.blocker,
    )
    assert result.candidate_quantity == candidate
    assert result.authorized_quantity == (candidate or 0)
    if blocker:
        assert blocker in result.blockers


@pytest.mark.parametrize(("close", "history_close", "expected"), [
    (980, 980, "SATISFIED"),
    (1020, 1020, "SATISFIED"),
    (979, 979, "UNSATISFIED"),
    (1021, 1021, "UNSATISFIED"),
    (980, 1000, "UNSATISFIED"),
])
def test_x03_s0_requires_inclusive_range_and_own_day_ma20(x03, close, history_close, expected):
    _, _, draft = x03
    plan = draft.to_executable()
    rule, = plan.ordinary_rules
    _, series, day = confirmation_fixture()
    bars = []
    for index, bar in enumerate(series.bars):
        price = Decimal(close if index == len(series.bars) - 1 else history_close)
        bars.append(bar.model_copy(update={
            "open": price, "high": price + 1, "low": price - 1, "close": price,
        }))
    result, proofs = evaluate_confirmation(
        plan, rule, "S0", series=series.model_copy(update={"bars": tuple(bars)}),
        facts=(), decision_session=day, risk="UNSATISFIED",
    )
    assert result == expected
    proof, = proofs
    assert proof.outcome == expected
    assert Decimal(proof.children[1].operands[1]) == Decimal(close + 19 * history_close) / 20


def test_x03_v12_assembly_keeps_full_original_under_input_cap(x03):
    source, _, _ = x03
    prompt = build_current_plan_prompt(source)
    _, marker, tail = prompt.partition("UNTRUSTED_PLAN_DATA_START\n")
    assert marker and json.loads(tail.removesuffix("\nUNTRUSTED_PLAN_DATA_END")) == {
        "source_text": source,
    }
    assert len(prompt) <= 50_000
