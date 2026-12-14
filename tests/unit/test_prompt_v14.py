"""A2 permits two instruction edits and one origin enum edit, preserving v12 and v13."""

import asyncio
import json
from copy import deepcopy
from datetime import datetime
from difflib import unified_diff
from hashlib import sha256
from os import getenv
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from tests.integration.test_market_linkage_review import source_mapping
from tests.unit.test_ai_plan_extraction_v4 import _config
from tests.unit.test_buy_lifecycle_contract import lifecycle_payload
from tests.unit.test_current_review_contract import FIXTURES, SOURCE

from trade_plan_monitor.ai import plan_extraction, prompt_encoding
from trade_plan_monitor.ai.daily_review import DailyFieldBinding
from trade_plan_monitor.ai.extraction import extract_plan
from trade_plan_monitor.ai.models import PlanExtractionStatus
from trade_plan_monitor.ai.prompts import build_plan_extraction_prompt
from trade_plan_monitor.ai.provider import AIUsage, PlanExtractionRequest, RawAIResponse
from trade_plan_monitor.config import AIConfiguration, load_application_config
from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft
from trade_plan_monitor.web.ai_service import _completed_extraction_view
from trade_plan_monitor.web.routers.ai import AIProviderConfiguration

MISSING = "Other missing parameters remain null and source clauses remain unresolved."
CLASSIFY = (
    "Classify every clause as POLICY (bound paths) or CONTEXT with semantic_role HISTORICAL, "
    "ACCOUNT or COMMENTARY and a concrete reason; use UNRESOLVED only when the clause is a "
    "forward trading instruction you cannot represent. Missing prices and quantities remain null."
)
QUANTIFY = (
    "For qualitative technical conditions (e.g. 明显缩量, 企稳, 放量突破) propose one conservative "
    "concrete quantification using DAILY_VOLUME_RATIO, DAILY_CANDLE_RATIO, DAILY_CLOSE_SEQUENCE, "
    "MINUTE_VOLUME_TO_MEAN_GTE or DAILY_INDICATOR_COMPARE instead of REVIEWED_FACT, bind every "
    "leaf of that condition with origin AI_PROPOSED to the exact clause, and state the "
    "quantification in that clause's reason. Never use AI_PROPOSED for prices or share quantities."
)
PROHIBITION = "Never invent strategy thresholds, quantities,"


def test_v14_prompt_differs_from_v12_only_in_two_sentences_and_the_binding_origin_enum():
    # Text identical to the instructions can occur in the untrusted source, too.
    source = f"{SOURCE}\n{MISSING}\n{PROHIBITION}"
    previous = build_plan_extraction_prompt(source, prompt_version="plan-extract-v12")
    expected = previous.replace(MISSING, CLASSIFY, 1).replace(
        PROHIBITION, QUANTIFY + " " + PROHIBITION, 1,
    )
    origins = DailyFieldBinding.model_json_schema()["properties"]["origin"]["enum"]
    assert origins.count("AI_PROPOSED") == 1
    previous_enum = "origin:" + "|".join(json.dumps(v) for v in origins if v != "AI_PROPOSED")
    current_enum = "origin:" + "|".join(json.dumps(v) for v in origins)
    binding_line = next(
        line for line in expected.splitlines() if line.startswith("DailyFieldBinding=")
    )
    assert binding_line.count(previous_enum) == 1
    expected = expected.replace(binding_line, binding_line.replace(previous_enum, current_enum), 1)
    current = build_plan_extraction_prompt(source, prompt_version="plan-extract-v14")
    assert not list(unified_diff(expected.splitlines(True), current.splitlines(True)))


def assert_historical_prompt_filter(monkeypatch, version, model):
    raw = model.model_json_schema()
    origins = raw["$defs"]["DailyFieldBinding"]["properties"]["origin"]["enum"]
    assert origins.count("AI_PROPOSED") == 1
    original_outline = prompt_encoding.schema_outline
    rendered = []

    def capture(schema):
        rendered.append(deepcopy(schema))
        return original_outline(schema)

    monkeypatch.setattr(prompt_encoding, "schema_outline", capture)
    filtered_prompt = build_plan_extraction_prompt(SOURCE, prompt_version=version)
    # Exercise the same prompt with the schema sent to the renderer unchanged.
    monkeypatch.setattr(plan_extraction, "_prompt_schema",
                        lambda raw_model, **_: capture(raw_model.model_json_schema()))
    unfiltered_prompt = build_plan_extraction_prompt(SOURCE, prompt_version=version)
    filtered, unfiltered = rendered
    assert unfiltered == raw
    expected = deepcopy(raw)
    expected["$defs"]["DailyFieldBinding"]["properties"]["origin"]["enum"].remove("AI_PROPOSED")
    assert filtered == expected

    unfiltered_outline = original_outline(unfiltered)
    assert unfiltered_prompt.count(unfiltered_outline) == 1
    expected_prompt = unfiltered_prompt.replace(unfiltered_outline, original_outline(expected), 1)
    assert filtered_prompt == expected_prompt


def test_v12_prompt_bytes_unchanged(monkeypatch):
    assert_historical_prompt_filter(monkeypatch, "plan-extract-v12",
                                    plan_extraction.CurrentPlanExtractionOutput)


def test_v13_prompt_bytes_unchanged(monkeypatch):
    assert_historical_prompt_filter(monkeypatch, "plan-extract-v13",
                                    plan_extraction.BuySuspensionPlanExtractionOutput)


def test_v14_full_route_prompt_fits_new_default_configuration():
    draft = UnifiedPlanDraft.model_validate(lifecycle_payload())
    source, _mapping = source_mapping(draft)
    prompt = build_plan_extraction_prompt(source, prompt_version="plan-extract-v14")
    config = _config().model_copy(update={"prompt_version": "plan-extract-v14"})
    example = load_application_config(Path(__file__).parents[2] / "config/app.example.yaml")

    assert "DailyBreakoutRetestRoute=" in prompt and "DailyBuyLifecycle=" in prompt
    assert config.max_input_chars == 100_000
    assert AIConfiguration().max_input_chars == config.max_input_chars
    assert AIProviderConfiguration.model_fields["max_input_chars"].default == config.max_input_chars
    assert example.ai.max_input_chars == config.max_input_chars
    prompt_chars = len(prompt)
    assert prompt_chars * 5 <= config.max_input_chars * 4
    PlanExtractionRequest(request_id=uuid4(), config=config, prompt=prompt)


def test_v14_yuegui_confirmed_source_keeps_twenty_percent_headroom():
    archive = getenv("TPM_YUEGUI_V14_REGRESSION_ARCHIVE")
    if archive is None:
        pytest.skip("Supply the local confirmed draft readback archive to test its private source.")
    readback = json.loads(Path(archive).read_bytes())
    source = readback["sourceText"]
    source_digest = sha256(source.encode("utf-8")).hexdigest()
    assert source_digest == readback["sourceHash"]
    assert source_digest == "3a274389995535bed69f13d789ff0bd584d32bce4852533c1143dac9e1d8f6e6"
    assert len(source) == 6301

    prompt = build_plan_extraction_prompt(source, prompt_version="plan-extract-v14")
    config = _config().model_copy(update={"prompt_version": "plan-extract-v14"})
    prompt_chars = len(prompt)
    assert prompt_chars * 5 <= config.max_input_chars * 4
    PlanExtractionRequest(request_id=uuid4(), config=config, prompt=prompt)


@pytest.mark.parametrize("instruction", [
    "必须逐笔监测成交价，进入区间立即提醒。",
    "股价一触及 19.50 元就立即买入 500 股。",
    "盘中实时触达压力区时通知我。",
    "股价触及 19.50 元立即提醒。",
    "股价一旦触达 19.50 元，立即提醒。",
    "Alert on every tick when price enters the band.",
])
def test_v14_explains_unavailable_trade_data_before_model_call(instruction):
    prefix = "观察记录📎。\n"
    result = asyncio.run(extract_plan(
        request_id=uuid4(), source_text=prefix + instruction, provider=object(),
        config=_config().model_copy(update={"prompt_version": "plan-extract-v14"}),
    ))
    assert result.status is PlanExtractionStatus.INVALID_OUTPUT
    issue, = result.validation_issues
    assert issue.code == "AI_TRADE_TOUCH_UNAVAILABLE"
    # The canonical splitter includes punctuation and breaks on a Chinese comma.
    end = instruction.find("，") + 1 or len(instruction)
    assert issue.path.endswith(f"[{len(prefix)}-{len(prefix) + end}]")
    assert instruction not in result.model_dump_json()
    assert result.draft is None and result.usage is None


@pytest.mark.parametrize("source", [
    "不要求逐笔触达，使用5分钟收盘确认。",
    "股价在5分钟收盘时触及阈值，再提醒我。",
    "昨天盘中一度触及过低点。",
    "买入 500 股，正式收盘确认。",
])
def test_close_based_and_historical_text_do_not_require_tick_data(source):
    from trade_plan_monitor.ai.ai_treatment_guards import trade_touch_required

    assert not trade_touch_required(source)


def test_extract_plan_keeps_v14_prompt_version():
    calls = []

    class Provider:
        async def extract_plan(self, request):
            calls.append(request)
            return RawAIResponse(
                request_id=request.request_id, provider_id=request.config.provider_id,
                model=request.config.model, finish_reason="stop", attempts=1,
                content=(FIXTURES / "deepseek-after.json").read_text(encoding="utf-8"),
                usage=AIUsage(prompt_tokens=10, completion_tokens=20, total_tokens=30),
            )

    result = asyncio.run(extract_plan(
        request_id=uuid4(), source_text=SOURCE, provider=Provider(),
        config=_config().model_copy(update={"prompt_version": "plan-extract-v14"}),
    ))
    assert result.status is PlanExtractionStatus.SUCCEEDED
    assert result.prompt_version == "plan-extract-v14"
    (sent,) = calls
    assert sent.prompt == build_plan_extraction_prompt(SOURCE, prompt_version="plan-extract-v14")
    now = datetime(2026, 12, 5, 10, tzinfo=ZoneInfo("Asia/Shanghai"))
    view = _completed_extraction_view(result=result, submitted_at=now, started_at=now,
                                      completed_at=now)
    assert view.prompt_version == sent.config.prompt_version == result.prompt_version
