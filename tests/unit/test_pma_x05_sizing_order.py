"""Record the specific X05 sizing order that the existing P2 policy cannot represent."""

import json
from datetime import date
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest

from trade_plan_monitor.decision.p2_sizing import calculate_sizing
from trade_plan_monitor.decision.quantity_policy import calculate_quantity
from trade_plan_monitor.domain.daily_plan_validation import (
    daily_draft_content_sha256,
    load_daily_draft_json,
)
from trade_plan_monitor.domain.market_linkage_models import legal_quantity_floor
from trade_plan_monitor.domain.market_quantity_rules import official_buy_grid

FIXTURES = Path(__file__).parents[1] / "fixtures/plan_assurance"
SOURCE_SHA256 = "042a9306390fe19da801115f26e14ebf951c94dae77bc9fb2b84cba7e6b9cb29"
WITNESS_CONTENT_SHA256 = "67769d8fd7c344be6d750e28a68320fae6cfba43d8feb145f13f433311c33b4b"


@pytest.fixture(scope="module")
def x05():
    source = (FIXTURES / "pma-x05-source.txt").read_bytes()
    assert len(source) == 3388 and sha256(source).hexdigest() == SOURCE_SHA256
    source_text = source.decode("utf-8")
    truth = json.loads((FIXTURES / "pma-x05-sizing-truth.json").read_bytes())
    assert truth["expected_case"] == "PASS_FOR_HUMAN_REVIEW"
    assert truth["manifest_frozen"] is truth["relation"]["authority_granted"] is False
    assert truth["relation"]["relation_id"] == "X05-REL-SIZING-SEQUENCE"
    assert truth["relation"]["order"] == [
        "TIER_MULTIPLIER", "MARKET_MULTIPLIER", "ONE_LEGAL_FLOOR", "WHOLE_CAPACITY_CHECK",
    ]
    for span in truth["relation"]["evidence_spans"]:
        assert span["source_sha256"] == SOURCE_SHA256
        assert source_text[span["start"]:span["end"]] == span["quote"]
    content = (FIXTURES / "pma-x05-witness.json").read_text(encoding="utf-8")
    draft = load_daily_draft_json(content)
    assert daily_draft_content_sha256(draft) == WITNESS_CONTENT_SHA256
    assert (draft.schema_version, draft.execution_version) == (8, "condition-plan-v4")
    plan = draft.to_executable()
    assert plan is not None
    rule, = plan.ordinary_rules
    assert rule.pretrade_policy.economics.mode == "PREVIEW_ONLY"
    return plan, rule.pretrade_policy.sizing, truth["relation"]


@pytest.mark.parametrize(("atr_fen", "tier", "quantity"), [
    ("29.999", 0, 1000), ("30", 1, 500), ("59.999", 1, 500), ("60", 2, 200),
])
def test_x05_retained_sizing_tier_boundaries(x05, atr_fen, tier, quantity):
    plan, sizing, _ = x05
    grid = official_buy_grid(plan.symbol, date(2026, 11, 2))
    assert (grid.minimum, grid.increment) == (100, 100)
    result = calculate_sizing(sizing, atr_fen=Decimal(atr_fen), close_fen=Decimal(1000),
                              minimum=grid.minimum, increment=grid.increment)
    assert (result.tier_index, result.q0, result.blocker) == (tier, quantity, None)


@pytest.mark.parametrize(("increment", "q0", "old_ceiling", "old_quantity"), [
    (100, 200, 100, 100),
    (200, 100, 50, 0),
], ids=["registered-grid", "synthetic-diagnostic-grid"])
def test_x05_one_floor_source_differs_from_p2_two_floors(
    x05, increment, q0, old_ceiling, old_quantity,
):
    _, sizing, oracle = x05
    sized = calculate_sizing(sizing, atr_fen=Decimal(60), close_fen=Decimal(1000),
                             minimum=100, increment=increment)
    assert (sized.tier_index, sized.q0) == (2, q0)
    retained_p2 = calculate_quantity(
        base_quantity=sized.q0, regime="WEAK", minimum=100, increment=increment,
        capacity=1000, condition="SATISFIED", risk="UNSATISFIED", route_blocker=None,
    )
    assert (retained_p2.ceiling, retained_p2.authorized_quantity) == (old_ceiling, old_quantity)

    # Derive the source's alternative independently of the P2 sizing result.
    source_multiplier = Decimal(oracle["tiers"][2]["multiplier"])
    source_ceiling = int(Decimal(oracle["base_qty"]) * source_multiplier * Decimal("0.5"))
    assert source_ceiling == 125
    assert legal_quantity_floor(source_ceiling, minimum=100, increment=increment) == 100
