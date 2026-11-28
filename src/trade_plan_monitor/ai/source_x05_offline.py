"""Isolated checks of the exact retained X05 source and native candidate."""

from dataclasses import dataclass, field, replace
from datetime import date, datetime, time
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from threading import Lock
from typing import Literal, Self
from zoneinfo import ZoneInfo

from trade_plan_monitor.ai.loop_plan_extraction import OpeningAccountFacts
from trade_plan_monitor.decision.confirmation_selection import select_confirmation
from trade_plan_monitor.decision.daily_lifecycle import next_session
from trade_plan_monitor.decision.market_exception_policy import (
    ExceptionEligibility,
    select_exception,
)
from trade_plan_monitor.decision.market_regime import Truth, all_truth, predicate
from trade_plan_monitor.decision.relative_strength import (
    evaluate_relative_strength,
    strength_from_predicates,
)
from trade_plan_monitor.decision.unified_conditions import evaluate_unified_condition
from trade_plan_monitor.domain import market_quantity_rules
from trade_plan_monitor.domain.daily_plan_models import DailyRangeActivation
from trade_plan_monitor.domain.market_linkage_models import legal_quantity_floor
from trade_plan_monitor.domain.p2_policy_models import MAX_SAFE
from trade_plan_monitor.domain.plan_hash import schema12_plan_content_sha256
from trade_plan_monitor.domain.plan_models import activation_is_eligible_on
from trade_plan_monitor.domain.unified_plan_models import UnifiedPriceCompare, condition_leaves
from trade_plan_monitor.domain.x05_single_floor_plan import Schema12OfflinePlan
from trade_plan_monitor.market_data.daily_data import CertifiedDailyBar, DailySeries
from trade_plan_monitor.market_data.daily_indicators import PARAMETERS
from trade_plan_monitor.market_data.models import TradingDay
from trade_plan_monitor.market_index.formulas import calculate_linked_index_facts
from trade_plan_monitor.market_index.identity import resolve_board_reference
from trade_plan_monitor.market_index.models import (
    LinkedIndexFacts,
    MarketIndexBar,
    MarketIndexInterval,
)
from trade_plan_monitor.state.daily_state_models import DailySignalState

_SOURCE_SHA256 = "042a9306390fe19da801115f26e14ebf951c94dae77bc9fb2b84cba7e6b9cb29"
_ASSET_SPAN = (13, 30)
_ACTIVATION_SPAN = (31, 70)
_ACTIVATION_DATE_SPAN = (31, 55)
_ACTIVATION_DATES = (date(2026, 11, 2), date(2026, 12, 31))
_DAILY_SOURCE_SPAN = (85, 114)
_FORMULA_VERSION_SPAN = (115, 126)
_MA20_SETTING_SPAN = (127, 135)
_MA60_SETTING_SPAN = (136, 144)
_RSI14_SETTING_SPAN = (145, 154)
_MACD_SETTING_SPAN = (155, 166)
_SESSION_ALIASES_SPAN = (167, 179)
_BUY_GRID_SPAN = (183, 218)
_SETTLEMENT_SPAN = (219, 226)
_SELLABLE_INVENTORY_SPAN = (226, 231)
_PRICE_TICK_SPAN = (232, 240)
_SPECIAL_STATE_SPAN = (241, 251)
_ACCOUNT_EXCLUSION_SPAN = (253, 277)
_ORDINARY_CONFLICT_SPAN = (277, 290)
_RISK_PRIORITY_SPAN = (291, 301)
_PENDING_INVALIDATION_SPAN = (302, 316)
_POSITION_CAP_SPAN = (318, 329)
_WHOLE_CAPACITY_SPAN = (781, 801)
_SIGNAL_QUANTITY_FREEZE_SPAN = (802, 808)
_NEXT_EXCHANGE_SESSION_SPAN = (809, 820)
_SOURCE_OPPORTUNITY_SPAN = (821, 838)
_POSITION_LIMIT = 3000
_BOARD_CLAUSE_SPAN = (331, 413)
_BOARD_IDENTITY_SPAN = (331, 402)
_SESSION_ALIGNMENT_SPAN = (403, 413)
_MA20_5_SPAN = (441, 457)
_LOW20_SPAN = (458, 477)
_BROKEN_SPAN = (478, 494)
_WEAK_SPAN = (495, 520)
_NORMAL_SPAN = (521, 535)
_MARKET_INPUT_PAUSE_SPAN = (536, 550)
_RELATIVE_STRENGTH_SPAN = (560, 611)
_RELATIVE_STRENGTH_WINDOWS = ((5, 5), (20, 20))
_ORDINARY_STRENGTH_SPAN = (612, 628)
_S0_SPAN = (860, 883)
_S0_ZONE_SPAN = (840, 859)
_TACTICAL_SCOPE_SPAN = (884, 897)
_NO_ORDINARY_SELL_SPAN = (898, 905)
_NO_RISK_EXIT_SPAN = (906, 911)
_NO_ALERTS_SPAN = (912, 917)
_S1_SPAN = (644, 720)
_S1_RSI14_PERIOD = 14
_S2_SPAN = (721, 743)
_S2_CLOSE_MA20_OFFSETS = ((0, 0), (1, 1))
_ORDINARY_ROUTES_SPAN = (745, 780)
_WEAK_MINIMUM_EXCEPTION_SPAN = (919, 926)
_BROKEN_STRONG_EXCEPTION_SPAN = (927, 937)
_EXCEPTIONS_DISABLED_SPAN = (937, 946)
_EXCEPTION_NO_BYPASS_SPAN = (947, 961)
_S0_ZONE = {"low_fen": 980, "high_fen": 1020, "include_low": True, "include_high": True}
_S0_MA20_REFERENCE = {
    "mode": "DYNAMIC", "indicator": "MA20", "formula_version": "daily-ta-v2",
    "parameters": {"period": 20}, "offset": 0,
}
_SIZING_SPANS = ((972, 1009), (1010, 1021), (1025, 1073), (1089, 1118))
_SIZING_SUPPORT = (_POSITION_CAP_SPAN, _ORDINARY_ROUTES_SPAN, _WHOLE_CAPACITY_SPAN)
_PREVIEW_SPANS = ((1163, 1180), (1139, 1162), (1181, 1197), (1212, 1229), (1241, 1257))
_FEE_SPANS = ((1279, 1394), (1396, 1520))
_FEE_SCHEDULE = {
    "schedule_id": "CORPUS_FEE",
    "version": "v1",
    "currency": "CNY",
    "symbols": ["600000.SH"],
    "effective_from": "2026-11-02",
    "effective_through": "2026-12-31",
    "provenance": {
        "source": "corpus-fees", "excerpt": "synthetic", "as_of": "2026-11-01",
        "classification": "ESTIMATE",
    },
    "commission_rate": "0.0003",
    "minimum_commission_fen": 500,
    "buy_slippage_fen": 1,
    "sell_slippage_fen": 1,
}
_FEE_COMPONENTS = {
    "STAMP": {"id": "STAMP", "side": "SELL", "kind": "TAX", "rate": "0.0005", "included_in": None},
    "TRANSFER": {
        "id": "TRANSFER", "side": "BOTH", "kind": "TRANSFER", "rate": "0.00001",
        "included_in": None,
    },
}
_TIERS = (
    (Decimal("0"), Decimal("0.03"), Decimal("1")),
    (Decimal("0.03"), Decimal("0.06"), Decimal("0.5")),
    (Decimal("0.06"), None, Decimal("0.25")),
)


@dataclass(frozen=True, slots=True)
class X05OfflineSourceAnalysis:
    """One matched relation, tied to the exact source and candidate content."""

    source_sha256: str
    candidate_content_hash: str
    relation_id: str
    spans: tuple[tuple[int, int], ...]
    supporting_spans: tuple[tuple[int, int], ...] = ()
    status: Literal["PARTIAL_OFFLINE"] = field(default="PARTIAL_OFFLINE", init=False)
    authority_granted: Literal[False] = field(default=False, init=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineActivationAnalysis(X05OfflineSourceAnalysis):
    date_range: DailyRangeActivation

    def meets_prerequisites_on(self, market_date: date, *, explicitly_enabled: bool) -> bool:
        """Check both prerequisites for an offline example with supplied enablement."""
        return explicitly_enabled is True and activation_is_eligible_on(
            self.date_range, market_date,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineDailySourceAnalysis(X05OfflineSourceAnalysis):
    official_completed_daily: Literal[True]
    price_basis: Literal["QFQ"]
    source_requirement: Literal["ONE_VERIFIED_PROVIDER"]
    comparability_requirement: Literal["CURRENT_QUOTE_BASIS"]


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineFormulaVersionAnalysis(X05OfflineSourceAnalysis):
    indicator_formula_version: Literal["daily-ta-v2"]


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineMA20SettingAnalysis(X05OfflineSourceAnalysis):
    period: int


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineSessionAlignment(X05OfflineSourceAnalysis):
    decision_session: date
    outcome: Literal["SATISFIED", "MISSING_INPUT"]


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineBrokenAnalysis(X05OfflineSourceAnalysis):
    decision_session: date
    below_low20: Truth
    below_ma60: Truth
    outcome: Truth


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineWeakAnalysis(X05OfflineSourceAnalysis):
    decision_session: date
    not_broken: Truth
    below_ma20: Truth
    falling_ma20: Truth
    outcome: Truth


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineNormalAnalysis(X05OfflineSourceAnalysis):
    decision_session: date
    not_broken: Truth
    not_weak: Truth
    outcome: Truth


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineMarketInputPause(X05OfflineSourceAnalysis):
    decision_session: date
    outcome: Literal["MISSING_INPUT", "NOT_TRIGGERED"]
    buy_blocker: Literal["MARKET_INPUT_UNKNOWN"] | None


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineRelativeStrength(X05OfflineSourceAnalysis):
    decision_session: date
    endpoint_dates: tuple[date, ...]
    outperform5: Truth
    outperform20: Truth
    above_ma20: Truth
    outcome: Truth


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineOrdinaryStrengthIndependence(X05OfflineSourceAnalysis):
    decision_session: date
    regime: Literal["NORMAL_TRANSITION", "WEAK"]
    strength_outcome: Truth
    confirmation_group: Literal["S0", "S1"]


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineS0Analysis(X05OfflineSourceAnalysis):
    decision_session: date
    close_fen: Decimal | None
    ma20_fen: Fraction | None
    price_outcome: Truth
    ma20_outcome: Truth
    outcome: Truth


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineS1Analysis(X05OfflineSourceAnalysis):
    decision_session: date
    s0_outcome: Truth
    previous_close_in_range: Truth
    nondecreasing_close: Truth
    volume_outcome: Truth
    rsi_outcome: Truth
    no_higher_priority_risk: Truth
    outcome: Truth


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineS2Analysis(X05OfflineSourceAnalysis):
    decision_session: date
    s1_outcome: Truth
    current_ma20_fen: Fraction | None
    previous_ma20_fen: Fraction | None
    current_outcome: Truth
    previous_outcome: Truth
    outcome: Truth


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineWeakMinimumAnalysis(X05OfflineSourceAnalysis):
    permission: Literal["DISABLED"]
    s1_outcome: Truth
    selection: ExceptionEligibility


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineBrokenStrongAnalysis(X05OfflineSourceAnalysis):
    permission: Literal["DISABLED"]
    decision_session: date
    strength_outcome: Truth
    s2_outcome: Truth
    selection: ExceptionEligibility
    regime: Literal["BROKEN"] = field(default="BROKEN", init=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineBuyGridAnalysis(X05OfflineSourceAnalysis):
    buy_session: date
    quantity: int
    market_rules: market_quantity_rules.MarketQuantityRules | None
    outcome: Truth


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineWholeCapacityAnalysis(X05OfflineSourceAnalysis):
    buy_session: date
    planned_quantity: int
    position_limit: int
    remaining_capacity: int | None
    outcome: Truth
    blocker: Literal["POSITION_UNKNOWN", "MAX_QUANTITY_CAPACITY"] | None


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineSignalQuantityFreeze(X05OfflineSourceAnalysis):
    signal_id: str
    planned_quantity: int
    recalculated_quantity: int | None = None

    def check_refresh(
        self, *, signal_id: str, recalculated_quantity: int, reported_planned_quantity: int,
    ) -> Self:
        """Check a reported refresh against the original offline confirmation."""
        if signal_id != self.signal_id:
            raise ValueError("refresh must refer to the same X05 signal")
        if (type(reported_planned_quantity) is not int
                or reported_planned_quantity != self.planned_quantity):
            raise ValueError("refresh cannot change the X05 frozen planned quantity")
        if type(recalculated_quantity) is not int or recalculated_quantity <= 0:
            raise ValueError("refresh calculation must supply a positive whole-share quantity")
        return replace(self, recalculated_quantity=recalculated_quantity)


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineNextSessionValidity(X05OfflineSourceAnalysis):
    signal_id: str
    planned_quantity: int
    confirmed_session: date
    valid_session: date | None

    def outcome_on(self, evaluation_session: date) -> Truth:
        """Check the date against the single certified eligible exchange session."""
        if type(evaluation_session) is not date:
            raise TypeError("X05 window analysis needs an evaluation date")
        if self.valid_session is None:
            return "MISSING_INPUT"
        return "SATISFIED" if evaluation_session == self.valid_session else "UNSATISFIED"


@dataclass(frozen=True, slots=True, kw_only=True)
class X05OfflineSourceOpportunityUse(X05OfflineSourceAnalysis):
    rule_id: str
    signal_id: str
    planned_quantity: int
    triggered: bool


class X05OfflineSourceOpportunityReplay:
    """Track one bound BUY opportunity in a single isolated replay."""

    def __init__(
        self, plan: Schema12OfflinePlan, source_bytes: bytes, *, opportunity_span: tuple[int, int],
    ) -> None:
        if (opportunity_span != _SOURCE_OPPORTUNITY_SPAN
                or any(type(bound) is not int for bound in opportunity_span)):
            raise ValueError("source analysis needs the retained X05 source opportunity span")
        self._content_hash = _retained_x05_candidate_hash(plan, source_bytes)
        rule, = plan.ordinary_rules
        if (rule.side, rule.independent_signal.mode) != ("BUY", "ONCE_PER_RULE"):
            raise ValueError("candidate does not match the retained X05 source opportunity policy")
        self._rule_id = rule.rule_id
        self._first_use: X05OfflineSourceOpportunityUse | None = None
        self._lock = Lock()

    def evaluate(self, signal: X05OfflineSignalQuantityFreeze) -> X05OfflineSourceOpportunityUse:
        """Record the first eligible frozen signal and reuse its evidence on later evaluations."""
        if (type(signal) is not X05OfflineSignalQuantityFreeze
                or signal.source_sha256 != _SOURCE_SHA256
                or signal.candidate_content_hash != self._content_hash
                or signal.relation_id != "X05-R-WHOLE-FROZEN-ONCE"
                or signal.spans != (_SIGNAL_QUANTITY_FREEZE_SPAN,)):
            raise ValueError("source analysis needs the retained X05 frozen signal")
        with self._lock:
            if self._first_use is not None:
                return replace(self._first_use, triggered=False)
            self._first_use = X05OfflineSourceOpportunityUse(
                signal.source_sha256, self._content_hash, signal.relation_id,
                (_SOURCE_OPPORTUNITY_SPAN,), signal.spans,
                rule_id=self._rule_id, signal_id=signal.signal_id,
                planned_quantity=signal.planned_quantity, triggered=True,
            )
            return self._first_use


def _retained_x05_candidate_hash(plan: Schema12OfflinePlan, source_bytes: bytes) -> str:
    if type(source_bytes) is not bytes:
        raise TypeError("X05 source analysis needs exact UTF-8 bytes")
    if sha256(source_bytes).hexdigest() != _SOURCE_SHA256:
        raise ValueError("source analysis needs the retained X05 source bytes")
    content_hash = schema12_plan_content_sha256(plan)
    if (plan.symbol, plan.market) != ("600000.SH", "SSE"):
        raise ValueError("candidate does not match the retained X05 security and market")
    return content_hash


def analyze_x05_asset_source_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    asset_span: tuple[int, int],
) -> X05OfflineSourceAnalysis:
    """Bind the exact source declaration of the security and market."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if asset_span != _ASSET_SPAN or any(type(bound) is not int for bound in asset_span):
        raise ValueError("source analysis needs the retained X05 asset span")
    return X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-ASSET", (_ASSET_SPAN,),
    )


def analyze_x05_activation_source_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    activation_span: tuple[int, int],
) -> X05OfflineActivationAnalysis:
    """Bind the retained plan-level date window and separate explicit enablement."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if activation_span != _ACTIVATION_SPAN or any(type(v) is not int for v in activation_span):
        raise ValueError("source analysis needs the retained X05 activation span")
    date_range = plan.activation
    if (not isinstance(date_range, DailyRangeActivation)
            or (date_range.start_date, date_range.end_date) != _ACTIVATION_DATES):
        raise ValueError("candidate does not match the retained X05 activation dates")
    return X05OfflineActivationAnalysis(
        _SOURCE_SHA256, content_hash, "X05-REL-DATE-AND-HUMAN", (_ACTIVATION_SPAN,),
        date_range=date_range,
    )


def analyze_x05_plan_active_validity_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    activation_date_span: tuple[int, int],
    window_span: tuple[int, int],
    user_confirmed: Literal[True],
) -> X05OfflineSourceAnalysis:
    """Check the user-confirmed scope against the plan date and signal window evidence."""
    if user_confirmed is not True:
        raise ValueError("source analysis requires the confirmed X05 rule validity interpretation")
    if ((activation_date_span, window_span) != (_ACTIVATION_DATE_SPAN, _NEXT_EXCHANGE_SESSION_SPAN)
            or any(type(bound) is not int
                   for span in (activation_date_span, window_span) for bound in span)):
        raise ValueError("source analysis needs the retained X05 rule validity spans")
    activation = analyze_x05_activation_source_offline(
        plan, source_bytes, activation_span=_ACTIVATION_SPAN,
    )
    rule, = plan.ordinary_rules
    if (rule.side, rule.validity.mode, rule.execution_window) != (
        "BUY", "PLAN_ACTIVE", "NEXT_EXCHANGE_SESSION_ONLY",
    ):
        raise ValueError("candidate does not match the retained X05 PLAN_ACTIVE BUY")
    return X05OfflineSourceAnalysis(
        activation.source_sha256, activation.candidate_content_hash, activation.relation_id,
        (_ACTIVATION_DATE_SPAN, _NEXT_EXCHANGE_SESSION_SPAN),
    )


def analyze_x05_daily_source_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    daily_span: tuple[int, int],
    official_completed_daily: Literal[True],
) -> X05OfflineDailySourceAnalysis:
    """Bind the monitoring declaration for complete official QFQ data."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if daily_span != _DAILY_SOURCE_SPAN or any(type(bound) is not int for bound in daily_span):
        raise ValueError("source analysis needs the retained X05 daily source span")
    if official_completed_daily is not True:
        raise ValueError("the retained X05 source requires complete official daily bars")
    monitoring = plan.monitoring
    return X05OfflineDailySourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-DATA-COMPLETE", (_DAILY_SOURCE_SPAN,),
        official_completed_daily=official_completed_daily, price_basis=monitoring.price_basis,
        source_requirement=monitoring.source_requirement,
        comparability_requirement=monitoring.comparability_requirement,
    )


def analyze_x05_formula_version_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    formula_span: tuple[int, int],
) -> X05OfflineFormulaVersionAnalysis:
    """Bind the standalone formula version declaration to the monitoring setting."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if (formula_span != _FORMULA_VERSION_SPAN
            or any(type(bound) is not int for bound in formula_span)):
        raise ValueError("source analysis needs the retained X05 formula version span")
    return X05OfflineFormulaVersionAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-SETTING-FORMULA", (_FORMULA_VERSION_SPAN,),
        indicator_formula_version=plan.monitoring.indicator_formula_version,
    )


def analyze_x05_ma20_setting_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    ma20_span: tuple[int, int],
) -> X05OfflineMA20SettingAnalysis:
    """Bind the period declaration to the existing S0 dynamic MA20 reference."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if ma20_span != _MA20_SETTING_SPAN or any(type(bound) is not int for bound in ma20_span):
        raise ValueError("source analysis needs the retained X05 MA20 setting span")
    rule, = plan.ordinary_rules
    comparisons = tuple(
        leaf for leaf in condition_leaves(rule.condition) if isinstance(leaf, UnifiedPriceCompare)
    )
    if len(comparisons) != 1:
        raise ValueError("source analysis needs the retained X05 S0 MA20 reference")
    reference = comparisons[0].reference
    if (reference.mode != "DYNAMIC"
            or reference.indicator != "MA20"
            or reference.formula_version != plan.monitoring.indicator_formula_version
            or reference.parameters != _S0_MA20_REFERENCE["parameters"]
            or reference.parameters != PARAMETERS["MA20"]):
        raise ValueError("candidate or registry does not match the retained X05 S0 MA20 period")
    return X05OfflineMA20SettingAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-SETTING-MA20", (_MA20_SETTING_SPAN,),
        (_FORMULA_VERSION_SPAN, _S0_SPAN), period=reference.parameters["period"],
    )


def analyze_x05_ma60_setting_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    ma60_span: tuple[int, int],
) -> X05OfflineSourceAnalysis:
    """Bind the standalone MA60 period to the candidate's daily-ta-v2 registry."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if ma60_span != _MA60_SETTING_SPAN or any(type(bound) is not int for bound in ma60_span):
        raise ValueError("source analysis needs the retained X05 MA60 setting span")
    if PARAMETERS.get("MA60") != {"period": 60}:
        raise ValueError("registry does not match the retained X05 MA60 period")
    return X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-SETTING-MA60", (_MA60_SETTING_SPAN,),
        (_FORMULA_VERSION_SPAN, _BROKEN_SPAN),
    )


def analyze_x05_rsi14_setting_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    rsi14_span: tuple[int, int],
) -> X05OfflineSourceAnalysis:
    """Bind the registered daily-ta-v2 RSI14 period to the one used by S1."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if rsi14_span != _RSI14_SETTING_SPAN or any(type(bound) is not int for bound in rsi14_span):
        raise ValueError("source analysis needs the retained X05 RSI14 setting span")
    if PARAMETERS.get("RSI14") != {"period": _S1_RSI14_PERIOD}:
        raise ValueError("registry does not match the retained X05 S1 RSI14 period")
    return X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-SETTING-RSI14", (_RSI14_SETTING_SPAN,),
        (_FORMULA_VERSION_SPAN, _S1_SPAN),
    )


def analyze_x05_macd_setting_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    macd_span: tuple[int, int],
) -> X05OfflineSourceAnalysis:
    """Bind the MACD observation minimum as a monitoring setting."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if macd_span != _MACD_SETTING_SPAN or any(type(bound) is not int for bound in macd_span):
        raise ValueError("source analysis needs the retained X05 MACD setting span")
    if plan.monitoring.macd_min_observations != 500:
        raise ValueError("candidate does not match the retained X05 MACD observation minimum")
    return X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-SETTING-MACD", (_MACD_SETTING_SPAN,),
    )


def analyze_x05_board_source_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    board_span: tuple[int, int],
) -> X05OfflineSourceAnalysis:
    """Bind the broad-index identity within the retained AUTO_BOARD clause."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if board_span != _BOARD_CLAUSE_SPAN or any(type(v) is not int for v in board_span):
        raise ValueError("source analysis needs the retained X05 board span")
    binding = plan.reference_market
    declared = (binding.selection, binding.mapping_version, binding.index_code)
    if (declared != ("AUTO_BOARD", "board-index-map-v1", "000001.SH")
            or binding != resolve_board_reference(plan.symbol).binding):
        raise ValueError("candidate does not match the retained X05 board mapping")
    return X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-BOARD-INDEX", (_BOARD_IDENTITY_SPAN,),
    )


def analyze_x05_session_alignment_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    alignment_span: tuple[int, int],
    decision_session: date,
    session_dates: tuple[date, ...],
    evidence_cutoff: datetime,
    stock_bar: CertifiedDailyBar | None,
    index_bar: MarketIndexBar | None,
) -> X05OfflineSessionAlignment:
    """Check the exact decision session using the caller's certified calendar."""
    board = analyze_x05_board_source_offline(plan, source_bytes, board_span=_BOARD_CLAUSE_SPAN)
    if (alignment_span != _SESSION_ALIGNMENT_SPAN
            or any(type(bound) is not int for bound in alignment_span)):
        raise ValueError("source analysis needs the retained X05 alignment span")

    if stock_bar is not None:
        if type(stock_bar) is not CertifiedDailyBar:
            raise TypeError("X05 alignment needs a certified stock daily bar")
        stock_bar = CertifiedDailyBar.model_validate(stock_bar.model_dump())
        if stock_bar.symbol != plan.symbol:
            raise ValueError("certified stock bar does not match the retained X05 security")
    if index_bar is not None:
        if type(index_bar) is not MarketIndexBar:
            raise TypeError("X05 alignment needs a validated index bar")
        if index_bar.index_code != plan.reference_market.index_code:
            raise ValueError("index bar does not match the retained X05 board mapping")
    if ((stock_bar is not None and stock_bar.trade_date != decision_session)
            or (index_bar is not None and index_bar.bar_at.date() != decision_session)):
        raise ValueError("X05 observation does not match the decision session")

    outcome: Literal["SATISFIED", "MISSING_INPUT"] = "MISSING_INPUT"
    if (decision_session in session_dates and stock_bar is not None and index_bar is not None
            and stock_bar.received_at <= evidence_cutoff
            and stock_bar.adjustment_as_of <= evidence_cutoff.date()
            and index_bar.interval is MarketIndexInterval.OFFICIAL_DAILY):
        facts = calculate_linked_index_facts(
            reference_market=plan.reference_market, bars=(index_bar,), session_dates=session_dates,
            decision_session=decision_session, evidence_cutoff=evidence_cutoff,
        )
        if facts.close is not None:
            outcome = "SATISFIED"
    return X05OfflineSessionAlignment(
        board.source_sha256, board.candidate_content_hash, board.relation_id,
        (_SESSION_ALIGNMENT_SPAN,), decision_session=decision_session, outcome=outcome,
    )


def analyze_x05_broken_source_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    broken_span: tuple[int, int],
    operator: Literal["ALL"],
    decision_session: date,
    session_dates: tuple[date, ...],
    evidence_cutoff: datetime,
    stock_bar: CertifiedDailyBar | None,
    index_bars: tuple[MarketIndexBar, ...],
) -> X05OfflineBrokenAnalysis:
    """Check the two strict BROKEN comparisons on an aligned official window."""
    if broken_span != _BROKEN_SPAN or any(type(bound) is not int for bound in broken_span):
        raise ValueError("source analysis needs the retained X05 broken span")
    if operator != "ALL":
        raise ValueError("source analysis needs the retained X05 broken conjunction")

    broken, _ = _evaluate_x05_broken_on_aligned_daily(
        plan, source_bytes, decision_session=decision_session, session_dates=session_dates,
        evidence_cutoff=evidence_cutoff, stock_bar=stock_bar, index_bars=index_bars,
    )
    return broken


def _all_observed(*comparisons: Truth) -> Truth:
    # Offline evidence requires all operands even if one comparison is false.
    return "MISSING_INPUT" if "MISSING_INPUT" in comparisons else all_truth(*comparisons)


def _negate_observed(value: Truth) -> Truth:
    if value == "MISSING_INPUT":
        return value
    return "SATISFIED" if value == "UNSATISFIED" else "UNSATISFIED"


def _evaluate_x05_broken_on_aligned_daily(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    decision_session: date,
    session_dates: tuple[date, ...],
    evidence_cutoff: datetime,
    stock_bar: CertifiedDailyBar | None,
    index_bars: tuple[MarketIndexBar, ...],
) -> tuple[X05OfflineBrokenAnalysis, LinkedIndexFacts | None]:
    current = tuple(bar for bar in index_bars if bar.bar_at.date() == decision_session)
    if len(current) > 1:
        raise ValueError("DUPLICATE_IDENTITY")
    alignment = analyze_x05_session_alignment_offline(
        plan, source_bytes, alignment_span=_SESSION_ALIGNMENT_SPAN,
        decision_session=decision_session, session_dates=session_dates,
        evidence_cutoff=evidence_cutoff, stock_bar=stock_bar, index_bar=next(iter(current), None),
    )
    facts = None
    below_low20: Truth = "MISSING_INPUT"
    below_ma60: Truth = "MISSING_INPUT"
    if alignment.outcome == "SATISFIED":
        facts = calculate_linked_index_facts(
            reference_market=plan.reference_market, bars=index_bars, session_dates=session_dates,
            decision_session=decision_session, evidence_cutoff=evidence_cutoff,
        )
        below_low20 = predicate(facts.close, facts.low20)
        below_ma60 = predicate(facts.close, facts.ma60)
    broken = X05OfflineBrokenAnalysis(
        alignment.source_sha256, alignment.candidate_content_hash, "X05-R-BROKEN-LEAVES",
        (_BROKEN_SPAN,), decision_session=decision_session,
        below_low20=below_low20, below_ma60=below_ma60,
        outcome=_all_observed(below_low20, below_ma60),
    )
    return broken, facts


def analyze_x05_index_lookbacks_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    low20_span: tuple[int, int],
    ma20_5_span: tuple[int, int],
    decision_session: date,
    session_dates: tuple[date, ...],
    evidence_cutoff: datetime,
    stock_bar: CertifiedDailyBar | None,
    index_bars: tuple[MarketIndexBar, ...],
) -> tuple[X05OfflineSourceAnalysis, LinkedIndexFacts | None]:
    """Bind the two retained lookback declarations to aligned index facts."""
    if ((low20_span, ma20_5_span) != (_LOW20_SPAN, _MA20_5_SPAN)
            or any(type(bound) is not int for span in (low20_span, ma20_5_span) for bound in span)):
        raise ValueError("source analysis needs the retained X05 index lookback spans")
    aligned, facts = _evaluate_x05_broken_on_aligned_daily(
        plan, source_bytes, decision_session=decision_session, session_dates=session_dates,
        evidence_cutoff=evidence_cutoff, stock_bar=stock_bar, index_bars=index_bars,
    )
    proof = X05OfflineSourceAnalysis(
        aligned.source_sha256, aligned.candidate_content_hash, "X05-LINK-OFFSETS",
        (_LOW20_SPAN,), (_MA20_5_SPAN,),
    )
    return proof, facts


def analyze_x05_weak_source_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    weak_span: tuple[int, int],
    operator: Literal["ALL"],
    decision_session: date,
    session_dates: tuple[date, ...],
    evidence_cutoff: datetime,
    stock_bar: CertifiedDailyBar | None,
    index_bars: tuple[MarketIndexBar, ...],
) -> X05OfflineWeakAnalysis:
    """Check the explicit negation of BROKEN and the two strict MA20 comparisons."""
    if weak_span != _WEAK_SPAN or any(type(bound) is not int for bound in weak_span):
        raise ValueError("source analysis needs the retained X05 weak span")
    if operator != "ALL":
        raise ValueError("source analysis needs the retained X05 weak conjunction")

    broken, facts = _evaluate_x05_broken_on_aligned_daily(
        plan, source_bytes, decision_session=decision_session, session_dates=session_dates,
        evidence_cutoff=evidence_cutoff, stock_bar=stock_bar, index_bars=index_bars,
    )
    not_broken = _negate_observed(broken.outcome)
    below_ma20: Truth = "MISSING_INPUT"
    falling_ma20: Truth = "MISSING_INPUT"
    if facts is not None:
        below_ma20 = predicate(facts.close, facts.ma20)
        falling_ma20 = predicate(facts.ma20, facts.ma20_5)
    return X05OfflineWeakAnalysis(
        broken.source_sha256, broken.candidate_content_hash, "X05-R-WEAK-LEAVES", (_WEAK_SPAN,),
        decision_session=broken.decision_session, not_broken=not_broken,
        below_ma20=below_ma20, falling_ma20=falling_ma20,
        outcome=_all_observed(not_broken, below_ma20, falling_ma20),
    )


def analyze_x05_normal_source_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    normal_span: tuple[int, int],
    operator: Literal["ALL"],
    decision_session: date,
    session_dates: tuple[date, ...],
    evidence_cutoff: datetime,
    stock_bar: CertifiedDailyBar | None,
    index_bars: tuple[MarketIndexBar, ...],
) -> X05OfflineNormalAnalysis:
    """Require both higher states to be false on the same aligned daily snapshot."""
    if normal_span != _NORMAL_SPAN or any(type(bound) is not int for bound in normal_span):
        raise ValueError("source analysis needs the retained X05 normal span")
    if operator != "ALL":
        raise ValueError("source analysis needs the retained X05 normal conjunction")

    weak = analyze_x05_weak_source_offline(
        plan, source_bytes, weak_span=_WEAK_SPAN, operator="ALL",
        decision_session=decision_session, session_dates=session_dates,
        evidence_cutoff=evidence_cutoff, stock_bar=stock_bar, index_bars=index_bars,
    )
    not_weak = _negate_observed(weak.outcome)
    return X05OfflineNormalAnalysis(
        weak.source_sha256, weak.candidate_content_hash,
        "X05-R-NORMAL-NOT-UNKNOWN", (_NORMAL_SPAN,),
        decision_session=weak.decision_session, not_broken=weak.not_broken, not_weak=not_weak,
        outcome=_all_observed(weak.not_broken, not_weak),
    )


def analyze_x05_market_input_pause_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    pause_span: tuple[int, int],
    missing_state: Literal["UNKNOWN"],
    decision_session: date,
    session_dates: tuple[date, ...],
    evidence_cutoff: datetime,
    stock_bar: CertifiedDailyBar | None,
    index_bars: tuple[MarketIndexBar, ...],
) -> X05OfflineMarketInputPause:
    """Check only the BUY pause for unknown market inputs on the aligned snapshot."""
    if (pause_span != _MARKET_INPUT_PAUSE_SPAN
            or any(type(bound) is not int for bound in pause_span)):
        raise ValueError("source analysis needs the retained X05 buy pause span")
    if missing_state != "UNKNOWN":
        raise ValueError("source analysis needs the retained X05 unknown market input policy")

    normal = analyze_x05_normal_source_offline(
        plan, source_bytes, normal_span=_NORMAL_SPAN, operator="ALL",
        decision_session=decision_session, session_dates=session_dates,
        evidence_cutoff=evidence_cutoff, stock_bar=stock_bar, index_bars=index_bars,
    )
    missing = normal.outcome == "MISSING_INPUT"
    return X05OfflineMarketInputPause(
        normal.source_sha256, normal.candidate_content_hash,
        normal.relation_id, (_MARKET_INPUT_PAUSE_SPAN,), decision_session=normal.decision_session,
        outcome="MISSING_INPUT" if missing else "NOT_TRIGGERED",
        buy_blocker="MARKET_INPUT_UNKNOWN" if missing else None,
    )


def analyze_x05_relative_strength_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    strength_span: tuple[int, int],
    operator: Literal["ALL"],
    return_windows: tuple[tuple[int, int], tuple[int, int]],
    decision_session: date,
    session_dates: tuple[date, ...],
    evidence_cutoff: datetime,
    stock_series: DailySeries | None,
    index_bars: tuple[MarketIndexBar, ...],
) -> X05OfflineRelativeStrength:
    """Verify the standalone strength clause on common certified trading dates."""
    if (strength_span != _RELATIVE_STRENGTH_SPAN
            or any(type(bound) is not int for bound in strength_span)):
        raise ValueError("source analysis needs the retained X05 strength span")
    if operator != "ALL":
        raise ValueError("source analysis needs the retained X05 strength conjunction")
    if (return_windows != _RELATIVE_STRENGTH_WINDOWS
            or any(type(days) is not int for pair in return_windows for days in pair)):
        raise ValueError("source analysis needs the retained X05 aligned return windows")
    board = analyze_x05_board_source_offline(plan, source_bytes, board_span=_BOARD_CLAUSE_SPAN)
    if stock_series is not None:
        if type(stock_series) is not DailySeries:
            raise TypeError("X05 strength needs a certified stock daily series")
        if stock_series.symbol != plan.symbol:
            raise ValueError("stock series does not match the retained X05 security")

    days = tuple(day for day in session_dates if day <= decision_session)
    if len(days) >= 21 and days[-1] == decision_session and days == tuple(sorted(set(days))):
        window = set(days[-21:])
        start = days[-21]
        index_window = tuple(
            bar for bar in index_bars if start <= bar.bar_at.date() <= decision_session
        )
        index_dates = tuple(bar.bar_at.date() for bar in index_window)
        stock_dates = () if stock_series is None else stock_series.session_dates
        if (len(index_dates) != len(set(index_dates)) or set(index_dates) - window
                or any(start <= day <= decision_session and day not in window
                       for day in stock_dates)):
            raise ValueError("observations do not match the certified X05 return window")
        if any(bar.index_code != plan.reference_market.index_code for bar in index_window):
            raise ValueError("index observations do not match the retained X05 board mapping")

    evidence = evaluate_relative_strength(
        series=stock_series, index_bars=index_bars, reference_market=plan.reference_market,
        session_dates=session_dates, decision_session=decision_session, cutoff=evidence_cutoff,
    )
    return X05OfflineRelativeStrength(
        board.source_sha256, board.candidate_content_hash,
        "X05-R-STRENGTH-ALL", (_RELATIVE_STRENGTH_SPAN,),
        decision_session=evidence.decision_session, endpoint_dates=evidence.endpoint_dates,
        outperform5=evidence.outperform5, outperform20=evidence.outperform20,
        above_ma20=evidence.above_ma20,
        outcome=_all_observed(evidence.outperform5, evidence.outperform20, evidence.above_ma20),
    )


def analyze_x05_ordinary_strength_independence_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    ordinary_span: tuple[int, int],
    extra_strength_gate: Literal[False],
    decision_session: date,
    session_dates: tuple[date, ...],
    evidence_cutoff: datetime,
    stock_series: DailySeries,
    index_bars: tuple[MarketIndexBar, ...],
) -> X05OfflineOrdinaryStrengthIndependence:
    """Check confirmation group selection with an ordinary quantity available."""
    if ordinary_span != _ORDINARY_STRENGTH_SPAN or any(type(v) is not int for v in ordinary_span):
        raise ValueError("source analysis needs the retained X05 ordinary strength span")
    if extra_strength_gate is not False:
        raise ValueError("the retained X05 ordinary paths do not require strength")
    if type(stock_series) is not DailySeries:
        raise TypeError("X05 ordinary path analysis needs a certified stock daily series")

    stock_bar = next((bar for bar in stock_series.bars if bar.trade_date == decision_session), None)
    normal = analyze_x05_normal_source_offline(
        plan, source_bytes, normal_span=_NORMAL_SPAN, operator="ALL",
        decision_session=decision_session, session_dates=session_dates,
        evidence_cutoff=evidence_cutoff, stock_bar=stock_bar, index_bars=index_bars,
    )
    if normal.outcome == "SATISFIED":
        regime = "NORMAL_TRANSITION"
    elif (normal.not_broken, normal.not_weak) == ("SATISFIED", "UNSATISFIED"):
        regime = "WEAK"
    else:
        raise ValueError("source analysis needs a verified normal or weak X05 market state")

    strength = analyze_x05_relative_strength_offline(
        plan, source_bytes, strength_span=_RELATIVE_STRENGTH_SPAN, operator="ALL",
        return_windows=_RELATIVE_STRENGTH_WINDOWS, decision_session=decision_session,
        session_dates=session_dates, evidence_cutoff=evidence_cutoff,
        stock_series=stock_series, index_bars=index_bars,
    )
    strength_state = {
        "SATISFIED": "STRONG",
        "UNSATISFIED": "NOT_STRONG",
        "MISSING_INPUT": "UNKNOWN",
    }[strength.outcome]
    selection = select_confirmation(
        regime=regime, ordinary_quantity_available=True, strength=strength_state,
    )
    if selection.needs_strength or selection.blocker is not None or selection.group not in (
        "S0", "S1",
    ):
        raise ValueError("the retained X05 ordinary paths do not require strength")
    return X05OfflineOrdinaryStrengthIndependence(
        normal.source_sha256, normal.candidate_content_hash,
        "X05-R-NO-EXTRA-STRENGTH", (_ORDINARY_STRENGTH_SPAN,),
        decision_session=normal.decision_session, regime=regime, strength_outcome=strength.outcome,
        confirmation_group=selection.group,
    )


def _x05_ma20(bars: tuple[CertifiedDailyBar, ...]) -> Fraction | None:
    """Keep exact fen equality in offline checks without the shared float conversion."""
    if len(bars) < 20:
        return None
    return sum(Fraction(bar.close) for bar in bars[-20:]) / 20


def analyze_x05_s0_source_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    s0_span: tuple[int, int],
    decision_session: date,
    stock_series: DailySeries | None,
) -> X05OfflineS0Analysis:
    """Bind and evaluate only the two S0 conditions against the official D close."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if s0_span != _S0_SPAN or any(type(bound) is not int for bound in s0_span):
        raise ValueError("source analysis needs the retained X05 S0 span")
    rule, = plan.ordinary_rules
    root = rule.condition
    if root.type != "ALL" or len(root.conditions) != 2:
        raise ValueError("source analysis needs the retained X05 S0 conjunction")
    leaves = {leaf.type: leaf for leaf in root.conditions}
    if set(leaves) != {"DAILY_PRICE_IN_RANGE", "DAILY_PRICE_COMPARE"}:
        raise ValueError("source analysis needs the retained X05 S0 conjunction")
    if rule.confirmation.kind != "OFFICIAL_DAILY_CLOSE":
        raise ValueError("source analysis needs the retained X05 S0 official close")

    price_condition = leaves["DAILY_PRICE_IN_RANGE"]
    if (rule.zone != "LOW_BUY" or plan.levels.low_buy is None
            or plan.levels.low_buy.model_dump(mode="json") != _S0_ZONE
            or (price_condition.field, price_condition.offset) != ("close", 0)
            or price_condition.range.model_dump(mode="json") != _S0_ZONE):
        raise ValueError("source analysis needs the retained X05 S0 closed range")
    ma_condition = leaves["DAILY_PRICE_COMPARE"]
    if ((ma_condition.field, ma_condition.offset, ma_condition.comparator) != ("close", 0, "GTE")
            or ma_condition.reference.model_dump(mode="json") != _S0_MA20_REFERENCE):
        raise ValueError("source analysis needs the retained X05 S0 same-day MA20 comparison")

    data = None
    if stock_series is not None:
        if type(stock_series) is not DailySeries:
            raise TypeError("X05 S0 needs a certified stock daily series")
        checked = DailySeries.model_validate(stock_series.model_dump())
        if checked.symbol != plan.symbol:
            raise ValueError("stock series does not match the retained X05 security")
        if checked.bars[-1].trade_date == decision_session:
            data = checked
    price = evaluate_unified_condition(price_condition, data)
    close_fen = data.bars[-1].close if data is not None else None
    ma20_fen = _x05_ma20(data.bars) if data is not None else None
    ma20_outcome = predicate(ma20_fen, close_fen, inclusive=True)
    return X05OfflineS0Analysis(
        _SOURCE_SHA256, content_hash, "X05-R-S0-ALL", (_S0_SPAN,), (_S0_ZONE_SPAN,),
        decision_session=decision_session, close_fen=close_fen, ma20_fen=ma20_fen,
        price_outcome=price.outcome, ma20_outcome=ma20_outcome,
        outcome=_all_observed(price.outcome, ma20_outcome),
    )


def analyze_x05_tactical_scope_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    bucket_span: tuple[int, int],
) -> X05OfflineSourceAnalysis:
    """Bind the exact bucket declaration on the retained ordinary BUY."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if bucket_span != _TACTICAL_SCOPE_SPAN or any(type(bound) is not int for bound in bucket_span):
        raise ValueError("source analysis needs the retained X05 tactical bucket span")
    rule, = plan.ordinary_rules
    if (rule.side, rule.bucket) != ("BUY", "TACTICAL"):
        raise ValueError("candidate does not match the retained X05 tactical BUY bucket")
    return X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-TACTICAL-ONLY-NO-EXIT", (_TACTICAL_SCOPE_SPAN,),
    )


def analyze_x05_no_ordinary_sell_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    no_sell_span: tuple[int, int],
) -> X05OfflineSourceAnalysis:
    """Bind the standalone no-ordinary-SELL declaration."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if (no_sell_span != _NO_ORDINARY_SELL_SPAN
            or any(type(bound) is not int for bound in no_sell_span)):
        raise ValueError("source analysis needs the retained X05 no ordinary SELL span")
    if tuple(rule.side for rule in plan.ordinary_rules) != ("BUY",):
        raise ValueError("candidate does not match the retained X05 single ordinary BUY")
    return X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-TACTICAL-ONLY-NO-EXIT", (_NO_ORDINARY_SELL_SPAN,),
    )


def analyze_x05_no_risk_exit_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    no_exit_span: tuple[int, int],
) -> X05OfflineSourceAnalysis:
    """Bind the standalone no-risk-exit declaration."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if no_exit_span != _NO_RISK_EXIT_SPAN or any(type(bound) is not int for bound in no_exit_span):
        raise ValueError("source analysis needs the retained X05 no risk exit span")
    if plan.risk_branches:
        raise ValueError("candidate has risk branches despite the retained X05 declaration")
    return X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-TACTICAL-ONLY-NO-EXIT", (_NO_RISK_EXIT_SPAN,),
    )


def analyze_x05_no_alerts_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    no_alerts_span: tuple[int, int],
) -> X05OfflineSourceAnalysis:
    """Bind the standalone no-alerts declaration."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if no_alerts_span != _NO_ALERTS_SPAN or any(type(bound) is not int for bound in no_alerts_span):
        raise ValueError("source analysis needs the retained X05 no alerts span")
    if plan.alert_rules:
        raise ValueError("candidate has alert rules despite the retained X05 declaration")
    return X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-TACTICAL-ONLY-NO-EXIT", (_NO_ALERTS_SPAN,),
    )


def _x05_rsi14_pair(bars: tuple[CertifiedDailyBar, ...]) -> tuple[Fraction | None, Fraction | None]:
    """Return the final two Wilder RSI14 values from the admitted daily-ta-v2 history."""
    closes = tuple(Fraction(bar.close) for bar in bars[-500:])
    moves = tuple(b - a for a, b in zip(closes[:-1], closes[1:], strict=True))
    zero = Fraction(0)
    period = _S1_RSI14_PERIOD
    prior_weight = period - 1
    gain = sum(max(move, zero) for move in moves[:period]) / period
    loss = sum(max(-move, zero) for move in moves[:period]) / period
    previous = None
    current = 100 * gain / (gain + loss) if gain + loss else None
    for move in moves[period:]:
        gain = (prior_weight * gain + max(move, zero)) / period
        loss = (prior_weight * loss + max(-move, zero)) / period
        previous, current = current, 100 * gain / (gain + loss) if gain + loss else None
    return previous, current


def analyze_x05_s1_source_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    s1_span: tuple[int, int],
    operator: Literal["ALL"],
    decision_session: date,
    stock_series: DailySeries | None,
    higher_priority_risk: Truth,
) -> X05OfflineS1Analysis:
    """Bind the S1 conjunction and check its observations without action authority."""
    if s1_span != _S1_SPAN or any(type(bound) is not int for bound in s1_span):
        raise ValueError("source analysis needs the retained X05 S1 span")
    if operator != "ALL":
        raise ValueError("source analysis needs the retained X05 S1 conjunction")
    if higher_priority_risk not in ("SATISFIED", "UNSATISFIED", "MISSING_INPUT"):
        raise ValueError("X05 S1 needs an explicit higher-priority risk outcome")

    s0 = analyze_x05_s0_source_offline(
        plan, source_bytes, s0_span=_S0_SPAN,
        decision_session=decision_session, stock_series=stock_series,
    )
    previous_close_in_range: Truth = "MISSING_INPUT"
    nondecreasing_close: Truth = "MISSING_INPUT"
    volume_outcome: Truth = "MISSING_INPUT"
    rsi_outcome: Truth = "MISSING_INPUT"
    if stock_series is not None and s0.close_fen is not None:
        data = DailySeries.model_validate(stock_series.model_dump())
        sessions = tuple(day for day in data.session_dates if day <= decision_session)[-21:]
        observed = tuple(bar.trade_date for bar in data.bars[-21:])
        if len(sessions) >= 2 and observed[-2:] == sessions[-2:]:
            previous, current = data.bars[-2:]
            zone = plan.levels.low_buy
            assert zone is not None  # Bound by the S0 source check.
            previous_close_in_range = (
                "SATISFIED" if zone.contains(previous.close) else "UNSATISFIED"
            )
            nondecreasing_close = predicate(previous.close, current.close, inclusive=True)
        if len(sessions) == 21 and observed == sessions:
            prior_total = sum(bar.volume_shares for bar in data.bars[-21:-1])
            volume_outcome = predicate(
                20 * data.bars[-1].volume_shares, prior_total, inclusive=True,
            )
            previous_rsi, current_rsi = _x05_rsi14_pair(data.bars)
            rsi_outcome = predicate(previous_rsi, current_rsi)

    no_risk = _negate_observed(higher_priority_risk)
    return X05OfflineS1Analysis(
        s0.source_sha256, s0.candidate_content_hash, "X05-R-S1-ALL", (_S1_SPAN,),
        s0.spans + s0.supporting_spans, decision_session=s0.decision_session,
        s0_outcome=s0.outcome, previous_close_in_range=previous_close_in_range,
        nondecreasing_close=nondecreasing_close, volume_outcome=volume_outcome,
        rsi_outcome=rsi_outcome, no_higher_priority_risk=no_risk,
        outcome=_all_observed(
            s0.outcome, previous_close_in_range, nondecreasing_close,
            volume_outcome, rsi_outcome, no_risk,
        ),
    )


def analyze_x05_exception_no_bypass_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    bypass_span: tuple[int, int],
) -> X05OfflineSourceAnalysis:
    """Bind the source prohibition on bypassing either disabled exception."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if (bypass_span != _EXCEPTION_NO_BYPASS_SPAN
            or any(type(bound) is not int for bound in bypass_span)):
        raise ValueError("source analysis needs the retained X05 exception no-bypass span")
    rule, = plan.ordinary_rules
    permissions = rule.market_policy.exception_routes
    if (permissions.weak_minimum, permissions.broken_strong) != ("DISABLED", "DISABLED"):
        raise ValueError("candidate does not match the retained X05 disabled exceptions")
    return X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-EXCEPTIONS-DISABLED",
        (_EXCEPTION_NO_BYPASS_SPAN,), (_EXCEPTIONS_DISABLED_SPAN,),
    )


def analyze_x05_weak_minimum_disabled_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    weak_minimum_span: tuple[int, int],
    permission_span: tuple[int, int],
    s1: X05OfflineS1Analysis,
    strength: Literal["STRONG", "NOT_STRONG", "UNKNOWN"],
    minimum: int | None,
    increment: int | None,
) -> X05OfflineWeakMinimumAnalysis:
    """Check exception selection at the unscaled sizing tier using the same S1 proof."""
    if ((weak_minimum_span, permission_span)
            != (_WEAK_MINIMUM_EXCEPTION_SPAN, _EXCEPTIONS_DISABLED_SPAN)
            or any(type(bound) is not int for span in (weak_minimum_span, permission_span)
                   for bound in span)):
        raise ValueError("source analysis needs the retained X05 weak minimum exception spans")
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    rule, = plan.ordinary_rules
    permissions = rule.market_policy.exception_routes
    if (type(s1) is not X05OfflineS1Analysis
            or s1.source_sha256 != _SOURCE_SHA256
            or s1.candidate_content_hash != content_hash
            or s1.relation_id != "X05-R-S1-ALL"
            or s1.spans != (_S1_SPAN,)):
        raise ValueError("source analysis needs the retained X05 S1 proof")

    selection = select_exception(
        regime="WEAK", strength=strength, base_quantity=rule.pretrade_policy.sizing.base_qty,
        minimum=minimum, increment=increment, confirmation=s1.outcome,
        risk=_negate_observed(s1.no_higher_priority_risk), permissions=permissions,
    )
    return X05OfflineWeakMinimumAnalysis(
        s1.source_sha256, content_hash, "X05-R-EXCEPTIONS-DISABLED",
        (_WEAK_MINIMUM_EXCEPTION_SPAN,), (_EXCEPTIONS_DISABLED_SPAN, _S1_SPAN),
        permission=permissions.weak_minimum, s1_outcome=s1.outcome, selection=selection,
    )


def analyze_x05_s2_source_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    s2_span: tuple[int, int],
    operator: Literal["ALL"],
    close_ma20_offsets: tuple[tuple[int, int], tuple[int, int]],
    decision_session: date,
    stock_series: DailySeries | None,
    higher_priority_risk: Truth,
) -> X05OfflineS2Analysis:
    """Check S1 and close/MA20 pairs with both offsets measured from D."""
    if s2_span != _S2_SPAN or any(type(bound) is not int for bound in s2_span):
        raise ValueError("source analysis needs the retained X05 S2 span")
    if operator != "ALL":
        raise ValueError("source analysis needs the retained X05 S2 conjunction")
    if (close_ma20_offsets != _S2_CLOSE_MA20_OFFSETS
            or any(type(offset) is not int for pair in close_ma20_offsets for offset in pair)):
        raise ValueError("source analysis needs the retained X05 S2 own-day MA20 pairs")

    s1 = analyze_x05_s1_source_offline(
        plan, source_bytes, s1_span=_S1_SPAN, operator="ALL", decision_session=decision_session,
        stock_series=stock_series, higher_priority_risk=higher_priority_risk,
    )
    current_ma20 = previous_ma20 = None
    current_outcome: Truth = "MISSING_INPUT"
    previous_outcome: Truth = "MISSING_INPUT"
    if stock_series is not None and stock_series.bars[-1].trade_date == decision_session:
        data = DailySeries.model_validate(stock_series.model_dump())
        sessions = tuple(day for day in data.session_dates if day <= decision_session)[-21:]
        current_window = data.bars[-20:]
        previous_window = data.bars[-21:-1]
        if tuple(bar.trade_date for bar in current_window) == sessions[-20:]:
            current_ma20 = _x05_ma20(current_window)
            current_outcome = predicate(current_ma20, current_window[-1].close, inclusive=True)
        if previous_window and tuple(bar.trade_date for bar in previous_window) == sessions[:-1]:
            previous_ma20 = _x05_ma20(previous_window)
            previous_outcome = predicate(previous_ma20, previous_window[-1].close, inclusive=True)
    return X05OfflineS2Analysis(
        s1.source_sha256, s1.candidate_content_hash, "X05-R-S2-OWN-DAYS", (_S2_SPAN,),
        s1.spans + s1.supporting_spans, decision_session=s1.decision_session,
        s1_outcome=s1.outcome, current_ma20_fen=current_ma20, previous_ma20_fen=previous_ma20,
        current_outcome=current_outcome, previous_outcome=previous_outcome,
        outcome=_all_observed(s1.outcome, current_outcome, previous_outcome),
    )


def analyze_x05_broken_strong_disabled_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    broken_strong_span: tuple[int, int],
    permission_span: tuple[int, int],
    decision_session: date,
    stock_series: DailySeries,
    index_bars: tuple[MarketIndexBar, ...],
    higher_priority_risk: Truth,
    minimum: int | None,
    increment: int | None,
) -> X05OfflineBrokenStrongAnalysis:
    """Check the disabled route using one certified stock and index snapshot."""
    if ((broken_strong_span, permission_span)
            != (_BROKEN_STRONG_EXCEPTION_SPAN, _EXCEPTIONS_DISABLED_SPAN)
            or any(type(bound) is not int for span in (broken_strong_span, permission_span)
                   for bound in span)):
        raise ValueError("source analysis needs the retained X05 broken strong exception spans")
    if type(stock_series) is not DailySeries:
        raise TypeError("X05 broken strong analysis needs a certified stock daily series")
    broken = analyze_x05_broken_source_offline(
        plan, source_bytes, broken_span=_BROKEN_SPAN, operator="ALL",
        decision_session=decision_session, session_dates=stock_series.session_dates,
        evidence_cutoff=stock_series.cutoff, stock_bar=stock_series.bars[-1], index_bars=index_bars,
    )
    if broken.outcome != "SATISFIED":
        raise ValueError("source analysis needs a verified broken X05 market state")
    strength = analyze_x05_relative_strength_offline(
        plan, source_bytes, strength_span=_RELATIVE_STRENGTH_SPAN, operator="ALL",
        return_windows=_RELATIVE_STRENGTH_WINDOWS, decision_session=decision_session,
        session_dates=stock_series.session_dates, evidence_cutoff=stock_series.cutoff,
        stock_series=stock_series, index_bars=index_bars,
    )
    s2 = analyze_x05_s2_source_offline(
        plan, source_bytes, s2_span=_S2_SPAN, operator="ALL",
        close_ma20_offsets=_S2_CLOSE_MA20_OFFSETS, decision_session=decision_session,
        stock_series=stock_series, higher_priority_risk=higher_priority_risk,
    )
    rule, = plan.ordinary_rules
    permissions = rule.market_policy.exception_routes
    selection = select_exception(
        regime="BROKEN", strength=strength_from_predicates(strength.outcome),
        base_quantity=rule.pretrade_policy.sizing.base_qty, minimum=minimum, increment=increment,
        confirmation=s2.outcome, risk=higher_priority_risk, permissions=permissions,
    )
    return X05OfflineBrokenStrongAnalysis(
        broken.source_sha256, broken.candidate_content_hash, "X05-R-EXCEPTIONS-DISABLED",
        (_BROKEN_STRONG_EXCEPTION_SPAN,),
        (_EXCEPTIONS_DISABLED_SPAN,) + broken.spans + strength.spans + s2.spans,
        permission=permissions.broken_strong, decision_session=broken.decision_session,
        strength_outcome=strength.outcome, s2_outcome=s2.outcome, selection=selection,
    )


def analyze_x05_buy_grid_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    grid_span: tuple[int, int],
    buy_session: date,
    quantity: int,
) -> X05OfflineBuyGridAnalysis:
    """Check membership in the dated official and simulation grids without resizing."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if grid_span != _BUY_GRID_SPAN or any(type(bound) is not int for bound in grid_span):
        raise ValueError("source analysis needs the retained X05 buy grid span")
    if type(quantity) is not int or quantity < 0:
        raise ValueError("X05 buy grid needs a nonnegative whole-share quantity")

    rules = market_quantity_rules.official_buy_grid(plan.symbol, buy_session)
    outcome: Truth = "MISSING_INPUT"
    if rules is not None:
        floor = legal_quantity_floor(quantity, minimum=rules.minimum, increment=rules.increment)
        outcome = "SATISFIED" if floor == quantity else "UNSATISFIED"
    return X05OfflineBuyGridAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-LEGAL-GRID", (_BUY_GRID_SPAN,),
        buy_session=buy_session, quantity=quantity, market_rules=rules, outcome=outcome,
    )


def analyze_x05_whole_capacity_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    capacity_span: tuple[int, int],
    buy_session: date,
    quantity: int,
    total_qty: int | None,
) -> X05OfflineWholeCapacityAnalysis:
    """Check the already-selected legal quantity against known total holdings."""
    if (capacity_span != _WHOLE_CAPACITY_SPAN
            or any(type(bound) is not int for bound in capacity_span)):
        raise ValueError("source analysis needs the retained X05 whole-capacity span")
    grid = analyze_x05_buy_grid_offline(
        plan, source_bytes, grid_span=_BUY_GRID_SPAN, buy_session=buy_session, quantity=quantity,
    )
    if grid.outcome != "SATISFIED":
        raise ValueError("whole-capacity analysis needs a verified legal X05 buy quantity")
    rule, = plan.ordinary_rules
    limit = plan.position.max_qty
    if (limit, rule.quantity_policy.capacity_policy) != (_POSITION_LIMIT, "BLOCK_FULL"):
        raise ValueError("candidate does not match the retained X05 whole-capacity policy")

    remaining = limit - total_qty if type(total_qty) is int and 0 <= total_qty <= MAX_SAFE else None
    outcome = predicate(grid.quantity, remaining, inclusive=True)
    return X05OfflineWholeCapacityAnalysis(
        grid.source_sha256, grid.candidate_content_hash, "X05-R-WHOLE-FROZEN-ONCE",
        (_WHOLE_CAPACITY_SPAN,), grid.spans + (_POSITION_CAP_SPAN,),
        buy_session=grid.buy_session, planned_quantity=grid.quantity, position_limit=limit,
        remaining_capacity=remaining, outcome=outcome,
        blocker={
            "SATISFIED": None,
            "UNSATISFIED": "MAX_QUANTITY_CAPACITY",
            "MISSING_INPUT": "POSITION_UNKNOWN",
        }[outcome],
    )


def analyze_x05_signal_quantity_freeze_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    freeze_span: tuple[int, int],
    signal_id: str,
    buy_session: date,
    confirmed_quantity: int,
    total_qty: int | None,
) -> X05OfflineSignalQuantityFreeze:
    """Bind the quantity of an isolated first confirmation to its signal ID."""
    if (freeze_span != _SIGNAL_QUANTITY_FREEZE_SPAN
            or any(type(bound) is not int for bound in freeze_span)):
        raise ValueError("source analysis needs the retained X05 signal freeze span")
    if type(signal_id) is not str or not signal_id.strip():
        raise ValueError("X05 signal quantity freeze requires a signal ID")
    capacity = analyze_x05_whole_capacity_offline(
        plan, source_bytes, capacity_span=_WHOLE_CAPACITY_SPAN, buy_session=buy_session,
        quantity=confirmed_quantity, total_qty=total_qty,
    )
    if capacity.outcome != "SATISFIED":
        raise ValueError("signal freeze needs a verified whole X05 confirmation quantity")
    rule, = plan.ordinary_rules
    if rule.quantity_policy.signal_quantity_policy != "FREEZE":
        raise ValueError("candidate does not match the retained X05 signal freeze policy")
    return X05OfflineSignalQuantityFreeze(
        capacity.source_sha256, capacity.candidate_content_hash, capacity.relation_id,
        (_SIGNAL_QUANTITY_FREEZE_SPAN,), capacity.spans + capacity.supporting_spans,
        signal_id=signal_id, planned_quantity=capacity.planned_quantity,
    )


def _certified_next_exchange_session(
    confirmed_session: date, calendar: tuple[TradingDay, ...], exchange: str,
) -> date | None:
    rows = sorted(
        (row for row in calendar if row.exchange == exchange and row.cal_date >= confirmed_session),
        key=lambda row: row.cal_date,
    )
    if not rows or rows[0].cal_date != confirmed_session or not rows[0].is_open:
        return None
    successor = next_session(confirmed_session, tuple(row.cal_date for row in rows if row.is_open))
    if successor is None:
        return None
    covered = tuple(row for row in rows if row.cal_date <= successor)
    expected_days = (successor - confirmed_session).days + 1
    if (len(covered) != expected_days or len({row.cal_date for row in covered}) != expected_days
            or any(row.previous_trade_date != confirmed_session for row in covered[1:])):
        return None
    return successor


def analyze_x05_settlement_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    settlement_span: tuple[int, int],
    acquired_session: date | None,
    evaluation_session: date,
    remaining_quantity: int | None,
    reported_sellable_quantity: int | None,
    calendar: tuple[TradingDay, ...],
) -> X05OfflineSessionAlignment:
    """Verify one lot's reported contribution under T+1 alone."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if (settlement_span != _SETTLEMENT_SPAN
            or any(type(bound) is not int for bound in settlement_span)):
        raise ValueError("source analysis needs the retained X05 settlement span")
    if plan.trading_rules.settlement != "NEXT_EXCHANGE_SESSION":
        raise ValueError("candidate does not match the retained X05 T+1 settlement")
    if type(evaluation_session) is not date or (
        acquired_session is not None and type(acquired_session) is not date
    ):
        raise TypeError("X05 T+1 settlement requires exchange dates")
    if any(quantity is not None and (type(quantity) is not int or not 0 <= quantity <= MAX_SAFE)
           for quantity in (remaining_quantity, reported_sellable_quantity)):
        raise ValueError("X05 T+1 settlement requires bounded whole-share quantities")

    proof = X05OfflineSessionAlignment(
        _SOURCE_SHA256, content_hash, "X05-R-SETTLEMENT", (_SETTLEMENT_SPAN,),
        decision_session=evaluation_session, outcome="MISSING_INPUT",
    )
    rows = tuple(row for row in calendar
                 if row.exchange == plan.market and row.cal_date == evaluation_session)
    if len(rows) != 1:
        return proof
    if not rows[0].is_open:
        raise ValueError("X05 T+1 sellability requires an open exchange session")
    if acquired_session is None or remaining_quantity is None or reported_sellable_quantity is None:
        return proof
    if evaluation_session < acquired_session:
        raise ValueError("X05 T+1 sellability cannot precede acquisition")

    eligible_quantity = 0
    if evaluation_session != acquired_session:
        first_eligible = _certified_next_exchange_session(acquired_session, calendar, plan.market)
        if first_eligible is None or first_eligible > evaluation_session:
            return proof
        eligible_quantity = remaining_quantity
    if reported_sellable_quantity != eligible_quantity:
        raise ValueError("reported X05 T+1 sellable quantity does not match the verified lot")
    return replace(proof, outcome="SATISFIED")


def analyze_x05_sellable_inventory_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    inventory_span: tuple[int, int],
    acquired_session: date | None,
    evaluation_session: date,
    remaining_quantity: int | None,
    reported_sellable_quantity: int | None,
    requested_quantity: int | None,
    calendar: tuple[TradingDay, ...],
) -> tuple[X05OfflineSourceAnalysis, Truth]:
    """Check the sellable-inventory requirement against one lot's verified T+1 quantity."""
    if (inventory_span != _SELLABLE_INVENTORY_SPAN
            or any(type(bound) is not int for bound in inventory_span)):
        raise ValueError("source analysis needs the retained X05 sellable inventory span")
    if requested_quantity is not None and (
        type(requested_quantity) is not int or not 0 < requested_quantity <= MAX_SAFE
    ):
        raise ValueError("X05 sellable inventory requires a positive whole-share request")
    settlement = analyze_x05_settlement_offline(
        plan, source_bytes, settlement_span=_SETTLEMENT_SPAN,
        acquired_session=acquired_session, evaluation_session=evaluation_session,
        remaining_quantity=remaining_quantity,
        reported_sellable_quantity=reported_sellable_quantity,
        calendar=calendar,
    )
    proof = X05OfflineSourceAnalysis(
        settlement.source_sha256, settlement.candidate_content_hash, settlement.relation_id,
        (_SELLABLE_INVENTORY_SPAN,), settlement.spans,
    )
    verified_quantity = reported_sellable_quantity if settlement.outcome == "SATISFIED" else None
    return proof, predicate(requested_quantity, verified_quantity, inclusive=True)


def analyze_x05_price_tick_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    tick_span: tuple[int, int],
) -> X05OfflineSourceAnalysis:
    """Bind the standalone one-fen price tick declaration."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if tick_span != _PRICE_TICK_SPAN or any(type(bound) is not int for bound in tick_span):
        raise ValueError("source analysis needs the retained X05 price tick span")
    if plan.trading_rules.tick_size_fen != 1:
        raise ValueError("candidate does not match the retained X05 one-fen price tick")
    return X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-SETTLEMENT", (_PRICE_TICK_SPAN,),
    )


def analyze_x05_special_state_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    special_state_span: tuple[int, int],
    special_state_verified: bool | None,
    special_state_allowed: bool | None,
) -> tuple[X05OfflineSourceAnalysis, Truth]:
    """Bind the special-state rule and evaluate only its supplied evidence."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if (special_state_span != _SPECIAL_STATE_SPAN
            or any(type(bound) is not int for bound in special_state_span)):
        raise ValueError("source analysis needs the retained X05 special state span")
    if plan.trading_rules.special_state_restrictions != "BLOCK_UNVERIFIED":
        raise ValueError("candidate does not match the retained X05 special state restriction")
    if any(flag is not None and type(flag) is not bool
           for flag in (special_state_verified, special_state_allowed)):
        raise TypeError("X05 special state requires boolean or missing evidence")

    proof = X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-SETTLEMENT", (_SPECIAL_STATE_SPAN,),
    )
    if special_state_verified is not True or special_state_allowed is None:
        return proof, "MISSING_INPUT"
    return proof, "SATISFIED" if special_state_allowed else "UNSATISFIED"


def analyze_x05_account_exclusion_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    account_span: tuple[int, int],
) -> tuple[X05OfflineSourceAnalysis, OpeningAccountFacts]:
    """Bind the exact account exclusion without deriving opening account facts."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if (account_span != _ACCOUNT_EXCLUSION_SPAN
            or any(type(bound) is not int for bound in account_span)):
        raise ValueError("source analysis needs the retained X05 account exclusion span")
    proof = X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-NO-ACCOUNT-AUTHORITY", (_ACCOUNT_EXCLUSION_SPAN,),
    )
    account = OpeningAccountFacts(
        inventory_quantity=None, lots=(), cash_fen=None, snapshot_at=None,
    )
    return proof, account


def analyze_x05_ordinary_conflict_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    conflict_span: tuple[int, int],
    buy_satisfied: bool,
    sell_satisfied: bool,
) -> tuple[X05OfflineSourceAnalysis, tuple[Literal["BUY", "SELL"], ...]]:
    """Bind the ordinary conflict policy and check a synthetic pair of outcomes."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if (conflict_span != _ORDINARY_CONFLICT_SPAN
            or any(type(bound) is not int for bound in conflict_span)):
        raise ValueError("source analysis needs the retained X05 ordinary conflict span")
    if plan.execution_policy.ordinary_conflict != "BLOCK_BOTH":
        raise ValueError("candidate does not match the retained X05 ordinary conflict policy")
    if type(buy_satisfied) is not bool or type(sell_satisfied) is not bool:
        raise TypeError("X05 ordinary conflict analysis requires two known condition outcomes")

    proof = X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-CONFLICT-PRIORITY-INVALIDATION",
        (_ORDINARY_CONFLICT_SPAN,),
    )
    return proof, ("BUY", "SELL") if buy_satisfied and sell_satisfied else ()


def analyze_x05_risk_priority_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    priority_span: tuple[int, int],
    severe_satisfied: bool,
    ordinary_satisfied: bool,
) -> tuple[X05OfflineSourceAnalysis, Literal["SEVERE_TECHNICAL", "ORDINARY_TECHNICAL"] | None]:
    """Bind the priority policy and select from synthetic satisfied risks."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if (priority_span != _RISK_PRIORITY_SPAN
            or any(type(bound) is not int for bound in priority_span)):
        raise ValueError("source analysis needs the retained X05 risk priority span")
    if plan.execution_policy.risk_priority != "SEVERE_THEN_ORDINARY":
        raise ValueError("candidate does not match the retained X05 risk priority policy")
    if type(severe_satisfied) is not bool or type(ordinary_satisfied) is not bool:
        raise TypeError("X05 risk priority analysis requires two known risk outcomes")

    proof = X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-CONFLICT-PRIORITY-INVALIDATION",
        (_RISK_PRIORITY_SPAN,),
    )
    if severe_satisfied:
        return proof, "SEVERE_TECHNICAL"
    return proof, "ORDINARY_TECHNICAL" if ordinary_satisfied else None


def analyze_x05_pending_invalidation_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    signal: DailySignalState,
    *,
    invalidation_span: tuple[int, int],
    risk_outcome: Truth,
    reviewed_outcome: Truth,
) -> tuple[X05OfflineSourceAnalysis, Truth, DailySignalState]:
    """Check synthetic outcomes already scoped to one supplied signal."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if (invalidation_span != _PENDING_INVALIDATION_SPAN
            or any(type(bound) is not int for bound in invalidation_span)):
        raise ValueError("source analysis needs the retained X05 pending invalidation span")
    rule, = plan.ordinary_rules
    if rule.invalidation != "RISK_OR_REVIEWED_INVALIDATION":
        raise ValueError("candidate does not match the retained X05 pending invalidation policy")
    if (type(signal) is not DailySignalState
            or (signal.lineage, signal.rule_id, signal.side, signal.bucket)
            != (plan.plan_id, rule.rule_id, rule.side, rule.bucket)):
        raise ValueError("source analysis needs the retained X05 signal owner")
    if any(value not in ("SATISFIED", "UNSATISFIED", "MISSING_INPUT")
           for value in (risk_outcome, reviewed_outcome)):
        raise ValueError("X05 pending invalidation needs explicit three-valued evidence")

    proof = X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-CONFLICT-PRIORITY-INVALIDATION",
        (_PENDING_INVALIDATION_SPAN,),
    )
    no_cause = all_truth(_negate_observed(risk_outcome), _negate_observed(reviewed_outcome))
    outcome = _negate_observed(no_cause)
    if outcome == "SATISFIED" and signal.state in {"CONFIRMED", "READY"}:
        signal = signal.model_copy(update={"state": "INVALIDATED", "executable_qty": 0})
    return proof, outcome, signal


def analyze_x05_session_aliases_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    aliases_span: tuple[int, int],
    session_offsets: tuple[int, int],
    decision_session: date,
    previous_session: date,
    evidence_cutoff: datetime,
    calendar: tuple[TradingDay, ...],
) -> X05OfflineSessionAlignment:
    """Verify D and D-1 from the calendar without asserting that either bar arrived."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if (aliases_span != _SESSION_ALIASES_SPAN
            or any(type(bound) is not int for bound in aliases_span)):
        raise ValueError("source analysis needs the retained X05 session alias span")
    if session_offsets != (0, 1) or any(type(offset) is not int for offset in session_offsets):
        raise ValueError("source analysis needs the retained X05 session offsets")
    if type(decision_session) is not date or type(previous_session) is not date:
        raise TypeError("X05 session aliases require exchange dates")
    if evidence_cutoff.utcoffset() is None:
        raise ValueError("X05 session aliases require a timezone-aware evaluation cutoff")
    cutoff = evidence_cutoff.astimezone(ZoneInfo("Asia/Shanghai"))
    if decision_session != cutoff.date():
        raise ValueError("X05 D must use the current evaluation date")

    rows = tuple(
        row for row in calendar if row.exchange == plan.market and row.cal_date == decision_session
    )
    outcome: Literal["SATISFIED", "MISSING_INPUT"] = "MISSING_INPUT"
    if len(rows) == 1:
        day, = rows
        if not day.is_open:
            raise ValueError("X05 D must be an open exchange session")
        prior = day.previous_trade_date
        if _certified_next_exchange_session(prior, calendar, plan.market) == decision_session:
            if previous_session != prior:
                raise ValueError("X05 D-1 must be the previous exchange session")
            if cutoff.time() >= time(15):
                outcome = "SATISFIED"
    return X05OfflineSessionAlignment(
        _SOURCE_SHA256, content_hash, "X05-R-SESSION-ALIASES", (_SESSION_ALIASES_SPAN,),
        (_S1_SPAN, _S2_SPAN), decision_session=decision_session, outcome=outcome,
    )


def analyze_x05_next_session_validity_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    window_span: tuple[int, int],
    signal: X05OfflineSignalQuantityFreeze,
    confirmed_session: date,
    calendar: tuple[TradingDay, ...],
) -> X05OfflineNextSessionValidity:
    """Bind the supplied original confirmation date and verify the next-day window."""
    if (window_span != _NEXT_EXCHANGE_SESSION_SPAN
            or any(type(bound) is not int for bound in window_span)):
        raise ValueError("source analysis needs the retained X05 next-session span")
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if (type(signal) is not X05OfflineSignalQuantityFreeze
            or signal.source_sha256 != _SOURCE_SHA256
            or signal.candidate_content_hash != content_hash
            or signal.spans != (_SIGNAL_QUANTITY_FREEZE_SPAN,)):
        raise ValueError("source analysis needs the retained X05 frozen signal")
    if type(confirmed_session) is not date:
        raise TypeError("X05 window analysis needs the original confirmation date")
    rule, = plan.ordinary_rules
    if rule.execution_window != "NEXT_EXCHANGE_SESSION_ONLY":
        raise ValueError("candidate does not match the retained X05 next-session window")

    return X05OfflineNextSessionValidity(
        signal.source_sha256, content_hash, signal.relation_id,
        (_NEXT_EXCHANGE_SESSION_SPAN,), signal.spans,
        signal_id=signal.signal_id, planned_quantity=signal.planned_quantity,
        confirmed_session=confirmed_session,
        valid_session=_certified_next_exchange_session(confirmed_session, calendar, plan.market),
    )


def analyze_x05_ordinary_routes_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    routes_span: tuple[int, int],
) -> X05OfflineSourceAnalysis:
    """Bind the ordinary S0/S1 route and quantity declaration."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if (routes_span != _ORDINARY_ROUTES_SPAN
            or any(type(bound) is not int for bound in routes_span)):
        raise ValueError("source analysis needs the retained X05 ordinary routes span")
    rule, = plan.ordinary_rules
    policy = rule.quantity_policy
    route_parameters = (
        rule.market_policy.base_confirmation, policy.mode,
        policy.normal_factor, policy.weak_factor, policy.rounding,
    )
    if route_parameters != ("S0", "DERIVED_MARKET_FACTOR", "1", "0.5", "LEGAL_FLOOR"):
        raise ValueError("candidate does not match the retained X05 ordinary routes")
    return X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-R-ORDINARY-ROUTES", (_ORDINARY_ROUTES_SPAN,),
    )


def analyze_x05_sizing_source_offline(
    plan: Schema12OfflinePlan, source_bytes: bytes,
) -> X05OfflineSourceAnalysis:
    """Check the retained tier, single-floor order and whole-capacity declarations."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    rule, = plan.ordinary_rules
    sizing = rule.pretrade_policy.sizing
    tiers = tuple((band.lower, band.upper, band.multiplier) for band in sizing.tiers)
    # The native model also fixes the market factors, legal floor and full-size capacity policy.
    if (sizing.base_qty, tiers, plan.position.max_qty) != (1000, _TIERS, _POSITION_LIMIT):
        raise ValueError("candidate does not match the retained X05 sizing and capacity")
    return X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-REL-SIZING-SEQUENCE", _SIZING_SPANS, _SIZING_SUPPORT,
    )


def analyze_x05_preview_source_offline(
    plan: Schema12OfflinePlan, source_bytes: bytes,
) -> X05OfflineSourceAnalysis:
    """Check preview mode and price roles independently of fees or review admission."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    rule, = plan.ordinary_rules
    preview = rule.pretrade_policy.economics
    levels = plan.levels
    if ((preview.target_price_fen, preview.risk_price_fen) != (1200, 800)
            or (levels.pressure, levels.risk_line_fen, levels.risk_comparison)
            != (None, None, None)):
        raise ValueError("candidate does not match the retained X05 preview price roles")
    return X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-REL-PREVIEW-ENTRY-AND-LEVELS", _PREVIEW_SPANS,
    )


def analyze_x05_fee_source_offline(
    plan: Schema12OfflinePlan,
    source_bytes: bytes,
    *,
    identity_span: tuple[int, int],
    terms_span: tuple[int, int],
) -> X05OfflineSourceAnalysis:
    """Match the fee estimate's identity and terms to their respective source clauses."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    if ((identity_span, terms_span) != _FEE_SPANS
            or any(type(bound) is not int for bound in (*identity_span, *terms_span))):
        raise ValueError("source analysis needs the retained X05 fee spans in order")
    rule, = plan.ordinary_rules
    fee = rule.pretrade_policy.economics.fee_schedule.model_dump(mode="json")
    components = {component["id"]: component for component in fee.pop("components")}
    if fee != _FEE_SCHEDULE or components != _FEE_COMPONENTS:
        raise ValueError("candidate does not match the retained X05 fee schedule")
    return X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-REL-FEE-APPLICATION", _FEE_SPANS,
    )
