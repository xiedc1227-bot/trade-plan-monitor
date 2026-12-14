"""Whole fills reported late or reversed against the original SQLite ledger."""

import json
from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from tests.integration import test_p0_trade_monitoring as flow
from tests.integration.test_daily_plan_chain import SH, WEDNESDAY, ready_chain
from tests.integration.test_daily_plan_chain import chain as chain
from tests.integration.test_daily_simulation import inventory

from trade_plan_monitor.state.daily_models import DailyRecord
from trade_plan_monitor.state.models import AuditLog
from trade_plan_monitor.state.p3_models import CapitalBook, CapitalBookRow


def candidates(chain):
    response = chain.client.get(f"/api/v1/trade-reconciliations/{chain.version['id']}")
    assert response.status_code == 200, response.text
    return response.json()


def late_trade(chain):
    series, _ = ready_chain(chain)
    chain.now = chain.now.replace(hour=14, minute=59)
    signal = chain.evaluate(series=series, price=3970).snapshot["signals"][0]
    assert signal["state"] == "READY"
    at = chain.now.isoformat()
    chain.now = chain.now.replace(hour=15, minute=1)
    expired = chain.evaluate(series=series, price=3970).snapshot["signals"][0]
    assert expired["state"] == "EXPIRED"
    chain.simulate(expired, 100, status=409)
    return {
        "planVersionId": chain.version["id"], "causeId": signal["signal_id"],
        "expectedCauseRevision": expired["revision"],
        "expectedInventoryRevision": inventory(chain)["revision"],
        "quantity": 100, "action": "REGISTER", "executedAt": at,
        "actualPriceFen": 3965, "reason": "成交后未及时同步",
    }


def reversal(chain, entry):
    return {
        "planVersionId": chain.version["id"], "causeId": entry["causeId"],
        "expectedCauseRevision": entry["causeRevision"],
        "expectedInventoryRevision": entry["inventoryRevision"],
        "quantity": entry["quantity"], "action": "REVERSE",
        "simulationId": entry["simulationId"], "reason": "误点确认，交易软件未成交",
    }


def test_after_close_preserves_fill_time_sellability_and_idempotency(chain):
    body = late_trade(chain)
    entry, = candidates(chain)
    assert entry["action"] == "REGISTER" and entry["causeId"] == body["causeId"]
    result = chain.post("trade-reconciliations", body, key="late-fill")
    assert result["inventory"]["totalQty"] == 200
    assert result["inventory"]["sellableTactical"] == 0
    assert result["priceFen"] == 3965
    assert result["executedAt"] == body["executedAt"]
    assert result["recordedAt"] == chain.now.isoformat()
    assert chain.post("trade-reconciliations", body, key="late-fill") == result
    chain.post("trade-reconciliations", body, status=409)
    chain.post("trade-reconciliations", {**body, "reason": "changed"}, key="late-fill", status=409)
    with chain.plans._unit_of_work() as work:
        stored = work.daily.get(body["causeId"])["payload"]
        assert (stored["state"], stored["executable_qty"]) == ("SIMULATED", 0)
        fill = work.daily.get(result["simulationId"])["payload"]
        assert fill["simulated_at"] == body["executedAt"]
    chain.now = datetime.combine(WEDNESDAY, datetime.min.time(), tzinfo=SH).replace(hour=10)
    assert inventory(chain)["sellableTactical"] == 100


@pytest.mark.parametrize("invalid", [
    {"quantity": 200}, {"executedAt": "2026-09-22T15:00:00+08:00"},
    {"executedAt": "2026-09-22T12:00:00+08:00"}, {"actualPriceFen": 50000},
    {"executedAt": "2026-09-18T14:59:00+08:00"},
    {"executedAt": "2026-09-22T14:50:00+08:00"},
    {"expectedCauseRevision": 999},
])
def test_rejects_unverified_fill_without_effects(chain, invalid):
    body = late_trade(chain)
    before = inventory(chain)
    chain.post("trade-reconciliations", {**body, **invalid}, status=409)
    assert inventory(chain) == before
    with chain.plans._unit_of_work() as work:
        assert not work.daily.list(symbol=chain.plan.symbol, kind="SIMULATION")


@pytest.mark.parametrize("late", [False, True])
def test_reverse_once_retains_original_and_invalidates_signal(chain, late):
    if late:
        body = late_trade(chain)
        receipt = chain.post("trade-reconciliations", body)
    else:
        _, ready = ready_chain(chain)
        receipt = chain.simulate(ready.snapshot["signals"][0])
    entry, = candidates(chain)
    assert entry["action"] == "REVERSE"
    assert entry["simulationId"] == receipt["simulationId"]
    cmd = reversal(chain, entry)
    chain.post("trade-reconciliations", {**cmd, "quantity": 200}, status=409)
    result = chain.post("trade-reconciliations", cmd, key="reverse")
    assert result["inventory"]["totalQty"] == 100
    assert result["inventory"]["tacticalQty"] == 0
    assert chain.post("trade-reconciliations", cmd, key="reverse") == result
    chain.post("trade-reconciliations", cmd, status=409)
    with chain.plans._unit_of_work() as work:
        assert work.daily.get(cmd["causeId"])["payload"]["state"] == "INVALIDATED"
        assert work.daily.get(cmd["simulationId"])["payload"]["quantity"] == 100
        audit = work.daily.session.scalars(select(AuditLog).where(
            AuditLog.entity_type == "WHOLE_TRADE", AuditLog.entity_id == cmd["simulationId"],
        )).all()
        assert {row.action for row in audit} == {"REGISTER" if late else "CONFIRM", "REVERSE"}
        undo = next(row for row in audit if row.action == "REVERSE")
        assert json.loads(undo.details_json)["reason"] == cmd["reason"]
        assert undo.created_at == chain.now.isoformat()
    assert not candidates(chain)


def test_next_day_registration_uses_original_lot_date(chain):
    body = late_trade(chain)
    chain.now += timedelta(days=1)
    result = chain.post("trade-reconciliations", body)
    assert result["inventory"]["sellableTactical"] == 100


def test_pause_blocks_ordinary_alerts_and_confirmation_until_user_review(chain):
    series, ready = ready_chain(chain)
    signal, = ready.snapshot["signals"]
    before = inventory(chain)
    url = f"/api/v1/inventory-reviews/{chain.version['id']}"
    assert chain.client.get(url).json()["paused"] is False
    body = {"planVersionId": chain.version["id"], "expectedRevision": 0,
            "expectedInventoryRevision": before["revision"], "paused": True,
            "reason": "交易软件与系统持仓不一致"}
    chain.post("inventory-reviews", {**body, "reason": " "}, status=422)
    paused = chain.post("inventory-reviews", body, key="pause")
    assert paused["paused"] and paused["revision"] == 1
    assert chain.client.get(url).json() == paused
    assert chain.post("inventory-reviews", body, key="pause") == paused
    chain.post("inventory-reviews", body, status=409)
    chain.simulate(signal, status=409)
    view = chain.client.get("/api/v1/plan-runtime/" + chain.plan.symbol).json()
    assert view["snapshot"]["signals"][0]["executableQty"] == 0
    result = chain.evaluate(series=series, price=3970)
    assert not result.event_ids
    assert "INVENTORY_REVIEW_PENDING" in result.snapshot["signals"][0]["blockers"]
    assert inventory(chain) == before
    clear = {**body, "paused": False, "reason": "已与真实持仓核对一致", "expectedRevision": 1}
    chain.post("inventory-reviews", {**clear, "expectedInventoryRevision": 999}, status=409)
    assert chain.post("inventory-reviews", clear)["paused"] is False
    checked = chain.evaluate(series=series, price=3970).snapshot["signals"][0]
    assert checked["executable_qty"] == 100
    assert chain.simulate(checked)["inventory"]["totalQty"] == 200


def test_legacy_report_cannot_be_bypassed_by_reconciliation(chain):
    body = late_trade(chain)
    with chain.plans._unit_of_work() as work:
        work.daily.session.add(DailyRecord(
            id=uuid4().hex, kind="REPORT", symbol=chain.plan.symbol, lineage=chain.plan.symbol,
            revision=1, payload_json=json.dumps({"status": "FILLED", "quantity": 100}),
            created_at=chain.now.isoformat(), updated_at=chain.now.isoformat(),
        ))
        work.commit()
    assert not candidates(chain)
    error = chain.post("trade-reconciliations", body, status=409)
    assert error["error"]["details"][0]["code"] == "DAILY_SIMULATION_LEGACY_DATA_UNSUPPORTED"


def test_existing_capital_book_blocks_position_only_reversal(chain):
    _, ready = ready_chain(chain)
    chain.simulate(ready.snapshot["signals"][0])
    entry, = candidates(chain)
    before = inventory(chain)
    with chain.plans._unit_of_work() as work:
        lots = work.daily.get("simulation-position-" + chain.plan.symbol)["payload"]["batches"]
        book = CapitalBook.build(
            symbol=chain.plan.symbol, revision=1, inventory_revision=before["revision"],
            lots=tuple(dict(lot_id=lot["id"], bucket=lot["bucket"], quantity=lot["quantity"],
                            retained_basis_fen=300000) for lot in lots), updated_at=chain.now,
        )
        work.daily.session.add(CapitalBookRow(
            symbol=book.symbol, revision=1, inventory_revision=book.inventory_revision,
            payload_json=book.model_dump_json(), updated_at=chain.now.isoformat(),
        ))
        work.commit()
    assert candidates(chain)[0]["blocker"] == "RECONCILIATION_POLICY_REVIEW_REQUIRED"
    chain.post("trade-reconciliations", reversal(chain, entry), status=409)
    assert inventory(chain) == before


def test_later_sale_fences_old_purchase_and_reversal_restores_original_lots(tmp_path):
    with flow.open_monitor(tmp_path, flow.TUESDAY) as case:
        _, buy = flow.first_alert(case)
        bought = flow.post(case.client, "simulated-trades", buy)
        original = {**buy, "action": "REVERSE", "reason": "核对原交易",
                    "simulationId": bought["simulationId"],
                    "expectedInventoryRevision": bought["inventoryRevision"],
                    "expectedCauseRevision": buy["expectedCauseRevision"] + 1}
    with flow.open_monitor(tmp_path, flow.WEDNESDAY) as case:
        replacement = flow.extract_and_activate(case, 2)
        case.now += timedelta(days=1)
        sale = flow.evaluate(case, replacement)
        sell = flow.acknowledge_without_fill(case, sale, "SELL", 200)
        position_id = "simulation-position-" + flow.SYMBOL
        with case.plans._unit_of_work() as work:
            batches = work.daily.get(position_id)["payload"]["batches"]
        sold = flow.post(case.client, "simulated-trades", sell)
        assert sold["inventory"]["totalQty"] == 400
        flow.post(case.client, "trade-reconciliations", original, expected=409)
        assert flow.inventory(case) == sold["inventory"]
        path = f"/api/v1/trade-reconciliations/{sell['planVersionId']}"
        entry, = case.client.get(path).json()
        assert entry["blocker"] is None
        undo = {**sell, "action": "REVERSE", "reason": "核对后未卖出",
                "simulationId": sold["simulationId"],
                "expectedInventoryRevision": entry["inventoryRevision"],
                "expectedCauseRevision": entry["causeRevision"]}
        restored = flow.post(case.client, "trade-reconciliations", undo)
        assert restored["inventory"]["totalQty"] == 600
        assert restored["inventory"]["sellableTactical"] == 500
        with case.plans._unit_of_work() as work:
            assert work.daily.get(position_id)["payload"]["batches"] == batches
