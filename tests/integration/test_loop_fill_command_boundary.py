"""Offline loop receipts preserve their original quote-based command contract."""

import json

import pytest
from tests.integration.test_monitor_loop_account import command, funded
from tests.unit.test_monitor_loop_schedule import calendar

from trade_plan_monitor.backtest.loop_account import LoopAccountReceipt
from trade_plan_monitor.backtest.loop_session import LoopSession
from trade_plan_monitor.state.simulation import SimulationCommand

_HISTORICAL_FIELDS = {
    "plan_version_id", "cause_id", "expected_cause_revision", "expected_inventory_revision",
    "quantity",
}


def test_loop_receipt_keeps_historical_command_schema_and_live_command_accepts_actual_price():
    schema = LoopAccountReceipt.model_json_schema(mode="serialization")
    assert schema["properties"]["command"]["$ref"] == "#/$defs/SimulationCommand"
    component = schema["$defs"]["SimulationCommand"]
    assert set(component) == {"title", "properties", "required", "type", "additionalProperties"}
    assert component["title"] == "SimulationCommand"
    assert set(component["properties"]) == set(component["required"]) == _HISTORICAL_FIELDS
    assert component["additionalProperties"] is False
    assert "actual_price_fen" in SimulationCommand.model_fields


def test_same_loop_input_replays_the_persisted_historical_command_shape(tmp_path):
    with LoopSession(tmp_path, funded(), calendar()) as loop:
        offered = command(loop)
        first = loop.execute(offered, request_key="historical-command")
        wire = json.loads(first.model_dump_json())
        assert set(wire["command"]) == _HISTORICAL_FIELDS
        persisted = LoopAccountReceipt.model_validate_json(json.dumps(wire))
        assert loop.execute(offered, request_key="historical-command") == persisted == first
        assert loop.account() == first.account


def test_actual_fill_price_is_rejected_by_loop_even_if_it_equals_the_quote(tmp_path):
    with LoopSession(tmp_path, funded(), calendar()) as loop:
        offered = command(loop)
        with loop.work() as work:
            head = work.daily.get("evaluation-head-" + loop.plan.symbol)
            quote_fen = head["payload"]["quote"]["price_fen"]
        # The daily fill command accepts this valid price. The loop boundary owns the refusal.
        actual = offered.model_copy(update={"actual_price_fen": quote_fen})
        assert actual.actual_price_fen == quote_fen
        before = loop.account(), loop.inventory()
        with pytest.raises(ValueError):
            loop.execute(actual, request_key="offline-quote-only")
        assert (loop.account(), loop.inventory()) == before
        receipt = loop.execute(offered, request_key="offline-quote-only")
        assert receipt.authority_receipt.price_fen == quote_fen
