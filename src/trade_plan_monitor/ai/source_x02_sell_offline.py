"""Offline source correspondence for the retained X02 ordinary SELL."""

import re
from dataclasses import dataclass, field
from decimal import Decimal
from hashlib import sha256
from typing import Literal

from trade_plan_monitor.ai.source_literal_sentences import LiteralSentence
from trade_plan_monitor.domain.daily_hash import daily_hash
from trade_plan_monitor.domain.plan_codec import dump_plan_json, load_plan_json
from trade_plan_monitor.domain.plan_hash import unified_plan_content_sha256
from trade_plan_monitor.domain.unified_plan_models import (
    MinuteCloseBelow,
    MinuteVolumeToMeanGte,
    UnifiedAll,
    UnifiedTradePlan,
)
from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft

_SOURCE_SHA256 = "de189ccc330601cdb9349f295497f388483dc847f6ee2ee9c18794b63ed11b28"
_SOURCE_BYTES = 2285
_SELL_SPAN = (1024, 1431)
_SELLABLE_INVENTORY_SPAN = (572, 595)
_PLAN_IDENTITY = re.compile(
    r"\AThis independent simulated monitoring plan is for "
    r"(?P<symbol>[0-9]{6}\.(?:SH|SZ|BJ)) on (?P<market>SSE|SZSE|BSE), "
)
_SELL = re.compile(
    r"(?P<declaration>There is exactly one independent ordinary (?P<side>SELL) of "
    r"(?P<quantity>[1-9][0-9]*) (?P<bucket>TACTICAL) shares, with no pressure-zone requirement\.) "
    r"(?P<price>On a completed (?P<minutes>[1-9][0-9]*)-minute bar in the current session, "
    r"close <(?P<yuan>[0-9]+(?:\.[0-9]{1,2})?)) (?P<conjunction>AND) "
    r"(?P<volume>volume >=(?P<ratio>[0-9]+(?:\.[0-9]+)?) times the mean of the previous "
    r"(?P<prior_count>[1-9][0-9]*) contiguous completed trading bars\.) "
    r"(?P<same_bar>Both predicates refer to the same completedbar\.) "
    r"(?P<window>Its execution window is (?P<execution_window>CURRENT_SESSION) and it is "
    r"(?P<occurrence>ONCE_PER_RULE); (?P<no_daily>daily confirmation is not a substitute\.))"
)


@dataclass(frozen=True, slots=True)
class X02SellOfflineSourceEvidence:
    """Matched source declarations for one rule, with no review or execution authority."""

    source_sha256: str
    candidate_content_hash: str
    schema_version: Literal[5]
    execution_version: Literal["condition-plan-v1"]
    rule_path: str
    price_path: str
    volume_path: str
    source_span: tuple[int, int]
    declaration_span: tuple[int, int]
    price_span: tuple[int, int]
    conjunction_span: tuple[int, int]
    volume_span: tuple[int, int]
    same_bar_span: tuple[int, int]
    window_span: tuple[int, int]
    unverified_source_spans: tuple[tuple[int, int], ...]
    status: Literal["PARTIAL_OFFLINE"] = field(default="PARTIAL_OFFLINE", init=False)
    authority_granted: Literal[False] = field(default=False, init=False)


def _read_x02_rule_source(
    plan: UnifiedTradePlan,
    source_bytes: bytes,
    *,
    source_sha256: str,
    side: Literal["BUY", "SELL", "RISK"],
    span: tuple[int, int],
    pattern: re.Pattern[str],
):
    """Verify the exact retained bytes and native candidate before comparing a rule."""
    if type(plan) is not UnifiedTradePlan:
        raise TypeError(f"X02 {side} analysis requires a native executable Schema5 plan")
    if (type(plan.schema_version) is not int or plan.schema_version != 5
            or plan.execution_version != "condition-plan-v1"
            or plan.execution_mode != "CONDITION_PLAN"):
        raise ValueError(f"X02 {side} analysis requires Schema5 condition-plan-v1")
    if type(source_bytes) is not bytes:
        raise TypeError(f"X02 {side} analysis requires exact UTF-8 bytes")
    if (len(source_bytes) != _SOURCE_BYTES or source_sha256 != _SOURCE_SHA256
            or sha256(source_bytes).hexdigest() != _SOURCE_SHA256):
        raise ValueError(f"X02 {side} analysis requires the retained X02 UTF-8 source and SHA-256")

    source = source_bytes.decode("utf-8")
    identity = _PLAN_IDENTITY.match(source)
    declared = pattern.fullmatch(source[slice(*span)])
    if identity is None or declared is None:
        raise ValueError(f"the retained X02 {side} declarations are invalid")

    candidate = load_plan_json(dump_plan_json(plan))
    if (candidate.symbol, candidate.market) != (identity["symbol"], identity["market"]):
        raise ValueError("candidate does not match the retained X02 source security and market")
    return candidate, source, declared


def _match_sell(candidate, declared):
    """Compare the whole retained SELL relationship and locate its native leaves."""
    sell_rules = [(index, rule) for index, rule in enumerate(candidate.ordinary_rules)
                  if rule.side == "SELL"]
    if len(sell_rules) != 1:
        raise ValueError("the retained X02 SELL requires exactly one ordinary SELL")
    index, sell = sell_rules[0]
    minutes = int(declared["minutes"])
    confirmation = sell.confirmation
    if (sell.status != "ENABLED" or sell.bucket != declared["bucket"] or sell.zone is not None
            or sell.quantity != int(declared["quantity"])
            or sell.independent_signal.mode != declared["occurrence"]
            or sell.execution_window != declared["execution_window"]
            or confirmation.kind != "COMPLETED_BAR_CLOSE"
            or confirmation.timeframe_minutes != minutes):
        raise ValueError("candidate does not match the retained X02 SELL declaration and window")

    root = sell.condition
    if not isinstance(root, UnifiedAll) or len(root.conditions) != 2:
        raise ValueError("the retained X02 SELL requires one same-bar ALL of two leaves")
    leaves = {type(leaf): (i, leaf) for i, leaf in enumerate(root.conditions)}
    if set(leaves) != {MinuteCloseBelow, MinuteVolumeToMeanGte}:
        raise ValueError("the retained X02 SELL requires current-bar price and volume leaves")
    price_index, price = leaves[MinuteCloseBelow]
    volume_index, volume = leaves[MinuteVolumeToMeanGte]
    yuan, _, cents = declared["yuan"].partition(".")
    threshold = int(yuan) * 100 + int(cents.ljust(2, "0"))
    if (price.price_fen != threshold or price.timeframe_minutes != minutes
            or volume.timeframe_minutes != minutes
            or volume.window_bars != int(declared["prior_count"])
            or volume.history_scope != "CONTIGUOUS_TRADING_BARS"
            or volume.minimum_ratio != Decimal(declared["ratio"])):
        raise ValueError("candidate differs from the X02 SELL thresholds or prior window")
    return index, price_index, volume_index


def analyze_x02_sell_source_offline(
    plan: UnifiedTradePlan, source_bytes: bytes, *, source_sha256: str,
) -> X02SellOfflineSourceEvidence:
    """Compare X02-SS01 through X02-SS04 with the submitted native Schema5 SELL."""
    candidate, source, declared = _read_x02_rule_source(
        plan, source_bytes, source_sha256=source_sha256,
        side="SELL", span=_SELL_SPAN, pattern=_SELL,
    )
    index, price_index, volume_index = _match_sell(candidate, declared)
    start, end = _SELL_SPAN

    def span(name):
        left, right = declared.span(name)
        return start + left, start + right

    rule_path = f"ordinary_rules[{index}]"
    leaves_path = f"{rule_path}.condition.conditions"
    return X02SellOfflineSourceEvidence(
        source_sha256=_SOURCE_SHA256,
        candidate_content_hash=unified_plan_content_sha256(candidate),
        schema_version=candidate.schema_version,
        execution_version=candidate.execution_version,
        rule_path=rule_path,
        price_path=f"{leaves_path}[{price_index}]",
        volume_path=f"{leaves_path}[{volume_index}]",
        source_span=_SELL_SPAN,
        declaration_span=span("declaration"),
        price_span=span("price"),
        conjunction_span=span("conjunction"),
        volume_span=span("volume"),
        same_bar_span=span("same_bar"),
        window_span=span("window"),
        unverified_source_spans=((0, start), (end, len(source))),
    )


def x02_sell_sentence(draft, source, source_hash) -> tuple[LiteralSentence, ...]:
    """Derive source ownership and the inventory requirement for the exact retained SELL."""
    if type(draft) is not UnifiedPlanDraft or source_hash != _SOURCE_SHA256:
        return ()
    executable = draft.to_executable()
    if executable is None:
        return ()
    try:
        candidate, _, declared = _read_x02_rule_source(
            executable, source.encode("utf-8"), source_sha256=source_hash,
            side="SELL", span=_SELL_SPAN, pattern=_SELL,
        )
        index, price_index, volume_index = _match_sell(candidate, declared)
    except (TypeError, ValueError):
        return ()

    # A rule-specific date range introduces an additional gate absent from this SELL.
    rule = candidate.ordinary_rules[index]
    if rule.validity.mode != "PLAN_ACTIVE":
        return ()

    prefix = f"ordinary_rules[{index}]"
    root = f"{prefix}.condition"
    price_path = f"{root}.conditions[{price_index}]"
    volume_path = f"{root}.conditions[{volume_index}]"
    price, volume = (rule.condition.conditions[i] for i in (price_index, volume_index))
    confirmation_kind = f"{prefix}.confirmation.kind"
    minutes = int(declared["minutes"])
    fields = (
        (f"{prefix}.side", declared["side"], "side"),
        (f"{prefix}.quantity", int(declared["quantity"]), "quantity"),
        (f"{prefix}.bucket", declared["bucket"], "bucket"),
        (confirmation_kind, "COMPLETED_BAR_CLOSE", "minutes"),
        (f"{prefix}.confirmation.timeframe_minutes", minutes, "minutes"),
        (f"{price_path}.timeframe_minutes", minutes, "minutes"),
        (f"{volume_path}.timeframe_minutes", minutes, "minutes"),
        (f"{root}.type", "ALL", "conjunction"),
        (f"{price_path}.type", "MINUTE_CLOSE_BELOW", "yuan"),
        (f"{price_path}.price_fen", price.price_fen, "yuan"),
        (f"{volume_path}.type", "MINUTE_VOLUME_TO_MEAN_GTE", "volume"),
        (f"{volume_path}.window_bars", int(declared["prior_count"]), "prior_count"),
        # The native comparison already verified exact decimal equality to the source.
        (f"{volume_path}.minimum_ratio", str(volume.minimum_ratio), "ratio"),
        (f"{volume_path}.history_scope", "CONTIGUOUS_TRADING_BARS", "volume"),
        (f"{prefix}.execution_window", declared["execution_window"], "execution_window"),
        (f"{prefix}.independent_signal.mode", declared["occurrence"], "occurrence"),
    )
    start, end = _SELL_SPAN

    def atom(path, capture):
        left, right = declared.span(capture)
        return path, start + left, start + right

    expected = (*((path, value) for path, value, _ in fields), (f"{prefix}.zone", None))
    atoms = (*(atom(path, capture) for path, _, capture in fields),
             atom(root, "conjunction"), atom(confirmation_kind, "no_daily"))
    collection_sizes = ((f"{root}.conditions", 2),)
    workflow = "RETAINED_X02_ORDINARY_SELL"
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, start=start, end=end, expected=expected, context=None,
        collection_sizes=collection_sizes, workflow=workflow,
    ))
    sell_sentence = LiteralSentence(start, end, group_id, "SELL", expected, atoms,
                                    collection_sizes=collection_sizes, workflow=workflow)

    # The execution check gets actual sellability from the ledger at runtime.
    start, end = _SELLABLE_INVENTORY_SPAN
    workflow = "RETAINED_X02_ORDINARY_SELL_REQUIRES_SELLABLE_INVENTORY"
    expected = ((f"{prefix}.side", declared["side"]), (f"{prefix}.bucket", declared["bucket"]))
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, start=start, end=end, expected=expected, context=None,
        collection_sizes=(), workflow=workflow,
    ))
    return sell_sentence, LiteralSentence(start, end, group_id, "SELL", expected, (),
                                          workflow=workflow)
