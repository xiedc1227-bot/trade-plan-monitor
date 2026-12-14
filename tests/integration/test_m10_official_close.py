"""M10 T01–T10. Only an isolated monitor, controlled market data and a fixed AI response."""

import asyncio
import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, time, timedelta
from decimal import Decimal
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from types import SimpleNamespace

import httpx
from fastapi.testclient import TestClient
from tests.integration.test_current_plan_api import coverage_review_payload, post, review_payload
from tests.integration.test_daily_plan_chain import SH, OfflineRuntime
from tests.integration.test_p0_trade_monitoring import deliver
from tests.integration.test_plan_extraction_diagnostics import _response, _submit
from tests.unit.test_official_close_extraction import SOURCE, candidate

from trade_plan_monitor.ai.official_close_wire import OfficialCloseAnswer
from trade_plan_monitor.domain.plan_codec import load_plan_json
from trade_plan_monitor.market_data.daily_data import (
    CertifiedDailyBar,
    DailyExecutionQuote,
    DailySeries,
)
from trade_plan_monitor.market_data.models import TradingDay
from trade_plan_monitor.runtime.daily_service import (
    DailyRuntimeEvaluationService,
    DailyRuntimeInputs,
)
from trade_plan_monitor.runtime.plan_calendar import CalendarBatch
from trade_plan_monitor.web.ai_service import ConfiguredAIWebLifecycle
from trade_plan_monitor.web.alert_service import PersistentAlertOperationService
from trade_plan_monitor.web.app import create_app
from trade_plan_monitor.web.plan_service import PersistentPlanWebLifecycle


def _at(day, hour):
    return datetime.combine(day, time(hour), SH)


def _calendar(answer):
    """Synthetic weekdays only. No public calendar or quote lookup."""
    start = answer.effective_date
    days = [start + timedelta(days=n) for n in range(-12, 15)
            if (start + timedelta(days=n)).weekday() < 5]
    return tuple(TradingDay(exchange=answer.market, cal_date=d, is_open=True,
                            previous_trade_date=prior) for prior, d in pairwise(days))


class _RehearsalRuntime(OfflineRuntime):
    async def load_plan_calendar(self, exchange, start, end):
        assert exchange == self.chain.answer.market
        previous = self.chain.calendar[0].previous_trade_date
        closed_and_open = []
        for session in self.chain.calendar:
            while previous + timedelta(days=1) < session.cal_date:
                previous += timedelta(days=1)
                closed_and_open.append(TradingDay(
                    exchange=exchange, cal_date=previous, is_open=False,
                    previous_trade_date=session.previous_trade_date,
                ))
            closed_and_open.append(session)
            previous = session.cal_date
        return CalendarBatch(tuple(closed_and_open), lambda: True)


@contextmanager
def _monitor(db, case):
    config = db.with_suffix(".yaml")
    config.write_text(
        "ai:\n  profile: DEEPSEEK\n  base_url: https://api.deepseek.com\n"
        "  model: simulated-v4-pro\n  api_key: offline-m10\n  max_retries: 0\n"
        "  prompt_version: plan-extract-v14\n  accept_ai_clause_treatments: true\n",
        encoding="utf-8",
    )

    def respond(request):
        case.calls += 1
        assert case.calls == 1 and "official-close-v1" in json.loads(
            request.content)["messages"][0]["content"]
        return _response(case.content, model="simulated-v4-pro")

    def clock():
        return case.now

    case.plans = PersistentPlanWebLifecycle(database_path=db, config_path=config, clock=clock)
    case.runtime = DailyRuntimeEvaluationService(case.plans._unit_of_work, clock=clock)
    ai = ConfiguredAIWebLifecycle(
        config_path=config, review_store=case.plans,
        client_factory=lambda: httpx.AsyncClient(
            transport=httpx.MockTransport(respond), trust_env=False),
    )
    app = create_app(
        runtime_factory=lambda: _RehearsalRuntime(case),
        plan_lifecycle_factory=lambda: case.plans, ai_lifecycle_factory=lambda: ai,
        alert_service=PersistentAlertOperationService(
            unit_of_work_factory=case.plans._unit_of_work, clock=clock,
        ),
    )
    with TestClient(app, base_url="http://127.0.0.1:8765") as case.client:
        yield


def _inventory(case):
    data = case.client.get("/api/v1/simulation-position-inventory", params={
        "symbol": case.answer.symbol, "asOfTradeDate": str(case.now.date()),
    })
    assert data.status_code == 200, data.text
    return data.json()["snapshot"]


def _prepare(case, source):
    client = case.client
    provider = client.get("/api/v1/ai-runtime").json()["providerId"]
    result = _submit(client, provider, source, "m10-fixed-response")
    assert result["status"] == "SUCCEEDED" and not result["validationIssues"]
    assert result["promptVersion"] == "plan-extract-v14"
    assert len(result["dailyMapping"]["clauses"]) == 17
    saved = post(client, "plan-drafts", {
        "planJson": result["draftPlanJson"], "extractionId": result["id"],
        "sourceText": source, "dailyMapping": result["dailyMapping"], "expectedRevision": 0,
    })
    assert not saved["canActivate"]
    assert saved["sourceHash"] == sha256(source.encode()).hexdigest()
    review = coverage_review_payload(client, saved)
    assert review["coverageRulesVersion"] == "source-coverage-rules-v2"
    plan = load_plan_json(saved["planJson"])
    assert not plan.ordinary_rules and len(plan.risk_branches) == 1 and len(plan.alert_rules) == 2
    assert plan.activation.mode == "FROM_TRADING_DAY"
    calendar = post(client, "plan-calendar-preparations", {
        "planVersionId": saved["id"], "contentHash": saved["contentHash"],
    })
    assert calendar["source"] == "PROVIDER" and calendar["exchange"] == plan.market
    assert calendar["firstOpen"] == str(case.now.date())
    with case.plans._unit_of_work() as work:
        assert work.plans.get_active(plan.symbol) is None
    assert not _inventory(case)["known"]
    qty = case.answer.core_qty
    post(client, "simulation-position-confirmations", {
        "symbol": plan.symbol, "coreQty": qty, "tacticalQty": 0, "expectedRevision": 0,
    })
    opened = _inventory(case)
    assert opened["totalQty"] == opened["coreQty"] == opened["sellableCore"] == qty
    assert opened["tacticalQty"] == opened["sellableTactical"] == 0
    confirmed = post(client, "plan-review-confirmations", review)
    assert confirmed["canActivate"]
    post(client, "plan-activations", review_payload(
        saved, reviewId=confirmed["reviewId"], reviewRevision=confirmed["revision"],
    ))
    # Model the regular post-activation reference refresh, including later sessions.
    with case.plans._unit_of_work() as work:
        work.references.upsert_trading_days(case.calendar)
        work.commit()
    case.plan, case.version = plan, saved["id"]
    assert _inventory(case) == opened
    return qty


def _series(case, history):
    day = history[-1][0]
    bars = []
    for date, px, vol in history:
        stamp = _at(date, 16)
        price = Decimal(px)
        bars.append(CertifiedDailyBar(
            bar_id=f"m10-{date}", symbol=case.plan.symbol, trade_date=date,
            open=price, high=price, low=price, close=price, volume_shares=vol, official=True,
            provider="offline", basis_id="offline-qfq", adjustment_as_of=day,
            received_at=stamp, available_at=stamp,
        ))
    return DailySeries(
        symbol=case.plan.symbol, bars=tuple(bars), basis_id="offline-qfq",
        adjustment_as_of=day, provider="offline", quote_comparable=True,
        session_dates=tuple(b.trade_date for b in bars), suspended_dates=(), cutoff=_at(day, 16),
    )


def _evaluate(case, series, price=None):
    quote = None if price is None else DailyExecutionQuote(
        symbol=case.plan.symbol, price_fen=price, quote_at=case.now, available_at=case.now,
        evaluated_at=case.now, tradable=True, special_state_verified=True,
        liquidity_available=True,
    )
    inputs = DailyRuntimeInputs(
        evaluated_at=case.now, official_trade_date=None if quote else series.bars[-1].trade_date,
        series=series, session_dates=case.sessions, trading_calendar=case.calendar,
        suspended_dates=(), quote=quote, data_blockers=(),
    )
    return case.runtime.run_inputs(plan=case.plan, inputs=inputs)


def _acknowledge(case, result, side, qty):
    before = _inventory(case)
    event_id, = result.event_ids
    asyncio.run(deliver(case, event_id))
    events = case.client.get("/api/v1/alerts").json()["items"]
    alert, = [item for item in events if item["eventId"] == event_id]
    assert alert["planVersionId"] == case.version and alert["symbol"] == case.plan.symbol
    assert (alert["signalType"], alert["quantity"]) == (side, qty)
    ack = post(case.client, "alert-acknowledgements", {
        "alertId": event_id, "expectedRevision": alert["revision"],
    })
    assert ack["acknowledgedAt"] and _inventory(case) == before
    return alert


def _fills(case):
    with case.plans._unit_of_work() as work:
        return [row["payload"] for row in work.daily.list(
            symbol=case.plan.symbol, kind="SIMULATION")]


def _close_sequence(case, neutral):
    exit_rule, low, high = case.answer.rules
    assert exit_rule.close_fen < low.close_fen < neutral < high.close_fen
    first = case.sessions.index(case.answer.effective_date)
    history = [(day, neutral, 1000) for day in case.sessions[first-5:first]]
    rows = ((neutral, 1000, ()), (low.close_fen - 1, 1000, (2,)),
            (high.close_fen + 1, 1500, (3,)), (exit_rule.close_fen - 1, 1000, (2,)))
    for n, (price, volume, expected) in enumerate(rows):
        day = case.sessions[first + n]
        case.now = _at(day, 16)
        before = _inventory(case)
        history.append((day, price, volume))
        series = _series(case, history)
        result = _evaluate(case, series)
        state = result.snapshot
        assert not state["signals"] and state["risk_action"]["core_qty"] == 0
        risk, = state["risks"]
        assert risk["status"] == ("CONFIRMED" if n == 3 else "CLEAR")
        ids = [r["rule_id"] for r in state["alerts"] if r["outcome"] == "SATISFIED"]
        assert ids == [f"rule-{i}-alert" for i in expected]
        assert len(result.event_ids) == len(expected)
        if expected:
            alert = _acknowledge(case, result, "REMINDER", None)
            assert alert["ruleId"] == ids[0] and alert["nextStep"] == "REVIEW_ALERT"
        assert _inventory(case) == before
        case.report[f"T0{n + 2}"] = (price, volume, ids, risk["status"])
    execute = case.sessions[first + 4]
    assert risk["earliest_execution_date"] == str(execute)
    case.now = _at(execute, 10)
    offered = _evaluate(case, series, price)
    action = offered.snapshot["risk_action"]
    qty = case.answer.current_qty
    assert (action["core_qty"], action["tactical_qty"]) == (qty, 0)
    alert = _acknowledge(case, offered, "RISK_EXIT", qty)
    assert alert["causeId"] == action["cause_id"] and alert["currentActionable"]
    assert not _fills(case)
    case.report["T06"] = (str(execute), qty)
    return series, price, dict(
        planVersionId=case.version, causeId=alert["causeId"],
        expectedCauseRevision=action["cause_revision"],
        expectedInventoryRevision=_inventory(case)["revision"], quantity=qty,
    )


def rehearse(directory: Path, source: str, response_content: str, *, neutral_close_fen=None):
    """Replay a caller's fixed response into new files, never an existing database."""
    folder = directory / "m10"
    folder.mkdir()
    filled, missed = folder / "filled.sqlite", folder / "missed.sqlite"
    answer = OfficialCloseAnswer.model_validate_json(response_content, strict=True)
    assert answer.core_qty == answer.current_qty > 0 and answer.tactical_qty == 0
    calendar = _calendar(answer)
    sessions = tuple(row.cal_date for row in calendar)
    case = SimpleNamespace(
        answer=answer, calendar=calendar, sessions=sessions, content=response_content,
        now=_at(answer.effective_date, 9), report={}, calls=0,
    )
    neutral = neutral_close_fen or (answer.rules[1].close_fen + answer.rules[2].close_fen) // 2
    with _monitor(filled, case):
        case.report["T01"] = qty = _prepare(case, source)
        series, price, sell = _close_sequence(case, neutral)
    # Branch after acknowledgement, before any simulated fill. Never share a live writer.
    with closing(sqlite3.connect(filled)) as src, closing(sqlite3.connect(missed)) as dst:
        src.backup(dst)
    with _monitor(filled, case):
        receipt = post(case.client, "simulated-trades", sell, key="m10-sell")
        assert receipt["side"] == "SELL" and receipt["quantity"] == qty
        assert _inventory(case)["totalQty"] == receipt["inventory"]["totalQty"] == 0
        case.report["T07"] = (receipt["side"], qty, 0)
        assert post(case.client, "simulated-trades", sell, key="m10-sell") == receipt
        post(case.client, "simulated-trades", sell, expected=409)
        case.report["T08"] = ("same receipt", 409)
    execute = case.now.date()
    after = sessions[sessions.index(execute) + 1]
    with _monitor(missed, case):
        case.now = _at(execute, 15)
        expired = _evaluate(case, series, price)
        assert expired.event_ids == () and expired.snapshot["risks"][0]["status"] == "CLEAR"
        assert expired.snapshot["risks"][0]["blockers"] == ["SEVERE_RISK_WINDOW_EXPIRED"]
        post(case.client, "simulated-trades", sell, expected=409)
        case.now = _at(after, 10)
        late = _evaluate(case, series, price)
        assert late.event_ids == () and late.snapshot["risk_action"]["core_qty"] == 0
        assert _inventory(case)["totalQty"] == qty and not _fills(case)
        case.report["T09"] = ("expired", qty)
    with _monitor(filled, case):
        restored = case.client.get(f"/api/v1/plan-versions/{case.version}").json()
        assert restored["status"] == "ACTIVE" and load_plan_json(restored["planJson"]) == case.plan
        assert post(case.client, "simulated-trades", sell, key="m10-sell") == receipt
        assert _inventory(case)["totalQty"] == 0
        fill, = _fills(case)
        assert fill["simulation_id"] == receipt["simulationId"] and fill["quantity"] == qty
        next_cycle = _evaluate(case, series, price)
        assert next_cycle.snapshot["inventory"]["total_qty"] == 0
        assert next_cycle.event_ids == () and case.calls == 1
        case.report["T10"] = (restored["status"], 0)
    return case.report


def test_m10_official_close_full_rehearsal(tmp_path):
    source = SOURCE.replace("核心仓700股、机动仓200股", "核心仓900股、机动仓0股")
    answer = dict(candidate(), core_qty=900, tactical_qty=0)
    report = rehearse(tmp_path, source, json.dumps(answer, ensure_ascii=False))
    assert list(report) == [f"T{i:02d}" for i in range(1, 11)]
