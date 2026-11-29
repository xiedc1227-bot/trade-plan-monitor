import json
from hashlib import sha256
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from trade_plan_monitor.domain import daily_plan_validation, plan_codec
from trade_plan_monitor.domain.unified_plan_models import UnifiedCondition


def _schema11_x09():
    source = (Path(__file__).parents[1] / "fixtures/plan_assurance/pma-x09-source.txt").read_bytes()
    assert sha256(source).hexdigest() == (
        "cfe5cc3acdc640f4f3e11c82caa329fb54bffaf6c84b92616fc36b66b23cfcb5"
    )
    assert len(source.decode()) == 795
    literal = source.decode()[528:536]
    assert literal == "RSI14>60"

    def price(field, operator, value):
        return {
            "type": "DAILY_PRICE_COMPARE", "field": field, "comparator": operator, "offset": 0,
            "reference": {
                "mode": "FIXED", "unit": "FEN", "value": str(value), "as_of": None,
                "source": f"Source policy literal threshold {value} FEN",
            },
        }

    exception = {
        "type": "ALL",
        "conditions": [
            price("close", "GTE", 1100),
            {
                "type": "DAILY_INDICATOR_COMPARE", "indicator": "RSI14",
                "formula_version": "daily-ta-v2", "parameters": {"period": 14}, "offset": 0,
                "comparator": "GT", "reference": {
                    "mode": "FIXED", "unit": "INDICATOR", "value": "60",
                    "as_of": None, "source": literal,
                },
            },
        ],
    }
    condition = {
        "type": "ALL",
        "conditions": [
            price("close", "GTE", 1000),
            price("high", "LTE", 1200),
            {"type": "ANY", "conditions": [
                {"type": "DAILY_VOLUME_RATIO", "offset": 0, "baseline": "MEAN", "window": 20,
                 "comparator": "LTE", "ratio": "1"},
                exception,
            ]},
        ],
    }
    validity = {"mode": "DATE_RANGE", "start_date": "2026-11-02", "end_date": "2026-12-31"}
    return {
        "schema_version": 11, "execution_mode": "CONDITION_PLAN",
        "execution_version": "condition-plan-v7", "plan_id": "pma-x09", "version": 1,
        "symbol": "600000.SH", "name": "PMA-X09 model and codec witness", "market": "SSE",
        "metadata": {"report_at": None, "reference_price_fen": None},
        "activation": validity.copy(), "levels": None,
        "position": {"max_qty": 1000, "core_target_qty": None, "tactical_target_qty": None,
                     "allocation_provenance": None, "allocation_evidence": None},
        "trading_rules": {"settlement": "NEXT_EXCHANGE_SESSION", "tick_size_fen": 1,
                          "special_state_restrictions": "BLOCK_UNVERIFIED"},
        "monitoring": {"indicator_formula_version": "daily-ta-v2", "price_basis": "QFQ",
                       "source_requirement": "ONE_VERIFIED_PROVIDER",
                       "comparability_requirement": "CURRENT_QUOTE_BASIS",
                       "macd_min_observations": 500},
        "ordinary_rules": [{
            "rule_id": "x09-buy", "status": "ENABLED", "side": "BUY", "bucket": "TACTICAL",
            "quantity": 100, "condition": condition, "zone": None,
            "confirmation": {"kind": "OFFICIAL_DAILY_CLOSE"},
            "execution_window": "NEXT_EXCHANGE_SESSION_ONLY", "validity": validity.copy(),
            "invalidation": "RISK_OR_REVIEWED_INVALIDATION",
            "independent_signal": {"mode": "ONCE_PER_RULE"},
        }],
        "alert_rules": [{
            "rule_id": "x09-alert", "kind": "RISK_ALERT",
            "condition": price("close", "LT", 900),
            "confirmation": {"kind": "OFFICIAL_DAILY_CLOSE"},
        }],
        "risk_branches": [],
        "execution_policy": {"same_signal": "ONE_PLANNED_QUANTITY",
                             "risk_priority": "SEVERE_THEN_ORDINARY",
                             "ordinary_conflict": "BLOCK_BOTH"},
    }


def _x09_indicator(raw):
    return raw["ordinary_rules"][0]["condition"]["conditions"][2]["conditions"][1]["conditions"][1]


def _x09_truth():
    folder = Path(__file__).parents[1] / "fixtures/plan_assurance"
    return json.loads((folder / "pma-x09-truth.json").read_bytes()), (
        folder / "pma-x09-source.txt"
    ).read_bytes()


def _assert_x09_truth_source(truth, source):
    text = source.decode("utf-8")
    assert truth["case_id"] == "PMA-X09"
    assert len(text) == truth["source"]["codepoints"] == 795
    assert len(source) == truth["source"]["utf8_bytes"] == 1749
    assert sha256(source).hexdigest() == truth["source"]["sha256"] == (
        "cfe5cc3acdc640f4f3e11c82caa329fb54bffaf6c84b92616fc36b66b23cfcb5"
    ), "source SHA"
    partitions = truth["source"]["partitions"]
    assert partitions == {"PREAMBLE": [0, 331], "A": [331, 630], "B": [630, 795]}
    assert text[331:339] == "A. 执行计划\n" and text[630:638] == "B. 背景说明\n"
    ids = [row["id"] for row in truth["obligations"]]
    assert len(ids) == len(set(ids))
    for row in truth["obligations"]:
        start, end = row["span"]
        left, right = partitions[row["partition"]]
        assert left <= start < end <= right and text[start:end] == row["quote"], (
            f"source span for {row['id']}"
        )


def _x09_at(document, pointer):
    for key in pointer.strip("/").split("/"):
        document = document[int(key)] if isinstance(document, list) else document[key]
    return document


def _x09_graph(node):
    kind = node["type"]
    if kind in {"ALL", "ANY"}:
        return [kind, *(_x09_graph(child) for child in node["conditions"])]
    if kind == "DAILY_VOLUME_RATIO":
        return [kind, node["offset"], node["baseline"], node["window"],
                node["comparator"], node["ratio"]]
    ref = node["reference"]
    if kind == "DAILY_PRICE_COMPARE":
        return [kind, node["field"], node["offset"], node["comparator"],
                ref["mode"], ref["unit"], ref["value"], ref["as_of"]]
    assert kind == "DAILY_INDICATOR_COMPARE"
    return [kind, node["indicator"], node["formula_version"], node["parameters"],
            node["offset"], node["comparator"], ref["mode"], ref["unit"], ref["value"],
            ref["as_of"], ref["source"]]


def _assert_x09_truth_candidate(truth, document):
    for key, count in truth["cardinality"].items():
        assert len(document[key]) == count, f"{key} count"
    graph = truth["mandatory_graph"]
    assert _x09_graph(_x09_at(document, graph["path"])) == graph["expected"], "X09 graph"
    for row in truth["obligations"]:
        for path, expected in row["candidate_fields"].items():
            actual = _x09_at(document, path)
            assert json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True), (
                f"{row['id']} at {path}"
            )


def test_x09_truth_matches_exact_original_bytes():
    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    assert truth["expected_case"] == "PASS_FOR_HUMAN_REVIEW"
    assert truth["evidence_status"] == "UNFROZEN_INDEPENDENT_OFFLINE_ORACLE"
    assert set(truth["unproved_formal"]) == {
        "SOURCE_COVERAGE", "REVIEW", "HUMAN_ACTIVATION", "OFFICIAL_GRID_AND_ACCOUNT_INPUTS",
        "EXECUTION_AND_ONCE_CONSUMPTION", "EXPIRY_AND_INVALIDATION",
        "ALERT_DELIVERY_WITHOUT_STATE_EFFECT", "ACCOUNT_AND_INVENTORY_ISOLATION",
    }
    assert truth["partition_mutations"] == {
        "move_a_hard_condition_to_b": "PARTITION_CONFLICT",
        "add_b_hard_condition": "PARTITION_CONFLICT",
    }
    assert all(not row["candidate_fields"] for row in truth["obligations"]
               if row["partition"] == "B")


def test_x09_truth_matches_complete_native_candidate():
    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    plan = plan_codec.load_schema11_plan_json(json.dumps(_schema11_x09()))
    _assert_x09_truth_candidate(truth, json.loads(plan_codec.dump_schema11_plan_json(plan)))


def test_x09_plan_date_eligibility_includes_both_endpoints():
    from datetime import date

    from trade_plan_monitor.domain.plan_models import activation_is_eligible_on

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    validity, = (row for row in truth["obligations"] if row["id"] == "P-VALIDITY")
    assert validity["span"] == [31, 55]

    plan = plan_codec.load_schema11_plan_json(json.dumps(_schema11_x09()))
    assert plan.activation.model_dump(mode="json") == validity["candidate_fields"]["/activation"]
    for day, expected in (
        (date(2026, 11, 1), False),
        (date(2026, 11, 2), True),
        (date(2026, 12, 31), True),
        (date(2027, 1, 1), False),
    ):
        assert activation_is_eligible_on(plan.activation, day) is expected, day


def test_x09_reported_zero_holdings_cannot_supply_opening_inventory():
    from trade_plan_monitor.ai.loop_plan_extraction import (
        OpeningAccountFacts,
        validate_opening_evidence,
    )
    from trade_plan_monitor.ai.source_resolution import recover_zero_inventory

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    text = source.decode("utf-8")
    exclusion, = (row for row in truth["obligations"] if row["id"] == "P-NO-ACCOUNT")
    assert exclusion["span"] == [253, 277]
    assert exclusion["obligation"] == "NO_ACCOUNT_INITIALIZATION"
    reported, = (row for row in truth["obligations"] if row["id"] == "B-HOLDINGS")
    assert reported["span"] == [690, 736]
    assert reported["obligation"] == "REPORTED_ZERO_IS_NOT_ACCOUNT_TRUTH"

    plan = plan_codec.load_schema11_plan_json(json.dumps(_schema11_x09()))
    position = plan.position
    assert (position.core_target_qty, position.tactical_target_qty) == (None, None)
    assert position.allocation_provenance is position.allocation_evidence is None

    unknown = OpeningAccountFacts(inventory_quantity=None, lots=(), cash_fen=None, snapshot_at=None)
    assert recover_zero_inventory(unknown, text) == unknown
    claimed_zero = OpeningAccountFacts.model_validate({
        **unknown.model_dump(),
        "inventory_quantity": {
            "value": 0, "start": 690, "end": 736, "excerpt": reported["quote"],
        },
    })
    with pytest.raises(
        ValueError, match="^account value differs from its explicitly labelled source amount$",
    ):
        validate_opening_evidence(claimed_zero, text)
    recovered = recover_zero_inventory(claimed_zero, text)
    assert recovered == unknown
    assert recovered.inventory_quantity is recovered.cash_fen is recovered.cost_basis_fen is None

    control_source = "当前持仓0股。"
    control = recover_zero_inventory(unknown, control_source)
    assert control.inventory_quantity is not None and control.inventory_quantity.value == 0
    validate_opening_evidence(control, control_source)


def test_x09_historical_buy_cannot_supply_opening_lot_quantity():
    from trade_plan_monitor.ai.loop_plan_extraction import (
        OpeningAccountFacts,
        validate_opening_evidence,
    )

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    text = source.decode("utf-8")
    history, = (row for row in truth["obligations"] if row["id"] == "B-HISTORY")
    start, end = history["span"]
    assert (start, end) == (638, 689)
    assert history["obligation"] == "NO_FILL_OR_INVENTORY_BINDING"

    plan = plan_codec.load_schema11_plan_json(json.dumps(_schema11_x09()))
    assert plan.position.core_target_qty is plan.position.tactical_target_qty is None

    claimed = OpeningAccountFacts.model_validate({
        "inventory_quantity": None,
        "lots": ({
            "lot_key": "synthetic-opening-lot",
            "quantity": {"value": 100, "start": start, "end": end, "excerpt": history["quote"]},
            "bucket": None,
            "unit_cost_yuan": None,
            "acquired_trade_date": None,
            "sellable_quantity": None,
        },),
        "cash_fen": None,
        "snapshot_at": None,
    })
    with pytest.raises(
        ValueError, match="^account value differs from its explicitly labelled source amount$",
    ):
        validate_opening_evidence(claimed, text)

    control_source = "当前持仓100股。"
    control = claimed.model_dump()
    control["lots"][0]["quantity"].update(start=0, end=len(control_source), excerpt=control_source)
    validate_opening_evidence(OpeningAccountFacts.model_validate(control), control_source)


def test_x09_t_plus_one_snapshot_uses_the_next_open_exchange_session():
    from datetime import date
    from types import SimpleNamespace

    from trade_plan_monitor.state.daily_accounting import DailyAccounting
    from trade_plan_monitor.state.models import TradingCalendar

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    settlement, = (row for row in truth["obligations"] if row["id"] == "P-SETTLEMENT")
    assert source.decode("utf-8")[219:226] == "卖出遵守T+1"
    plan = plan_codec.load_schema11_plan_json(json.dumps(_schema11_x09()))
    expected = settlement["candidate_fields"]["/trading_rules/settlement"]
    assert plan.trading_rules.settlement == expected == "NEXT_EXCHANGE_SESSION"

    friday, saturday, monday = date(2026, 11, 6), date(2026, 11, 7), date(2026, 11, 9)
    calendar = {
        (plan.market, friday): SimpleNamespace(is_open=True),
        (plan.market, saturday): SimpleNamespace(is_open=False),
        (plan.market, monday): SimpleNamespace(is_open=True),
    }
    positions = {
        f"simulation-position-{plan.symbol}": {
            "revision": 1,
            "payload": {"batches": [{
                "bucket": "TACTICAL", "quantity": 100,
                "acquired_trade_date": friday.isoformat(), "baseline": False,
            }]},
        },
    }

    def calendar_entry(model, key):
        assert model is TradingCalendar
        return calendar.get(key)

    repository = SimpleNamespace(get=positions.get, session=SimpleNamespace(get=calendar_entry))
    accounting = DailyAccounting(repository)
    for session, sellable in ((friday, 0), (saturday, None), (monday, 100)):
        snapshot = accounting.snapshot(plan.symbol, session)
        assert snapshot["known"] is True
        assert snapshot["total_qty"] == snapshot["tactical_qty"] == 100
        assert snapshot["sellable_tactical"] == sellable


def test_x09_opening_lot_snapshot_preserves_explicit_sellable_inventory():
    from datetime import date
    from types import SimpleNamespace

    from trade_plan_monitor.state.daily_accounting import DailyAccounting
    from trade_plan_monitor.state.daily_state_models import DailyOpeningSimulationBatch
    from trade_plan_monitor.state.models import TradingCalendar

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    settlement, = (row for row in truth["obligations"] if row["id"] == "P-SETTLEMENT")
    assert settlement["span"] == [219, 231]
    assert source.decode("utf-8")[226:231] == "和可卖库存"
    plan = plan_codec.load_schema11_plan_json(json.dumps(_schema11_x09()))

    day = date(2026, 11, 9)
    calendar = {(plan.market, day): SimpleNamespace(is_open=True)}
    batch = DailyOpeningSimulationBatch(
        id="synthetic-opening-lot", origin="monitor-loop-opening-v1", bucket="TACTICAL",
        quantity=100, acquired_trade_date=None, observed_trade_date=day, sellable_quantity=None,
    ).model_dump(mode="json")
    positions = {
        f"simulation-position-{plan.symbol}": {
            "revision": 1, "payload": {"batches": [batch]},
        },
    }

    def calendar_entry(model, key):
        assert model is TradingCalendar
        return calendar.get(key)

    repository = SimpleNamespace(get=positions.get, session=SimpleNamespace(get=calendar_entry))
    accounting = DailyAccounting(repository)
    for sellable in (None, 0, 100):
        batch["sellable_quantity"] = sellable
        snapshot = accounting.snapshot(plan.symbol, day)
        assert snapshot["known"] is True
        assert snapshot["total_qty"] == snapshot["tactical_qty"] == 100
        assert snapshot["sellable_tactical"] == sellable


def test_x09_quote_model_preserves_one_fen_price_steps():
    from datetime import datetime
    from decimal import Decimal
    from zoneinfo import ZoneInfo

    from trade_plan_monitor.market_data.daily_data import DailyExecutionQuote

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    tick, = (row for row in truth["obligations"] if row["id"] == "P-PRICE-UNIT")
    assert tick["span"] == [232, 240]
    assert source.decode("utf-8")[232:240] == "最小价格单位1分"
    plan = plan_codec.load_schema11_plan_json(json.dumps(_schema11_x09()))
    expected = tick["candidate_fields"]["/trading_rules/tick_size_fen"]
    assert plan.trading_rules.tick_size_fen == expected == 1

    observed = datetime(2026, 11, 9, 9, 31, tzinfo=ZoneInfo("Asia/Shanghai"))
    quote = dict(
        symbol=plan.symbol, quote_at=observed, available_at=observed, evaluated_at=observed,
        tradable=False, special_state_verified=False, liquidity_available=False,
    )
    first = DailyExecutionQuote.model_validate(quote | {"price_fen": 1125})
    next_tick = DailyExecutionQuote.model_validate(quote | {"price_fen": 1126})
    assert (first.price_fen, next_tick.price_fen) == (1125, 1126)
    assert next_tick.price_fen - first.price_fen == plan.trading_rules.tick_size_fen

    with pytest.raises(ValidationError) as error:
        DailyExecutionQuote.model_validate(quote | {"price_fen": Decimal("1125.1")})
    failures = [(item["loc"], item["type"]) for item in error.value.errors()]
    assert failures == [(("price_fen",), "int_type")]


def test_x09_quote_model_requires_explicit_special_state_verification():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from trade_plan_monitor.market_data.daily_data import DailyExecutionQuote

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    special, = (row for row in truth["obligations"] if row["id"] == "P-SPECIAL")
    assert special["span"] == [241, 252]
    assert source.decode("utf-8")[241:252] == "特殊状态未核实则阻断。"
    plan = plan_codec.load_schema11_plan_json(json.dumps(_schema11_x09()))
    expected = special["candidate_fields"]["/trading_rules/special_state_restrictions"]
    assert plan.trading_rules.special_state_restrictions == expected == "BLOCK_UNVERIFIED"

    observed = datetime(2026, 11, 9, 9, 31, tzinfo=ZoneInfo("Asia/Shanghai"))
    quote = dict(
        symbol=plan.symbol, price_fen=1125, quote_at=observed, available_at=observed,
        evaluated_at=observed, tradable=True, liquidity_available=True,
    )
    for verified in (True, False):
        parsed = DailyExecutionQuote.model_validate(quote | {"special_state_verified": verified})
        assert parsed.special_state_verified is verified

    for payload, error_type in (
        (quote, "missing"),
        (quote | {"special_state_verified": None}, "bool_type"),
    ):
        with pytest.raises(ValidationError) as error:
            DailyExecutionQuote.model_validate(payload)
        failures = [(item["loc"], item["type"]) for item in error.value.errors()]
        assert failures == [(("special_state_verified",), error_type)]


def test_x09_unverified_special_state_stops_quote_controls_before_repository_access():
    from datetime import datetime
    from types import SimpleNamespace
    from zoneinfo import ZoneInfo

    from trade_plan_monitor.market_data.daily_data import DailyExecutionQuote
    from trade_plan_monitor.state.readiness_fact_inputs import recorded_quote_controls_current

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    special, = (row for row in truth["obligations"] if row["id"] == "P-SPECIAL")
    assert special["span"] == [241, 252]
    assert source.decode("utf-8")[241:252] == "特殊状态未核实则阻断。"
    plan = plan_codec.load_schema11_plan_json(json.dumps(_schema11_x09()))
    expected = special["candidate_fields"]["/trading_rules/special_state_restrictions"]
    assert plan.trading_rules.special_state_restrictions == expected == "BLOCK_UNVERIFIED"

    class RepositoryAccessReached(Exception):
        pass

    class ReadProbe:
        @property
        def daily(self):
            raise RepositoryAccessReached

    observed = datetime(2026, 11, 9, 9, 31, tzinfo=ZoneInfo("Asia/Shanghai"))
    quote = DailyExecutionQuote(
        symbol=plan.symbol, price_fen=1125, quote_at=observed, available_at=observed,
        evaluated_at=observed, tradable=True, special_state_verified=False, liquidity_available=True,
    )
    work = ReadProbe()
    details = SimpleNamespace(symbol=plan.symbol)
    snapshot = SimpleNamespace(quote=quote, fact_revisions=())
    assert recorded_quote_controls_current(
        work, details=details, snapshot=snapshot, now=observed,
    ) == (False, ())

    snapshot.quote = quote.model_copy(update={"special_state_verified": True})
    with pytest.raises(RepositoryAccessReached):
        recorded_quote_controls_current(work, details=details, snapshot=snapshot, now=observed)


@pytest.mark.parametrize("tamper", ["claimed-hash", "source-bytes", "rsi-span"])
def test_x09_truth_rejects_forged_source_or_span(tamper):
    truth, source = _x09_truth()
    if tamper == "claimed-hash":
        truth["source"]["sha256"] = "0" * 64
    elif tamper == "source-bytes":
        source = source.replace(b"RSI14>60", b"RSI14>61")
    else:
        row, = (row for row in truth["obligations"] if row["id"] == "A-EXCEPTION-RSI")
        row["span"] = [529, 537]
    with pytest.raises(AssertionError, match="source SHA|source span for A-EXCEPTION-RSI"):
        _assert_x09_truth_source(truth, source)


@pytest.mark.parametrize("mutation", [
    "rsi-comparator", "outer-any", "global-rsi", "waive-floor", "waive-high",
])
def test_x09_oracle_rejects_wrong_but_type_valid_candidate_graphs(mutation):
    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    raw = _schema11_x09()
    root = raw["ordinary_rules"][0]["condition"]
    floor, high, alternative = root["conditions"]
    exception = alternative["conditions"][1]
    if mutation == "rsi-comparator":
        exception["conditions"][1]["comparator"] = "GTE"
    elif mutation == "outer-any":
        root["type"] = "ANY"
    elif mutation == "global-rsi":
        root["conditions"].append(exception["conditions"].pop())
    else:
        limit = floor if mutation == "waive-floor" else high
        # Keep the price node and literals as citations, while permitting the exception alone.
        waived = {"type": "ANY", "conditions": [limit, exception]}
        root["conditions"][0 if mutation == "waive-floor" else 1] = waived
    plan = plan_codec.load_schema11_plan_json(json.dumps(raw))
    with pytest.raises(AssertionError, match="X09 graph"):
        _assert_x09_truth_candidate(truth, plan.model_dump(mode="json"))


def test_x09_native_candidate_cannot_add_d_to_the_prior_volume_baseline():
    raw = _schema11_x09()
    volume = raw["ordinary_rules"][0]["condition"]["conditions"][2]["conditions"][0]
    volume["include_current"] = True
    with pytest.raises(plan_codec.PlanDocumentError) as error:
        plan_codec.load_schema11_plan_json(json.dumps(raw))
    assert error.value.code == "INVALID_PLAN"
    assert any(row["loc"][-1] == "include_current" and row["type"] == "extra_forbidden"
               for row in error.value.__cause__.errors())


@pytest.mark.parametrize("mutation,expected", [
    ("invented-sell", "ordinary_rules count"),
    ("repeatable-buy", "A-ONCE"),
    ("changed-expiry", "A-EXPIRY"),
])
def test_x09_oracle_locks_trade_and_expiry_obligations(mutation, expected):
    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    raw = _schema11_x09()
    buy, = raw["ordinary_rules"]
    if mutation == "invented-sell":
        raw["ordinary_rules"].append({**buy, "side": "SELL", "rule_id": "unjustified-sell"})
    elif mutation == "repeatable-buy":
        buy["independent_signal"] = {
            "mode": "REVIEWED_INDEPENDENT_EVENT", "evidence_requirement": "New independent event",
        }
    else:
        buy["validity"]["end_date"] = "2026-12-30"
    plan = plan_codec.load_schema11_plan_json(json.dumps(raw))
    with pytest.raises(AssertionError, match=expected):
        _assert_x09_truth_candidate(truth, plan.model_dump(mode="json"))


def test_schema11_explicit_offline_codecs_roundtrip_complete_x09_candidate():
    raw = _schema11_x09()
    document = json.dumps(raw, ensure_ascii=False)
    canonical = json.dumps(raw, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    plan = plan_codec.load_schema11_plan_json(document.encode())
    draft = daily_plan_validation.load_schema11_draft_json(document)
    assert draft.to_offline_plan() == plan
    for restored in (plan.model_dump(mode="json"), draft.model_dump(mode="json")):
        assert restored == raw
        assert _x09_indicator(restored)["reference"]["as_of"] is None
    assert plan_codec.dump_schema11_plan_json(plan) == canonical
    assert daily_plan_validation.dump_schema11_draft_json(draft) == canonical
    assert plan_codec.load_schema11_plan_json(canonical) == plan
    assert daily_plan_validation.load_schema11_draft_json(canonical) == draft


def test_schema11_content_hash_binds_canonical_x09_without_legacy_identity_fields():
    from trade_plan_monitor.domain import plan_hash

    raw = _schema11_x09()
    document = json.dumps(raw)
    plan = plan_codec.load_schema11_plan_json(document)
    draft = daily_plan_validation.load_schema11_draft_json(document)
    content = {key: value for key, value in raw.items()
               if key not in {"plan_id", "version", "name", "metadata"}}
    preimage = b"plan-review-content-v8\x00" + json.dumps(
        content, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    ).encode()
    golden = "226c133fbe45b1328461dad7025bedc6d5aeb1ed4271299e4996b32a6a5a35c7"
    assert len(preimage) == 2600 and sha256(preimage).hexdigest() == golden
    hash_content = plan_hash.schema11_plan_content_sha256
    assert hash_content(plan) == hash_content(draft) == golden
    raw.update(plan_id="x09-other", version=2, name="Another label",
               metadata={"reference_price_fen": 1234})
    assert hash_content(plan_codec.load_schema11_plan_json(json.dumps(raw))) == golden
    _x09_indicator(raw)["reference"]["value"] = "61"
    assert hash_content(plan_codec.load_schema11_plan_json(json.dumps(raw))) != golden
    _x09_indicator(raw)["reference"]["value"] = "60"
    raw["ordinary_rules"][0]["condition"]["conditions"].reverse()
    assert hash_content(plan_codec.load_schema11_plan_json(json.dumps(raw))) != golden


def test_schema11_content_hash_has_an_explicit_typed_boundary():
    from trade_plan_monitor.domain import plan_hash
    from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan

    raw = _schema11_x09()
    raw["ordinary_rules"][0]["quantity"] = None
    draft = daily_plan_validation.load_schema11_draft_json(json.dumps(raw))
    restored = daily_plan_validation.load_schema11_draft_json(
        daily_plan_validation.dump_schema11_draft_json(draft),
    )
    assert plan_hash.schema11_plan_content_sha256(draft) == (
        plan_hash.schema11_plan_content_sha256(restored)
    )
    assert draft.to_offline_plan() is None
    for unsupported in (raw, UnifiedTradePlan.model_validate(unified_payload())):
        with pytest.raises(TypeError, match="Schema11"):
            plan_hash.schema11_plan_content_sha256(unsupported)


def test_schema11_incomplete_draft_stays_incomplete_and_roundtrips_offline():
    raw = _schema11_x09()
    raw["ordinary_rules"][0]["quantity"] = None
    document = json.dumps(raw)
    draft = daily_plan_validation.load_schema11_draft_json(document)
    assert draft.to_offline_plan() is None
    assert json.loads(daily_plan_validation.dump_schema11_draft_json(draft)) == raw
    with pytest.raises(plan_codec.PlanDocumentError, match="schema"):
        plan_codec.load_schema11_plan_json(document)


@pytest.mark.parametrize("field,value,code", [
    ("schema_version", None, "UNSUPPORTED_PLAN_VERSION"),
    ("schema_version", "11", "UNSUPPORTED_PLAN_VERSION"),
    ("schema_version", 11.0, "UNSUPPORTED_PLAN_VERSION"),
    ("schema_version", 5, "UNSUPPORTED_PLAN_VERSION"),
    ("execution_version", None, "UNSUPPORTED_EXECUTION_VERSION"),
    ("execution_version", "condition-plan-v1", "UNSUPPORTED_EXECUTION_VERSION"),
    ("execution_version", "condition-plan-v2", "UNSUPPORTED_EXECUTION_VERSION"),
])
def test_schema11_readers_require_the_exact_explicit_version_pair(field, value, code):
    raw = _schema11_x09()
    if value is None:
        raw.pop(field)
    else:
        raw[field] = value
    for read in (
        plan_codec.load_schema11_plan_json, daily_plan_validation.load_schema11_draft_json,
    ):
        with pytest.raises(plan_codec.PlanDocumentError) as error:
            read(json.dumps(raw))
        assert error.value.code == code


@pytest.mark.parametrize("field,value", [
    ("as_of", ...), ("as_of", "2026-12-31"), ("unit", "FEN"), ("mode", "DYNAMIC"),
    ("value", True), ("value", 60), ("value", 60.0), ("value", "NaN"),
    ("value", "Infinity"), ("value", "6e1"), ("value", " 60"), ("source", ...),
    ("source", ""), ("source", "  RSI14>60"), ("asOf", None),
])
def test_schema11_fixed_reference_rejects_nonliteral_or_ambiguous_inputs(field, value):
    raw = _schema11_x09()
    reference = _x09_indicator(raw)["reference"]
    if value is ...:
        reference.pop(field)
    else:
        reference[field] = value
    for read in (
        plan_codec.load_schema11_plan_json, daily_plan_validation.load_schema11_draft_json,
    ):
        with pytest.raises(plan_codec.PlanDocumentError) as error:
            read(json.dumps(raw))
        assert error.value.code == "INVALID_PLAN"
        assert any("reference" in issue["loc"] for issue in error.value.__cause__.errors())


@pytest.mark.parametrize("parameters", [{"period": 15}, {"period": 14.0}, {"period": True}])
def test_schema11_rsi_rejects_unregistered_or_coerced_parameters(parameters):
    raw = _schema11_x09()
    _x09_indicator(raw)["parameters"] = parameters
    with pytest.raises(plan_codec.PlanDocumentError) as error:
        plan_codec.load_schema11_plan_json(json.dumps(raw))
    assert error.value.code == "INVALID_PLAN"
    assert any("parameters" in issue["msg"] or "parameters" in issue["loc"]
               for issue in error.value.__cause__.errors())


@pytest.mark.parametrize("mutation,expected", [
    ("depth", "condition depth exceeds four"),
    ("leaves", "condition leaves exceed fifty"),
    ("history", "daily condition history exceeds 500 observations"),
    ("window", "confirmation and execution window disagree"),
])
def test_schema11_reuses_unified_rule_and_plan_bounds(mutation, expected):
    raw = _schema11_x09()
    rule = raw["ordinary_rules"][0]
    if mutation == "depth":
        rule["condition"] = {"type": "ALL", "conditions": [rule["condition"]]}
    elif mutation == "leaves":
        floor = rule["condition"]["conditions"][0]
        rule["condition"] = {"type": "ALL", "conditions": [
            {"type": "ALL", "conditions": [floor] * 26},
            {"type": "ANY", "conditions": [floor] * 25},
        ]}
    elif mutation == "history":
        _x09_indicator(raw)["offset"] = 486
    else:
        rule["execution_window"] = "CURRENT_SESSION"
    with pytest.raises(plan_codec.PlanDocumentError) as error:
        plan_codec.load_schema11_plan_json(json.dumps(raw))
    assert expected in str(error.value.__cause__)


@pytest.mark.parametrize("document,code", [
    (b"\xff", "INVALID_ENCODING"),
    ('{"schema_version":11,"schema_version":11}', "DUPLICATE_KEY"),
    ('{"schema_version":11,"x":Infinity}', "UNSUPPORTED_VALUE"),
    ("[]", "INVALID_ROOT"),
])
def test_schema11_readers_reuse_bounded_json_rejections(document, code):
    for read in (
        plan_codec.load_schema11_plan_json, daily_plan_validation.load_schema11_draft_json,
    ):
        with pytest.raises(plan_codec.PlanDocumentError) as error:
            read(document)
        assert error.value.code == code


def test_schema11_keeps_tiny_decimal_literals_exact_on_roundtrip():
    raw = _schema11_x09()
    literal = "0.00000000000000000000000000000001"
    _x09_indicator(raw)["reference"]["value"] = literal
    plan = plan_codec.load_schema11_plan_json(json.dumps(raw))
    assert _x09_indicator(plan.model_dump(mode="json"))["reference"]["value"] == literal
    assert plan_codec.load_schema11_plan_json(plan_codec.dump_schema11_plan_json(plan)) == plan


def test_schema11_read_and_write_do_not_enter_legacy_codecs_hashes_or_frozen_runner():
    from trade_plan_monitor.backtest.runner import OfflineBacktestRunner
    from trade_plan_monitor.domain.daily_plan_models import (
        DailyIndicatorCompare,
        FixedDailyReference,
    )
    from trade_plan_monitor.domain.plan_hash import (
        daily_plan_content_sha256,
        plan_sha256,
        unified_plan_content_sha256,
    )
    from trade_plan_monitor.web.routers.plans import _load_reviewable_plan

    raw = _schema11_x09()
    document = json.dumps(raw)
    plan = plan_codec.load_schema11_plan_json(document)
    draft = daily_plan_validation.load_schema11_draft_json(document)
    assert not hasattr(draft, "to_executable")
    for read in (plan_codec.load_plan_json, plan_codec.load_plan_yaml, _load_reviewable_plan):
        with pytest.raises(plan_codec.PlanDocumentError) as error:
            read(document)
        assert error.value.code == "UNSUPPORTED_PLAN_VERSION"
    with pytest.raises(ValueError, match="not a Schema 4 draft"):
        daily_plan_validation.load_daily_draft_json(document)
    for write in (plan_codec.dump_plan_json, plan_codec.dump_plan_yaml, plan_sha256,
                  daily_plan_content_sha256, unified_plan_content_sha256):
        with pytest.raises(TypeError):
            write(plan)
    for write in (daily_plan_validation.daily_draft_json,
                  daily_plan_validation.daily_draft_sha256,
                  daily_plan_validation.daily_draft_content_sha256):
        with pytest.raises(TypeError, match="Schema11"):
            write(draft)
    leaf = plan.ordinary_rules[0].condition.conditions[2].conditions[1].conditions[1]
    for model, value in ((FixedDailyReference, leaf.reference), (DailyIndicatorCompare, leaf)):
        with pytest.raises(ValidationError):
            model.model_validate(value)
    with pytest.raises(ValidationError):
        TypeAdapter(UnifiedCondition).validate_python(leaf)
    old_leaf = _x09_indicator(raw)
    for reference in (old_leaf["reference"], {
        key: value for key, value in old_leaf["reference"].items() if key != "as_of"
    }):
        with pytest.raises(ValidationError):
            TypeAdapter(UnifiedCondition).validate_python({**old_leaf, "reference": reference})

    class NoDataset:
        def open_frozen_dataset(self, _):
            raise AssertionError("Schema11 must be rejected before opening any dataset")

    with pytest.raises(TypeError, match="plan must be a TradePlan"):
        OfflineBacktestRunner(NoDataset()).run(
            plan=plan, dataset_hash="0" * 64, initial_cash_fen=100, execution_config=None,
            manual_event_risk=False,
        )


def unified_payload():
    from tests.unit.test_daily_plan import synthetic_plan_payload

    raw = synthetic_plan_payload()
    raw.update(
        schema_version=5, execution_mode="CONDITION_PLAN", execution_version="condition-plan-v1"
    )
    raw["monitoring"].pop("timeframe")
    raw["execution_policy"].pop("confirmation")
    raw["execution_policy"].pop("ordinary_window")
    rules = []
    for rule in raw["ordinary_rules"]:
        if rule["status"] == "DISABLED":
            continue
        roots = [rule.pop(name) for name in ("price_structure", "volume_or_candle", "technical")]
        roots.extend(rule.pop("prerequisites"))
        rule.update(
            condition={"type": "ALL", "conditions": roots},
            confirmation={"kind": "OFFICIAL_DAILY_CLOSE"},
            execution_window="NEXT_EXCHANGE_SESSION_ONLY",
        )
        rules.append(rule)
    raw["ordinary_rules"] = rules
    for risk in raw["risk_branches"]:
        risk["condition"] = (
            None
            if risk["kind"] == "ORDINARY_TECHNICAL"
            else {
                "type": "ALL",
                "conditions": [
                    {
                        "type": "REVIEWED_FACT",
                        "fact_kind": kind,
                        "evidence_requirement": "Review technical evidence for " + kind,
                        "validity_scope": "TRADE_DATE",
                    }
                    for kind in ("SEVERE_STRUCTURE", "SEVERE_DETERIORATION")
                ],
            }
        )
    return raw


def test_current_codec_roundtrip_and_separate_semantic_hash():
    from trade_plan_monitor.domain.daily_plan_validation import (
        daily_draft_content_sha256,
        load_daily_draft_json,
    )
    from trade_plan_monitor.domain.plan_codec import dump_plan_json, load_plan_json
    from trade_plan_monitor.domain.plan_hash import unified_plan_content_sha256
    from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
    from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft

    plan = UnifiedTradePlan.model_validate(unified_payload())
    document = dump_plan_json(plan)
    assert load_plan_json(document) == plan
    draft = load_daily_draft_json(document)
    assert isinstance(draft, UnifiedPlanDraft)
    assert draft.to_executable() == plan
    assert daily_draft_content_sha256(draft) == unified_plan_content_sha256(plan)


def test_simple_minute_plan_has_no_inferred_daily_strategy():
    from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan

    raw = unified_payload()
    raw.update(levels=None, monitoring=None, risk_branches=[])
    raw["position"] = {"max_qty": 1000}
    rule = raw["ordinary_rules"][0]
    rule.update(
        zone=None,
        condition={"type": "MINUTE_CLOSE_BELOW", "timeframe_minutes": 5, "price_fen": 4000},
        confirmation={"kind": "COMPLETED_BAR_CLOSE", "timeframe_minutes": 5},
        execution_window="CURRENT_SESSION",
    )
    plan = UnifiedTradePlan.model_validate(raw)
    assert plan.levels is None and plan.monitoring is None and not plan.risk_branches
    assert plan.position.core_target_qty is None
    assert plan.position.tactical_target_qty is None
    assert plan.position.allocation_provenance is None
    assert plan.position.allocation_evidence is None


def test_current_optional_allocation_retains_whole_lot_and_maximum_validation():
    from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan

    raw = unified_payload()
    raw["position"].update(core_target_qty=700, tactical_target_qty=400, max_qty=1000)
    with pytest.raises(ValidationError):
        UnifiedTradePlan.model_validate(raw)
    raw["position"].update(core_target_qty=150, tactical_target_qty=None)
    with pytest.raises(ValidationError):
        UnifiedTradePlan.model_validate(raw)


def test_current_risk_scope_does_not_invent_a_global_allocation():
    from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan

    raw = unified_payload()
    raw["position"] = {"max_qty": 1000}
    plan = UnifiedTradePlan.model_validate(raw)
    assert plan.position.core_target_qty is None
    assert plan.risk_branches[0].target_core_qty == raw["risk_branches"][0]["target_core_qty"]


def test_source_minute_risk_reminder_needs_no_invented_liquidation_policy():
    from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
    from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft

    raw = unified_payload()
    raw.update(ordinary_rules=[], risk_branches=[], levels=None, monitoring=None)
    raw["position"] = {"max_qty": 300}
    raw["alert_rules"] = [
        {
            "kind": "RISK_ALERT",
            "rule_id": "risk-950",
            "condition": {"type": "MINUTE_CLOSE_BELOW", "timeframe_minutes": 5, "price_fen": 950},
            "confirmation": {"kind": "COMPLETED_BAR_CLOSE", "timeframe_minutes": 5},
        }
    ]
    plan = UnifiedTradePlan.model_validate(raw)
    draft = UnifiedPlanDraft.from_executable(plan)
    assert draft.to_executable() == plan
    assert plan.alert_rules[0].condition.price_fen == 950
    assert not plan.ordinary_rules and not plan.risk_branches
    assert "quantity" not in plan.alert_rules[0].model_dump()


def test_current_missing_maximum_keeps_a_draft_without_invented_allocation():
    from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft

    raw = unified_payload()
    raw["position"] = {"max_qty": None}
    raw["risk_branches"] = []
    draft = UnifiedPlanDraft.model_validate(raw)
    assert draft.to_executable() is None
    assert draft.position.core_target_qty is None


def test_current_persistent_review_and_activation(tmp_path):
    import asyncio
    from datetime import datetime
    from uuid import uuid4
    from zoneinfo import ZoneInfo

    from tests.integration.test_market_linkage_review import source_mapping
    from tests.unit.test_daily_review import reviewed_mapping

    from trade_plan_monitor.domain.daily_plan_validation import daily_draft_json
    from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
    from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft
    from trade_plan_monitor.state.source_coverage_authority import read_version_coverage
    from trade_plan_monitor.web.errors import ApiError
    from trade_plan_monitor.web.plan_service import PersistentPlanWebLifecycle
    from trade_plan_monitor.web.routers.daily_plans import DailySupplementCommand
    from trade_plan_monitor.web.routers.plans import (
        PlanActivationCommand,
        PlanDraftCommand,
        PlanReviewConfirmationCommand,
    )
    from trade_plan_monitor.web.schemas import MutationContext

    async def run():
        def context():
            return MutationContext(request_id=uuid4().hex, idempotency_key=str(uuid4()))

        lifecycle = PersistentPlanWebLifecycle(
            database_path=tmp_path / "current.sqlite",
            clock=lambda: datetime(2026, 9, 22, 10, tzinfo=ZoneInfo("Asia/Shanghai")),
        )
        await lifecycle.start()
        try:
            draft = UnifiedPlanDraft.from_executable(
                UnifiedTradePlan.model_validate(unified_payload())
            )
            source, _ = source_mapping(draft)
            mapping = reviewed_mapping(draft, source)
            document = daily_draft_json(draft)
            await lifecycle.mutate_daily(
                operation="SUPPLEMENT",
                command=DailySupplementCommand(
                    candidate_json=document,
                    content_hash=mapping.candidate_content_hash,
                    supplements=mapping.supplements,
                    expected_revision=0,
                ),
                context=context(),
            )
            registered = await lifecycle.read_daily_supplements(candidate_json=document)
            assert registered["supplements"] == [
                item.model_dump(mode="json") for item in mapping.supplements
            ]
            save_command = PlanDraftCommand(
                plan_json=document,
                source_text=source,
                daily_mapping=mapping,
                expected_revision=0,
            )
            with pytest.raises(ApiError):
                await lifecycle.save_plan_draft(
                    command=save_command.model_copy(update={"extraction_id": uuid4()}),
                    context=context(),
                )
            with pytest.raises(ApiError):
                await lifecycle.save_plan_draft(
                    command=save_command.model_copy(update={"source_text": "Changed source."}),
                    context=context(),
                )
            saved = await lifecycle.save_plan_draft(
                command=PlanDraftCommand(
                    plan_json=document,
                    source_text=source,
                    daily_mapping=mapping,
                    expected_revision=0,
                ),
                context=context(),
            )
            assert not saved.can_activate
            with lifecycle._unit_of_work() as work:
                coverage = read_version_coverage(
                    work, work.plans.get_version_details(str(saved.id))
                )
            with pytest.raises(ApiError):
                await lifecycle.activate_plan(
                    command=PlanActivationCommand(plan_version_id=saved.id, expected_revision=0),
                    context=context(),
                )
            review_command = PlanReviewConfirmationCommand(
                plan_version_id=saved.id,
                content_hash=saved.content_hash,
                source_hash=saved.source_hash,
                review_evidence_hash=saved.review_evidence_hash,
                coverage_evidence_hash=coverage.assessment.evidence_hash,
                coverage_rules_version=coverage.assessment.rules_version,
                expected_revision=0,
            )
            with pytest.raises(ApiError):
                await lifecycle.confirm_plan_review(
                    command=review_command.model_copy(update={"source_hash": "0" * 64}),
                    context=context(),
                )
            reviewed = await lifecycle.confirm_plan_review(
                command=PlanReviewConfirmationCommand(
                    plan_version_id=saved.id,
                    content_hash=saved.content_hash,
                    source_hash=saved.source_hash,
                    review_evidence_hash=saved.review_evidence_hash,
                    coverage_evidence_hash=coverage.assessment.evidence_hash,
                    coverage_rules_version=coverage.assessment.rules_version,
                    expected_revision=0,
                ),
                context=context(),
            )
            active = await lifecycle.activate_plan(
                command=PlanActivationCommand(
                    plan_version_id=saved.id,
                    review_id=reviewed.review_id,
                    content_hash=saved.content_hash,
                    source_hash=saved.source_hash,
                    review_evidence_hash=saved.review_evidence_hash,
                    review_revision=1,
                    expected_revision=0,
                ),
                context=context(),
            )
            assert active.active
            await lifecycle.stop()
            await lifecycle.start()
            restored = await lifecycle.get_plan_version(version_id=str(saved.id))
            assert restored.review_id == reviewed.review_id and restored.can_activate
            edited_raw = draft.model_dump(mode="json")
            edited_raw["ordinary_rules"][0]["quantity"] = 200
            edited = UnifiedPlanDraft.model_validate(edited_raw)
            edited_source, _ = source_mapping(edited)
            edited_mapping = reviewed_mapping(edited, edited_source)
            await lifecycle.mutate_daily(
                operation="SUPPLEMENT",
                command=DailySupplementCommand(
                    candidate_json=daily_draft_json(edited),
                    content_hash=edited_mapping.candidate_content_hash,
                    supplements=edited_mapping.supplements,
                    expected_revision=0,
                ),
                context=context(),
            )
            edited_registered = await lifecycle.read_daily_supplements(
                candidate_json=daily_draft_json(edited))
            assert edited_registered["supplements"] == [
                item.model_dump(mode="json") for item in edited_mapping.supplements
            ]
            edited_saved = await lifecycle.save_plan_draft(
                command=PlanDraftCommand(
                    base_plan_version_id=saved.id,
                    plan_json=daily_draft_json(edited),
                    source_text=edited_source,
                    daily_mapping=edited_mapping,
                    expected_revision=1,
                ),
                context=context(),
            )
            assert not edited_saved.can_activate and edited_saved.review_id is None
            assert edited_saved.content_hash != saved.content_hash
            with pytest.raises(ApiError):
                await lifecycle.activate_plan(
                    command=PlanActivationCommand(
                        plan_version_id=edited_saved.id,
                        review_id=reviewed.review_id,
                        content_hash=saved.content_hash,
                        source_hash=saved.source_hash,
                        review_evidence_hash=saved.review_evidence_hash,
                        review_revision=1,
                        expected_revision=1,
                    ),
                    context=context(),
                )
        finally:
            await lifecycle.stop()

    asyncio.run(run())


def test_current_extraction_keeps_missing_review_and_mixed_conditions_visible():
    import asyncio
    import json
    from uuid import uuid4

    from tests.unit.test_ai_plan_extraction_v4 import _config

    from trade_plan_monitor.ai.extraction import extract_plan
    from trade_plan_monitor.ai.models import PlanExtractionStatus
    from trade_plan_monitor.ai.provider import RawAIResponse
    from trade_plan_monitor.ai.review import server_source_clauses
    from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
    from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft

    raw = unified_payload()
    raw["ordinary_rules"][0]["condition"]["conditions"].append(
        {"type": "MINUTE_CLOSE_BELOW", "timeframe_minutes": 5, "price_fen": 4000}
    )
    draft = UnifiedPlanDraft.from_executable(UnifiedTradePlan.model_validate(raw))
    source = (
        "Synthetic mixed daily and five-minute rule; every missing source binding needs review."
    )
    output = {
        "draft": draft.model_dump(mode="json"),
        "bindings": [],
        "clauses": [
            {
                **c.model_dump(mode="json"),
                "disposition": "UNRESOLVED",
                "paths": [],
                "reason": "Review synthetic source bindings.",
            }
            for c in server_source_clauses(source)
        ],
    }
    config = _config().model_copy(update={"prompt_version": "plan-extract-v9"})
    identity = uuid4()

    class Provider:
        async def extract_plan(self, request):
            assert "plan-extract-v12" in request.prompt
            assert request.config.prompt_version == "plan-extract-v12"
            return RawAIResponse(
                request_id=identity,
                provider_id=config.provider_id,
                model=config.model,
                content=json.dumps(output),
                finish_reason="stop",
                attempts=1,
                usage=None,
            )

    result = asyncio.run(
        extract_plan(request_id=identity, source_text=source, config=config, provider=Provider())
    )
    assert result.status is PlanExtractionStatus.SUCCEEDED
    assert result.draft.schema_version == 5
    assert result.draft.ordinary_rules[0].condition.conditions[-1].type == "MINUTE_CLOSE_BELOW"
    assert result.validation_issues
    assert not result.daily_mapping.supplements


def test_one_condition_tree_preserves_daily_and_minute_timeframes():
    raw = {
        "type": "ALL",
        "conditions": [
            {
                "type": "DAILY_PRICE_IN_RANGE",
                "field": "close",
                "offset": 0,
                "range": {
                    "low_fen": 1000,
                    "high_fen": 1200,
                    "include_low": True,
                    "include_high": True,
                },
            },
            {"type": "MINUTE_CLOSE_BELOW", "timeframe_minutes": 5, "price_fen": 1150},
        ],
    }
    condition = TypeAdapter(UnifiedCondition).validate_python(raw)
    assert condition.model_dump(mode="json") == raw


def test_minute_condition_cannot_infer_a_timeframe_or_accept_one_minute():
    adapter = TypeAdapter(UnifiedCondition)
    for raw in (
        {"type": "MINUTE_CLOSE_BELOW", "price_fen": 1150},
        {"type": "MINUTE_CLOSE_BELOW", "timeframe_minutes": 1, "price_fen": 1150},
    ):
        with pytest.raises(ValidationError):
            adapter.validate_python(raw)
