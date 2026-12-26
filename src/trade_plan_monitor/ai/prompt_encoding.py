"""Compact prompt representations without changing source evidence or validation."""

import json

from pydantic.json_schema import GenerateJsonSchema

from trade_plan_monitor.ai.daily_review import DailyFieldBinding
from trade_plan_monitor.ai.review import server_source_clauses
from trade_plan_monitor.domain.unified_plan_models import DAILY_ENTRY_ROUTE_TYPES


class NoDailyEntryProviderSchema(GenerateJsonSchema):
    include_daily_entry = False

    def __init__(
        self, *, include_open_ceiling=False, include_confirmation_index_gate=False,
        include_buy_lifecycle=False, include_minute_observation=False,
        include_ordinary=False, **kwargs,
    ):
        super().__init__(**kwargs)
        self.include_open_ceiling = include_open_ceiling
        self.include_ordinary = include_ordinary
        self.include_confirmation_index_gate = include_confirmation_index_gate
        self.include_buy_lifecycle = include_buy_lifecycle
        self.include_minute_observation = include_minute_observation

    def union_schema(self, schema):
        choices = schema["choices"]
        if (not self.include_minute_observation and len(choices) == 2
                and isinstance(choices[1], tuple) and choices[1][1] == "minute-observation"):
            return self.generate_inner(choices[0])
        return super().union_schema(schema)

    def model_fields_schema(self, schema):
        fields = schema["fields"]
        # The close-only wire carries this field separately. Preserve the
        # provider schemas for historical prompts and ordinary rule windows.
        if not self.include_ordinary and "evidence_mode" in fields and "execution_window" in fields:
            fields = {k: v for k, v in fields.items() if k != "execution_window"}
            schema = {**schema, "fields": fields}
        excluded = {
            field for field, included in (
                ("execution_open_max_fen", self.include_open_ceiling),
                ("confirmation_index_gate", self.include_confirmation_index_gate),
                ("buy_lifecycle", self.include_buy_lifecycle),
            ) if not included and field in fields
        }
        if excluded:
            schema = {**schema, "fields": {name: field for name, field in fields.items()
                                          if name not in excluded}}
        return super().model_fields_schema(schema)

    def tagged_union_schema(self, schema):
        choices = schema["choices"]
        if (not self.include_ordinary and schema["discriminator"] == "mode"
                and "FROM_TRADING_DAY" in choices):
            schema = {**schema, "choices": {
                tag: choice for tag, choice in choices.items() if tag != "FROM_TRADING_DAY"
            }}
        if (not self.include_daily_entry and schema["discriminator"] == "type"
                and DAILY_ENTRY_ROUTE_TYPES.intersection(choices)):
            schema = {**schema, "choices": {
                tag: choice for tag, choice in choices.items() if tag not in DAILY_ENTRY_ROUTE_TYPES
            }}
        return super().tagged_union_schema(schema)


class Schema5To9ProviderSchema(NoDailyEntryProviderSchema):
    """Render the Schema 5–9 condition and route-stop profile."""

    include_route_stop = False

    def union_schema(self, schema):
        choices = schema["choices"]
        if (not self.include_route_stop and len(choices) == 2 and isinstance(choices[1], tuple)
                and choices[1][1] == "filled-route-stop"):
            return self.generate_inner(choices[0])
        return super().union_schema(schema)

class RouteStopProviderSchema(Schema5To9ProviderSchema):
    include_route_stop = True


class DailyEntryProviderSchema(Schema5To9ProviderSchema):
    include_daily_entry = True


class DailyEntryAndRouteStopProviderSchema(DailyEntryProviderSchema):
    include_route_stop = True


class LegacyResearchProviderSchema(Schema5To9ProviderSchema):
    """The legacy full-response fallback predates AI-proposed binding origins."""

    def model_schema(self, schema):
        rendered = super().model_schema(schema)
        if schema["cls"] is DailyFieldBinding:
            rendered["properties"]["origin"]["enum"].remove("AI_PROPOSED")
        return rendered


def legacy_research_outline(model) -> str:
    return schema_outline(model.model_json_schema(schema_generator=LegacyResearchProviderSchema))


def schema_outline(schema: dict) -> str:
    """Readable named types; the runtime still validates the complete schema."""
    def render(node):
        if "$ref" in node:
            return node["$ref"].rsplit("/", 1)[-1]
        if "const" in node:
            return json.dumps(node["const"], ensure_ascii=False)
        if "enum" in node:
            return "|".join(json.dumps(v, ensure_ascii=False) for v in node["enum"])
        if "anyOf" in node or "oneOf" in node:
            return "(" + "|".join(render(v) for v in node.get("anyOf", node.get("oneOf"))) + ")"
        if node.get("type") == "object":
            required = node.get("required", ())
            value = "{" + ",".join(
                key + ("" if key in required else "?") + ":" + render(child)
                for key, child in node.get("properties", {}).items()) + "}"
            if node.get("additionalProperties") is False:
                value += " (no extra fields)"
        elif node.get("type") == "array":
            value = "Array<" + render(node.get("items", {})) + ">"
        else:
            value = str(node.get("type", "JSON"))
        constraints = {k: node[k] for k in (
            "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf",
            "minLength", "maxLength", "minItems", "maxItems", "pattern", "format",
        ) if k in node}
        return value + (json.dumps(constraints, ensure_ascii=False, separators=(",", ":"))
                        if constraints else "")

    return "Root=" + render(schema) + "\n" + "\n".join(
        key + "=" + render(value) for key, value in schema.get("$defs", {}).items())


def compact_schema(schema: dict) -> str:
    """Omit titles and redundant union dispatch hints; retain every validation constraint.

    JSON Schema oneOf/const still define each union. The OpenAPI discriminator
    annotation repeats those tags and is not a JSON Schema validation keyword.
    Literal values and property names are deliberately not traversed as schemas.
    """

    def visit(node):
        if not isinstance(node, dict):
            return node
        result = {
            key: value for key, value in node.items() if key not in {"title", "discriminator"}
        }
        for key in ("$defs", "definitions", "properties", "patternProperties", "dependentSchemas"):
            if key in result:
                result[key] = {name: visit(value) for name, value in result[key].items()}
        for key in ("items", "additionalProperties", "contains", "not", "if", "then", "else"):
            if key in result:
                result[key] = visit(result[key])
        for key in ("allOf", "anyOf", "oneOf", "prefixItems"):
            if key in result:
                result[key] = [visit(value) for value in result[key]]
        return result

    compact = visit(schema)
    counts, references, shared = {}, {}, {}

    def walk(node, transform):
        if not isinstance(node, dict):
            return node
        result = dict(node)
        for key in ("$defs", "definitions", "properties", "patternProperties", "dependentSchemas"):
            if key in result:
                result[key] = {name: walk(value, transform) for name, value in result[key].items()}
        for key in ("items", "additionalProperties", "contains", "not", "if", "then", "else"):
            if key in result:
                result[key] = walk(result[key], transform)
        for key in ("allOf", "anyOf", "oneOf", "prefixItems"):
            if key in result:
                result[key] = [walk(value, transform) for value in result[key]]
        return transform(node, result)

    def key_for(node):
        return json.dumps(node, sort_keys=True, separators=(",", ":"))

    def count(original, result):
        key = key_for(original)
        # Repeated property constraints also grow with each explicit plan variant.
        # Share complete schemas, retaining defaults, bounds and every keyword.
        if len(key) > 80:
            counts[key] = counts.get(key, 0) + 1
        return result

    def factor(original, result):
        key = key_for(original)
        if counts.get(key, 0) <= 1:
            return result
        if key not in references:
            name = "Shared" + str(len(references))
            while name in compact.get("$defs", {}) or name in shared:
                name += "_"
            references[key] = name
            shared[name] = result
        return {"$ref": "#/$defs/" + references[key]}

    walk(compact, count)
    compact = walk(compact, factor)
    if shared:
        compact.setdefault("$defs", {}).update(shared)
    return json.dumps(compact, ensure_ascii=False, separators=(",", ":"))


def source_clause_evidence(text: str) -> list[dict]:
    """Send exact identities/spans/excerpts, without empty output classification placeholders."""
    return [
        clause.model_dump(mode="json", include={"clause_id", "start", "end", "excerpt"})
        for clause in server_source_clauses(text)
    ]


def compact_previous_proposal(value, predecessor):
    """Summarize redundant unapproved context, never trim authoritative source data."""
    draft = value.get("draft", {})
    changes = {key: child for key, child in draft.items() if child != predecessor.get(key)}
    groups = {}
    for group in value.get("clause_groups", ()):
        key = group["meaning"], group["disposition"]
        groups.setdefault(key, []).extend(group["clause_ids"])
    return {"draft_changes_from_predecessor": changes,
        "operations": value.get("operations", []),
        "clause_groups": [dict(meaning=key[0], disposition=key[1],
                               clause_ids=list(dict.fromkeys(ids)))
                          for key, ids in groups.items()],
        "classification_reasons_omitted": True}
