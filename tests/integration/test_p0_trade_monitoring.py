"""MTS-05: fixed v14 responses, real local APIs, isolated SQLite and controlled bars."""

import asyncio
import json
from contextlib import contextmanager
from datetime import datetime, time, timedelta
from types import SimpleNamespace
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient
from tests.integration.test_current_plan_api import (
    coverage_review_payload,
    post,
    review_payload,
    simple_plan,
)
from tests.integration.test_daily_plan_chain import (
    FRIDAY,
    SH,
    SYMBOL,
    TUESDAY,
    WEDNESDAY,
    OfflineRuntime,
)
from tests.integration.test_daily_plan_chain import chain as chain
from tests.integration.test_market_linkage_review import source_mapping
from tests.integration.test_unified_runtime import minute_inputs, persist_minute_inputs

from trade_plan_monitor.domain.plan_codec import load_plan_json
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft
from trade_plan_monitor.market_data.models import TradingDay
from trade_plan_monitor.notifications.dispatcher import NotificationDispatcher
from trade_plan_monitor.runtime.daily_service import DailyRuntimeEvaluationService
from trade_plan_monitor.state.models import TradingCalendar
from trade_plan_monitor.web.ai_service import ConfiguredAIWebLifecycle
from trade_plan_monitor.web.alert_service import PersistentAlertOperationService
from trade_plan_monitor.web.app import create_app
from trade_plan_monitor.web.plan_service import PersistentPlanWebLifecycle

THURSDAY = WEDNESDAY + timedelta(days=1)
SESSIONS = (FRIDAY, TUESDAY, WEDNESDAY, THURSDAY)


def fixed_response(version):
    raw = simple_plan().model_dump(mode="json")
    raw["version"] = version
    raw["position"]["max_qty"] = 900
    first = raw["ordinary_rules"][0]
    first.update(rule_id="entry", quantity=500, independent_signal={"mode": "ONCE_PER_RULE"})
    if version == 1:
        raw["ordinary_rules"].append({
            **first, "rule_id": "add", "quantity": 300,
            "condition": {**first["condition"], "price_fen": 3980},
            "independent_signal": {"mode": "AFTER_RULE_COMPLETED", "prior_rule_id": "entry"},
        })
    else:
        first.update(rule_id="reduce", side="SELL", quantity=200)
    draft = UnifiedPlanDraft.from_executable(UnifiedTradePlan.model_validate(raw))
    source, mapping = source_mapping(draft)
    return source, {
        "draft": draft.model_dump(mode="json"),
        "clauses": [row.model_dump(mode="json") for row in mapping.clauses],
        "bindings": [row.model_dump(mode="json") for row in mapping.bindings],
    }


@contextmanager
def open_monitor(tmp_path, day):
    """Recreate all service owners on restart, keeping only the on-disk ledger."""
    config = tmp_path / "fixture.yaml"
    config.write_text(
        "ai:\n  profile: DEEPSEEK\n  base_url: https://api.deepseek.com\n"
        "  model: deepseek-v4-flash\n  api_key: offline-fixture\n  max_retries: 0\n"
        "  prompt_version: plan-extract-v14\n  accept_ai_clause_treatments: true\n",
        encoding="utf-8",
    )
    case = SimpleNamespace(now=datetime.combine(day, time(9, 35, 12), SH), calls=0)

    def respond(request):
        case.calls += 1
        prompt = json.loads(request.content)["messages"][0]["content"]
        data = prompt.split("UNTRUSTED_PLAN_DATA_START\n", 1)[1].split(
            "\nUNTRUSTED_PLAN_DATA_END", 1
        )[0]
        assert json.loads(data)["source_text"] == case.source
        return httpx.Response(200, json={
            "model": "deepseek-v4-flash",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": json.dumps(case.output)}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20},
        })

    def clock():
        return case.now

    case.plans = PersistentPlanWebLifecycle(
        database_path=tmp_path / "monitor.sqlite", config_path=config, clock=clock,
    )
    case.runtime = DailyRuntimeEvaluationService(case.plans._unit_of_work, clock=clock)
    ai = ConfiguredAIWebLifecycle(
        config_path=config, review_store=case.plans,
        client_factory=lambda: httpx.AsyncClient(transport=httpx.MockTransport(respond)),
    )
    app = create_app(
        runtime_factory=lambda: OfflineRuntime(case),
        plan_lifecycle_factory=lambda: case.plans, ai_lifecycle_factory=lambda: ai,
        alert_service=PersistentAlertOperationService(
            unit_of_work_factory=case.plans._unit_of_work, clock=clock,
        ),
    )
    with TestClient(app, base_url="http://127.0.0.1:8765") as case.client:
        if day == TUESDAY:
            with case.plans._unit_of_work() as work:
                for prior, session in zip((FRIDAY - timedelta(days=1), *SESSIONS[:-1]),
                                          SESSIONS, strict=True):
                    work.daily.session.add(TradingCalendar(
                        exchange="SSE", cal_date=session, is_open=True, previous_trade_date=prior,
                    ))
                work.commit()
        yield case


def extract_and_activate(case, version):
    case.source, case.output = fixed_response(version)
    source = case.source
    client = case.client
    provider = client.get("/api/v1/ai-runtime").json()["providerId"]
    receipt = post(client, "plan-extractions", {
        "providerId": provider, "sourceText": source, "expectedRevision": 0,
    }, expected=202)
    for _ in range(100):
        result = client.get("/api/v1/plan-extractions/" + receipt["operationId"]).json()
        if result["status"] not in {"QUEUED", "RUNNING"}:
            break
    assert result["status"] == "SUCCEEDED", str(result)[:1000]
    assert case.calls == 1 and result["promptVersion"] == "plan-extract-v14"
    saved = post(client, "plan-drafts", {
        "planJson": result["draftPlanJson"], "extractionId": result["id"],
        "sourceText": source, "dailyMapping": result["dailyMapping"],
        "expectedRevision": version - 1,
    })
    assert saved["version"] == version and not saved["canActivate"]
    review = coverage_review_payload(client, saved)
    assert review["coverageRulesVersion"] == "source-coverage-rules-v2"
    confirmed = post(client, "plan-review-confirmations", review)
    assert confirmed["canActivate"]
    post(client, "plan-activations", review_payload(
        saved, reviewId=confirmed["reviewId"], reviewRevision=confirmed["revision"],
        expectedRevision=version - 1,
    ))
    return load_plan_json(saved["planJson"])


def inventory(case):
    response = case.client.get("/api/v1/simulation-position-inventory", params={
        "symbol": SYMBOL, "asOfTradeDate": str(case.now.date()),
    })
    assert response.status_code == 200, response.text
    return response.json()["snapshot"]


def evaluate(case, plan, *, missing=False, minutes_after_first=0):
    day = case.now.date()
    calendar = TradingDay(exchange="SSE", cal_date=day, is_open=True,
                          previous_trade_date=SESSIONS[SESSIONS.index(day) - 1])
    shift = timedelta(minutes=minutes_after_first)
    inputs = minute_inputs(SimpleNamespace(now=case.now - shift), missing=missing).model_copy(
        update={"session_dates": SESSIONS, "trading_calendar": (calendar,)},
    )
    if minutes_after_first:
        target = inputs.minute_target + shift
        inputs = inputs.model_copy(update={
            "evaluated_at": case.now,
            "minute_target": target,
            "minute_prefix": tuple(
                m.model_copy(update={"bar_end": m.bar_end + shift, "received_at": case.now})
                for m in inputs.minute_prefix
            ),
            "five_minute_bars": (
                inputs.five_minute_bars[0].model_copy(update={"bar_end": target}),
            ),
            "quote": inputs.quote.model_copy(update={
                "quote_at": target, "available_at": case.now, "evaluated_at": case.now,
            }),
        })
    if not missing:
        persist_minute_inputs(case, inputs)
    return case.runtime.run_inputs(plan=plan, inputs=inputs)


async def deliver(case, event_id):
    dispatcher = NotificationDispatcher(
        case.plans._require_session_factory(), clock=lambda: case.now,
        enforce_current_plan=True, channels=(),
    )
    try:
        attempts = await dispatcher.dispatch_event(UUID(event_id))
        assert [(a.channel, a.status) for a in attempts] == [("IN_APP", "DELIVERED")]
    finally:
        await dispatcher.aclose()


def acknowledge_without_fill(case, result, side, quantity):
    before = inventory(case)
    event_id, = result.event_ids
    asyncio.run(deliver(case, event_id))
    client = case.client
    events = client.get("/api/v1/alerts").json()["items"]
    alert = next(item for item in events if item["eventId"] == event_id)
    assert (alert["signalType"], alert["quantity"]) == (side, quantity)
    assert alert["currentActionable"]
    ack = post(client, "alert-acknowledgements", {
        "alertId": event_id, "expectedRevision": alert["revision"],
    })
    assert ack["acknowledgedAt"] and inventory(case) == before
    state = client.get(f"/api/v1/plan-runtime/{SYMBOL}").json()["snapshot"]
    if side == "RISK_EXIT":
        action = state["riskAction"]
        assert action["causeId"] == alert["causeId"]
        assert action["coreQty"] + action["tacticalQty"] == quantity
        revision = action["causeRevision"]
    else:
        signal, = [s for s in state["signals"] if s["state"] == "READY"]
        assert (signal["signalId"], signal["executableQty"]) == (alert["causeId"], quantity)
        revision = signal["revision"]
    return {
        "planVersionId": alert["planVersionId"], "causeId": alert["causeId"],
        "expectedCauseRevision": revision,
        "expectedInventoryRevision": before["revision"],
        "quantity": quantity,
    }


def first_alert(case, *, tactical=0):
    plan = extract_and_activate(case, 1)
    post(case.client, "simulation-position-confirmations", {
        "symbol": SYMBOL, "coreQty": 100, "tacticalQty": tactical, "expectedRevision": 0,
    })
    assert inventory(case)["totalQty"] == 100 + tactical
    missing = evaluate(case, plan, missing=True)
    assert not missing.event_ids and not missing.snapshot["signals"]
    first = evaluate(case, plan)
    assert [s["rule_id"] for s in first.snapshot["signals"]] == ["entry"]
    return plan, acknowledge_without_fill(case, first, "BUY", 500)


def test_two_staged_entries_restart_and_sell_on_replacement(tmp_path):
    with open_monitor(tmp_path, TUESDAY) as case:
        _, buy = first_alert(case)
        assert inventory(case)["totalQty"] == 100
        for wrong in (300, 600):
            post(case.client, "simulated-trades", {**buy, "quantity": wrong}, expected=422)
        buy["actualPriceFen"] = 3965
        receipt = post(case.client, "simulated-trades", buy, key="entry")
        assert receipt["inventory"]["totalQty"] == 600
        assert receipt["inventory"]["sellableTactical"] == 0
        assert receipt["priceFen"] == 3965

    with open_monitor(tmp_path, WEDNESDAY) as case:
        restored = case.client.get(f"/api/v1/plan-versions/{buy['planVersionId']}")
        assert restored.status_code == 200 and restored.json()["status"] == "ACTIVE"
        plan = load_plan_json(restored.json()["planJson"])
        assert post(case.client, "simulated-trades", buy, key="entry") == receipt
        post(case.client, "simulated-trades", buy, expected=409)
        assert inventory(case)["totalQty"] == 600
        assert inventory(case)["sellableTactical"] == 500
        second = evaluate(case, plan)
        add = acknowledge_without_fill(case, second, "BUY", 300)
        added = post(case.client, "simulated-trades", add)
        assert added["inventory"]["totalQty"] == plan.position.max_qty == 900
        assert added["priceFen"] == 3970
        assert added["inventory"]["sellableTactical"] == 500
        post(case.client, "simulated-trades", add, expected=409)
        replacement = extract_and_activate(case, 2)
        assert inventory(case) == added["inventory"]
        post(case.client, "simulated-trades", add, expected=409)
        case.now += timedelta(days=1)
        assert inventory(case)["sellableTactical"] == 800
        sale = evaluate(case, replacement)
        sell = acknowledge_without_fill(case, sale, "SELL", 200)
        sold = post(case.client, "simulated-trades", sell, key="reduce")
        assert post(case.client, "simulated-trades", sell, key="reduce") == sold
        assert (sold["inventory"]["totalQty"], sold["inventory"]["coreQty"],
                sold["inventory"]["tacticalQty"]) == (700, 100, 600)
        state = case.client.get(f"/api/v1/plan-runtime/{SYMBOL}").json()["snapshot"]
        assert state["inventory"]["totalQty"] == 700
        assert not any(s["executableQty"] for s in state["signals"])
        assert case.client.get("/api/v1/alerts").json()["total"] == 3


@pytest.mark.parametrize("reverse", [False, True])
def test_same_day_add_needs_a_strictly_later_bar_and_an_unreversed_receipt(tmp_path, reverse):
    with open_monitor(tmp_path, TUESDAY) as case:
        plan, buy = first_alert(case)
        # The 09:35 bar qualifies both rules. Confirmation at 09:40 must not reuse
        # the earlier bucket or the one ending exactly at the time of the fill.
        case.now = case.now.replace(minute=40, second=0)
        receipt = post(case.client, "simulated-trades", buy)
        state = case.client.get(f"/api/v1/plan-runtime/{SYMBOL}").json()["snapshot"]
        assert [s["ruleId"] for s in state["signals"]] == ["entry"]
        equal = evaluate(case, plan, minutes_after_first=5)
        assert not equal.event_ids
        assert [s["rule_id"] for s in equal.snapshot["signals"]] == ["entry"]
        if reverse:
            cause, = case.client.get(
                f"/api/v1/trade-reconciliations/{buy['planVersionId']}"
            ).json()
            post(case.client, "trade-reconciliations", {
                **buy, "action": "REVERSE", "simulationId": receipt["simulationId"],
                "expectedCauseRevision": cause["causeRevision"],
                "expectedInventoryRevision": cause["inventoryRevision"],
                "reason": "No fill in trading software",
            })
        case.now += timedelta(minutes=5)
        later = evaluate(case, plan, minutes_after_first=10)
        if reverse:
            assert not later.event_ids and inventory(case)["totalQty"] == 100
            assert [s["state"] for s in later.snapshot["signals"]] == ["INVALIDATED"]
        else:
            add = acknowledge_without_fill(case, later, "BUY", 300)
            assert post(case.client, "simulated-trades", add)["inventory"]["totalQty"] == 900


def test_acknowledged_but_expired_entry_never_unlocks_the_add(tmp_path):
    with open_monitor(tmp_path, TUESDAY) as case:
        plan, buy = first_alert(case)
        case.now += timedelta(days=1)
        later = evaluate(case, plan)
        assert not later.event_ids
        assert [(s["rule_id"], s["state"]) for s in later.snapshot["signals"]] == [
            ("entry", "EXPIRED")
        ]
        post(case.client, "simulated-trades", buy, expected=409)
        assert inventory(case)["totalQty"] == 100


def test_position_cap_blocks_the_add_without_shrinking_it(tmp_path):
    with open_monitor(tmp_path, TUESDAY) as case:
        plan, buy = first_alert(case, tactical=100)
        post(case.client, "simulated-trades", buy)
        case.now += timedelta(days=1)
        later = evaluate(case, plan)
        assert not later.event_ids
        add, = [s for s in later.snapshot["signals"] if s["rule_id"] == "add"]
        assert (add["planned_qty"], add["executable_qty"]) == (300, 0)
        assert "MAX_QUANTITY_CAPACITY" in add["blockers"]
        assert inventory(case)["totalQty"] == 700


def test_acknowledged_risk_exit_waits_for_explicit_whole_sale(chain):
    chain.app.state.alert_operation_service = PersistentAlertOperationService(
        unit_of_work_factory=chain.plans._unit_of_work, clock=lambda: chain.now
    )
    chain.evaluate(series=chain.series(close=3800), official=FRIDAY)
    chain.now = datetime.combine(TUESDAY, time(16), SH)
    series = chain.series(TUESDAY, close=3810)
    chain.evaluate(series=series, official=TUESDAY)
    chain.now = datetime.combine(WEDNESDAY, time(10), SH)
    chain.position(core=100, tactical=100)
    exit_due = chain.evaluate(series=series, price=3800)
    sell = acknowledge_without_fill(chain, exit_due, "RISK_EXIT", 200)
    post(chain.client, "simulated-trades", {**sell, "quantity": 100}, expected=422)
    assert inventory(chain)["totalQty"] == 200
    receipt = post(chain.client, "simulated-trades", sell, key="exit")
    assert post(chain.client, "simulated-trades", sell, key="exit") == receipt
    assert receipt["side"] == "SELL" and inventory(chain)["totalQty"] == 0
