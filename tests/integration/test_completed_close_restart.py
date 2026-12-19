"""Exercise two production lifespans against one temporary, offline v2 close plan."""

import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_daily_plan_chain import SH
from test_daily_production_reevaluation import DailyRecoverySDK, ProductionDailyChain
from tests.integration.test_close_qfq_window import _calendar
from tests.integration.test_current_plan_api import coverage_review_payload, review_payload
from tests.unit.test_official_close_extraction import SOURCE, candidate, simulate
from tests.unit.test_unified_plan_domain import unified_payload

from trade_plan_monitor.domain.daily_plan_validation import daily_draft_json
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.runtime.scheduler import (
    DEFAULT_OFFICIAL_CLOSE_ATTEMPTS,
    DeadlineKind,
    MarketDeadline,
)
from trade_plan_monitor.web import monitor_composition
from trade_plan_monitor.web.app import create_app
from trade_plan_monitor.web.plan_service import PersistentPlanWebLifecycle

SYMBOL = "001234.SZ"
CLOSE = datetime(2026, 12, 18, 17, tzinfo=SH)
RESTART = CLOSE.replace(hour=18, minute=35)


class CloseSDK(DailyRecoverySDK):
    failure = None
    close = "14.98"

    def __init__(self, clock, symbols):
        super().__init__(clock, (SYMBOL,))

    def _stock_daily(self, kwargs):
        bars = super()._stock_daily(kwargs)
        bars[["open", "high", "low", "close"]] = "14.98"
        target = bars.trade_date == CLOSE.strftime("%Y%m%d")
        bars.loc[target, ["open", "high", "low", "close"]] = self.close
        if self.failure == "missing":
            bars = bars.loc[~target]
        elif self.failure == "volume":
            bars.loc[target, "vol"] = "2000"
        elif self.failure == "price":
            bars.loc[target, ["open", "high", "low", "close"]] = "11.20"
        elif self.failure == "history":
            previous = (CLOSE - timedelta(days=2)).strftime("%Y%m%d")
            bars.loc[bars.trade_date == previous, "vol"] = "1500"
        return bars

    def adj_factor(self, **kwargs):
        factors = super().adj_factor(**kwargs)
        if self.failure == "factor":
            return factors.loc[factors.trade_date != CLOSE.strftime("%Y%m%d")]
        if self.failure == "anchor":
            # Uniform scaling keeps every QFQ OHLC value equal but changes the basis.
            factors["adj_factor"] = "2"
        return factors


class CloseChain(ProductionDailyChain):
    def compose(self):
        self.plans = PersistentPlanWebLifecycle(database_path=self.database, clock=self.clock.now)
        self.composition = monitor_composition.create_monitor_composition(
            config_path=self.config, database_path=self.database, monitor_contract_version=2,
        )
        self.app = create_app(
            runtime_factory=lambda: self.composition, read_service=self.composition.read_service,
            plan_lifecycle_factory=lambda: self.plans, monitor_contract_version=2,
            bind_port=18765,
        )
        self.client = TestClient(self.app, base_url="http://127.0.0.1:18765",
                                 headers={"X-Monitor-Contract-Version": "2"})

    def get(self, route):
        response = self.client.get("/api/v1/" + route)
        assert response.status_code == 200, response.text
        return response.json()

    def evaluate_close(self, when=CLOSE):
        self.now = when
        deadline = MarketDeadline(
            kind=DeadlineKind.OFFICIAL_CLOSE, trade_date=when.date(),
            due_at=when, close_attempt=DEFAULT_OFFICIAL_CLOSE_ATTEMPTS.index(when.time()) + 1,
        )
        self.client.portal.call(self.composition._runtime._execute_deadline, deadline)

    def ledger(self):
        with self.plans._unit_of_work() as work:
            session = work.daily.session
            # daily_plan_record includes immutable evaluations, head, position and risk records.
            records = {
                table: tuple(session.execute(text(f"SELECT * FROM {table} ORDER BY 1")))
                for table in ("daily_plan_record", "active_plan", "plan_activation_state",
                              "alert_event", "delivery_attempt")
            }
            records["alerts"] = tuple(session.execute(text(
                "SELECT * FROM monitor_event WHERE event_type = 'alert.created' ORDER BY sequence"
            )))
            return records

    def restart(self, failure=None, when=RESTART):
        self.now = when
        self.sdk.failure = failure
        self.sdk.calls.clear()
        self.compose()
        return self.client


@pytest.fixture
def chain(tmp_path, monkeypatch):
    chain = CloseChain(
        tmp_path, monkeypatch, sdk_type=CloseSDK, initial_now=CLOSE.replace(hour=14),
    )
    source = SOURCE.replace("900股（核心仓700股、机动仓200股）", "600股（核心仓600股、机动仓0股）")
    answer = dict(candidate(), current_qty=600, core_qty=600, tactical_qty=0)
    chain.source = source
    chain.extraction = simulate(answer, source)
    chain.plan = chain.extraction.draft.to_executable()
    return chain


def activate(chain):
    with chain.plans._unit_of_work() as work:
        work.references.upsert_trading_days(tuple(_calendar(chain.plan.market)))
        work.commit()
    chain.position(core=600, tactical=0)
    extraction = chain.extraction
    chain.client.portal.call(chain.app.state.plan_operation_service.record_plan_extraction,
                             extraction)
    chain.version = chain.post("plan-drafts", {
        "planJson": daily_draft_json(extraction.draft),
        "sourceText": chain.source,
        "dailyMapping": extraction.daily_mapping.model_dump(mode="json"),
        "extractionId": str(extraction.request_id),
        "expectedRevision": 0,
    })
    review = chain.post("plan-review-confirmations",
                        coverage_review_payload(chain.client, chain.version))
    chain.post("plan-activations", review_payload(
        chain.version, reviewId=review["reviewId"], reviewRevision=review["revision"],
    ))


def plan_scope(resource):
    scope, = (s for s in resource["runtimeStatus"]["scopes"] if s["kind"] == "PLAN")
    return scope


def assert_current(chain, *, reminder=False, evaluated_at=CLOSE, cutoff=None):
    dashboard = chain.get("dashboard")
    health = chain.get("health")
    row, = dashboard["symbols"]
    assert datetime.fromisoformat(health["latestEvaluationAt"]) == evaluated_at
    assert health["latestEvaluationAgeSeconds"] == int((chain.now - evaluated_at).total_seconds())
    assert datetime.fromisoformat(row["scope"]["dataCutoff"]) == (cutoff or evaluated_at)
    assert row["availability"] == "CURRENT", row["scope"]
    assert datetime.fromisoformat(row["planRuntime"]["evaluatedAt"]) == evaluated_at
    assert row["planRuntime"]["dataBlockers"] == []
    assert row["planRuntime"]["signals"] == []
    for resource in (dashboard, health):
        scope = plan_scope(resource)
        assert scope == row["scope"]
        assert scope["status"] == "READY" and not scope["readOnly"]
        assert scope["progress"] == {"requiredCount": 1, "completedCount": 1}
        assert scope["requiredTarget"]["tradeDate"] == str(CLOSE.date())
    readiness = chain.get(f"plan-versions/{chain.version['id']}/monitor-readiness")
    axes = {axis["axis"]: axis["state"] for axis in readiness["axes"]}
    assert axes["DATA_EVALUATION"] == "PASS", axes
    assert axes["RUNTIME_OWNERSHIP"] == axes["INVENTORY_CAPITAL"] == "PASS"
    # A mixed risk/alert plan has no independent notification-service certification.
    # A restored evaluation or a past IN_APP delivery cannot grant that certification.
    notification, = (a for a in readiness["axes"] if a["axis"] == "NOTIFICATION_DELIVERY")
    assert (notification["state"], notification["reason"]) == ("UNKNOWN", "DELIVERY_UNVERIFIED")
    assert readiness["summary"] == "UNKNOWN"
    assert {rule["facts"]["ownerId"]: rule["state"] for rule in readiness["rules"]} == {
        "rule-1-severe-risk": "CONDITION_FALSE",
        "rule-2-alert": "CONDITION_TRUE" if reminder else "CONDITION_FALSE",
        "rule-3-alert": "CONDITION_FALSE",
    }
    for rule in readiness["rules"]:
        facts = rule["facts"]
        assert facts["evaluatedTarget"] == {"kind": "OFFICIAL_CLOSE", "trade_date": "2026-12-18"}
        assert datetime.fromisoformat(facts["evaluatedAt"]) == evaluated_at
        assert facts["observation"]["availability"] == "CURRENT"
    inventory = chain.get(f"simulation-position-inventory?symbol={SYMBOL}&asOfTradeDate=2026-12-18")
    assert inventory["snapshot"]["totalQty"] == inventory["snapshot"]["sellableCore"] == 600
    return dashboard["runtimeGeneration"]


def assert_cached(chain, first, *, evaluated_at=CLOSE):
    dashboard = chain.get("dashboard")
    assert dashboard["runtimeGeneration"] != first
    row, = dashboard["symbols"]
    assert row["availability"] == "CACHED" and not row["currentActionable"]
    assert datetime.fromisoformat(row["planRuntime"]["evaluatedAt"]) == evaluated_at
    for resource in (dashboard, chain.get("health")):
        scope = plan_scope(resource)
        assert scope == row["scope"]
        assert scope["status"] != "READY" and scope["readOnly"]
        assert scope["progress"] == {"requiredCount": 1, "completedCount": 0}
    readiness = chain.get(f"plan-versions/{chain.version['id']}/monitor-readiness")
    axes = {axis["axis"]: axis["state"] for axis in readiness["axes"]}
    assert axes["DATA_EVALUATION"] != "PASS"
    assert readiness["summary"] != "READY_FOR_MONITORING"
    assert len(readiness["rules"]) == 3
    assert all(r["state"] not in ("CONDITION_TRUE", "CONDITION_FALSE")
               for r in readiness["rules"])
    return row["scope"]


@pytest.mark.parametrize("reminder", [False, True])
def test_completed_close_restarts_without_re_evaluation(chain, reminder):
    if reminder:
        chain.sdk.close = "12.29"
    with chain.client:
        activate(chain)
        chain.evaluate_close()
        first = assert_current(chain, reminder=reminder)
        before = chain.ledger()
        assert len(before["alert_event"]) == int(reminder)
        assert len(before["alerts"]) == int(reminder)
        assert [(a.channel, a.attempt, a.status) for a in before["delivery_attempt"]] == (
            [("IN_APP", 1, "DELIVERED")] if reminder else []
        )
    with chain.restart():
        assert assert_current(chain, reminder=reminder) != first
        assert chain.ledger() == before
        for name in ("daily", "adj_factor"):
            assert any(call == name and params.get("ts_code") == SYMBOL
                       for call, params in chain.sdk.calls)


@pytest.mark.parametrize("failure", ["missing", "factor", "price", "volume", "history", "anchor"])
def test_completed_close_not_promoted_when_revalidation_fails(chain, failure):
    with chain.client:
        activate(chain)
        chain.evaluate_close()
        first = assert_current(chain)
        before = chain.ledger()
    with chain.restart(failure):
        assert_cached(chain, first)
        assert chain.ledger() == before


def test_head_without_its_immutable_result_cannot_prove_readiness(chain):
    with chain.client:
        activate(chain)
        chain.evaluate_close()
        first = assert_current(chain)
        with chain.plans._unit_of_work() as work:
            deleted = work.daily.session.execute(text(
                "DELETE FROM daily_plan_record WHERE kind = 'EVALUATION' AND id <> :head"
            ), {"head": f"evaluation-head-{SYMBOL}"})
            assert deleted.rowcount == 1
            work.commit()
        before = chain.ledger()
    with chain.restart():
        assert_cached(chain, first)
        assert chain.ledger() == before


def test_clear_risk_state_cannot_replace_missing_rule_evidence(chain):
    with chain.client:
        activate(chain)
        chain.evaluate_close()
        first = assert_current(chain)
        # Model a legacy result with a CLEAR obligation but no comparison evidence.
        with chain.plans._unit_of_work() as work:
            changed = work.daily.session.execute(text(
                "UPDATE daily_plan_record SET payload_json = "
                "json_remove(payload_json, '$.risk_evaluations') WHERE kind = 'EVALUATION'"
            ))
            assert changed.rowcount == 2
            work.commit()
        before = chain.ledger()
    with chain.restart():
        assert_cached(chain, first)
        assert chain.ledger() == before


def test_existing_duplicate_is_preserved_without_creating_a_third_record(chain, monkeypatch):
    with chain.client:
        activate(chain)
        chain.evaluate_close()
        first = assert_current(chain)
    # Reproduce the previous startup behavior once in this temporary database.
    with monkeypatch.context() as prior:
        prior.setattr("trade_plan_monitor.runtime.close_recovery.reuse_completed_close",
                      AsyncMock(return_value=False))
        with chain.restart():
            second = chain.get("dashboard")["runtimeGeneration"]
            assert second != first
            before = chain.ledger()
            records = [r for r in before["daily_plan_record"] if r.kind == "EVALUATION"]
            assert len(records) == 3  # Two immutable results plus the mutable head.
            assert next(r.revision for r in records if r.id.startswith("evaluation-head-")) == 2
    for hour in (19, 20):
        with chain.restart(when=CLOSE.replace(hour=hour)):
            assert assert_current(chain, evaluated_at=RESTART, cutoff=CLOSE) != second
            assert chain.ledger() == before
    with chain.restart(when=CLOSE.replace(day=19, hour=0, minute=16)):
        scope = assert_cached(chain, second, evaluated_at=RESTART)
        assert scope["reasonCode"] == "SESSION_CLOSED"
        assert chain.ledger() == before


@pytest.mark.parametrize("failure", [None, "missing"])
def test_same_day_retry_keeps_the_original_close_and_delivery(chain, failure):
    earlier = CLOSE.replace(hour=16)
    chain.sdk.close = "12.29"
    with chain.client:
        activate(chain)
        chain.evaluate_close(earlier)
        first = assert_current(chain, reminder=True, evaluated_at=earlier)
        before = chain.ledger()
        assert len(before["delivery_attempt"]) == 1
    with chain.restart(failure, when=earlier.replace(minute=35)):
        if failure:
            assert_cached(chain, first, evaluated_at=earlier)
        else:
            assert assert_current(chain, reminder=True, evaluated_at=earlier) != first
        assert chain.ledger() == before
        chain.sdk.failure = None
        chain.evaluate_close()
        assert assert_current(chain, reminder=True, evaluated_at=earlier) != first
        assert chain.ledger() == before


def test_verified_friday_close_explains_saturday_standby_without_promotion(chain):
    with chain.client:
        activate(chain)
        chain.evaluate_close()
        first = assert_current(chain)
        before = chain.ledger()
    with chain.restart(when=CLOSE.replace(day=19, hour=0, minute=16)):
        scope = assert_cached(chain, first)
        assert scope["reasonCode"] == "SESSION_CLOSED"
        assert scope["status"] == "WAITING"
        assert scope["dataCutoff"] is None
        assert scope["requiredTarget"]["tradeDate"] == "2026-12-18"
        assert chain.ledger() == before


@pytest.mark.parametrize("mutation", [
    pytest.param("DELETE FROM daily_plan_record WHERE kind = 'EVALUATION' "
                 "AND id NOT LIKE 'evaluation-head-%'", id="missing-immutable-record"),
    pytest.param("UPDATE daily_plan_record SET revision = revision + 1 WHERE kind = 'POSITION'",
                 id="changed-position"),
    pytest.param("UPDATE daily_plan_record SET payload_json = "
                 "json_remove(payload_json, '$.risk_evaluations') WHERE kind = 'EVALUATION'",
                 id="legacy-clear-without-comparison"),
    pytest.param("UPDATE daily_plan_record SET payload_json = "
                 "json_set(payload_json, '$.alerts[0].evidence', json('[]')) "
                 "WHERE kind = 'EVALUATION'", id="missing-reminder-evidence"),
    pytest.param("UPDATE daily_plan_record SET payload_json = json_remove(payload_json, "
                 "'$.alerts[1].evidence[0].children[1].bar_ids[1]', "
                 "'$.alerts[1].evidence[0].children[1].session_dates[1]') "
                 "WHERE kind = 'EVALUATION'", id="shortened-volume-window"),
    pytest.param("UPDATE daily_plan_record SET payload_json = "
                 "json_set(payload_json, '$.alerts[0].evidence[0].bar_ids[0]', 'another-bar') "
                 "WHERE kind = 'EVALUATION'", id="unrelated-reminder-bar"),
    pytest.param("UPDATE trading_calendar SET previous_trade_date = '2026-12-17' "
                 "WHERE exchange = 'SZSE' AND cal_date = '2026-12-19'", id="wrong-previous-day"),
])
def test_unverified_rest_day_never_claims_previous_close_complete(chain, mutation):
    with chain.client:
        activate(chain)
        chain.evaluate_close()
        assert_current(chain)
    with chain.restart(when=CLOSE.replace(day=19, hour=0, minute=16)):
        assert plan_scope(chain.get("dashboard"))["reasonCode"] == "SESSION_CLOSED"
        with chain.plans._unit_of_work() as work:
            assert work.daily.session.execute(text(mutation)).rowcount > 0
            work.commit()
        before = chain.ledger()
        row, = chain.get("dashboard")["symbols"]
        assert row["availability"] == "CACHED" and not row["currentActionable"]
        assert row["scope"]["reasonCode"] == "STATE_UNAVAILABLE"
        assert row["scope"]["readOnly"]
        assert chain.ledger() == before


def test_prior_session_is_not_replayed_and_the_next_one_can_run(chain):
    with chain.client:
        activate(chain)
        chain.evaluate_close()
        first = assert_current(chain)
        before = chain.ledger()
    monday = CLOSE.replace(day=21, hour=9)
    with chain.restart(when=monday):
        assert assert_cached(chain, first)["reasonCode"] == "STATE_UNAVAILABLE"
        assert chain.ledger() == before
        chain.evaluate_close(monday.replace(hour=15, minute=20))
        row, = chain.get("dashboard")["symbols"]
        assert row["availability"] == "CURRENT", row["scope"]
        assert row["scope"]["requiredTarget"]["tradeDate"] == "2026-12-21"
        assert row["planRuntime"]["officialTradeDate"] == "2026-12-21"
        after = chain.ledger()
        assert len(after["daily_plan_record"]) == len(before["daily_plan_record"]) + 1
        for table in ("active_plan", "plan_activation_state", "alert_event", "delivery_attempt"):
            assert before[table] == after[table]


def test_waiting_for_next_session_does_not_repeat_the_breach(chain):
    chain.sdk.close = "11.20"
    with chain.client:
        activate(chain)
        chain.evaluate_close()
        original, = chain.get("dashboard")["symbols"]
        assert original["planRuntime"]["riskAction"]["status"] == "WAITING"
        assert original["planRuntime"]["risks"][0]["earliestExecutionDate"] == "2026-12-21"
        before = chain.ledger()
    with chain.restart():
        row, = chain.get("dashboard")["symbols"]
        assert row["availability"] == "CURRENT", row["scope"]
        assert row["planRuntime"] == original["planRuntime"]
        assert not row["currentActionable"]
        assert chain.ledger() == before
    with chain.restart(when=CLOSE.replace(day=19, hour=0, minute=16)):
        assert plan_scope(chain.get("dashboard"))["reasonCode"] != "SESSION_CLOSED"
    monday = CLOSE.replace(day=21, hour=10)
    with chain.restart(when=monday):
        row, = chain.get("dashboard")["symbols"]
        runtime = row["planRuntime"]
        assert datetime.fromisoformat(runtime["evaluatedAt"]) == monday
        assert runtime["risks"][0]["status"] == "CONFIRMED"
        assert runtime["risks"][0]["earliestExecutionDate"] == "2026-12-21"
        chain.evaluate_close(monday.replace(hour=15, minute=20))
        row, = chain.get("dashboard")["symbols"]
        assert row["planRuntime"]["risks"][0]["status"] == "CLEAR"
        assert not row["currentActionable"]
        inventory = chain.get(
            f"simulation-position-inventory?symbol={SYMBOL}&asOfTradeDate=2026-12-21")
        assert inventory["snapshot"]["totalQty"] == 600


@pytest.mark.parametrize("when", ["before", "during", "after"])
def test_inventory_revision_fences_restored_observation(chain, monkeypatch, when):
    with chain.client:
        activate(chain)
        chain.evaluate_close()
        first = assert_current(chain)
        before = chain.ledger()

    def bump_revision():
        # Simulate another writer. No fill or change of quantity is needed to
        # invalidate the earlier inventory revision.
        with closing(sqlite3.connect(chain.database)) as db, db:
            updated = db.execute(
                "UPDATE daily_plan_record SET revision = revision + 1 WHERE kind = 'POSITION'"
            )
            assert updated.rowcount == 1

    if when == "before":
        bump_revision()
    if when == "during":
        original = chain.sdk.adj_factor
        changed = False

        def change_during_acquisition(**kwargs):
            nonlocal changed
            if not changed and kwargs.get("ts_code") == SYMBOL:
                bump_revision()
                changed = True
            return original(**kwargs)

        monkeypatch.setattr(chain.sdk, "adj_factor", change_during_acquisition)
    with chain.restart():
        if when == "after":
            assert assert_current(chain) != first
            bump_revision()
        assert_cached(chain, first)
        after = chain.ledger()
        new, = (r for r in after["daily_plan_record"] if r.kind == "POSITION")
        old, = (r for r in before["daily_plan_record"] if r.kind == "POSITION")
        assert new.revision == old.revision + 1 and new.payload_json == old.payload_json
        for ledger in (before, after):
            ledger["daily_plan_record"] = tuple(
                r for r in ledger["daily_plan_record"] if r.kind != "POSITION")
        assert after == before


@pytest.mark.parametrize("close, pending", [("14.98", False), ("12.29", True)])
def test_ordinary_close_without_execution_work_reuses_its_original_judgment(chain, close, pending):
    raw = unified_payload()
    raw.update(symbol=SYMBOL, market="SZSE", levels=None, risk_branches=[])
    raw["ordinary_rules"][0]["zone"] = None
    raw["ordinary_rules"][0]["condition"] = {
        "type": "DAILY_PRICE_COMPARE", "field": "close", "offset": 0, "comparator": "LT",
        "reference": {"mode": "FIXED", "value": "1230", "unit": "FEN",
                      "as_of": "2026-12-11", "source": "Synthetic threshold"},
    }
    chain.plan = UnifiedTradePlan.model_validate(raw)
    chain.sdk.close = close
    with chain.client:
        with chain.plans._unit_of_work() as work:
            work.references.upsert_trading_days(tuple(_calendar(chain.plan.market)))
            work.commit()
        chain.position()
        chain.activate()
        chain.evaluate_close()
        original, = chain.get("dashboard")["symbols"]
        assert original["availability"] == "CURRENT", original["scope"]
        assert len(original["planRuntime"]["signals"]) == int(pending)
        before = chain.ledger()
    with chain.restart():
        row, = chain.get("dashboard")["symbols"]
        assert row["availability"] == "CURRENT", row["scope"]
        assert row["planRuntime"] == original["planRuntime"]
        assert not row["currentActionable"]
        assert chain.ledger() == before
    if pending:
        monday = CLOSE.replace(day=21, hour=10)
        with chain.restart(when=monday):
            row, = chain.get("dashboard")["symbols"]
            assert datetime.fromisoformat(row["planRuntime"]["evaluatedAt"]) == monday
            signal, = row["planRuntime"]["signals"]
            assert signal["executionDate"] == "2026-12-21"
            assert signal["signalId"] == original["planRuntime"]["signals"][0]["signalId"]
