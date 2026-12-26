"""A half-position A2 stays bound to the A1 receipt frozen at draft save."""

import json
from uuid import uuid4

import pytest
from sqlalchemy import delete, select, update
from tests.integration.test_daily_a1_routes_runtime import BREAKOUT, BULLISH, DAY_1, START
from tests.integration.test_daily_plan_chain import SYMBOL
from tests.integration.test_research_ordinary_flow import (
    _approved_plan,
    _chain,
    _close,
    _half_second,
    _open,
    _start,
)

from trade_plan_monitor.state.daily_models import DailyRecord
from trade_plan_monitor.state.models import AuditLog

BARS = {START: BULLISH, BREAKOUT: BULLISH}


def _first_fill(chain):
    """Fill the original version's A1 for 600 shares through the public API."""
    calendar = _start(chain)
    assert [s["rule_id"] for s in _close(chain, calendar, START, BARS)["signals"]] == ["A1"]
    (ready,) = _open(chain, calendar, BREAKOUT, START, BARS)["signals"]
    assert ready["rule_id"] == "A1" and ready["executable_qty"] == 600
    receipt = chain.simulate(ready, actual_price_fen=1920)
    assert receipt["inventory"]["tacticalQty"] == 600
    return calendar, receipt


def _activate_half(chain, *, before_activation=None, status=200):
    """Save, review and activate the half-position draft; hook right before activation."""
    chain.plan = _approved_plan(600, "COMPLETE")
    original = chain.post
    saved = {}

    def hooked(path, data, **kwargs):
        if path == "plan-activations":
            saved["id"] = data["planVersionId"]
            if before_activation is not None:
                before_activation(data["planVersionId"])
            kwargs["status"] = status
        return original(path, data, **kwargs)

    chain.post = hooked
    try:
        chain.activate(activation_revision=1)
    finally:
        del chain.post
    return saved["id"]


def _draft_audits(chain, version_id):
    with chain.plans._unit_of_work() as work:
        return [
            json.loads(document)
            for document in work.daily.session.scalars(
                select(AuditLog.details_json).where(
                    AuditLog.action == "PLAN_DRAFT_SAVED",
                    AuditLog.entity_id == version_id,
                )
            )
        ]


def _replace_receipt(chain, simulation_id):
    """Re-key the A1 receipt with a new UUID, keeping amount, position, version and revision."""
    replacement = str(uuid4())
    with chain.plans._unit_of_work() as work:
        session = work.daily.session
        row = session.get(DailyRecord, simulation_id)
        payload = json.loads(row.payload_json)
        assert payload["simulation_id"] == simulation_id
        payload["simulation_id"] = replacement
        copied = DailyRecord(
            id=replacement,
            kind=row.kind,
            symbol=row.symbol,
            lineage=row.lineage,
            revision=row.revision,
            payload_json=json.dumps(payload, ensure_ascii=False),
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
        session.execute(delete(DailyRecord).where(DailyRecord.id == simulation_id))
        session.add(copied)
        work.commit()
    return replacement


def _inventory(chain, day):
    return chain.client.get(
        "/api/v1/simulation-position-inventory",
        params={"symbol": SYMBOL, "asOfTradeDate": str(day)},
    ).json()["snapshot"]


def test_saved_half_draft_freezes_receipt_identity_without_position_values(tmp_path):
    chain = _chain(tmp_path)
    with chain.client:
        calendar, receipt = _first_fill(chain)
        original = chain.version["id"]
        half = _activate_half(chain)
        (details,) = _draft_audits(chain, half)
        binding = details["carriedFirstFill"]
        assert set(binding) == {
            "sourcePlanVersionId",
            "simulationId",
            "inventoryRevision",
            "receiptDigest",
        }
        assert binding["sourcePlanVersionId"] == original
        assert binding["simulationId"] == receipt["simulationId"]
        assert binding["inventoryRevision"] == receipt["inventory"]["revision"]
        assert len(binding["receiptDigest"]) == 64
        stored = json.dumps(details)
        for plain in ("tactical", "core", "Qty", "quantity", "1920"):
            assert plain not in stored
        (confirmed,) = _half_second(_close(chain, calendar, BREAKOUT, BARS), half)
        assert confirmed["planned_qty"] == 600
        (second,) = _half_second(_open(chain, calendar, DAY_1, BREAKOUT, BARS), half)
        assert second["state"] == "READY" and second["executable_qty"] == 600
        filled = chain.simulate(second, actual_price_fen=1920)
        assert filled["inventory"]["totalQty"] == 1800
        chain.simulate(second, quantity=600, status=409)


def test_receipt_replaced_before_activation_blocks_half_draft(tmp_path):
    chain = _chain(tmp_path)
    with chain.client:
        _, receipt = _first_fill(chain)
        original = chain.version["id"]
        revision = receipt["inventory"]["revision"]
        _activate_half(
            chain,
            before_activation=lambda _: _replace_receipt(chain, receipt["simulationId"]),
            status=409,
        )
        with chain.plans._unit_of_work() as work:
            assert work.plans.get_active(SYMBOL).plan_version_id == original
        inventory = _inventory(chain, BREAKOUT)
        assert inventory["totalQty"] == 1200 and inventory["revision"] == revision


def test_receipt_replaced_after_activation_never_confirms_or_fills_a2(tmp_path):
    chain = _chain(tmp_path)
    with chain.client:
        calendar, receipt = _first_fill(chain)
        revision = receipt["inventory"]["revision"]
        half = _activate_half(chain)
        _replace_receipt(chain, receipt["simulationId"])
        assert not _half_second(_close(chain, calendar, BREAKOUT, BARS), half)
        snapshot = _open(chain, calendar, DAY_1, BREAKOUT, BARS)
        assert not [s for s in _half_second(snapshot, half) if s["executable_qty"]]
        inventory = _inventory(chain, DAY_1)
        assert inventory["totalQty"] == 1200 and inventory["revision"] == revision


def test_receipt_replaced_between_confirmation_and_fill_blocks_execution(tmp_path):
    chain = _chain(tmp_path)
    with chain.client:
        calendar, receipt = _first_fill(chain)
        revision = receipt["inventory"]["revision"]
        half = _activate_half(chain)
        (confirmed,) = _half_second(_close(chain, calendar, BREAKOUT, BARS), half)
        assert confirmed["planned_qty"] == 600
        _replace_receipt(chain, receipt["simulationId"])
        (second,) = _half_second(_open(chain, calendar, DAY_1, BREAKOUT, BARS), half)
        assert not second["executable_qty"] and second["state"] != "READY"
        assert "ENTRY_ROUTE_UNVERIFIED" in second["blockers"]
        chain.simulate(second, quantity=600, status=409)
        inventory = _inventory(chain, DAY_1)
        assert inventory["totalQty"] == 1200 and inventory["revision"] == revision


@pytest.mark.parametrize("legacy", ["NO_BINDING_KEY", "NULL_BINDING", "NO_AUDIT"])
def test_legacy_half_draft_without_frozen_binding_is_blocked(tmp_path, legacy):
    chain = _chain(tmp_path)

    def strip_binding(version_id):
        with chain.plans._unit_of_work() as work:
            session = work.daily.session
            where = (AuditLog.action == "PLAN_DRAFT_SAVED", AuditLog.entity_id == version_id)
            if legacy == "NO_AUDIT":
                session.execute(delete(AuditLog).where(*where))
            else:
                details = json.loads(session.scalar(select(AuditLog.details_json).where(*where)))
                assert details["carriedFirstFill"] is not None
                if legacy == "NO_BINDING_KEY":
                    del details["carriedFirstFill"]
                else:
                    details["carriedFirstFill"] = None
                session.execute(
                    update(AuditLog)
                    .where(*where)
                    .values(details_json=json.dumps(details, sort_keys=True))
                )
            work.commit()

    with chain.client:
        _, receipt = _first_fill(chain)
        original = chain.version["id"]
        revision = receipt["inventory"]["revision"]
        _activate_half(chain, before_activation=strip_binding, status=409)
        with chain.plans._unit_of_work() as work:
            assert work.plans.get_active(SYMBOL).plan_version_id == original
        inventory = _inventory(chain, BREAKOUT)
        assert inventory["totalQty"] == 1200 and inventory["revision"] == revision
