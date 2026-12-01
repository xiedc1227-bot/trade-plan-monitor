"""Offline source-coverage check for the exact F083 initial input."""

from datetime import date
from hashlib import sha256
from pathlib import Path

from tests.unit.test_ai_plan_extraction_v4 import _REQUEST_ID, _config

from trade_plan_monitor.ai.extraction import _parse_untrusted_output, _review_current_output
from trade_plan_monitor.ai.loop_plan_extraction import LOOP_PROMPT_VERSION
from trade_plan_monitor.ai.models import PlanExtractionStatus
from trade_plan_monitor.ai.plan_extraction import CurrentPlanExtractionResult
from trade_plan_monitor.ai.preparation_wire import expand_compact_output, response_model
from trade_plan_monitor.ai.provider import RawAIResponse
from trade_plan_monitor.backtest.preparation_models import PreparationSource

_FIXTURES = Path(__file__).parents[1] / "fixtures"
_SOURCE_ID = "03-20260930-095728"
_GUARD = "5. 如果再次跌破**24.20**创新低，则继续空仓，等待新的底部结构，"
_RISK_TAIL = "不向下移动原25.99风险线。"


def test_f083_original_daily_alert_leaves_persistent_buy_suspension_unresolved():
    source_path = _FIXTURES / "shengxin_sources" / f"{_SOURCE_ID}.txt"
    response_path = _FIXTURES / "ai/shengxin-unified-base-03.json"
    # F083 reads both fixtures with universal newlines. Reconstruct the historical
    # CRLF source separately so the raw spans are stable across Git checkouts.
    source_text = source_path.read_text("utf-8-sig")
    response_text = response_path.read_text("utf-8-sig")
    source_crlf = source_text.replace("\n", "\r\n").encode("utf-8")
    assert sha256(source_crlf).hexdigest() == (
        "ed0addcd166735798111a6a22e9951270a2e4a8b1fc4448d0f49443baf8eb6bc"
    )
    assert source_crlf[3142:3264].decode("utf-8") == _GUARD + _RISK_TAIL
    assert sha256(response_text.encode("utf-8")).hexdigest() == (
        "993752a61850d11f13e11b8129705a1488af927d9150864511768e13f7871591"
    )

    source = PreparationSource(
        source_id=_SOURCE_ID,
        effective_trade_date=date(2026, 9, 30),
        text=source_text,
    )
    assert source.source_hash == (
        "25a413676d1ea931f8d686ff82c23aae2d72c8367a399576a2a139743f6a1a58"
    )
    assert source.text[1468:1505] == _GUARD
    assert source.text[1505:1520] == _RISK_TAIL
    config = _config().model_copy(update={"prompt_version": LOOP_PROMPT_VERSION})
    raw = RawAIResponse(
        request_id=_REQUEST_ID,
        provider_id=config.provider_id,
        model=config.model,
        content=response_text,
        finish_reason="stop",
        attempts=1,
        usage=None,
    )
    wire = _parse_untrusted_output(
        raw.content, prompt_version=config.prompt_version, output_model=response_model()
    ).root
    assert wire.schema_version == "monitor-loop-wire-v1"
    assert getattr(wire.draft, "buy_suspension", None) is None
    alert, = wire.draft.alert_rules
    assert (alert.rule_id, alert.condition.type, alert.confirmation.kind) == (
        "alert-new-low-2420", "DAILY_PRICE_COMPARE", "OFFICIAL_DAILY_CLOSE"
    )
    assert (alert.condition.field, alert.condition.comparator, alert.condition.reference.value) == (
        "close", "LT", 2420
    )

    output = expand_compact_output(wire, source)
    result = _review_current_output(output, source.text, _REQUEST_ID, config, raw)
    assert isinstance(result, CurrentPlanExtractionResult)
    assert result.status == PlanExtractionStatus.SUCCEEDED
    coverage = result.coverage
    assert coverage is not None
    assert (coverage.source_hash, coverage.status, coverage.authority_granted) == (
        source.source_hash, "BLOCKED", False
    )

    issue, = (issue for issue in coverage.issues if issue.code == "SOURCE_BUY_SUSPENSION_REQUIRED")
    assert (issue.path, issue.start, issue.end) == ("buy_suspension", 1468, 1505)
    obligation, = (row for row in coverage.obligations if (row.start, row.end) == (1468, 1505))
    assert (obligation.excerpt, obligation.scope, obligation.state, obligation.paths) == (
        _GUARD, "BUY", "UNRESOLVED", ()
    )
