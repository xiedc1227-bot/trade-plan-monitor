"""Offline source correspondence for the retained X02 ordinary BUY."""

import re
from dataclasses import dataclass, field
from typing import Literal

from trade_plan_monitor.ai.source_literal_sentences import LiteralSentence
from trade_plan_monitor.ai.source_x02_sell_offline import _SOURCE_SHA256, _read_x02_rule_source
from trade_plan_monitor.domain import market_quantity_rules
from trade_plan_monitor.domain.daily_hash import daily_hash
from trade_plan_monitor.domain.daily_plan_models import (
    DailyPriceInRange,
    DailyVolumeRatio,
    DynamicDailyReference,
)
from trade_plan_monitor.domain.market_linkage_models import legal_quantity_floor
from trade_plan_monitor.domain.plan_hash import unified_plan_content_sha256
from trade_plan_monitor.domain.unified_plan_models import (
    UnifiedAll,
    UnifiedAny,
    UnifiedPriceCompare,
    UnifiedTradePlan,
)
from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft

_BUY_SPAN = (596, 1023)
_FORMULA_SPAN = (377, 408)
_MA20_SPAN = (394, 409)
_OFFSET_SPAN = (473, 520)
_D_DECLARATION_SPAN = (472, 521)
_BUY_GRID_SPAN = (2132, 2243)
_BUY_MISSING_GRID_SPAN = (2244, 2284)
_FORMULA = re.compile(r"Use (?P<formula>daily-ta-v2), MA20 period (?P<period>[1-9][0-9]*)")
_OFFSET = re.compile(r"D means the latest completed session, offset (?P<offset>[0-9]+)\.")
_YUAN = r"[0-9]+(?:\.[0-9]{1,2})?"
_BUY = re.compile(
    r"(?P<declaration>There is exactly one ordinary BUY of (?P<quantity>[1-9][0-9]*) "
    r"(?P<bucket>TACTICAL) shares\.) "
    rf"(?P<range>Its daily close must be in \[(?P<low>{_YUAN}),(?P<high>{_YUAN})\] "
    r"(?P<inclusive>inclusive)) "
    r"(?P<outer_connector>AND either) (?P<ma>close>=its own day (?P<indicator>MA20)) "
    r"(?P<inner_connector>OR) (?P<volume>volume<=the mean of the previous "
    r"(?P<prior_count>[1-9][0-9]*) sessions excluding D\.) "
    r"(?P<relationship>Preserve the outer AND and inner OR\.) "
    r"(?P<confirmation>Confirm at official daily close;) "
    r"(?P<execution>execute the whole quantity only in the next exchange session\.) "
    r"(?P<occurrence>This source rule is (?P<mode>ONCE_PER_RULE) and "
    r"risk/review invalidation cancels its pending signal\.)"
)


@dataclass(frozen=True, slots=True)
class X02BuyOfflineSourceEvidence:
    """Matched declarations for the BUY. Data interpretation and execution remain separate."""

    source_sha256: str
    candidate_content_hash: str
    schema_version: Literal[5]
    execution_version: Literal["condition-plan-v1"]
    rule_path: str
    range_path: str
    ma_path: str
    volume_path: str
    source_span: tuple[int, int]
    declaration_span: tuple[int, int]
    range_span: tuple[int, int]
    outer_connector_span: tuple[int, int]
    ma_span: tuple[int, int]
    inner_connector_span: tuple[int, int]
    volume_span: tuple[int, int]
    relationship_span: tuple[int, int]
    confirmation_span: tuple[int, int]
    execution_span: tuple[int, int]
    occurrence_span: tuple[int, int]
    formula_context_span: tuple[int, int]
    offset_context_span: tuple[int, int]
    unverified_source_spans: tuple[tuple[int, int], ...]
    open_checks: tuple[str, str] = field(
        default=("SUSPENDED_SESSION_WINDOW", "CERTIFIED_ZERO_VOLUME_BASELINE"), init=False,
    )
    status: Literal["PARTIAL_OFFLINE"] = field(default="PARTIAL_OFFLINE", init=False)
    authority_granted: Literal[False] = field(default=False, init=False)


def _fen(value: str) -> int:
    yuan, _, cents = value.partition(".")
    return int(yuan) * 100 + int(cents.ljust(2, "0"))


def _match_buy_declaration(candidate, declared):
    buys = [(i, rule) for i, rule in enumerate(candidate.ordinary_rules) if rule.side == "BUY"]
    if len(buys) != 1:
        raise ValueError("the retained X02 BUY requires exactly one ordinary BUY")
    index, buy = buys[0]
    if buy.bucket != declared["bucket"] or buy.quantity != int(declared["quantity"]):
        raise ValueError("candidate does not match the retained X02 BUY declaration")
    return index, buy


def _matches_buy_range(price, declared, offset):
    return (price.field == "close" and price.offset == offset
            and price.range.include_low and price.range.include_high
            and price.range.low_fen == _fen(declared["low"])
            and price.range.high_fen == _fen(declared["high"]))


def _matches_buy_ma(ma, declared, formula, offset):
    reference = ma.reference
    return (ma.field == "close" and ma.offset == offset and ma.comparator == "GTE"
            and isinstance(reference, DynamicDailyReference)
            and reference.indicator == declared["indicator"] and reference.offset == offset
            and reference.formula_version == formula["formula"]
            and reference.parameters == {"period": int(formula["period"])})


def _matches_buy_volume(volume, declared, offset):
    return (volume.offset == offset and volume.comparator == "LTE" and volume.baseline == "MEAN"
            and volume.window == int(declared["prior_count"]) and volume.ratio == 1)


def _match_buy_trigger(buy, declared, formula, offset):
    root = buy.condition
    if not isinstance(root, UnifiedAll) or len(root.conditions) != 2:
        raise ValueError("the retained X02 BUY requires a price range and an inner ANY under ALL")
    outer = {type(child): (i, child) for i, child in enumerate(root.conditions)}
    if set(outer) != {DailyPriceInRange, UnifiedAny}:
        raise ValueError("the retained X02 BUY requires a price range and an inner ANY under ALL")
    range_index, price = outer[DailyPriceInRange]
    alternatives_index, alternatives = outer[UnifiedAny]
    if not _matches_buy_range(price, declared, offset):
        raise ValueError("candidate differs from the retained X02 BUY inclusive close range")

    branches = {type(child): (i, child) for i, child in enumerate(alternatives.conditions)}
    if (len(alternatives.conditions) != 2
            or set(branches) != {UnifiedPriceCompare, DailyVolumeRatio}):
        raise ValueError("the retained X02 BUY requires exactly the MA and volume alternatives")
    ma_index, ma = branches[UnifiedPriceCompare]
    volume_index, volume = branches[DailyVolumeRatio]
    if not _matches_buy_ma(ma, declared, formula, offset):
        raise ValueError("candidate differs from the retained X02 BUY same-day MA20 comparison")
    if not _matches_buy_volume(volume, declared, offset):
        raise ValueError("candidate differs from the retained X02 BUY prior-volume declaration")
    return range_index, alternatives_index, ma_index, volume_index


def analyze_x02_buy_source_offline(
    plan: UnifiedTradePlan, source_bytes: bytes, *, source_sha256: str,
) -> X02BuyOfflineSourceEvidence:
    """Compare X02-BS01 through X02-BS06 with the submitted native Schema5 BUY."""
    candidate, source, declared = _read_x02_rule_source(
        plan, source_bytes, source_sha256=source_sha256, side="BUY", span=_BUY_SPAN, pattern=_BUY,
    )
    formula = _FORMULA.fullmatch(source[slice(*_FORMULA_SPAN)])
    day = _OFFSET.fullmatch(source[slice(*_OFFSET_SPAN)])
    if formula is None or day is None:
        raise ValueError("the retained X02 BUY formula and offset declarations are invalid")
    offset = int(day["offset"])

    index, buy = _match_buy_declaration(candidate, declared)
    if (buy.status != "ENABLED" or buy.zone is not None
            or buy.independent_signal.mode != declared["mode"]
            or buy.confirmation.kind != "OFFICIAL_DAILY_CLOSE"
            or buy.execution_window != "NEXT_EXCHANGE_SESSION_ONLY"
            or candidate.execution_policy.same_signal != "ONE_PLANNED_QUANTITY"
            or buy.invalidation != "RISK_OR_REVIEWED_INVALIDATION"):
        raise ValueError("candidate does not match the retained X02 BUY declaration and window")

    range_index, alternatives_index, ma_index, volume_index = _match_buy_trigger(
        buy, declared, formula, offset,
    )

    start, end = _BUY_SPAN

    def span(name):
        left, right = declared.span(name)
        return start + left, start + right

    rule_path = f"ordinary_rules[{index}]"
    parent = f"{rule_path}.condition.conditions"
    paths = f"{parent}[{alternatives_index}].conditions"
    return X02BuyOfflineSourceEvidence(
        source_sha256=source_sha256,
        candidate_content_hash=unified_plan_content_sha256(candidate),
        schema_version=candidate.schema_version,
        execution_version=candidate.execution_version,
        rule_path=rule_path,
        range_path=f"{parent}[{range_index}]",
        ma_path=f"{paths}[{ma_index}]",
        volume_path=f"{paths}[{volume_index}]",
        source_span=_BUY_SPAN,
        declaration_span=span("declaration"),
        range_span=span("range"),
        outer_connector_span=span("outer_connector"),
        ma_span=span("ma"),
        inner_connector_span=span("inner_connector"),
        volume_span=span("volume"),
        relationship_span=span("relationship"),
        confirmation_span=span("confirmation"),
        execution_span=span("execution"),
        occurrence_span=span("occurrence"),
        formula_context_span=_FORMULA_SPAN,
        offset_context_span=_OFFSET_SPAN,
        unverified_source_spans=(
            (0, _FORMULA_SPAN[0]), (_FORMULA_SPAN[1], _OFFSET_SPAN[0]),
            (_OFFSET_SPAN[1], start), (end, len(source)),
        ),
    )


def _buy_close_range_sentence(index, buy, declared, source_hash) -> tuple[LiteralSentence, ...]:
    if not isinstance(buy.condition, UnifiedAll):
        return ()
    prices = [(i, child) for i, child in enumerate(buy.condition.conditions)
              if isinstance(child, DailyPriceInRange)]
    if len(prices) != 1:
        return ()
    price_index, price = prices[0]
    if not _matches_buy_range(price, declared, offset=0):
        return ()

    base = _BUY_SPAN[0]
    # Include the space after the declaration, which the retained partition keeps here.
    left, right = base + declared.start("range") - 1, base + declared.end("range")
    prefix = f"ordinary_rules[{index}].condition.conditions[{price_index}]"
    fields = (
        (f"{prefix}.range.low_fen", _fen(declared["low"]), "low"),
        (f"{prefix}.range.high_fen", _fen(declared["high"]), "high"),
        (f"{prefix}.range.include_low", True, "inclusive"),
        (f"{prefix}.range.include_high", True, "inclusive"),
    )
    condition_fields = ((f"{prefix}.type", price.type), (f"{prefix}.field", price.field))
    expected = (*((path, value) for path, value, _ in fields), *condition_fields)
    atoms = (
        *((path, base + declared.start(group), base + declared.end(group)) for path, _, group in fields),
        *((path, left, base + declared.start("low")) for path, _ in condition_fields),
    )
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, start=left, end=right, expected=expected,
        context=None, collection_sizes=[],
    ))
    return (LiteralSentence(left, right, group_id, "BUY", expected, atoms),)


def _buy_alternative(buy, condition_type):
    if not isinstance(buy.condition, UnifiedAll):
        return None
    matches = [
        (outer, inner, child)
        for outer, alternatives in enumerate(buy.condition.conditions)
        if isinstance(alternatives, UnifiedAny)
        for inner, child in enumerate(alternatives.conditions)
        if isinstance(child, condition_type)
    ]
    return matches[0] if len(matches) == 1 else None


def _buy_ma_comparison_sentence(index, buy, declared, source, source_hash) -> tuple[LiteralSentence, ...]:
    comparison = _buy_alternative(buy, UnifiedPriceCompare)
    if comparison is None:
        return ()
    outer, inner, ma = comparison
    formula = _FORMULA.fullmatch(source[slice(*_FORMULA_SPAN)])
    if formula is None or not _matches_buy_ma(ma, declared, formula, offset=0):
        return ()

    left, right = (point + _BUY_SPAN[0] for point in declared.span("ma"))
    prefix = f"ordinary_rules[{index}].condition.conditions[{outer}].conditions[{inner}]"
    expected = (
        (f"{prefix}.field", "close"),
        (f"{prefix}.comparator", "GTE"),
        (f"{prefix}.reference.indicator", declared["indicator"]),
        (f"{prefix}.type", ma.type),
        (f"{prefix}.reference.mode", ma.reference.mode),
    )
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, start=left, end=right, expected=expected,
        context=None, collection_sizes=[],
    ))
    return (LiteralSentence(left, right, group_id, "BUY", expected,
                            tuple((path, left, right) for path, _ in expected)),)


def _buy_volume_sentence(index, buy, declared, source_hash) -> tuple[LiteralSentence, ...]:
    comparison = _buy_alternative(buy, DailyVolumeRatio)
    if comparison is None:
        return ()
    outer, inner, volume = comparison
    if not _matches_buy_volume(volume, declared, offset=0):
        return ()

    left, right = (point + _BUY_SPAN[0] for point in declared.span("volume"))
    prefix = f"ordinary_rules[{index}].condition.conditions[{outer}].conditions[{inner}]"
    expected = (
        (f"{prefix}.baseline", "MEAN"),
        (f"{prefix}.window", int(declared["prior_count"])),
        (f"{prefix}.comparator", "LTE"),
        (f"{prefix}.ratio", str(volume.ratio)),
        (f"{prefix}.type", volume.type),
    )
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, start=left, end=right, expected=expected,
        context=None, collection_sizes=[],
    ))
    return (LiteralSentence(left, right, group_id, "BUY", expected,
                            tuple((path, left, right) for path, _ in expected)),)


def _buy_trigger_sentences(index, buy, declared, source, source_hash) -> tuple[LiteralSentence, ...]:
    formula = _FORMULA.fullmatch(source[slice(*_FORMULA_SPAN)])
    if formula is None:
        return ()
    try:
        _, alternatives_index, _, _ = _match_buy_trigger(buy, declared, formula, offset=0)
    except ValueError:
        return ()

    root = f"ordinary_rules[{index}].condition"
    alternatives = f"{root}.conditions[{alternatives_index}]"
    expected = ((f"{root}.type", "ALL"), (f"{alternatives}.type", "ANY"))
    sizes = ((f"{root}.conditions", 2), (f"{alternatives}.conditions", 2))
    fragments = (
        ("outer_connector", (root, f"{root}.type")),
        ("inner_connector", (alternatives, f"{alternatives}.type")),
        ("relationship", ()),
    )
    base = _BUY_SPAN[0]
    # Keep the separator spaces with the relationship fragments, ending before confirmation.
    spans = tuple((base + declared.start(name) - 1, base + declared.end(name) + 1)
                  for name, _ in fragments)
    workflow = "RETAINED_X02_BUY_TRIGGER"
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, spans=spans, expected=expected, context=None,
        collection_sizes=sizes, workflow=workflow,
    ))
    return tuple(LiteralSentence(
        left, right, group_id, "BUY", expected, tuple((path, left, right) for path in paths),
        collection_sizes=sizes, workflow=workflow,
    ) for (left, right), (_, paths) in zip(spans, fragments, strict=True))


def _buy_confirmation_sentence(index, buy, declared, source_hash) -> tuple[LiteralSentence, ...]:
    if buy.confirmation.kind != "OFFICIAL_DAILY_CLOSE":
        return ()

    left, right = (point + _BUY_SPAN[0] for point in declared.span("confirmation"))
    path = f"ordinary_rules[{index}].confirmation.kind"
    expected = ((path, "OFFICIAL_DAILY_CLOSE"),)
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, start=left, end=right, expected=expected,
        context=None, collection_sizes=[],
    ))
    return (LiteralSentence(left, right, group_id, "BUY", expected, ((path, left, right),)),)


def x02_buy_declaration_sentence(draft, source, source_hash) -> tuple[LiteralSentence, ...]:
    """Prove the retained BUY declaration, trigger, and confirmation."""
    if type(draft) is not UnifiedPlanDraft or source_hash != _SOURCE_SHA256:
        return ()
    plan = draft.to_executable()
    if plan is None:
        return ()
    try:
        candidate, _, declared = _read_x02_rule_source(
            plan, source.encode("utf-8"), source_sha256=source_hash,
            side="BUY", span=_BUY_SPAN, pattern=_BUY,
        )
        index, buy = _match_buy_declaration(candidate, declared)
    except (TypeError, ValueError):
        return ()

    left, right = (point + _BUY_SPAN[0] for point in declared.span("declaration"))
    prefix = f"ordinary_rules[{index}]"
    expected = (
        (f"{prefix}.side", "BUY"),
        (f"{prefix}.quantity", int(declared["quantity"])),
        (f"{prefix}.bucket", declared["bucket"]),
    )
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, start=left, end=right, expected=expected,
        context=None, collection_sizes=[],
    ))
    declaration = LiteralSentence(left, right, group_id, "BUY", expected,
                                  tuple((path, left, right) for path, _ in expected))
    return (declaration, *_buy_close_range_sentence(index, buy, declared, source_hash),
            *_buy_ma_comparison_sentence(index, buy, declared, source, source_hash),
            *_buy_volume_sentence(index, buy, declared, source_hash),
            *_buy_trigger_sentences(index, buy, declared, source, source_hash),
            *_buy_confirmation_sentence(index, buy, declared, source_hash))


def x02_buy_reference_formula_field(draft, source, source_hash) -> tuple:
    """Return the referenced formula field when the exact retained BUY matches."""
    if type(draft) is not UnifiedPlanDraft or source_hash != _SOURCE_SHA256:
        return ()
    plan = draft.to_executable()
    if plan is None:
        return ()
    try:
        proof = analyze_x02_buy_source_offline(plan, source.encode("utf-8"), source_sha256=source_hash)
    except (TypeError, ValueError):
        return ()
    return ((f"{proof.ma_path}.reference.formula_version", "daily-ta-v2"),)


def x02_buy_execution_sentence(draft, source, source_hash) -> tuple[LiteralSentence, ...]:
    """Prove the retained BUY execution, grid policies, MA20 period and D clauses."""
    if type(draft) is not UnifiedPlanDraft or source_hash != _SOURCE_SHA256:
        return ()
    plan = draft.to_executable()
    if plan is None:
        return ()
    try:
        proof = analyze_x02_buy_source_offline(plan, source.encode("utf-8"),
                                              source_sha256=source_hash)
    except (TypeError, ValueError):
        return ()
    prefix = proof.rule_path
    rule = next(rule for rule in plan.ordinary_rules if rule.side == "BUY")
    if rule.validity.mode != "PLAN_ACTIVE":
        return ()

    window = f"{prefix}.execution_window"
    once = f"{prefix}.independent_signal.mode"
    invalidation = f"{prefix}.invalidation"
    expected = (
        (window, "NEXT_EXCHANGE_SESSION_ONLY"),
        (once, "ONCE_PER_RULE"),
        (invalidation, "RISK_OR_REVIEWED_INVALIDATION"),
    )
    atoms = (
        (window, *proof.execution_span),
        (once, *proof.occurrence_span),
        (invalidation, *proof.occurrence_span),
    )
    start, end = proof.execution_span[0], proof.occurrence_span[1]
    workflow = "RETAINED_X02_BUY_EXECUTION"
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, start=start, end=end, expected=expected,
        context=None, collection_sizes=[], workflow=workflow,
    ))
    execution = LiteralSentence(start, end, group_id, "BUY", expected, atoms, workflow=workflow)

    start, end = _MA20_SPAN
    period = f"{proof.ma_path}.reference.parameters.period"
    expected = ((period, 20),)
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, start=start, end=end, expected=expected,
        context=None, collection_sizes=[],
    ))
    ma20 = LiteralSentence(start, end, group_id, "BUY", expected, ((period, start, end),))

    start, end = _D_DECLARATION_SPAN
    offset_start = source.index("offset ", *proof.offset_context_span)
    expected = (
        (f"{proof.range_path}.offset", 0),
        (f"{proof.ma_path}.offset", 0),
        (f"{proof.ma_path}.reference.offset", 0),
        (f"{proof.volume_path}.offset", 0),
    )
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, start=start, end=end, expected=expected,
        context=None, collection_sizes=[],
    ))
    # Both fragments attest the declaration. Only the explicit offset owns fields.
    day = LiteralSentence(start, end, group_id, "BUY", expected, tuple(
        (path, offset_start, proof.offset_context_span[1]) for path, _ in expected
    ))
    sentences = (execution, ma20, day)

    activation = plan.activation
    if (activation.mode != "DATE_RANGE"
            or activation.start_date < market_quantity_rules.BUY_GRID_EFFECTIVE_FROM):
        return sentences

    # The retained neighboring text identifies the missing data as grid inputs.
    # This execution policy applies even when the registry cannot supply a grid.
    start, end = _BUY_MISSING_GRID_SPAN
    workflow = "RETAINED_X02_BUY_BLOCKS_MISSING_GRID_WITHOUT_RESIZING"
    expected = (
        (f"{prefix}.side", "BUY"),
        (f"{prefix}.confirmation.kind", "OFFICIAL_DAILY_CLOSE"),
        (window, "NEXT_EXCHANGE_SESSION_ONLY"),
        ("execution_policy.same_signal", "ONE_PLANNED_QUANTITY"),
    )
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, start=start, end=end, expected=expected,
        context=None, collection_sizes=(), workflow=workflow,
    ))
    sentences = (*sentences, LiteralSentence(start, end, group_id, "BUY", expected, (),
                                            workflow=workflow))

    # The local record proves the intersection for the retained plan. Eligibility
    # still checks the grid for the actual execution day.
    grid = market_quantity_rules.official_buy_grid(plan.symbol, activation.start_date)
    if grid is None or legal_quantity_floor(
        rule.quantity, minimum=grid.minimum, increment=grid.increment
    ) != rule.quantity:
        return sentences

    start, end = _BUY_GRID_SPAN
    workflow = "RETAINED_X02_BUY_REQUIRES_VERIFIED_GRID_INTERSECTION"
    expected = (
        (f"{prefix}.side", "BUY"),
        (f"{prefix}.confirmation.kind", "OFFICIAL_DAILY_CLOSE"),
        (window, "NEXT_EXCHANGE_SESSION_ONLY"),
    )
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, start=start, end=end, expected=expected,
        context=None, collection_sizes=(), workflow=workflow,
    ))
    return (*sentences, LiteralSentence(start, end, group_id, "BUY", expected, (),
                                       workflow=workflow))
