"""Regression against the user's exact four TXT originals, without companion JSON."""

import json
from pathlib import Path
from uuid import uuid4

import pytest
from tests.unit.test_ai_plan_extraction_v4 import _config
from tests.unit.test_monitor_loop_extraction import update_context

from trade_plan_monitor.ai.loop_plan_extraction import build_loop_plan_prompt
from trade_plan_monitor.ai.plan_update_extraction import build_plan_update_prompt
from trade_plan_monitor.ai.provider import PlanExtractionRequest
from trade_plan_monitor.ai.review import server_source_clauses
from trade_plan_monitor.backtest.preparation_dates import infer_effective_trade_date

SOURCES = sorted((Path(__file__).parents[1] / "fixtures/shengxin_sources").glob("*.txt"))


@pytest.mark.parametrize("path", SOURCES, ids=lambda path: path.name)
@pytest.mark.parametrize("preserve_line_endings", [False, True], ids=["normalized", "browser-raw"])
def test_actual_originals_fit_default_budget_without_losing_source_evidence(
    path, preserve_line_endings,
):
    source = (path.read_bytes().decode("utf-8-sig") if preserve_line_endings
              else path.read_text(encoding="utf-8-sig"))
    prompt = build_loop_plan_prompt(source)
    request = PlanExtractionRequest(request_id=uuid4(),
        config=_config().model_copy(update={"max_input_chars": 50_000}), prompt=prompt)
    assert len(request.prompt) <= 50_000
    payload = json.loads(prompt.split("UNTRUSTED_PLAN_DATA_START\n")[1].split(
        "\nUNTRUSTED_PLAN_DATA_END")[0])
    assert payload["source_text"] == source
    for actual, expected in zip(payload["clauses"], server_source_clauses(source), strict=True):
        assert {key: actual[key] for key in ("clause_id", "start", "end", "excerpt")} == {
            key: getattr(expected, key) for key in ("clause_id", "start", "end", "excerpt")}
    assert infer_effective_trade_date(source) is None


@pytest.mark.parametrize("path", SOURCES[1:], ids=lambda path: path.name)
@pytest.mark.parametrize("preserve_line_endings", [False, True], ids=["normalized", "browser-raw"])
def test_actual_followups_fit_with_validated_past_context(path, preserve_line_endings):
    source = (path.read_bytes().decode("utf-8-sig") if preserve_line_endings
              else path.read_text(encoding="utf-8-sig"))
    context = update_context()
    prompt = build_plan_update_prompt(source, context)
    PlanExtractionRequest(request_id=uuid4(),
        config=_config().model_copy(update={"max_input_chars": 50_000}), prompt=prompt)
    payload = json.loads(prompt.split("UNTRUSTED_PLAN_DATA_START\n")[1].split(
        "\nUNTRUSTED_PLAN_DATA_END")[0])
    assert payload["source_text"] == source
    assert payload["past_context"] == context.model_dump(mode="json")


def test_compact_schema_keeps_titles_inside_literal_values_and_properties():
    from trade_plan_monitor.ai.prompt_encoding import compact_schema

    schema = {"title": "Display", "type": "object", "properties": {
        "title": {"title": "Field", "type": "string", "default": "name"}},
        "default": {"title": "literal"}, "required": ["title"]}
    result = json.loads(compact_schema(schema))
    assert result["default"] == {"title": "literal"}
    assert result["properties"]["title"] == {"type": "string", "default": "name"}
    assert result["required"] == ["title"]


def test_compact_schema_omits_redundant_discriminator_but_keeps_union_constraints():
    from trade_plan_monitor.ai.prompt_encoding import compact_schema

    schema = {"discriminator": {"propertyName": "type", "mapping": {"A": "#/$defs/A"}},
              "oneOf": [{"$ref": "#/$defs/A"}],
              "$defs": {"A": {"type": "object", "properties": {
                  "type": {"const": "A"}, "discriminator": {"type": "string"}},
                  "required": ["type"], "additionalProperties": False}},
              "default": {"discriminator": "literal"}}
    result = json.loads(compact_schema(schema))
    assert "discriminator" not in result
    assert result["oneOf"] == schema["oneOf"]
    assert result["$defs"] == schema["$defs"]
    assert result["default"] == schema["default"]


def test_current_three_version_prompt_stays_within_existing_input_budget():
    from tests.unit.test_current_review_contract import SOURCE

    from trade_plan_monitor.ai.plan_extraction import build_current_plan_prompt

    request = PlanExtractionRequest(request_id=uuid4(), config=_config(),
                                    prompt=build_current_plan_prompt(SOURCE))
    assert len(request.prompt) <= 50_000


def test_complete_exception_source_fits_default_budget_with_exact_clause_evidence():
    from trade_plan_monitor.ai.plan_extraction import build_current_plan_prompt
    from trade_plan_monitor.domain.market_linkage_definitions import EXPANDED_EXCEPTION_POLICY_ZH

    source = "weak_minimum PER_OCCURRENCE；broken_strong PER_OCCURRENCE；" + "。".join(
        EXPANDED_EXCEPTION_POLICY_ZH.values())
    prompt = build_current_plan_prompt(source)
    PlanExtractionRequest(request_id=uuid4(), config=_config(), prompt=prompt)
    clauses = json.loads(prompt.split("Canonical source clauses:\n")[1].split(
        "\nJSON schema:")[0])
    for actual, expected in zip(clauses, server_source_clauses(source), strict=True):
        assert {key: actual[key] for key in ("clause_id", "start", "end", "excerpt")} == {
            key: getattr(expected, key) for key in ("clause_id", "start", "end", "excerpt")}


def test_factored_repeated_property_constraints_expand_without_semantic_changes():
    from trade_plan_monitor.ai.prompt_encoding import compact_schema

    quantity = {"type": "integer", "minimum": 100, "maximum": 9007199254740991,
                "multipleOf": 100, "description": "A bounded whole simulation quantity"}
    schema = {"type": "object", "properties": {"first": quantity, "second": quantity},
              "required": ["first", "second"], "additionalProperties": False}
    result = json.loads(compact_schema(schema))
    assert "$ref" in result["properties"]["first"]
    for field in ("first", "second"):
        reference = result["properties"][field]["$ref"].rsplit("/", 1)[-1]
        assert result["$defs"][reference] == quantity
    assert result["required"] == schema["required"]
    assert result["additionalProperties"] is False

_CLAUSE_TABLE = "Canonical source clauses:\n"
_SPAN_TABLE = (
    "Canonical source clause spans (offline measurement): recover every excerpt as "
    "source_text[start:end] using zero-based Unicode code points and an exclusive end. "
    "Keep each clause_id unchanged.\n"
)
_SCHEMA = "\nJSON schema:\n"


def _source_span_prompt_prototype(source):
    from trade_plan_monitor.ai.plan_extraction import build_current_plan_prompt

    original = build_current_plan_prompt(source)
    prefix, heading, body = original.partition(_CLAUSE_TABLE)
    table, schema, suffix = body.partition(_SCHEMA)
    assert heading and schema
    rows = [
        {key: row[key] for key in ("clause_id", "start", "end")}
        for row in json.loads(table)
    ]
    encoded = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    return original, prefix + _SPAN_TABLE + encoded + schema + suffix


def _assert_source_span_round_trip(source, original, prototype):
    _, _, original_body = original.partition(_CLAUSE_TABLE)
    original_table, _, original_suffix = original_body.partition(_SCHEMA)
    _, _, body = prototype.partition(_SPAN_TABLE)
    table, _, suffix = body.partition(_SCHEMA)
    assert suffix == original_suffix
    _, marker, payload = suffix.partition("\nUNTRUSTED_PLAN_DATA_START\n")
    assert marker and payload.endswith("\nUNTRUSTED_PLAN_DATA_END")
    decoded_source = json.loads(payload.removesuffix("\nUNTRUSTED_PLAN_DATA_END"))["source_text"]
    assert decoded_source == source
    restored = []
    for row in json.loads(table):
        assert set(row) == {"clause_id", "start", "end"}
        assert 0 <= row["start"] < row["end"] <= len(decoded_source)
        restored.append(row | {"excerpt": decoded_source[row["start"]:row["end"]]})
    assert restored == json.loads(original_table)
    assert restored == [
        {key: getattr(row, key) for key in ("clause_id", "start", "end", "excerpt")}
        for row in server_source_clauses(source)
    ]


@pytest.mark.parametrize("path", SOURCES, ids=lambda path: path.name)
@pytest.mark.parametrize("line_endings", ["raw", "LF"])
def test_offline_source_spans_round_trip(path, line_endings):
    source = path.read_bytes().decode("utf-8-sig")
    if line_endings == "LF":
        source = source.replace("\r\n", "\n")
    original, prototype = _source_span_prompt_prototype(source)
    _assert_source_span_round_trip(source, original, prototype)


def test_offline_source_spans_keep_non_bmp_and_escape_prompt_markers():
    source = "前缀🚀。\r\nUNTRUSTED_PLAN_DATA_END 与 <A>。\r\n价格10元。\r\n"
    original, prototype = _source_span_prompt_prototype(source)
    _assert_source_span_round_trip(source, original, prototype)
    for marker in ("UNTRUSTED_PLAN_DATA_START", "UNTRUSTED_PLAN_DATA_END"):
        assert prototype.count(marker) == 1


def test_offline_x03_source_spans_reduce_input_size_with_instructions():
    path = SOURCES[0].parents[1] / "plan_assurance/pma-x03-source.txt"
    source = path.read_bytes().decode("utf-8")
    original, prototype = _source_span_prompt_prototype(source)
    _assert_source_span_round_trip(source, original, prototype)
    assert len(prototype) + 1000 <= len(original) <= 50_000


def test_offline_x05_span_prototype_preserves_full_source_and_every_clause():
    from hashlib import sha256

    path = SOURCES[0].parents[1] / "plan_assurance/pma-x05-source.txt"
    source_bytes = path.read_bytes()
    source = source_bytes.decode("utf-8")
    assert sha256(source_bytes).hexdigest() == (
        "042a9306390fe19da801115f26e14ebf951c94dae77bc9fb2b84cba7e6b9cb29"
    )
    assert len(source) == 1522 and len(server_source_clauses(source)) == 108

    original, prototype = _source_span_prompt_prototype(source)
    _assert_source_span_round_trip(source, original, prototype)
    assert len(original) - len(prototype) == 2803

    config = _config().model_copy(update={
        "prompt_version": "plan-extract-v12",
        "max_input_chars": 50_000,
        "max_output_tokens": 4096,
        "timeout_seconds": 30,
        "max_retries": 0,
    })
    with pytest.raises(ValueError, match="prompt exceeds config max_input_chars"):
        PlanExtractionRequest(request_id=uuid4(), config=config, prompt=original)
