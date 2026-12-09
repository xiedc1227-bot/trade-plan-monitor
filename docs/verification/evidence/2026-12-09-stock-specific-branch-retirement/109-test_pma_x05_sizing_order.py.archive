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


@pytest.fixture
def schema12_payload(x05):
    raw = json.loads((FIXTURES / "pma-x05-witness.json").read_bytes())
    raw.update(schema_version=12, execution_version="condition-plan-v8")
    raw["ordinary_rules"][0]["pretrade_policy"]["policy_version"] = "pretrade-policy-v2"
    return raw


@pytest.fixture
def schema12_plan(schema12_payload):
    from trade_plan_monitor.domain.plan_codec import load_schema12_plan_json

    return load_schema12_plan_json(json.dumps(schema12_payload))


def test_x05_schema12_roundtrip_and_independent_content_hash(schema12_plan, schema12_payload):
    from trade_plan_monitor.domain.plan_codec import (
        dump_schema12_plan_json,
        load_schema12_plan_json,
    )
    from trade_plan_monitor.domain.plan_hash import schema12_plan_content_sha256

    canonical = dump_schema12_plan_json(schema12_plan)
    assert canonical == json.dumps(
        schema12_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )
    assert load_schema12_plan_json(canonical) == schema12_plan
    preimage = dict(schema12_payload)
    for key in ("plan_id", "version", "name", "metadata"):
        del preimage[key]
    expected = sha256(b"plan-review-content-v9\x00" + json.dumps(
        preimage, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    ).encode()).hexdigest()
    assert schema12_plan_content_sha256(schema12_plan) == expected != WITNESS_CONTENT_SHA256
    changed = schema12_plan.model_copy(update={"name": "Offline X05 display"})
    assert schema12_plan_content_sha256(changed) == expected
    changed = schema12_plan.model_copy(update={"position": {"max_qty": 3100}})
    assert schema12_plan_content_sha256(changed) != expected


@pytest.mark.parametrize("bad", [
    "missing", "float", "legacy", "policy", "exception", "evidence", "required", "fixed",
])
def test_x05_schema12_rejects_implicit_or_mixed_policy(schema12_payload, bad):
    from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json

    policy = schema12_payload["ordinary_rules"][0]["pretrade_policy"]
    if bad == "missing":
        schema12_payload.pop("schema_version")
    elif bad == "float":
        schema12_payload["schema_version"] = 12.0
    elif bad == "legacy":
        schema12_payload["execution_version"] = "condition-plan-v4"
    elif bad == "policy":
        policy["policy_version"] = "pretrade-policy-v1"
    elif bad == "exception":
        routes = schema12_payload["ordinary_rules"][0]["market_policy"]["exception_routes"]
        routes["weak_minimum"] = "PER_OCCURRENCE"
    elif bad == "required":
        policy["economics"]["mode"] = "REQUIRED"
    elif bad == "fixed":
        schema12_payload["ordinary_rules"][0]["quantity_policy"]["base_quantity"] = 1000
    else:
        policy["level_evidence"] = [{"level": "PRESSURE"}]
    with pytest.raises(PlanDocumentError):
        load_schema12_plan_json(json.dumps(schema12_payload))


def test_x05_schema12_stays_outside_legacy_review_freeze_and_execution(
    schema12_plan, schema12_payload,
):
    from pydantic import TypeAdapter, ValidationError

    from trade_plan_monitor.ai.plan_extraction import CurrentPlanDraft
    from trade_plan_monitor.backtest.plan_schedule import LoopPlanVersion, ScheduledPlanVersion
    from trade_plan_monitor.backtest.run_input import BacktestRunInput
    from trade_plan_monitor.backtest.runner import OfflineBacktestRunner
    from trade_plan_monitor.domain import plan_codec
    from trade_plan_monitor.domain.daily_plan_validation import daily_draft_json, daily_draft_sha256
    from trade_plan_monitor.domain.plan_hash import daily_plan_content_sha256, plan_sha256
    from trade_plan_monitor.web.routers.plans import _load_reviewable_plan

    document = plan_codec.dump_schema12_plan_json(schema12_plan)
    for load in (plan_codec.load_plan_json, plan_codec.load_plan_yaml, _load_reviewable_plan):
        with pytest.raises(plan_codec.PlanDocumentError) as error:
            load(document)
        assert error.value.code == "UNSUPPORTED_PLAN_VERSION"
    with pytest.raises(ValueError, match="not a Schema 4 draft"):
        load_daily_draft_json(document)
    for write in (plan_codec.dump_plan_json, plan_codec.dump_plan_yaml,
                  plan_sha256, daily_plan_content_sha256):
        with pytest.raises(TypeError):
            write(schema12_plan)
    for write in (daily_draft_json, daily_draft_sha256, daily_draft_content_sha256):
        with pytest.raises(TypeError, match="Schema12"):
            write(schema12_plan)
    for annotation in (
        CurrentPlanDraft, LoopPlanVersion.model_fields["snapshot"].annotation,
        ScheduledPlanVersion.model_fields["snapshot"].annotation,
        BacktestRunInput.model_fields["plan_snapshot"].annotation,
    ):
        with pytest.raises(ValidationError):
            TypeAdapter(annotation).validate_python(schema12_payload)

    schema12_payload.update(schema_version=8, execution_version="condition-plan-v4")
    with pytest.raises(plan_codec.PlanDocumentError, match="executable plan schema"):
        plan_codec.load_plan_json(json.dumps(schema12_payload))
    with pytest.raises(ValidationError):
        load_daily_draft_json(json.dumps(schema12_payload))

    class NoDataset:
        def open_frozen_dataset(self, _):
            pytest.fail("offline sizing must be rejected before opening a dataset")

    with pytest.raises(TypeError, match="plan must be a TradePlan"):
        OfflineBacktestRunner(NoDataset()).run(
            plan=schema12_plan, dataset_hash="0" * 64, initial_cash_fen=100,
            execution_config=None, manual_event_risk=False,
        )


def test_x05_v12_output_rejects_the_fixed_schema12_draft_at_the_parser(schema12_plan):
    from pydantic import ValidationError

    from trade_plan_monitor.ai.extraction import _parse_untrusted_output
    from trade_plan_monitor.ai.review import server_source_clauses
    from trade_plan_monitor.domain.plan_codec import dump_schema12_plan_json

    source = (FIXTURES / "pma-x05-source.txt").read_bytes().decode("utf-8")
    clauses = [
        {
            "clause_id": row.clause_id, "start": row.start, "end": row.end,
            "excerpt": row.excerpt, "disposition": "UNRESOLVED",
            "paths": [], "reason": "Offline parser control with no source bindings",
        }
        for row in server_source_clauses(source)
    ]
    assert len(clauses) == 108
    for clause in clauses:
        assert clause["excerpt"] == source[clause["start"]:clause["end"]]

    def parse(draft):
        return _parse_untrusted_output(
            json.dumps({"draft": draft, "clauses": clauses, "bindings": []}),
            prompt_version="plan-extract-v12",
        )

    legacy = json.loads((FIXTURES / "pma-x05-witness.json").read_bytes())
    control = parse(legacy)
    assert control.draft.schema_version == 8
    assert len(control.clauses) == 108 and control.bindings == ()

    document = dump_schema12_plan_json(schema12_plan)
    assert len(document.encode("utf-8")) == 3386
    assert sha256(document.encode("utf-8")).hexdigest() == (
        "ce95083aa322f45112ddc4f61a1d7c5187447a766ed9c2c4133c9c03c28a82ac"
    )
    with pytest.raises(ValidationError) as error:
        parse(json.loads(document))
    assert [(issue["type"], issue["loc"]) for issue in error.value.errors()] == [
        ("union_tag_invalid", ("draft",)),
    ]


def _single_floor(plan, **overrides):
    from trade_plan_monitor.decision.x05_single_floor_sizing import calculate_x05_single_floor

    operands = {
        "atr_fen": Decimal("60"), "close_fen": Decimal("1000"), "quote_comparable": True,
        "regime": "WEAK", "minimum": 100, "increment": 100, "total_qty": 0,
    }
    return calculate_x05_single_floor(plan, **(operands | overrides))


@pytest.mark.parametrize(("atr", "tier", "normal", "weak"), [
    ("29.999", 0, 1000, 500), ("30", 1, 500, 200),
    ("59.999", 1, 500, 200), ("60", 2, 200, 100),
])
def test_x05_schema12_uses_exact_tiers_for_both_ordinary_routes(
    schema12_plan, atr, tier, normal, weak,
):
    from decimal import localcontext

    with localcontext() as context:
        context.prec = 1
        for regime, group, quantity in (("NORMAL_TRANSITION", "S0", normal), ("WEAK", "S1", weak)):
            result = _single_floor(schema12_plan, regime=regime, atr_fen=Decimal(atr))
            assert (result.tier_index, result.confirmation_group, result.candidate_quantity) == (
                tier, group, quantity,
            )
            assert result.blocker is None and result.authority_granted is False


@pytest.mark.parametrize(("change", "blocker"), [
    ({"atr_fen": None}, "VOLATILITY_INPUT_UNKNOWN"),
    ({"close_fen": Decimal(0)}, "VOLATILITY_INPUT_UNKNOWN"),
    ({"quote_comparable": False}, "VOLATILITY_INPUT_UNKNOWN"),
    ({"regime": "UNKNOWN"}, "MARKET_INPUT_UNKNOWN"),
    ({"regime": "BROKEN"}, "MARKET_BROKEN"),
    ({"minimum": None}, "MARKET_RULES_UNKNOWN"),
    ({"increment": None}, "MARKET_RULES_UNKNOWN"),
    ({"minimum": 200}, "MARKET_QUANTITY_BELOW_MINIMUM"),
    ({"minimum": 150}, "MARKET_QUANTITY_INCOMPATIBLE"),
])
def test_x05_schema12_unknown_and_empty_grid_stop_before_capacity(schema12_plan, change, blocker):
    result = _single_floor(schema12_plan, total_qty=None, **change)
    assert result.candidate_quantity is None and result.blocker == blocker


@pytest.mark.parametrize(("total_qty", "blocker"), [
    (2900, None), (2901, "MAX_QUANTITY_CAPACITY"), (3001, "MAX_QUANTITY_CAPACITY"),
    (None, "POSITION_UNKNOWN"),
])
def test_x05_schema12_checks_capacity_without_resizing_the_candidate(
    schema12_plan, total_qty, blocker,
):
    for increment in (100, 200):
        result = _single_floor(schema12_plan, total_qty=total_qty, increment=increment)
        assert result.upper_bound == 125 and result.candidate_quantity == 100
        assert result.blocker == blocker and result.authority_granted is False


def test_x05_schema12_preview_unavailable_keeps_the_ordinary_candidate(schema12_plan):
    from trade_plan_monitor.decision.p2_economics import calculate_economics

    rule, = schema12_plan.ordinary_rules
    result = _single_floor(schema12_plan)
    preview = calculate_economics(
        rule.pretrade_policy.economics, quantity=result.candidate_quantity,
        entry_fen=None, symbol=schema12_plan.symbol, session=date(2026, 11, 2),
    )
    assert (preview.outcome, preview.blockers) == ("UNKNOWN", ())
    assert result.candidate_quantity == 100 and result.blocker is None
    assert result.authority_granted is False


def test_x05_offline_binds_ordinary_routes_to_exact_source_and_candidate(schema12_plan):
    from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256

    from trade_plan_monitor.ai.source_x05_offline import analyze_x05_ordinary_routes_offline

    source = (FIXTURES / "pma-x05-source.txt").read_bytes()
    truth = json.loads((FIXTURES / "pma-x05-ordinary-routes-truth.json").read_bytes())
    evidence = truth["evidence_span"]
    span = (evidence["start"], evidence["end"])
    assert span == (745, 780)
    assert source.decode("utf-8")[span[0]:span[1]] == evidence["quote"]
    proof = analyze_x05_ordinary_routes_offline(schema12_plan, source, routes_span=span)
    assert proof.source_sha256 == evidence["source_sha256"] == SOURCE_SHA256
    assert proof.candidate_content_hash == CANDIDATE_SHA256
    assert proof.relation_id == truth["atom_id"] == "X05-R-ORDINARY-ROUTES"
    assert proof.spans == (span,)
    assert proof.status == "PARTIAL_OFFLINE"
    assert proof.authority_granted is truth["authority_granted"] is False

    normal = _single_floor(schema12_plan, regime="NORMAL_TRANSITION")
    weak = _single_floor(schema12_plan, regime="WEAK")
    semantic = truth["semantic_assertion"]
    rule, = schema12_plan.ordinary_rules
    assert semantic["exclusive_routes"] == [
        {"state": "NORMAL_OR_TRANSITION", "condition": f"X05-R-{normal.confirmation_group}-ALL",
         "multiplier": rule.quantity_policy.normal_factor},
        {"state": "WEAK", "condition": f"X05-R-{weak.confirmation_group}-ALL",
         "multiplier": rule.quantity_policy.weak_factor},
    ]
    assert rule.quantity_policy.rounding == semantic["quantity_rounding"] == "LEGAL_FLOOR"
    assert normal.blocker is weak.blocker is None
    assert (normal.upper_bound, normal.candidate_quantity) == (250, 200)
    assert (weak.upper_bound, weak.candidate_quantity) == (125, 100)

    for regime, blocker in (("BROKEN", "MARKET_BROKEN"), ("UNKNOWN", "MARKET_INPUT_UNKNOWN")):
        blocked = _single_floor(schema12_plan, regime=regime)
        assert blocked.blocker == blocker
        assert blocked.confirmation_group is blocked.candidate_quantity is None
    assert semantic["broken_ordinary_path"] is False


@pytest.mark.parametrize("span", [(612, 628), (721, 743), (781, 801), (745, 781)])
def test_x05_offline_ordinary_routes_rejects_misbound_span(schema12_plan, span):
    from trade_plan_monitor.ai.source_x05_offline import analyze_x05_ordinary_routes_offline

    source = (FIXTURES / "pma-x05-source.txt").read_bytes()
    with pytest.raises(ValueError, match="retained X05 ordinary routes span"):
        analyze_x05_ordinary_routes_offline(schema12_plan, source, routes_span=span)


def test_x05_offline_ordinary_routes_rejects_changed_branch_in_source(schema12_plan):
    from trade_plan_monitor.ai.source_x05_offline import analyze_x05_ordinary_routes_offline

    source = (FIXTURES / "pma-x05-source.txt").read_bytes()
    changed = source.replace("偏弱普通路径用S1".encode(), "偏弱普通路径用S0".encode(), 1)
    assert changed != source
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        analyze_x05_ordinary_routes_offline(schema12_plan, changed, routes_span=(745, 780))


@pytest.mark.parametrize(("key", "value"), [
    ("normal_factor", "0.5"), ("weak_factor", "1"), ("rounding", "ROUND_NEAREST"),
])
def test_x05_schema12_rejects_changed_ordinary_route_quantity_policy(schema12_payload, key, value):
    from pydantic import ValidationError

    from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json

    schema12_payload["ordinary_rules"][0]["quantity_policy"][key] = value
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"
    cause = error.value.__cause__
    assert isinstance(cause, ValidationError)
    assert [item["loc"] for item in cause.errors()] == [
        ("ordinary_rules", 0, "quantity_policy", key),
    ]


def test_x05_offline_source_binds_single_floor_relation_to_schema12(schema12_plan, x05):
    from trade_plan_monitor.ai.source_x05_offline import analyze_x05_sizing_source_offline
    from trade_plan_monitor.domain.plan_hash import schema12_plan_content_sha256

    _, _, oracle = x05
    source = (FIXTURES / "pma-x05-source.txt").read_bytes()
    result = analyze_x05_sizing_source_offline(schema12_plan, source)
    assert result.relation_id == oracle["relation_id"]
    assert result.source_sha256 == SOURCE_SHA256
    assert result.candidate_content_hash == schema12_plan_content_sha256(schema12_plan)
    assert result.spans == tuple((row["start"], row["end"]) for row in oracle["evidence_spans"])
    assert result.supporting_spans == ((318, 329), (745, 780), (781, 801))
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False


@pytest.mark.parametrize("change", ["source", "symbol", "base", "tier", "cap", "legacy"])
def test_x05_offline_source_rejects_changed_sizing_or_legacy_plan(schema12_payload, change):
    from trade_plan_monitor.ai.source_x05_offline import analyze_x05_sizing_source_offline
    from trade_plan_monitor.domain.plan_codec import load_schema12_plan_json

    source = (FIXTURES / "pma-x05-source.txt").read_bytes()
    sizing = schema12_payload["ordinary_rules"][0]["pretrade_policy"]["sizing"]
    if change == "source":
        source = source.replace(b"0.25", b"0.26", 1)
    elif change == "symbol":
        schema12_payload["symbol"] = "601288.SH"
    elif change == "base":
        sizing["base_qty"] = 1100
    elif change == "tier":
        sizing["tiers"][2]["multiplier"] = "0.24"
    elif change == "cap":
        schema12_payload["position"]["max_qty"] = 3100
    elif change == "legacy":
        draft = load_daily_draft_json((FIXTURES / "pma-x05-witness.json").read_bytes())
        with pytest.raises(TypeError, match="Schema12"):
            analyze_x05_sizing_source_offline(draft.to_executable(), source)
        return
    plan = load_schema12_plan_json(json.dumps(schema12_payload))
    with pytest.raises(ValueError, match="retained X05"):
        analyze_x05_sizing_source_offline(plan, source)
