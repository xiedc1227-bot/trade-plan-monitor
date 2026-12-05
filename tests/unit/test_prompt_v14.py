"""A2 permits two instruction edits and one origin enum edit, preserving v12 and v13."""

import asyncio
import json
from copy import deepcopy
from datetime import datetime
from difflib import unified_diff
from uuid import uuid4
from zoneinfo import ZoneInfo

from tests.unit.test_ai_plan_extraction_v4 import _config
from tests.unit.test_current_review_contract import FIXTURES, SOURCE

from trade_plan_monitor.ai import plan_extraction, prompt_encoding
from trade_plan_monitor.ai.daily_review import DailyFieldBinding
from trade_plan_monitor.ai.extraction import extract_plan
from trade_plan_monitor.ai.models import PlanExtractionStatus
from trade_plan_monitor.ai.prompts import build_plan_extraction_prompt
from trade_plan_monitor.ai.provider import AIUsage, RawAIResponse
from trade_plan_monitor.web.ai_service import _completed_extraction_view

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
