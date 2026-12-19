"""M10 T11. Synthetic BUY, isolated API lifecycle and temporary SQLite only."""

from contextlib import contextmanager
from datetime import datetime, time, timedelta

from tests.integration.test_daily_plan_chain import FRIDAY, SH, SYMBOL, TUESDAY, WEDNESDAY, Chain
from tests.integration.test_daily_simulation import inventory

from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.state.models import TradingCalendar
from trade_plan_monitor.web.alert_service import PersistentAlertOperationService


@contextmanager
def _offline_session(tmp_path, when):
    chain = Chain(tmp_path)
    chain.now = when
    with chain.client:
        chain.app.state.alert_operation_service = PersistentAlertOperationService(
            unit_of_work_factory=chain.plans._unit_of_work,
            clock=lambda: chain.now,
        )
        yield chain


def _activate_synthetic_buy(chain):
    raw = chain.plan.model_dump(mode="json")
    raw.update(plan_id="synthetic-m10-t11", levels=None, risk_branches=[])
    raw["position"].update(max_qty=700, core_target_qty=100, tactical_target_qty=100)
    (rule,) = raw["ordinary_rules"]
    rule.update(
        rule_id="synthetic-buy",
        side="BUY",
        quantity=500,
        zone=None,
        independent_signal={"mode": "ONCE_PER_RULE"},
        condition={
            "type": "DAILY_PRICE_COMPARE",
            "field": "close",
            "offset": 0,
            "comparator": "LT",
            "reference": {
                "mode": "FIXED",
                "value": "3990",
                "unit": "FEN",
                "source": "Synthetic threshold",
                "as_of": str(FRIDAY),
            },
        },
    )
    chain.plan = UnifiedTradePlan.model_validate(raw)
    with chain.plans._unit_of_work() as work:
        previous = FRIDAY - timedelta(days=1)
        for day in (FRIDAY, TUESDAY, WEDNESDAY):
            work.daily.session.add(
                TradingCalendar(
                    exchange="SSE",
                    cal_date=day,
                    is_open=True,
                    previous_trade_date=previous,
                )
            )
            previous = day
        work.commit()
    chain.activate()
    chain.position(core=100, tactical=100)


def _buy_alert(chain):
    response = chain.client.get("/api/v1/alerts", params={"symbol": SYMBOL, "signalType": "BUY"})
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 1
    return response.json()["items"][0]


def _signal(chain):
    response = chain.client.get("/api/v1/plan-runtime/" + SYMBOL)
    assert response.status_code == 200, response.text
    (signal,) = response.json()["snapshot"]["signals"]
    return signal


def _shares(snapshot):
    assert snapshot["known"] is True
    return tuple(
        snapshot[k]
        for k in (
            "totalQty",
            "coreQty",
            "tacticalQty",
            "sellableCore",
            "sellableTactical",
        )
    )


def test_m10_t11_whole_buy_survives_restart_and_settles_next_session(tmp_path):
    execution_time = datetime.combine(TUESDAY, time(10), SH)
    # The plan must be active before the close used to confirm this purchase.
    with _offline_session(tmp_path, datetime.combine(FRIDAY, time(10), SH)) as chain:
        _activate_synthetic_buy(chain)
        opening = inventory(chain)
        assert _shares(opening) == (200, 100, 100, 100, 100)
        chain.now = datetime.combine(FRIDAY, time(16), SH)
        series = chain.series(close=3970)
        confirmed = chain.evaluate(series=series, official=FRIDAY)
        assert not confirmed.event_ids
        signal = _signal(chain)
        assert (signal["state"], signal["executionDate"], signal["executableQty"]) == (
            "CONFIRMED",
            str(TUESDAY),
            0,
        )

        chain.now = execution_time
        ready = chain.evaluate(series=series, price=3970)
        (event_id,) = ready.event_ids
        alert = _buy_alert(chain)
        signal = _signal(chain)
        assert alert["eventId"] == event_id and alert["currentActionable"]
        assert (alert["signalType"], alert["nextStep"], alert["quantity"]) == (
            "BUY",
            "CONFIRM_SIMULATED_TRADE",
            500,
        )
        assert (alert["confirmedTradeDate"], alert["executionDate"]) == (str(FRIDAY), str(TUESDAY))
        assert alert["planVersionId"] == chain.version["id"]
        assert "500 股" in alert["messageText"]
        assert signal["signalId"] == alert["causeId"]
        assert (signal["state"], signal["plannedQty"], signal["executableQty"]) == (
            "READY",
            500,
            500,
        )
        acknowledged = chain.post(
            "alert-acknowledgements", {"alertId": event_id, "expectedRevision": alert["revision"]}
        )
        assert acknowledged["acknowledgedAt"] is not None
        assert _signal(chain) == signal
        assert inventory(chain) == opening
        payload = {
            "planVersionId": alert["planVersionId"],
            "causeId": alert["causeId"],
            "expectedCauseRevision": signal["revision"],
            "expectedInventoryRevision": opening["revision"],
            "quantity": alert["quantity"],
            "actualPriceFen": 3965,
        }
        for invalid_quantity in (300, 600):
            chain.post("simulated-trades", {**payload, "quantity": invalid_quantity}, status=422)
            assert inventory(chain) == opening and _signal(chain) == signal
        receipt = chain.post("simulated-trades", payload, key="t11-once")
        assert (receipt["side"], receipt["quantity"], receipt["priceFen"]) == ("BUY", 500, 3965)
        assert receipt["signalId"] == alert["causeId"]
        filled = receipt["inventory"]
        assert filled == inventory(chain)
        assert _shares(filled) == (700, 100, 600, 100, 100)
        assert filled["revision"] == opening["revision"] + 1
        assert not _buy_alert(chain)["currentActionable"]

    # A fresh app and database connection must recover the same immutable version
    # and receipt. Only the old tactical lot is sellable during the purchase day.
    with _offline_session(tmp_path, execution_time + timedelta(minutes=1)) as restarted:
        version = restarted.client.get("/api/v1/plan-versions/" + payload["planVersionId"])
        assert version.status_code == 200, version.text
        restarted.plan = UnifiedTradePlan.model_validate_json(version.json()["planJson"])
        assert inventory(restarted) == filled
        assert restarted.post("simulated-trades", payload, key="t11-once") == receipt
        restarted.post("simulated-trades", payload, key="t11-new-key", status=409)
        assert inventory(restarted) == filled
        assert not restarted.evaluate(series=series, price=3970).event_ids
        final = _signal(restarted)
        assert final["signalId"] == alert["causeId"]
        assert (final["state"], final["simulatedQty"], final["executableQty"]) == (
            "SIMULATED",
            500,
            0,
        )
        # The price stays below the threshold. The completed once-only buy
        # cannot generate a second actionable reminder at the following open.
        restarted.now = datetime.combine(TUESDAY, time(16), SH)
        later = restarted.series(TUESDAY, close=3970)
        assert not restarted.evaluate(series=later, official=TUESDAY).event_ids
        restarted.now = datetime.combine(WEDNESDAY, time(10), SH)
        assert not restarted.evaluate(series=later, price=3970).event_ids
        assert _signal(restarted)["executableQty"] == 0
        settled = inventory(restarted)
        assert _shares(settled) == (700, 100, 600, 100, 600)
        assert settled["revision"] == filled["revision"]
        historical = _buy_alert(restarted)
        assert historical["eventId"] == event_id and not historical["currentActionable"]
        with restarted.plans._unit_of_work() as work:
            (trade,) = work.daily.list(symbol=SYMBOL, kind="SIMULATION")
            assert (trade["payload"]["quantity"], trade["payload"]["price_fen"]) == (500, 3965)
