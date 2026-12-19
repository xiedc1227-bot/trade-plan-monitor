"""Production daily transaction participant and current send-time authority."""

import json
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from uuid import UUID, uuid4

from pydantic import Field, JsonValue, field_validator, model_validator

from trade_plan_monitor.decision.daily_conditions import evaluate_daily_condition
from trade_plan_monitor.decision.daily_lifecycle import (
    check_daily_execution,
    confirm_daily_signal,
    expire_daily_signal,
    next_session,
)
from trade_plan_monitor.decision.daily_risk import advance_daily_risks, risk_execution
from trade_plan_monitor.decision.entry_route_lifecycle import entry_lifecycle_rule
from trade_plan_monitor.decision.market_linkage import evaluate_market_linkage
from trade_plan_monitor.decision.models import (
    IntradayEvaluationTarget,
    OfficialCloseEvaluationTarget,
)
from trade_plan_monitor.decision.nominal_price_basis import (
    NOMINAL_PRICE_REVIEW_REQUIRED,
    build_nominal_price_basis_evidence,
    nominal_price_review_rules,
    uses_nominal_condition,
)
from trade_plan_monitor.decision.unified_conditions import (
    UnifiedConditionEvidence,
    entry_route_index,
    evaluate_unified_condition,
    requires_daily,
    requires_minutes,
)
from trade_plan_monitor.decision.unified_lifecycle import (
    check_execution,
    confirm_signal,
    current_session_open,
    entry_quantity_matches,
    supports_ordinary_condition_facts,
)
from trade_plan_monitor.domain.daily_plan_models import (
    DailyEnabledRule,
    DailyResetPolicy,
    DailyTradePlan,
    DailyValue,
)
from trade_plan_monitor.domain.market_linkage_models import MarketLinkedRule, MarketLinkedTradePlan
from trade_plan_monitor.domain.plan_hash import daily_plan_content_sha256, plan_sha256
from trade_plan_monitor.domain.plan_models import activation_is_eligible_on
from trade_plan_monitor.domain.reviewed_fact_targets import (
    filter_unbound_facts,
    resolve_reviewed_fact_target,
)
from trade_plan_monitor.domain.risk_scope import blocks_new_entry, risk_fulfilled, risk_identity
from trade_plan_monitor.domain.unified_plan_models import (
    AfterRuleCompleted,
    MinutePriceThreshold,
    UnifiedResetPolicy,
    UnifiedRule,
    UnifiedTradePlan,
    condition_leaves,
)
from trade_plan_monitor.market_data.aggregation import (
    FiveMinuteBar,
    aggregate_five_minute_bar,
    expected_five_minute_ends,
)
from trade_plan_monitor.market_data.daily_data import DailyExecutionQuote, DailySeries
from trade_plan_monitor.market_data.models import DailyBar, MinuteBar, ShanghaiDatetime, TradingDay
from trade_plan_monitor.market_data.opening import OfficialSessionOpen
from trade_plan_monitor.market_data.qfq_factors import (
    CONTINUITY_UNVERIFIED,
    FEN_MISMATCH,
    QFQ_FACTOR_CONTRACT,
)
from trade_plan_monitor.market_index.models import MarketIndexSnapshot
from trade_plan_monitor.notifications.daily_models import DailyAlertPayload, daily_alert_key
from trade_plan_monitor.runtime.minute_observations import (
    minute_evidence,
    minute_only,
    minute_reminder_current,
    minute_rules,
    observation_cause,
    persisted_minute,
)
from trade_plan_monitor.runtime.official_close_window import (
    before_first_close,
    first_close_date,
    is_close_only,
)
from trade_plan_monitor.state.daily_accounting import DailyAccounting
from trade_plan_monitor.state.daily_repository import daily_hash
from trade_plan_monitor.state.daily_state_models import (
    DailyOrdinaryEvaluation,
    DailyRiskEvaluation,
    reviewed_fact_observation_source_hash,
    route_stop_close_values,
)
from trade_plan_monitor.state.entry_route_attempts import read_entry_route_attempts
from trade_plan_monitor.state.entry_route_fills import (
    held_entry_route_fills,
    recording_route_births,
    route_fills_at_close,
)
from trade_plan_monitor.state.official_close_revocation import rule_revocation_blockers
from trade_plan_monitor.state.plan_buy_lifecycle import (
    BUY_LOCKED_AFTER_RISK_EXIT,
    risk_exit_buy_locked,
)
from trade_plan_monitor.state.repositories import MarketHistoryRepository
from trade_plan_monitor.state.reviewed_fact_authority import signal_fact_evidence_satisfied


def _fact_checked_signal(work, plan, signal):
    if (signal["state"] not in {"SIMULATED", "EXPIRED", "INVALIDATED"}
            and not signal_fact_evidence_satisfied(work, plan, signal)):
        return {**signal, "executable_qty": 0, "state": "CONFIRMED",
            "blockers": list(dict.fromkeys([*signal["blockers"], "REVIEWED_FACT_REQUIRED"]))}
    return signal


def _buy_suspension_status(work, plan, now, current, *, expected_revision=None):
    """Read guard-only admission and native suppression facts; never acquire or write."""
    from trade_plan_monitor.state.activation_history import (
        resolve_buy_suspension_context,
        suspension_plan,
    )

    context = None
    try:
        context = resolve_buy_suspension_context(work.plans, plan.symbol, work=work)
        if context.owner is not None and getattr(plan, "buy_suspension", None) != (
                suspension_plan(context.owner).buy_suspension):
            raise ValueError("active policy dropped or changed its inherited guard")
        allowed = (current(work, plan, expected_revision=expected_revision) is True
                   if callable(current) else plan.schema_version != 10
                   and getattr(plan, "buy_suspension", None) is None)
        if (context.strategy_effective_from is not None
                and now < context.strategy_effective_from):
            allowed = False
    except ValueError:
        allowed = False
    if getattr(plan, "buy_suspension", None) is None and allowed:
        return True, False, {}
    owner = None if context is None or context.owner is None else context.owner.id
    try:
        row = None if owner is None else work.daily.get_buy_suspension(
            symbol=plan.symbol, owner_plan_version_id=owner)
    except ValueError:
        row = None
        allowed = False
    latched = row is not None and row["state"].outcome == "LATCHED"
    from trade_plan_monitor.runtime.recovery import buy_suspension_target

    days = work.references.list_trading_days(plan.market, now.date(), now.date())
    if days and (not days[0].is_open or now.time() < time(9, 30)):
        days += work.references.list_trading_days(plan.market,
            days[0].previous_trade_date, days[0].previous_trade_date)
    target = buy_suspension_target(now, days)
    facts = {"buy_suspension_owner_plan_version_id": owner,
             "buy_suspension_revision": None if row is None else row["revision"],
             "buy_suspension_target": None if target is None else target.isoformat()}
    if not allowed:
        facts["buy_suspension_blocker"] = (
            "BUY_SUSPENSION_LATCHED" if latched else "BUY_SUSPENSION_UNVERIFIED")
        facts["buy_suspension_skipped_rules"] = [
            rule.rule_id for rule in plan.ordinary_rules if rule.side == "BUY"]
    return allowed, latched, facts


def _facts_at_cutoff(rows, *, plan_version_id, content_hash, cutoff):
    """Read the bound plan's facts as of this evaluation's inclusive cutoff."""
    return tuple(
        {**row["payload"], "id": row["id"]}
        for row in rows
        if row["payload"]["plan_version_id"] == plan_version_id
        and row["payload"]["content_hash"] == content_hash
        and datetime.fromisoformat(row["payload"]["verified_at"]) <= cutoff
        and datetime.fromisoformat(row["payload"]["available_at"]) <= cutoff
    )


def _same_day_completion(repo, plan, version_id, review_id, rows, target):
    """Bind the one prior tranche to its receipt, without changing stored SIGNAL bytes."""
    if target is None or not isinstance(plan, UnifiedTradePlan):
        return {}
    prior_id = next((
        rule.independent_signal.prior_rule_id for rule in plan.ordinary_rules
        if isinstance(rule.independent_signal, AfterRuleCompleted)
        and rule.confirmation.kind == "COMPLETED_BAR_CLOSE"
    ), None)
    if prior_id is None:
        return {}
    prior = next(rule for rule in plan.ordinary_rules if rule.rule_id == prior_id)
    # Reversal preserves the original receipt but invalidates its signal.
    candidates = [row for row in rows if row["payload"]["rule_id"] == prior_id
                  and row["payload"]["plan_version_id"] == version_id
                  and row["payload"]["state"] == "SIMULATED"]
    if len(candidates) != 1:
        return {}
    row, = candidates
    signal = row["payload"]
    if (signal["execution_date"] != str(target.date()) or signal["review_id"] != review_id
            or row["id"] != signal["signal_id"] or row["lineage"] != plan.plan_id
            or signal["lineage"] != plan.plan_id or signal["side"] != prior.side
            or signal.get("occurrence_mode") != "ONCE_PER_RULE"
            or not signal["simulated_qty"] == signal["planned_qty"] > 0
            or not entry_quantity_matches(plan, prior, signal)):
        return {}

    from sqlalchemy import func, select

    from trade_plan_monitor.state.daily_models import DailyRecord

    ids = repo.session.scalars(select(DailyRecord.id).where(
        DailyRecord.kind == "SIMULATION", DailyRecord.symbol == plan.symbol,
        DailyRecord.lineage == plan.plan_id,
        func.json_extract(DailyRecord.payload_json, "$.plan_version_id") == version_id,
        func.json_extract(DailyRecord.payload_json, "$.signal_id") == row["id"],
    ).limit(2)).all()
    if len(ids) != 1:
        return {}
    receipt = repo.get(ids[0])
    fill = receipt["payload"]
    if (receipt["revision"] != 1 or fill["simulation_id"] != receipt["id"]
            or fill["cause_id"] != row["id"] or fill["cause_revision"] >= row["revision"]
            or fill["side"] != prior.side or fill["quantity"] != signal["planned_qty"]
            or datetime.fromisoformat(fill["simulated_at"]).date() != target.date()):
        return {}
    return {row["id"]: fill["simulated_at"]}


def _minute_condition_facts(plan, rule, version_id, inputs, facts):
    """Select testimony for this input bucket; recorded SQL still gates actions."""
    selected = [fact for fact in facts if "reviewed_fact_target" not in fact]
    if (inputs.minute_target is None or not inputs.five_minute_bars
            or inputs.five_minute_bars[-1].symbol != plan.symbol):
        return tuple(selected)
    ends = expected_five_minute_ends(inputs.minute_target)
    minutes = tuple(value for value in inputs.minute_prefix if value.bar_end in ends)
    observation = dict(bar_end=inputs.minute_target.isoformat(),
        source_hash=reviewed_fact_observation_source_hash(minutes, inputs.five_minute_bars[-1]))
    for fact in facts:
        if ("reviewed_fact_target" not in fact
                or fact.get("reviewed_fact_observation") != observation):
            continue
        try:
            ref = resolve_reviewed_fact_target(plan, fact["reviewed_fact_target"],
                                               plan_version_id=version_id)
        except (TypeError, ValueError):
            continue
        if (ref.owner_kind == "ORDINARY_RULE" and ref.owner_id == rule.rule_id
                and ref.validity_scope == "TRADE_DATE"
                and json.loads(ref.observation_context)["purpose"] == "ORDINARY_CONFIRMATION"):
            selected.append(fact)
    return tuple(selected)


class DailyRuntimeInputs(DailyValue):
    linked_index: MarketIndexSnapshot | None = None
    confirmation_index: MarketIndexSnapshot | None = Field(
        default=None, exclude_if=lambda value: value is None)
    qfq_factor_evidence: dict[str, JsonValue] | None = Field(
        default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def qfq_window_identity(self):
        proof = self.qfq_factor_evidence
        if proof is None:
            return self
        if proof.get("contract") != QFQ_FACTOR_CONTRACT:
            raise ValueError("unknown daily factor evidence contract")
        if proof.get("blocker") is not None and not isinstance(proof["blocker"], str):
            raise ValueError("invalid daily factor blocker")
        if self.series is not None and (
            proof.get("blocker") is not None
            or proof.get("symbol") != self.series.symbol
            or proof.get("anchor_date") != str(self.series.adjustment_as_of)
            or proof.get("window_start") != str(self.series.bars[0].trade_date)
            or proof.get("window_end") != str(self.series.bars[-1].trade_date)
            or proof.get("cutoff") != self.series.cutoff.isoformat()
        ):
            raise ValueError("daily factor evidence does not match the series")
        return self

    @field_validator("linked_index", "confirmation_index", mode="before")
    @classmethod
    def index_json(cls, value):
        if isinstance(value, dict):
            return (MarketIndexSnapshot.model_validate_json(json.dumps(value))
                    if isinstance(value.get("decision_cutoff"), str)
                    else MarketIndexSnapshot.model_validate(value))
        return value

    evaluated_at: ShanghaiDatetime
    official_trade_date: date | None
    series: DailySeries | None
    route_stop_nominal_close: DailyBar | None = Field(default=None, exclude_if=lambda v: v is None)
    official_revocation_closes: tuple[DailyBar, ...] = Field(
        default=(), max_length=2, exclude_if=lambda values: not values)
    # The production calendar is bounded to 3000 history days plus 32 future
    # days (inclusive). Keep this proof complete for recovery/next-session timing;
    # each separate DailySeries still carries only its own <=1000-date window.
    session_dates: tuple[date, ...] = Field(max_length=3033)
    suspended_dates: tuple[date, ...] = Field(max_length=3033)
    quote: DailyExecutionQuote | None
    session_open: OfficialSessionOpen | None = Field(default=None, exclude_if=lambda v: v is None)
    data_blockers: tuple[str, ...] = Field(max_length=20)
    minute_prefix: tuple[MinuteBar, ...] = Field(default=(), max_length=240)
    five_minute_bars: tuple[FiveMinuteBar, ...] = Field(default=(), max_length=1000)
    trading_calendar: tuple[TradingDay, ...] = Field(default=(), max_length=3033)
    minute_target: ShanghaiDatetime | None = None
    runtime_generation: str | None = None
    buy_suspension_revision: int | None = Field(
        default=None, exclude_if=lambda value: value is None)

    @field_validator("route_stop_nominal_close", mode="before")
    @classmethod
    def nominal_close_json(cls, value):
        if isinstance(value, dict) and isinstance(value.get("trade_date"), str):
            return DailyBar.model_validate_json(json.dumps(value))
        return value

    @model_validator(mode="after")
    def exact_minute_evidence(self):
        if self.minute_target is None:
            if self.minute_prefix or self.five_minute_bars:
                raise ValueError("minute evidence requires its exact completed target")
            return self
        if self.minute_target > self.evaluated_at:
            raise ValueError("minute target follows evaluation")
        if self.five_minute_bars:
            expected = expected_five_minute_ends(self.minute_target)
            ends = tuple(m.bar_end for m in self.minute_prefix)
            if (ends != tuple(sorted(set(ends))) or not set(expected).issubset(ends)
                or any(m.bar_end > self.minute_target or m.received_at > self.evaluated_at
                    for m in self.minute_prefix)):
                raise ValueError("minute conditions require their complete available source bucket")
            symbols = {m.symbol for m in self.minute_prefix}
            if len(symbols) != 1 or any(b.symbol not in symbols for b in self.five_minute_bars):
                raise ValueError("minute evidence symbol mismatch")
            ends = tuple(b.bar_end for b in self.five_minute_bars)
            if ends != tuple(sorted(set(ends))) or ends[-1] != self.minute_target:
                raise ValueError("minute history must end at the exact ordered target")
            expected_bucket = expected_five_minute_ends(self.minute_target)
            selected = tuple(m for m in self.minute_prefix if m.bar_end in expected_bucket)
            if (
                aggregate_five_minute_bar(selected, bucket_end=self.minute_target, is_open=True)
                != self.five_minute_bars[-1]
            ):
                raise ValueError("minute close must agree with exact normalized source minutes")
        return self


class DailyActivationChangedError(ValueError):
    """A reviewed activation changed between source acquisition and commit."""


class DailyRuntimeCycleResult(DailyValue):
    symbol: str
    plan_hash: str
    activation_revision: int
    evaluated_at: ShanghaiDatetime
    duplicate: bool
    snapshot: dict
    event_ids: tuple[str, ...]
    evaluation_id: str | None = None


def _eligible(plan, day):
    return activation_is_eligible_on(plan.activation, day)


def _alert_only(plan):
    return (isinstance(plan, UnifiedTradePlan) and bool(plan.alert_rules)
            and not plan.ordinary_rules and not plan.risk_branches)


def _alert_inventory(symbol):
    return {"symbol": symbol, "revision": 0, "known": False,
            "total_qty": None, "core_qty": None, "tactical_qty": None,
            "sellable_core": None, "sellable_tactical": None}


def _legacy_route_close(snapshot, active, identity):
    """Find a definite pre-upgrade comparison in one owned evaluation."""
    if (snapshot.get("plan_version_id") != active.plan_version_id
            or snapshot.get("activation_revision") != active.revision
            or not snapshot.get("daily_evidence")):
        return None
    prior = next((risk for risk in snapshot["risks"] if risk_identity(risk) == identity), None)
    if prior is None or prior["status"] != "CLEAR" or prior["blockers"]:
        return None
    return snapshot["daily_evidence"]["bars"][-1]["trade_date"]


def _recover_legacy_route_close(work, plan, active, branch, previous):
    identity = risk_identity(branch)
    state = next((risk for risk in previous if risk_identity(risk) == identity), None)
    if (state is None or state["status"] != "CLEAR" or state["blockers"]
            or state.get("last_evaluated_route_close") is not None):
        return previous
    head = work.daily.get("evaluation-head-" + plan.symbol)
    close_day = None if head is None else _legacy_route_close(head["payload"], active, identity)
    if close_day is None:
        records = work.daily.iter_records(
            symbol=plan.symbol, kind="EVALUATION", lineage=plan.plan_id)
        close_day = max((day for row in records
                         if (day := _legacy_route_close(row["payload"], active, identity))),
                        default=None)
    if close_day is None:
        return previous
    return tuple({**risk, "last_evaluated_route_close": close_day}
                 if risk is state else risk for risk in previous)


def minute_source_current(session, snapshot, now, *, required_history=None):
    """Keep every consumed five-minute bar tied to its persisted source minutes."""
    raw_target = snapshot.get("minute_target")
    if raw_target is None:
        return required_history is None
    try:
        target = datetime.fromisoformat(raw_target)
        expected = expected_five_minute_ends(target)
        recorded = tuple(MinuteBar.model_validate_json(json.dumps(value))
            for value in snapshot.get("minute_prefix", ()))
        if tuple(bar.bar_end for bar in recorded) != expected:
            return False
        bars = tuple(FiveMinuteBar.model_validate_json(json.dumps(value))
            for value in snapshot.get("five_minute_bars", ()))
        if required_history is not None:
            if len(bars) < required_history + 1:
                return False
            bars = bars[-(required_history + 1):]
        if not bars or bars[-1].bar_end != target or len(bars) > 501:
            return False
        history = MarketHistoryRepository(session)
        persisted = history.list_minutes(snapshot["symbol"],
            start=expected_five_minute_ends(bars[0].bar_end)[0], end=target)
        by_end = {bar.bar_end: bar for bar in persisted if bar.received_at <= now}
        if tuple(by_end.get(end) for end in expected) != recorded:
            return False
        prior = history.list_five_minute(snapshot["symbol"],
            start=bars[0].bar_end, end=target - timedelta(minutes=1),
            formula_version="ta-v1") if len(bars) > 1 else ()
        stored = {bar.bar_end: bar for bar in prior}
        for bar in bars:
            source = tuple(by_end.get(end) for end in expected_five_minute_ends(bar.bar_end))
            if any(item is None for item in source):
                return False
            aggregate = aggregate_five_minute_bar(source, bucket_end=bar.bar_end, is_open=True)
            if aggregate is None or aggregate != bar:
                return False
            if (bar.bar_end != target
                and (stored.get(bar.bar_end) is None or
                    stored[bar.bar_end].model_dump(mode="json") != bar.model_dump(mode="json"))):
                return False
        return True
    except (KeyError, TypeError, ValueError):
        return False


def _action_source(work, version_id, *, cause_id=None, reader=None, activation_revision=None):
    """Read a transaction-local basis; a rejected source remains observable."""
    from trade_plan_monitor.state.source_action_authority import require_source_action_authority
    from trade_plan_monitor.state.source_coverage_authority import SourceCoverageAuthorityError

    try:
        basis = (require_source_action_authority(work, version_id, cause_id=cause_id)
                 if reader is None else reader(work, version_id, cause_id=cause_id))
    except SourceCoverageAuthorityError as error:
        return None, {"blocker": error.reason}
    if reader is not None:
        if (basis is None or getattr(basis, "basis", None) != "REPLAY_OBSERVATION"
                or hasattr(basis, "coverage_complete")
                or hasattr(basis, "status")
                or getattr(basis, "coverage_evidence_hash", None) is not None
                or type(getattr(basis, "risk_rows", None)) is not tuple):
            return None, {"blocker": "SOURCE_COVERAGE_REQUIRED"}
    if (getattr(basis, "plan_version_id", None) != version_id
            or type(getattr(basis, "activation_revision", None)) is not int
            or basis.activation_revision != activation_revision):
        return None, {"blocker": "SOURCE_COVERAGE_STALE"}
    if reader is not None:
        return basis, {"basis": "REPLAY_OBSERVATION"}
    return basis, {
        "basis": basis.basis,
        "coverage_evidence_hash": basis.coverage_evidence_hash,
        "cutover_evidence_hash": basis.cutover_evidence_hash,
        "risk_revisions": [(row["id"], row["revision"]) for row in basis.risk_rows],
    }


def _ordinary_source(work, version_id, *, reader=None, activation_revision=None):
    """Include the exact current generation even when the assessment is unchanged."""
    from sqlalchemy.exc import SQLAlchemyError

    from trade_plan_monitor.state.repositories import RepositoryError
    from trade_plan_monitor.state.source_coverage_store import SourceCoverageStore

    basis, generation = _action_source(work, version_id, reader=reader,
                                       activation_revision=activation_revision)
    if reader is not None:
        return basis, generation
    if generation.get("blocker") not in {
        "SOURCE_COVERAGE_UPGRADE_REQUIRED", "SOURCE_COVERAGE_INTEGRITY",
        "SOURCE_COVERAGE_LIMIT_EXCEEDED",
    }:
        try:
            stored = SourceCoverageStore(work.daily.session).latest(version_id)
        except (RepositoryError, SQLAlchemyError):
            return None, {"blocker": "SOURCE_COVERAGE_INTEGRITY"}
        generation["coverage_bundle_hash"] = None if stored is None else stored.evidence_hash
        generation["coverage_revision"] = None if stored is None else stored.revision
    return basis, generation


def _risk_sources(work, version_id, rows, *, reader=None, activation_revision=None):
    """Only actual validated causes can contribute to a newly offered risk exit."""
    rows = tuple(rows)
    validated, generations, blockers = set(), [], []
    for row in rows:
        if row["payload"]["status"] != "CONFIRMED" or row["id"] in validated:
            continue
        basis, generation = _action_source(work, version_id, cause_id=row["id"], reader=reader,
                                           activation_revision=activation_revision)
        generations.append({"cause_id": row["id"], **generation})
        if basis is None:
            blockers.append({"cause_id": row["id"], "reason": generation["blocker"]})
        else:
            validated.update(item["id"] for item in basis.risk_rows)
    return tuple(row for row in rows if row["id"] in validated
                 and row["payload"]["status"] == "CONFIRMED"), generations, blockers


class DailyRuntimeEvaluationService:
    def __init__(
        self,
        unit_of_work_factory,
        *,
        prepare_inputs: Callable | None = None,
        committed_event_publisher=None,
        committed_result_observer=None,
        clock=None,
        commit_admission=None,
        event_id_factory: Callable[[str], UUID] | None = None,
        _source_authority_reader=None,
        buy_suspension_current=None,
    ):
        self._work = unit_of_work_factory
        self._prepare = prepare_inputs
        self._publish = committed_event_publisher
        self._observe = committed_result_observer
        self._clock = clock
        self._admission = commit_admission
        self._event_id = event_id_factory or (lambda _key: uuid4())
        self._source_authority_reader = _source_authority_reader
        self._current_inputs = {}
        self._buy_suspension_current = buy_suspension_current

    def _binding(self, work, plan):
        active, binding, _ = self._binding_with_version(work, plan)
        return active, binding

    def _binding_with_version(self, work, plan):
        active = work.plans.get_active(plan.symbol)
        if active is None:
            raise ValueError("daily plan is not active")
        version = work.plans.get_version_details(active.plan_version_id)
        review = work.daily.get("review-" + active.plan_version_id)
        if version is None or version.plan_hash != plan_sha256(plan) or review is None:
            raise ValueError("daily plan/review binding changed")
        binding = review["payload"]
        if not binding.get("confirmed") or binding["content_hash"] != daily_plan_content_sha256(
            plan
        ):
            raise ValueError("daily content is not currently reviewed")
        return active, binding, version

    async def run_minute_observations(
        self, *, plan, context, evaluated_at, expected_activation_revision,
    ):
        """Enqueue the first verified threshold hit per rule/day without advancing trade state."""
        rules = minute_rules(plan)
        if (not rules or self._source_authority_reader is not None
                or context.symbol != plan.symbol or not context.health.actionable
                or context.health.observed_at != evaluated_at
                or context.health.data_health.latest_bar_end != context.bar_end):
            return ()
        target = context.bar_end
        observed = next((m for m in context.minutes if m.bar_end == target), None)
        if observed is None:
            return ()
        hits = [(r, evidence) for r in rules
                if (evidence := minute_evidence(r.condition, observed)) is not None]
        if not hits:
            return ()
        event_ids = []
        with self._work() as work:
            work.daily.lock_symbol(plan.symbol)
            active = work.plans.get_active(plan.symbol)
            if active is None or active.revision != expected_activation_revision:
                return ()
            try:
                active, binding = self._binding(work, plan)
            except ValueError:
                return ()
            if persisted_minute(work.daily.session, plan, active, target, evaluated_at) != observed:
                return ()
            basis, _ = _action_source(
                work, active.plan_version_id, activation_revision=active.revision
            )
            if basis is None or basis.basis != "CURRENT":
                return ()
            for rule, evidence in hits:
                event_id = self._enqueue(
                    work, plan, active, binding, evaluated_at,
                    cause_id=observation_cause(active.plan_version_id, rule.rule_id, target.date()),
                    side="REMINDER", quantity=None, simulated=0, confirmed=target.date(),
                    execution=None, scope=None, evidence=[evidence],
                    rule_id=rule.rule_id, alert_kind=rule.kind,
                )
                if event_id is not None:
                    event_ids.append(event_id)
            if self._admission is not None and not self._admission():
                raise RuntimeError("daily runtime commit admission changed")
            work.commit()
        await self._publish_events(event_ids)
        return tuple(event_ids)

    async def run_target(
        self,
        *,
        plan,
        evaluated_at,
        official_trade_date=None,
        minutes=(),
        expected_activation_revision=None,
    ):
        if minute_only(plan):
            return None
        if self._prepare is None:
            raise RuntimeError("daily provider adapter is not composed")
        with self._work() as work:
            if expected_activation_revision is not None:
                current = work.plans.get_active(plan.symbol)
                if current is None or current.revision != expected_activation_revision:
                    return None
            active, _ = self._binding(work, plan)
            revision = active.revision
            if (before_first_close(plan, active.activated_at, official_trade_date)
                    and is_close_only(plan)
                    and not DailyAccounting(work.daily).has_latched_risk(plan.symbol)):
                return None
            if (
                expected_activation_revision is not None
                and revision != expected_activation_revision
            ):
                return None
            unsupported = (None if _alert_only(plan)
                else DailyAccounting(work.daily).legacy_reason(plan.symbol))
        if unsupported:
            try:
                return self.run_inputs(
                    plan=plan,
                    inputs=DailyRuntimeInputs(
                        evaluated_at=evaluated_at,
                        official_trade_date=None,
                        series=None,
                        session_dates=(),
                        suspended_dates=(),
                        quote=None,
                        data_blockers=(unsupported,),
                    ),
                    expected_activation_revision=revision,
                )
            except DailyActivationChangedError:
                return None
        inputs = await self._prepare(plan, evaluated_at, official_trade_date, minutes)
        try:
            result = self.run_inputs(plan=plan, inputs=inputs,
                expected_activation_revision=revision)
        except DailyActivationChangedError:
            return None
        await self._publish_events(result.event_ids)
        return result

    async def reevaluate_version(self, version_id):
        """Human facts reuse fresh certified inputs and recheck the active binding."""
        from sqlalchemy import select

        from trade_plan_monitor.domain.plan_codec import load_plan_json
        from trade_plan_monitor.state.models import TradingCalendar

        with self._work() as work:
            details = work.plans.get_version_details(str(version_id))
            if details is None:
                return None
            active = work.plans.get_active(details.symbol)
            if active is None or active.plan_version_id != details.id:
                return None
            plan = load_plan_json(details.payload_json)
            if not isinstance(plan, DailyTradePlan) or minute_only(plan):
                return None
            now = self._clock()
            if not _alert_only(plan) and DailyAccounting(work.daily).legacy_reason(plan.symbol):
                return None
            if (plan.activation.mode == "FROM_TRADING_DAY" and not _eligible(plan, now.date())
                    and (_alert_only(plan)
                         or not DailyAccounting(work.daily).has_latched_risk(plan.symbol))):
                # Recording opening holdings may precede this plan's effective date.
                return None
            head = work.daily.get("evaluation-head-" + plan.symbol)
            data = {} if head is None else head["payload"]
            if (is_close_only(plan) and data.get("official_trade_date")
                    and before_first_close(plan, active.activated_at,
                                           date.fromisoformat(data["official_trade_date"]))
                    and not DailyAccounting(work.daily).has_latched_risk(plan.symbol)):
                # A previous process may have persisted a pre-activation attempt.
                return None
            series = (
                None
                if data.get("daily_evidence") is None
                else DailySeries.model_validate(data["daily_evidence"])
            )
            calendars = work.daily.session.scalars(
                select(TradingCalendar)
                .where(
                    TradingCalendar.exchange == plan.market,
                    TradingCalendar.cal_date >= now.date() - timedelta(days=3000),
                    TradingCalendar.cal_date <= now.date() + timedelta(days=32),
                )
                .order_by(TradingCalendar.cal_date)
            ).all()
            sessions = tuple(c.cal_date for c in calendars if c.is_open)
            trading_calendar = tuple(TradingDay(exchange=c.exchange, cal_date=c.cal_date,
                is_open=c.is_open, previous_trade_date=c.previous_trade_date) for c in calendars)
            facts = tuple(
                r["payload"]
                for r in work.daily.list(symbol=plan.symbol, kind="FACT")
                if r["payload"]["plan_version_id"] == details.id
                and r["payload"]["content_hash"] == details.content_hash
                and "reviewed_fact_target" not in r["payload"]
            )
            suspended = tuple(
                date.fromisoformat(f["trade_date"])
                for f in facts
                if f["kind"] == "FULL_SESSION_SUSPENSION"
            )
            quote = None
            if data.get("quote") is not None:
                verified = any(
                    f["kind"] == "TRADABILITY" and f["trade_date"] == str(now.date()) for f in facts
                )
                try:
                    quote = DailyExecutionQuote.model_validate(
                        {
                            **data["quote"],
                            "evaluated_at": now,
                            "special_state_verified": verified,
                            "tradable": now.date() in sessions and now.date() not in suspended,
                        }
                    )
                except ValueError:
                    pass
        inputs = DailyRuntimeInputs(
            evaluated_at=now,
            official_trade_date=None if series is None else series.bars[-1].trade_date,
            series=series,
            route_stop_nominal_close=data.get("route_stop_nominal_close"),
            session_dates=sessions,
            suspended_dates=suspended,
            quote=quote,
            session_open=current_session_open(data.get("session_open"),
                                              symbol=plan.symbol, evaluated_at=now),
            data_blockers=() if quote is not None else ("CURRENT_TRADABILITY_OR_QUOTE_MISSING",),
            minute_target=None
            if data.get("minute_target") is None
            else datetime.fromisoformat(data["minute_target"]),
            minute_prefix=tuple(
                MinuteBar.model_validate_json(json.dumps(m))
                for m in data.get("minute_prefix", ())
            ),
            five_minute_bars=tuple(
                FiveMinuteBar.model_validate_json(json.dumps(b))
                for b in data.get("five_minute_bars", ())
            ),
            trading_calendar=trading_calendar,
            runtime_generation=data.get("runtime_generation"),
            linked_index=data.get("linked_index_source"),
            qfq_factor_evidence=data.get("qfq_factor_evidence"),
            buy_suspension_revision=data.get("buy_suspension_revision"),
        )
        try:
            result = self.run_inputs(
                plan=plan, inputs=inputs, expected_activation_revision=active.revision
            )
        except DailyActivationChangedError:
            # The command already committed. Stale local inputs grant no new
            # action; the next owned acquisition captures a new revision.
            return None
        await self._publish_events(result.event_ids)
        return result

    async def _publish_events(self, event_ids):
        from inspect import isawaitable

        if self._publish is not None:
            for identity in event_ids:
                with self._work() as work:
                    event = work.events.get(UUID(identity))
                if event is not None:
                    sent = self._publish(event)
                    if isawaitable(sent):
                        await sent

    def run_inputs(
        self, *, plan: DailyTradePlan | UnifiedTradePlan, inputs: DailyRuntimeInputs,
        expected_activation_revision=None,
        ordinary_authority_ended=False,
        allow_ineligible_observation=False,
    ):
        inputs = DailyRuntimeInputs.model_validate(inputs.model_dump())
        now = inputs.evaluated_at
        index_gated = any(getattr(rule, "confirmation_index_gate", None) is not None
                          for rule in plan.ordinary_rules)
        confirmation_index = inputs.confirmation_index if index_gated else None
        if confirmation_index is not None:
            from trade_plan_monitor.market_index.canonical import (
                validate_market_index_snapshot_integrity,
            )

            try:
                validate_market_index_snapshot_integrity(confirmation_index)
            except (TypeError, ValueError):
                confirmation_index = None
        session_open = (
            current_session_open(inputs.session_open, symbol=plan.symbol, evaluated_at=now)
            if any(getattr(rule, "execution_open_max_fen", None) is not None
                   for rule in plan.ordinary_rules) else None
        )
        series = inputs.series
        qfq_evidence = inputs.qfq_factor_evidence
        qfq_blocker = None if qfq_evidence is None else qfq_evidence.get("blocker")
        data_blockers = list(inputs.data_blockers)
        if qfq_blocker is not None and qfq_blocker not in data_blockers:
            data_blockers.append(qfq_blocker)
        if series is not None and series.cutoff > now:
            raise ValueError("daily series cutoff follows evaluation")
        quote = inputs.quote
        if quote is not None:
            quote = quote.model_copy(update={"evaluated_at": now})
            if quote.symbol != plan.symbol:
                raise ValueError("quote symbol mismatch")
        if series is not None and series.symbol != plan.symbol:
            raise ValueError("daily series symbol mismatch")
        official = inputs.official_trade_date
        nominal_bar = inputs.route_stop_nominal_close
        nominal_close = (None if nominal_bar is None else
                         route_stop_close_values(nominal_bar, series, official))
        with self._work() as work:
            work.daily.lock_symbol(plan.symbol)
            if expected_activation_revision is not None:
                current = work.plans.get_active(plan.symbol)
                if current is None or current.revision != expected_activation_revision:
                    raise DailyActivationChangedError(
                        "daily activation changed during acquisition")
            active, binding, version = self._binding_with_version(work, plan)
            effective_start = first_close_date(plan, active.activated_at)
            if official is not None and official < effective_start:
                official = None
                nominal_close = None
            if (
                expected_activation_revision is not None
                and active.revision != expected_activation_revision
            ):
                raise DailyActivationChangedError("daily activation changed during acquisition")
            if getattr(plan, "buy_suspension", None) is not None:
                from trade_plan_monitor.state.activation_history import (
                    resolve_buy_suspension_context,
                )

                context = resolve_buy_suspension_context(work.plans, plan.symbol)
                guard = work.daily.get_buy_suspension(symbol=plan.symbol,
                    owner_plan_version_id=context.owner.id) if context.owner is not None else None
                # Absence captured as absence is unverified, not a whole-cycle
                # failure. A real revision change still fences stale inputs.
                actual_revision = None if guard is None else guard["revision"]
                if actual_revision != inputs.buy_suspension_revision:
                    raise DailyActivationChangedError("suspension changed during acquisition")
            buy_allowed, buy_latched, suspension_facts = _buy_suspension_status(
                work, plan, max(now, self._clock()) if callable(self._clock) else now,
                self._buy_suspension_current,
                expected_revision=inputs.buy_suspension_revision)
            price_basis_evidence = None
            if qfq_evidence is not None and qfq_blocker is None:
                if (binding.get("review_id"), binding.get("review_revision"),
                    binding.get("source_hash"), binding.get("evidence_hash")) != (
                        version.review_id, version.review_revision,
                        version.source_hash, version.review_evidence_hash):
                    raise ValueError("daily nominal price basis has no exact reviewed source")
                price_basis_evidence = build_nominal_price_basis_evidence(
                    qfq_evidence, plan_activation=plan.activation,
                    source_text=version.source_text, source_hash=version.source_hash,
                    review_id=version.review_id, review_confirmed_at=version.review_confirmed_at,
                    evaluated_at=now,
                )
            corporate_action = bool(
                price_basis_evidence and price_basis_evidence["corporate_action_dates"])
            review_rules = nominal_price_review_rules(plan, corporate_action)
            ordinary_eligible = _eligible(plan, now.date()) and not ordinary_authority_ended
            accounting = DailyAccounting(work.daily)
            legacy_reason = None if _alert_only(plan) else accounting.legacy_reason(plan.symbol)
            historical_risks = (
                work.daily.list(symbol=plan.symbol, kind="RISK")
                if not _alert_only(plan)
                and not legacy_reason
                else ()
            )
            maintain_risk = any(
                r["payload"]["status"] in {"PENDING", "CONFIRMED", "FULFILLED"}
                or r["payload"].get("reassessment_id")
                for r in historical_risks
            )
            if (not ordinary_eligible and not maintain_risk and not ordinary_authority_ended
                and not allow_ineligible_observation) or (
                self._admission is not None and not self._admission()
            ):
                raise ValueError("daily runtime commit admission is closed")
            if legacy_reason:
                return DailyRuntimeCycleResult(
                    symbol=plan.symbol,
                    plan_hash=plan_sha256(plan),
                    activation_revision=active.revision,
                    evaluated_at=now,
                    duplicate=False,
                    snapshot={
                        "status": "UNSUPPORTED",
                        "reason": "DAILY_SIMULATION_LEGACY_DATA_UNSUPPORTED",
                        "risks": list(accounting.obsolete_risks(plan.symbol)),
                    },
                    event_ids=(),
                )
            inventory = (_alert_inventory(plan.symbol) if _alert_only(plan)
                else accounting.snapshot(plan.symbol, now.date()))
            capital_inputs = None
            if plan.schema_version == 9:
                from trade_plan_monitor.state.p3_current import current_capital_inputs
                capital_inputs = current_capital_inputs(accounting, plan.symbol, now)
            lots = accounting.lots(plan.symbol, now.date())
            fact_rows = work.daily.list(symbol=plan.symbol, kind="FACT")
            facts = _facts_at_cutoff(
                fact_rows, plan_version_id=active.plan_version_id,
                content_hash=binding["content_hash"], cutoff=now,
            )
            eligible_ids = {f["id"] for f in facts}
            condition_facts = (facts if self._source_authority_reader is None
                               and plan.schema_version in {5, 10} else None)
            # Keep new condition testimony out of every existing flat/control
            # consumer, including the separate frozen/replay observation path.
            facts = tuple(f for f in facts if "reviewed_fact_target" not in f)
            if self._source_authority_reader is None:
                facts = filter_unbound_facts(plan, facts)
            risk_rows = (() if _alert_only(plan)
                else work.daily.list(symbol=plan.symbol, kind="RISK"))
            version_buy_locked = risk_exit_buy_locked(work.daily, plan, active.plan_version_id, now)
            ordinary_source, source_generation = (None, {}) if _alert_only(plan) else (
                _ordinary_source(work, active.plan_version_id,
                    reader=self._source_authority_reader, activation_revision=active.revision))
            revocation_blockers = rule_revocation_blockers(work.daily.session, plan,
                active.plan_version_id, now,
                record=ordinary_source is not None and self._source_authority_reader is None,
                acquired_closes=inputs.official_revocation_closes,
                suspended_dates=inputs.suspended_dates)
            source_blockers = ([source_generation["blocker"]]
                if "blocker" in source_generation else [])
            _, risk_source_generation, risk_source_denied = _risk_sources(work,
                active.plan_version_id, risk_rows, reader=self._source_authority_reader,
                activation_revision=active.revision)
            replay_observation = (self._source_authority_reader is not None
                and ordinary_source is not None and not risk_source_denied)
            target = {
                **({"version_buy_locked": True} if version_buy_locked else {}),
                **({"rule_revocation_blockers": revocation_blockers}
                   if revocation_blockers else {}),
                **({"buy_suspension_allowed": buy_allowed,
                    "buy_suspension_current_target": suspension_facts.get("buy_suspension_target")}
                   if suspension_facts else {}),
                **({"buy_suspension_revision": inputs.buy_suspension_revision}
                   if getattr(plan, "buy_suspension", None) is not None else {}),
                **({"capital_inputs": capital_inputs} if capital_inputs is not None else {}),
                "plan_hash": plan_sha256(plan),
                "activation_revision": active.revision,
                "review_id": binding["review_id"],
                "target": now.isoformat(),
                "official_trade_date": None if official is None else str(official),
                "quote": None if quote is None else quote.model_dump(mode="json"),
                **({"session_open": session_open.model_dump(mode="json")}
                   if session_open is not None else {}),
                "inventory_revision": inventory["revision"],
                "facts": [(r["id"], r["revision"]) for r in fact_rows if r["id"] in eligible_ids],
                "risk_revisions": [(r["id"], r["revision"]) for r in risk_rows],
                "basis": None if series is None else series.basis_id,
                "minute_target": None
                if inputs.minute_target is None
                else inputs.minute_target.isoformat(),
                "minute_prefix": [m.model_dump(mode="json") for m in inputs.minute_prefix],
                "daily_evidence": None
                if series is None
                else daily_hash("daily-series-v1", series.model_dump(mode="json")),
                **({"source_generation": {"ordinary": source_generation,
                    "risks": risk_source_generation}}
                   if not _alert_only(plan) and not replay_observation else {}),
            }
            if index_gated:
                target["confirmation_index"] = (
                    None if confirmation_index is None else confirmation_index.snapshot_hash)
            if qfq_evidence is not None:
                target["qfq_factor_evidence"] = daily_hash("qfq-factor-proof-v1", qfq_evidence)
            if price_basis_evidence is not None:
                target["nominal_price_basis_evidence"] = daily_hash(
                    "nominal-price-basis-v1", price_basis_evidence)
            if nominal_close is not None:
                target["route_stop_nominal_close"] = nominal_close[1]
            linked_source_current = True
            if isinstance(plan, MarketLinkedTradePlan):
                target["linked_index"] = (None if inputs.linked_index is None
                                          else inputs.linked_index.snapshot_hash)
                if inputs.linked_index is not None:
                    from trade_plan_monitor.market_index.canonical import (
                        validate_market_index_snapshot_integrity,
                    )
                    validate_market_index_snapshot_integrity(inputs.linked_index)
                    if (inputs.linked_index.index_code != plan.reference_market.index_code
                            or inputs.linked_index.observed_at > now):
                        raise ValueError("linked index identity or cutoff mismatch")
                    work.projections.put_market_index_snapshot(inputs.linked_index,
                        provider_content_revision=inputs.linked_index.revision)
                    head = work.projections.get_market_index_head(
                        mapping_version=inputs.linked_index.mapping_version,
                        index_code=inputs.linked_index.index_code,
                        decision_cutoff=inputs.linked_index.decision_cutoff,
                        request_set_hash=inputs.linked_index.request_set_hash)
                    # Re-evaluation may reuse a cached snapshot. It cannot roll
                    # back a correction already admitted by the owned collector.
                    if head is None or (
                        inputs.linked_index.revision != head.provider_content_revision
                        and inputs.linked_index.observed_at > head.snapshot.observed_at
                    ):
                        work.projections.advance_market_index_head(
                            inputs.linked_index,
                            provider_content_revision=inputs.linked_index.revision,
                            observed_at=inputs.linked_index.observed_at,
                        )
                    from trade_plan_monitor.state.market_linkage_authority import (
                        linked_index_current,
                    )

                    linked_source_current = linked_index_current(work.daily.session, {
                        "market_linkage": True,
                        "linked_index_source": inputs.linked_index.model_dump(mode="json"),
                    }, now)
                    target["linked_source_current"] = linked_source_current
            if ordinary_authority_ended:
                target["ordinary_authority_ended"] = True
            if plan.schema_version in {7, 8, 9}:
                target["exception_revisions"] = [
                    (row["id"], row["revision"]) for row in work.daily.list(
                        symbol=plan.symbol, kind="EXCEPTION_CANDIDATE")]
            from trade_plan_monitor.state.inventory_review import block_ordinary, latest_review

            review_event = latest_review(work.daily, plan.symbol) if plan.ordinary_rules else None
            if review_event is not None:
                target["inventory_review"] = review_event.id
            identity = daily_hash("daily-decision-result-v1", target)
            existing = work.daily.get(identity)
            if existing is not None:
                snapshot = existing["payload"]
                if self._source_authority_reader is None:
                    snapshot = {**snapshot, "signals": [
                        _fact_checked_signal(work, plan, signal)
                        for signal in snapshot.get("signals", ())]}
                    if (snapshot.get("next_action") == "CONFIRM_SIMULATED_TRADE"
                            and not any(s["executable_qty"] for s in snapshot["signals"])):
                        snapshot["next_action"] = "WAIT_FOR_VERIFIED_INPUT_OR_NEXT_SESSION"
                return DailyRuntimeCycleResult(
                    symbol=plan.symbol,
                    plan_hash=plan_sha256(plan),
                    activation_revision=active.revision,
                    evaluated_at=now,
                    duplicate=True,
                    snapshot=snapshot,
                    event_ids=(),
                )
            previous_risks = tuple(r["payload"] for r in risk_rows)
            # Filter decision dates before risk processing. Prefixes still include
            # every earlier bar needed to compute volume means and indicators.
            completed_series = (
                tuple(
                    series.model_copy(update={"bars": series.bars[: index + 1]})
                    for index, bar in enumerate(series.bars)
                    if bar.trade_date >= effective_start
                    and now >= datetime.combine(bar.trade_date, time(15), now.tzinfo)
                )
                if series is not None
                else ()
            )
            capture_risks = (isinstance(plan, UnifiedTradePlan) and self._observe is not None
                and inputs.runtime_generation is not None and self._source_authority_reader is None)
            risk_births = {}
            route_branch = next((branch for branch in plan.risk_branches
                                 if getattr(branch, "route_stop", None) is not None), None)
            route_stop = None if route_branch is None else route_branch.route_stop
            # A current anchor revalues every historical prefix. A filled-route
            # stop consumes only the newly targeted official close.
            route_close_target = (
                official if route_stop is not None and series is not None
                and series.bars[-1].trade_date == official
                and (nominal_close is not None or series.adjustment_as_of == official) else None
            )
            risks = (previous_risks if route_close_target is None else
                     _recover_legacy_route_close(work, plan, active, route_branch, previous_risks))
            held_entries = (() if route_close_target is None else held_entry_route_fills(
                work.daily, plan, active.plan_version_id, route_stop, lots,
                observed_date=now.date()))
            entry_history_blockers = set()
            session_predecessors = None
            if inputs.trading_calendar and any(
                getattr(branch, "execution_window", None) for branch in plan.risk_branches
            ):
                session_predecessors = {
                    day.cal_date: day.previous_trade_date for day in inputs.trading_calendar
                    if day.exchange == plan.market and day.is_open
                }
            for completed in completed_series or (None,):
                close_observations, new_births = [], []
                severe_branches = [b for b in plan.risk_branches if b.kind == "SEVERE_TECHNICAL"]
                severe_minute_target = (inputs.minute_target
                    if completed is not None and inputs.minute_target is not None
                    and inputs.minute_target.date() == completed.bars[-1].trade_date
                    else None)
                severe_evidence = ({risk_identity(severe): evaluate_unified_condition(
                    severe.condition, completed,
                    facts=facts, bars=inputs.five_minute_bars
                        if severe_minute_target is not None else (),
                    target=severe_minute_target,
                    trading_calendar=inputs.trading_calendar,
                    macd_min_observations=(500 if plan.monitoring is None
                        else plan.monitoring.macd_min_observations))
                    for severe in severe_branches}
                    if isinstance(plan, UnifiedTradePlan) else None)
                route_close = (route_close_target is not None and completed is not None
                               and completed.bars[-1].trade_date == route_close_target)
                entries = None
                if route_close:
                    entries = route_fills_at_close(held_entries, route_close_target)
                    if entries is None:
                        entry_history_blockers.add("ENTRY_ROUTE_HOLDING_HISTORY_UNVERIFIED")
                risks = advance_daily_risks(
                    plan,
                    previous=risks,
                    evaluated_at=now,
                    session_predecessors=session_predecessors,
                    close_date=None if completed is None else completed.bars[-1].trade_date,
                    close_fen=None if completed is None else completed.bars[-1].close,
                    basis_id=None if completed is None else completed.basis_id,
                    session_dates=inputs.session_dates,
                    suspended_dates=inputs.suspended_dates,
                    facts=facts,
                    effective_start_date=effective_start,
                    allow_new_causes=ordinary_eligible,
                    severe_evidence=severe_evidence,
                    entry_route_fills=entries,
                    allow_route_stop_close=route_close,
                    nominal_route_close=nominal_close if route_close else None,
                    **({"_evaluation_observer": close_observations.append}
                       if capture_risks else {}),
                    **({"_birth_observer": new_births.append}
                       if capture_risks or route_stop is not None else {}),
                )
                if not capture_risks:
                    new_births = [birth for birth in new_births
                                  if birth.entry_route_index is not None]
                if new_births:
                    born = {birth.risk_identity for birth in new_births}
                    for birth in new_births:
                        if birth.risk_identity in risk_births:
                            raise ValueError("risk cause must start at most once per evaluation")
                        risk_births[birth.risk_identity] = birth.model_dump(mode="json")
                    risks = tuple({**risk, "origin_evaluation_id": identity}
                        if risk_identity(risk) in born else risk for risk in risks)
            risk_evaluations = []
            if capture_risks:
                owner = dict(plan_version_id=active.plan_version_id,
                    content_hash=binding["content_hash"], review_id=binding["review_id"],
                    activation_revision=active.revision, evaluated_at=now)
                for severe in severe_branches:
                    actual_target = (IntradayEvaluationTarget(bucket_end=severe_minute_target)
                        if severe_minute_target is not None and requires_minutes(severe.condition)
                        else OfficialCloseEvaluationTarget(trade_date=completed.bars[-1].trade_date)
                        if completed is not None else None)
                    risk_evaluations.append(DailyRiskEvaluation(**owner,
                        risk_identity=risk_identity(severe), kind=severe.kind,
                        target=actual_target, evidence=severe_evidence[risk_identity(severe)],
                        ordinary_close=None).model_dump(mode="json"))
                for observation in close_observations:
                    risk_evaluations.append(DailyRiskEvaluation(**owner,
                        risk_identity=observation.risk_identity, kind=observation.kind,
                        target=OfficialCloseEvaluationTarget(trade_date=observation.close_date),
                        evidence=None, ordinary_close=observation).model_dump(mode="json"))
            fulfilled = []
            for risk in risks:
                if (
                    risk["status"] == "CONFIRMED"
                    and risk_fulfilled(risk, inventory, lots)
                ):
                    risk = {
                        **risk,
                        "status": "FULFILLED",
                        "fulfilled_at": now.isoformat(),
                        "cause_cutover_date": str(now.date()),
                        "cause_cutover_at": now.isoformat(),
                        "consumed_evidence_ids": sorted(
                            set(risk.get("consumed_evidence_ids", ())) | set(risk["evidence_ids"])
                        ),
                    }
                fulfilled.append(risk)
            risks = tuple(fulfilled)
            saved_risks = []
            for risk in risks:
                risk_id = daily_hash(
                    "daily-risk-obligation-v1", {"symbol": plan.symbol, "kind": risk_identity(risk)}
                )
                old = work.daily.get(risk_id)
                risk = {**risk, "risk_id": risk_id}
                if old is None or old["payload"] != risk:
                    old = work.daily.save(
                        risk_id,
                        kind="RISK",
                        symbol=plan.symbol,
                        lineage=plan.symbol,
                        payload=risk,
                        expected_revision=0 if old is None else old["revision"],
                    )
                saved_risks.append({**risk, "revision": old["revision"]})
            risk_blocked = any(
                blocks_new_entry(r, now.date()) for r in risks
            )
            active_risk_branches = [b for b in plan.risk_branches if blocks_new_entry(
                {"status": "PENDING", "holding_scope": getattr(b, "holding_scope", None)},
                now.date())]
            risk_series = completed_series[-1] if completed_series else None
            risk_known = risk_series is not None or not active_risk_branches
            if isinstance(plan, UnifiedTradePlan) and plan.risk_branches:
                for severe in (b for b in plan.risk_branches if b.kind == "SEVERE_TECHNICAL"
                               and blocks_new_entry({"status": "PENDING",
                                   "holding_scope": b.holding_scope}, now.date())):
                    risk_minute_target = (inputs.minute_target
                        if risk_series is not None and inputs.minute_target is not None
                        and inputs.minute_target.date() == risk_series.bars[-1].trade_date
                        else None)
                    risk_known = risk_known and evaluate_unified_condition(severe.condition,
                        risk_series, facts=facts,
                        bars=inputs.five_minute_bars if risk_minute_target is not None else (),
                        target=risk_minute_target, trading_calendar=inputs.trading_calendar,
                        macd_min_observations=(500 if plan.monitoring is None
                            else plan.monitoring.macd_min_observations)).outcome != "MISSING_INPUT"
            # Plan IDs are display identities, never authority to reuse a consumed
            # stock/rule occurrence. Replacement needs independently verified evidence.
            signal_rows = (() if _alert_only(plan)
                else work.daily.current_signals(symbol=plan.symbol))
            for row in signal_rows:
                signal = row["payload"]
                if signal["execution_date"] is None:
                    next_day = next_session(
                        date.fromisoformat(signal["confirmed_trade_date"]), inputs.session_dates
                    )
                    if next_day is not None:
                        signal = {**signal, "execution_date": str(next_day)}
                signal = expire_daily_signal(signal, now)
                if any(
                    r["status"] in {"CONFIRMED", "FULFILLED"}
                    and blocks_new_entry({**r, "status": "CONFIRMED"}, now.date())
                    and r.get("confirmed_trade_date", "") >= signal["confirmed_trade_date"]
                    for r in risks
                ):
                    signal = {
                        **signal,
                        "risk_invalidated": True,
                        "executable_qty": 0,
                        "state": signal["state"]
                        if signal["state"] in {"SIMULATED"}
                        else "INVALIDATED",
                    }
                rule = next(
                    (
                        r
                        for r in plan.ordinary_rules
                        if isinstance(r, (DailyEnabledRule, UnifiedRule))
                        and r.rule_id == signal["rule_id"]
                    ),
                    None,
                )
                if rule is not None and isinstance(
                    rule.independent_signal, (DailyResetPolicy, UnifiedResetPolicy)
                ):
                    for completed in completed_series:
                        if any(
                            r["status"] in {"CONFIRMED", "FULFILLED"}
                            and blocks_new_entry({**r, "status": "CONFIRMED"}, now.date())
                            and r.get("confirmed_trade_date", "")
                            >= str(completed.bars[-1].trade_date)
                            for r in risks
                        ):
                            continue
                        reset_day = str(completed.bars[-1].trade_date)
                        if (
                            signal["confirmed_trade_date"] < reset_day
                            and (
                                evaluate_unified_condition
                                if isinstance(plan, UnifiedTradePlan)
                                else evaluate_daily_condition
                            )(
                                rule.independent_signal.reset_condition,
                                completed,
                                facts=facts,
                                macd_min_observations=500
                                if plan.monitoring is None
                                else plan.monitoring.macd_min_observations,
                            ).outcome
                            == "SATISFIED"
                        ):
                            signal = {**signal, "reset_trade_date": reset_day}
                if signal != row["payload"]:
                    work.daily.save(
                        row["id"],
                        kind="SIGNAL",
                        symbol=plan.symbol,
                        lineage=row["lineage"],
                        payload=signal,
                        expected_revision=row["revision"],
                    )
            signal_rows = (() if _alert_only(plan)
                else work.daily.current_signals(symbol=plan.symbol))
            previous = tuple(r["payload"] for r in signal_rows)
            entry_rule = entry_lifecycle_rule(plan)
            entry_attempts = read_entry_route_attempts(work.daily, plan, active.plan_version_id)
            completions = _same_day_completion(
                work.daily, plan, active.plan_version_id, binding["review_id"], signal_rows,
                inputs.minute_target,
            )
            if completions:
                def with_completion(signal):
                    when = completions.get(signal["signal_id"])
                    return signal if when is None else {**signal, "simulated_at": when}

                previous = tuple(map(with_completion, previous))
                if entry_attempts:
                    entry_attempts = tuple(map(with_completion, entry_attempts))
            linkage_by_rule = {}
            pretrade_by_rule = {}
            from trade_plan_monitor.decision.market_exception_decision import (
                evaluate_market_exception,
            )
            from trade_plan_monitor.domain.market_exception_models import MarketExceptionTradePlan
            from trade_plan_monitor.runtime.market_exceptions import (
                candidate_shadow,
                exception_signal_current,
                record_candidate,
                synchronize_candidates,
            )
            from trade_plan_monitor.state.market_exception_models import ExceptionCandidate
            from trade_plan_monitor.state.market_exception_repository import ExceptionRepository
            def evaluate_linked(plan, rule, **values):
                if hasattr(rule, "pretrade_policy"):
                    from trade_plan_monitor.decision.p2_composition import evaluate_p2_market
                    from trade_plan_monitor.domain.p2_evidence import freeze_pretrade
                    if plan.schema_version == 9:
                        from trade_plan_monitor.decision.p3_composition import evaluate_p3_market
                        result = evaluate_p3_market(plan, rule, **values,
                            **capital_inputs)
                    else:
                        result = evaluate_p2_market(plan, rule, **values)
                    pretrade_by_rule[rule.rule_id] = freeze_pretrade(plan, rule,
                        sizing=result.sizing, economics=result.economics,
                        decision_session=values["decision_session"], cutoff=values["cutoff"])
                    return result.decision
                evaluator = (evaluate_market_exception
                             if isinstance(plan, MarketExceptionTradePlan)
                             else evaluate_market_linkage)
                return evaluator(plan, rule, **values)

            linked_day = next((day for day in reversed(inputs.session_dates)
                if day >= effective_start
                and datetime.combine(day, time(15), now.tzinfo) <= now), None)
            if isinstance(plan, MarketLinkedTradePlan) and linked_day is not None:
                for rule in plan.ordinary_rules:
                    if (qfq_blocker or rule.rule_id in review_rules
                            or rule.side == "BUY" and not buy_allowed):
                        continue
                    if isinstance(rule, MarketLinkedRule):
                        decision = evaluate_linked(
                            plan,
                            rule,
                            series=series,
                            index_bars=(
                                ()
                                if inputs.linked_index is None or not linked_source_current
                                else inputs.linked_index.official_daily_bars
                            ),
                            session_dates=inputs.session_dates,
                            decision_session=linked_day,
                            cutoff=now,
                            facts=facts,
                            inventory=inventory,
                            risk="SATISFIED"
                            if risk_blocked
                            else "UNSATISFIED"
                            if risk_known
                            else "MISSING_INPUT",
                        )
                        if decision is not None:
                            linkage_by_rule[rule.rule_id] = decision
            previous = synchronize_candidates(work, plan, active, binding, linkage_by_rule,
                now=now, previous=previous, completed_series=completed_series,
                facts=facts, risks=risks,
                source_missing=(ordinary_source is None or series is None
                    or inputs.linked_index is None))
            ordinary_evaluations = {}
            index_diagnostics = set()
            capture_ordinary = (self._observe is not None and inputs.runtime_generation is not None
                                and self._source_authority_reader is None)
            if (not risk_blocked and ordinary_eligible and ordinary_source is not None
                    and qfq_blocker is None):
                for rule in plan.ordinary_rules:
                    if (rule.rule_id in revocation_blockers
                            or rule.rule_id in review_rules
                            or version_buy_locked and rule.side == "BUY"):
                        continue
                    if isinstance(plan, UnifiedTradePlan):
                        daily_rule = rule.confirmation.kind == "OFFICIAL_DAILY_CLOSE"
                        confirmations = completed_series if daily_rule else (series,)
                        if isinstance(rule, MarketLinkedRule):
                            confirmations = (series,) if series is not None and (
                                series.bars[-1].trade_date == linked_day) else ()
                    elif isinstance(rule, DailyEnabledRule):
                        daily_rule, confirmations = True, completed_series
                    else:
                        continue
                    route_entry = (
                        route_stop is not None and route_stop.entry_rule_id == rule.rule_id)
                    for completed in confirmations:
                        confirmation_day = (
                            completed.bars[-1].trade_date
                            if daily_rule and completed is not None
                            else now.date()
                        )
                        if any(
                            r["status"] in {"CONFIRMED", "FULFILLED"}
                            and r.get("confirmed_trade_date", "") >= str(confirmation_day)
                            for r in risks
                        ):
                            continue
                        extra = (
                            {}
                            if not isinstance(plan, UnifiedTradePlan)
                            else {
                                "buy_suspension_allowed": buy_allowed,
                                "bars": inputs.five_minute_bars,
                                "target": inputs.minute_target,
                                "trading_calendar": inputs.trading_calendar,
                                "evaluated_at": now,
                                "entry_attempts": entry_attempts,
                            }
                        )
                        candidate_only = (
                            isinstance(plan, MarketExceptionTradePlan)
                            and rule.rule_id in linkage_by_rule
                            and linkage_by_rule[rule.rule_id].calculation.route is not None)
                        if candidate_only:
                            extra["candidate_only"] = True
                        index_blockers = []
                        if getattr(rule, "confirmation_index_gate", None) is not None:
                            extra.update(
                                confirmation_index=confirmation_index,
                                _index_blocker_observer=index_blockers.append,
                            )
                        if (condition_facts is not None
                                and supports_ordinary_condition_facts(plan, rule)):
                            scoped_facts = (condition_facts if daily_rule else
                                _minute_condition_facts(plan, rule, active.plan_version_id,
                                                        inputs, condition_facts))
                            extra.update(_condition_facts=scoped_facts,
                                _fact_owner=(plan, active.plan_version_id,
                                             "ORDINARY_RULE", rule.rule_id))
                        observed = []
                        if isinstance(plan, UnifiedTradePlan) and (
                                capture_ordinary or route_entry):
                            extra["_evaluation_observer"] = observed.append
                        signal = (
                            confirm_signal
                            if isinstance(plan, UnifiedTradePlan)
                            else confirm_daily_signal
                        )(
                            plan,
                            rule,
                            series=completed,
                            facts=facts,
                            previous=previous,
                            session_dates=inputs.session_dates,
                            plan_version_id=active.plan_version_id,
                            review_id=binding["review_id"],
                            **({"linkage": linkage_by_rule.get(rule.rule_id)}
                               if isinstance(rule, MarketLinkedRule) else {}),
                            **extra,
                        )
                        if (index_blockers and completed is not None and series is not None
                                and confirmation_day == series.bars[-1].trade_date):
                            index_diagnostics.update(index_blockers)
                        if observed and (not daily_rule
                                or completed is not None and series is not None
                                and completed.bars[-1].trade_date == series.bars[-1].trade_date):
                            if len(observed) != 1:
                                raise ValueError("confirmation must observe its single actual root")
                            actual_target = (
                                OfficialCloseEvaluationTarget(
                                    trade_date=completed.bars[-1].trade_date) if daily_rule
                                else IntradayEvaluationTarget(bucket_end=inputs.minute_target))
                            ordinary_evaluations[rule.rule_id] = DailyOrdinaryEvaluation(
                                plan_version_id=active.plan_version_id,
                                content_hash=binding["content_hash"],
                                review_id=binding["review_id"],
                                activation_revision=active.revision, rule_id=rule.rule_id,
                                target=actual_target, evaluated_at=now, evidence=observed[0],
                            ).model_dump(mode="json")
                            if (route_entry and (rule != entry_rule or not entry_attempts)
                                    and signal is None and observed[0].outcome == "SATISFIED"
                                    and entry_route_index(rule, observed[0]) is None):
                                entry_history_blockers.add("ENTRY_ROUTE_UNVERIFIED")
                        if signal is not None and candidate_only:
                            row = record_candidate(work, plan, active, binding,
                                linkage_by_rule[rule.rule_id], signal,
                                sessions=inputs.session_dates, now=now)
                            if row is not None:
                                previous = (*previous, candidate_shadow(
                                    ExceptionCandidate.model_validate(row["payload"])))
                            continue
                        if signal is not None and work.daily.get(signal["signal_id"]) is None:
                            work.daily.save(
                                signal["signal_id"],
                                kind="SIGNAL",
                                symbol=plan.symbol,
                                lineage=plan.plan_id,
                                payload=signal,
                                expected_revision=0,
                            )
                            previous = (*previous, expire_daily_signal(signal, now))
                            if rule == entry_rule:
                                entry_attempts = read_entry_route_attempts(
                                    work.daily, plan, active.plan_version_id
                                )
            signal_rows = (() if _alert_only(plan)
                else work.daily.current_signals(symbol=plan.symbol))
            market_clock = now.time().replace(tzinfo=None)
            in_session = now.date() in inputs.session_dates and (
                time(9, 30) <= market_clock < time(11, 30) or time(13) <= market_clock < time(15)
            )
            tradable = (
                in_session
                and quote is not None
                and quote.tradable
                and quote.special_state_verified
                and quote.liquidity_available
            )
            signals = []
            for row in signal_rows:
                signal = row["payload"]
                exception_unknown = bool(
                    (signal.get("market_linkage") or {}).get("approval_binding")
                    and (series is None or inputs.linked_index is None))
                if signal["state"] != "SIMULATED" and not exception_signal_current(
                        work.daily, signal, now):
                    signal = {**signal, "state": "INVALIDATED", "executable_qty": 0,
                              "blockers": ["EXCEPTION_AUTHORITY_ENDED"]}
                if (signal.get("market_linkage") and not exception_unknown
                        and signal["state"] not in {
                    "SIMULATED",
                    "INVALIDATED",
                    "EXPIRED",
                }):
                    current_linkage = linkage_by_rule.get(signal["rule_id"])
                    if current_linkage is None or (
                        current_linkage.consumed_hash != signal["market_linkage"]["consumed_hash"]
                    ):
                        signal = {
                            **signal,
                            "state": "INVALIDATED",
                            "executable_qty": 0,
                            "blockers": ["MARKET_LINKAGE_EVIDENCE_CHANGED"],
                        }
                if signal["execution_date"] is None:
                    next_day = next_session(
                        date.fromisoformat(signal["confirmed_trade_date"]), inputs.session_dates
                    )
                    if next_day is not None:
                        signal = {**signal, "execution_date": str(next_day)}
                if signal.get("plan_version_id") != active.plan_version_id:
                    signals.append(
                        {
                            **signal,
                            "executable_qty": 0,
                            "blockers": ["SUCCESSOR_EQUIVALENCE_REVIEW_REQUIRED"],
                            "revision": row["revision"],
                        }
                    )
                    continue
                if signal["state"] != "SIMULATED" and any(
                    f.get("kind") == "SIGNAL_INVALIDATION" and f.get("signal_id") == row["id"]
                    for f in facts
                ):
                    signal = {**signal, "state": "INVALIDATED"}
                if not ordinary_eligible and signal["state"] != "SIMULATED":
                    signal = {
                        **signal,
                        "state": "INVALIDATED",
                        "executable_qty": 0,
                        "blockers": ["PLAN_ACTIVATION_WINDOW_ENDED"],
                    }
                checked = (
                    check_execution if isinstance(plan, UnifiedTradePlan) else check_daily_execution
                )(
                    plan,
                    signal,
                    inventory=inventory,
                    quote_fen=None if quote is None else quote.price_fen,
                    evaluated_at=now,
                    tradable=tradable,
                    risk_blocked=risk_blocked,
                    risk_known=risk_known,
                    **({"buy_suspension_allowed": buy_allowed,
                        "buy_suspension_latched": buy_latched,
                        "rule_revocation_blocker": revocation_blockers.get(signal["rule_id"]),
                        "session_open": session_open,
                        "entry_attempts": entry_attempts}
                       if isinstance(plan, UnifiedTradePlan) else {}),
                    **({"capital_inputs": capital_inputs} if plan.schema_version == 9 else {}),
                )
                if (version_buy_locked and checked["side"] == "BUY"
                        and checked["state"] not in {"SIMULATED", "EXPIRED"}):
                    checked = {**checked, "state": "INVALIDATED", "executable_qty": 0,
                        "blockers": [BUY_LOCKED_AFTER_RISK_EXIT, *checked["blockers"]]}
                basis_blocker = (NOMINAL_PRICE_REVIEW_REQUIRED if signal["rule_id"] in review_rules
                                 else qfq_blocker)
                if (basis_blocker is not None
                        and checked["state"] not in {"SIMULATED", "INVALIDATED", "EXPIRED"}):
                    checked = {**checked, "executable_qty": 0, "state": signal["state"],
                        "blockers": [basis_blocker, *checked["blockers"]]}
                if (exception_unknown and checked["state"] not in {
                        "SIMULATED", "INVALIDATED", "EXPIRED"}):
                    checked = {**checked, "executable_qty": 0, "blockers": [
                        *checked["blockers"], "EXCEPTION_CURRENT_EVIDENCE_REQUIRED"]}
                if ordinary_source is None and checked["state"] != "SIMULATED":
                    checked = {**checked, "executable_qty": 0,
                        "state": signal["state"] if checked["state"] == "READY"
                            else checked["state"],
                        "blockers": list(dict.fromkeys([*checked["blockers"], *source_blockers]))}
                if self._source_authority_reader is None:
                    checked = _fact_checked_signal(work, plan, checked)
                if checked != row["payload"]:
                    row = work.daily.save(
                        row["id"],
                        kind="SIGNAL",
                        symbol=plan.symbol,
                        lineage=plan.plan_id,
                        payload=checked,
                        expected_revision=row["revision"],
                    )
                signals.append({**checked, "revision": row["revision"]})
            if review_event is not None and review_event.action != "RESUME":
                signals = block_ordinary(signals)
            ready = [s for s in signals if s["executable_qty"] > 0]
            if len({s["side"] for s in ready}) > 1:
                for s in signals:
                    s["executable_qty"] = 0
                    s["blockers"] = [*s["blockers"], "ORDINARY_CONFLICT_BLOCK_BOTH"]
            route_births = (row for row in saved_risks if risk_identity(row) in risk_births)
            with recording_route_births(work.daily, active.plan_version_id, identity, route_births):
                validated_risks, _, risk_source_blockers = _risk_sources(work,
                    active.plan_version_id, (work.daily.get(row["risk_id"]) for row in saved_risks),
                    reader=self._source_authority_reader, activation_revision=active.revision)
            risk_action = risk_execution(
                tuple({**row["payload"], "revision": row["revision"]}
                      for row in validated_risks),
                plan=plan, inventory=inventory, evaluated_at=now, tradable=tradable,
                lots=lots,
            )
            alerts = []
            if (isinstance(plan, UnifiedTradePlan) and not ordinary_authority_ended
                    and (not allow_ineligible_observation or _eligible(plan, now.date()))):
                latest_official = next((day for day in reversed(inputs.session_dates)
                    if datetime.combine(day, time(15), now.tzinfo) <= now), None)
                for rule in plan.alert_rules:
                    if isinstance(rule.condition, MinutePriceThreshold):
                        continue
                    daily = rule.confirmation.kind == "OFFICIAL_DAILY_CLOSE"
                    alert_series = completed_series[-1] if completed_series else None
                    minute_target = inputs.minute_target
                    day = (None if alert_series is None else alert_series.bars[-1].trade_date)
                    if not daily:
                        day = None if minute_target is None else minute_target.date()
                    period_valid = (
                        (alert_series is not None and day == latest_official and (
                            not requires_minutes(rule.condition)
                            or minute_target is not None and minute_target.date() == day))
                        if daily else (
                            minute_target is not None and bool(inputs.five_minute_bars)
                            and (not requires_daily(rule.condition)
                                or alert_series is not None
                                and alert_series.bars[-1].trade_date == latest_official)
                        )
                    )
                    nominal_review = corporate_action and uses_nominal_condition(rule.condition)
                    evidence = (evaluate_unified_condition(rule.condition, alert_series,
                        facts=facts, bars=inputs.five_minute_bars,
                        target=minute_target if not daily or minute_target is not None
                            and minute_target.date() == day else None,
                        trading_calendar=inputs.trading_calendar,
                        macd_min_observations=500 if plan.monitoring is None
                            else plan.monitoring.macd_min_observations)
                        if period_valid and not nominal_review else None)
                    if nominal_review:
                        evidence = UnifiedConditionEvidence(
                            outcome="MISSING_INPUT", condition=rule.condition,
                            reason=NOMINAL_PRICE_REVIEW_REQUIRED,
                        )
                    outcome = "MISSING_INPUT" if evidence is None else evidence.outcome
                    cause_id = (None if day is None else daily_hash(
                        "condition-alert-occurrence-v1", {
                            "plan_version_id": active.plan_version_id,
                            "rule_id": rule.rule_id,
                            "confirmation": (str(day) if daily
                                else minute_target.isoformat()),
                        }))
                    alerts.append({
                        "rule_id": rule.rule_id, "cause_id": cause_id,
                        "alert_kind": rule.kind,
                        "outcome": outcome,
                        "confirmation_kind": rule.confirmation.kind,
                        "confirmed_trade_date": None if day is None else str(day),
                        "confirmed_at": None if day is None else (
                            datetime.combine(day, time(15), now.tzinfo).isoformat()
                            if daily else minute_target.isoformat()),
                        "evidence": [] if evidence is None else [evidence.model_dump(mode="json")],
                    })
            source_diagnostics = dict.fromkeys([
                *source_blockers, *(row["reason"] for row in risk_source_blockers)])
            snapshot = {
                **suspension_facts,
                **({"risk_evaluations": risk_evaluations} if risk_evaluations else {}),
                **({"risk_births": list(risk_births.values())} if risk_births else {}),
                **({"ordinary_evaluations": list(ordinary_evaluations.values())}
                   if ordinary_evaluations else {}),
                **({"pretrade": [v.model_dump(mode="json") for v in pretrade_by_rule.values()]}
                   if plan.schema_version in {8, 9} else {}),
                **({"exception_candidates": [
                    {"candidate": row["payload"], "revision": row["revision"]}
                    for row in ExceptionRepository(work.daily).list(plan.symbol)]}
                   if isinstance(plan, MarketExceptionTradePlan) else {}),
                **({"market_linkage": [v.model_dump(mode="json") for v in linkage_by_rule.values()],
                    "linked_index_source": None if inputs.linked_index is None
                        else inputs.linked_index.model_dump(mode="json")}
                   if isinstance(plan, MarketLinkedTradePlan) else {}),
                "symbol": plan.symbol,
                "plan_version_id": active.plan_version_id,
                "plan_hash": plan_sha256(plan),
                "content_hash": binding["content_hash"],
                "review_id": binding["review_id"],
                "activation_revision": active.revision,
                "evaluated_at": now.isoformat(),
                "official_trade_date": str(official) if official else None,
                "inventory": inventory,
                "fact_revisions": [{"id": i, "revision": r} for i, r in target["facts"]],
                "signals": signals,
                "alerts": alerts,
                "risks": saved_risks,
                "risk_action": risk_action,
                "risk_input_known": risk_known,
                "data_blockers": [*data_blockers, *(code for code in dict.fromkeys(
                    (*source_diagnostics, *sorted(entry_history_blockers),
                     *sorted(index_diagnostics),
                     *((NOMINAL_PRICE_REVIEW_REQUIRED,) if review_rules else ()),
                     *((BUY_LOCKED_AFTER_RISK_EXIT,) if version_buy_locked else ()))
                ) if code not in data_blockers)],
                **({"session_open": session_open.model_dump(mode="json")}
                   if session_open is not None else {}),
                "daily_evidence": None if series is None else series.model_dump(mode="json"),
                **({"route_stop_nominal_close": nominal_bar.model_dump(mode="json")}
                   if nominal_bar is not None else {}),
                **({"qfq_factor_evidence": qfq_evidence} if qfq_evidence is not None else {}),
                **({"nominal_price_basis_evidence": price_basis_evidence}
                   if price_basis_evidence is not None else {}),
                **({"nominal_price_review_rules": sorted(review_rules)} if review_rules else {}),
                "runtime_generation": inputs.runtime_generation,
                "minute_target": None
                if inputs.minute_target is None
                else inputs.minute_target.isoformat(),
                "minute_prefix": [m.model_dump(mode="json") for m in inputs.minute_prefix],
                "five_minute_bars": [b.model_dump(mode="json") for b in inputs.five_minute_bars],
                "quote": None if quote is None else quote.model_dump(mode="json"),
                "next_action": "REVIEW_RISK_EXIT"
                if risk_action["status"] == "RISK_EXIT"
                else "CONFIRM_SIMULATED_TRADE"
                if any(s["executable_qty"] for s in signals)
                else "WAIT_FOR_VERIFIED_INPUT_OR_NEXT_SESSION",
            }
            events = []
            for resource in snapshot.get("exception_candidates", ()):
                candidate = resource["candidate"]
                if candidate["state"] == "PENDING" and ordinary_source is not None:
                    events.append(self._enqueue(work, plan, active, binding, now,
                        cause_id=candidate["candidate_id"], side="REMINDER", quantity=None,
                        simulated=0, confirmed=candidate["binding"]["decision_session"],
                        execution=None, scope=None, evidence=[candidate["binding"]],
                        rule_id=candidate["binding"]["rule_id"], alert_kind="EXCEPTION_REVIEW"))
            for alert in alerts:
                if alert["outcome"] == "SATISFIED" and alert["cause_id"] is not None:
                    events.append(self._enqueue(work, plan, active, binding, now,
                        cause_id=alert["cause_id"], side="REMINDER", quantity=None,
                        simulated=0, confirmed=alert["confirmed_trade_date"],
                        execution=None, scope=None, evidence=alert["evidence"],
                        rule_id=alert["rule_id"], alert_kind=alert["alert_kind"]))
            for signal in signals:
                if signal["executable_qty"]:
                    events.append(
                        self._enqueue(
                            work,
                            plan,
                            active,
                            binding,
                            now,
                            cause_id=signal["signal_id"],
                            side=signal["side"],
                            quantity=signal["executable_qty"],
                            simulated=signal["simulated_qty"],
                            confirmed=signal["confirmed_trade_date"],
                            execution=signal["execution_date"],
                            scope=None,
                            evidence=signal["evidence"],
                            rule_id=signal["rule_id"] if plan.schema_version in {8, 9} else None,
                        )
                    )
            if risk_action["status"] == "RISK_EXIT":
                confirmed = next(r for r in saved_risks if r["risk_id"] == risk_action["cause_id"])
                quantities = [risk_action["core_qty"], risk_action["tactical_qty"]]
                quantity = None if any(q is None for q in quantities) else sum(quantities)
                if quantity is None or quantity > 0:
                    events.append(
                        self._enqueue(
                            work,
                            plan,
                            active,
                            binding,
                            now,
                            cause_id=confirmed["risk_id"],
                            side="RISK_EXIT",
                            quantity=quantity,
                            simulated=0,
                            confirmed=confirmed.get("confirmed_trade_date"),
                            execution=confirmed["earliest_execution_date"],
                            scope=risk_action,
                            evidence=[],
                        )
                    )
            work.daily.save(
                identity,
                kind="EVALUATION",
                symbol=plan.symbol,
                lineage=plan.plan_id,
                payload=snapshot,
                expected_revision=0,
            )
            head = work.daily.get("evaluation-head-" + plan.symbol)
            work.daily.save(
                "evaluation-head-" + plan.symbol,
                kind="EVALUATION",
                symbol=plan.symbol,
                lineage=plan.symbol,
                payload=snapshot,
                expected_revision=0 if head is None else head["revision"],
            )
            if self._admission is not None and not self._admission():
                raise RuntimeError("daily runtime commit admission changed")
            work.commit()
        self._current_inputs[plan.symbol] = inputs
        result = DailyRuntimeCycleResult(
            symbol=plan.symbol,
            plan_hash=plan_sha256(plan),
            activation_revision=active.revision,
            evaluated_at=now,
            duplicate=False,
            snapshot=snapshot,
            event_ids=tuple(event for event in events if event is not None),
            evaluation_id=identity,
        )
        if self._observe is not None:
            self._observe(plan, result, inputs)
        return result

    def _enqueue(
        self,
        work,
        plan,
        active,
        binding,
        now,
        *,
        cause_id,
        side,
        quantity,
        simulated,
        confirmed,
        execution,
        scope,
        evidence,
        rule_id=None,
        alert_kind=None,
    ):
        key = daily_alert_key(
            cause_id, plan_sha256(plan), side, simulated, quantity, scope, confirmed
        )
        if work.alerts.has_dedup_key(key):
            return None
        event = work.alerts.enqueue_daily(
            DailyAlertPayload(
                event_id=self._event_id(key),
                dedup_key=key,
                plan_id=plan.plan_id,
                plan_version=plan.version,
                plan_hash=plan_sha256(plan),
                plan_version_id=active.plan_version_id,
                review_id=binding["review_id"],
                activation_revision=active.revision,
                symbol=plan.symbol,
                name=plan.name,
                signal_type=side,
                severity="RISK" if side in {"RISK_EXIT", "REMINDER"} else "ACTION",
                trading_date=now.date(),
                evaluated_at=now,
                cause_id=cause_id,
                rule_id=rule_id,
                alert_kind=alert_kind,
                pretrade_mode=next((r.pretrade_policy.economics.mode
                    for r in plan.ordinary_rules if hasattr(r, "pretrade_policy")
                    and (r.rule_id == rule_id or rule_id is None and side == "BUY")), None)
                    if side == "BUY" or alert_kind == "EXCEPTION_REVIEW" else None,
                capital_mode=plan.position.limit.capital_policy.mode
                    if plan.schema_version == 9 and (side == "BUY"
                        or alert_kind == "EXCEPTION_REVIEW") else None,
                confirmed_trade_date=confirmed,
                execution_date=execution,
                quantity=quantity,
                simulated_qty=simulated,
                risk_scope=scope,
                evidence=tuple(evidence),
                next_step="REVIEW_RISK_EXIT" if side == "RISK_EXIT" else
                    "REVIEW_ALERT" if side == "REMINDER" else "CONFIRM_SIMULATED_TRADE",
            )
        )
        return str(event.event_id)


def daily_delivery_allowed(session, event, now, *, buy_suspension_current=None):
    """Recheck actual active binding, latest quantity, window and risk just before send."""
    from trade_plan_monitor.runtime.source_delivery_authority import read_delivery_source

    with session.no_autoflush:
        source = read_delivery_source(session, event, now)
        return source is not None and _daily_delivery_allowed(session, event, now, source,
            buy_suspension_current=buy_suspension_current)


def _daily_delivery_allowed(session, event, now, source, *, buy_suspension_current=None):
    plan, repo, review = source.plan, source.daily, source.review
    if not isinstance(plan, UnifiedTradePlan):
        return False
    if event.signal_type != "REMINDER" and DailyAccounting(repo).legacy_reason(event.symbol):
        return False
    if event.signal_type == "REMINDER":
        if event.alert_kind == "EXCEPTION_REVIEW":
            from trade_plan_monitor.runtime.market_exceptions import exception_reminder_current
            return exception_reminder_current(repo, event, now)
        rule = next((item for item in plan.alert_rules if item.rule_id == event.rule_id), None)
        if rule is None:
            return False
        if isinstance(rule.condition, MinutePriceThreshold):
            return minute_reminder_current(session, source, rule, event, now)
        head = repo.get("evaluation-head-" + event.symbol)
        if head is None or head["payload"].get("plan_version_id") != event.plan_version_id:
            return False
        daily_required = requires_daily(rule.condition)
        if daily_required:
            if set(head["payload"].get("data_blockers", ())) & {
                "OFFICIAL_DAILY_SESSION_UNVERIFIED",
                "DAILY_SESSION_OR_BASIS_UNVERIFIED",
                "DAILY_CALENDAR_GAP",
                "DAILY_TARGET_BAR_MISSING",
                "DAILY_HISTORY_BAR_MISSING",
                "DAILY_BAR_RESPONSE_INVALID",
                "DAILY_QFQ_PROVIDER_UNAVAILABLE",
                "DAILY_QFQ_FACTOR_MISSING",
                "DAILY_QFQ_FACTOR_INVALID",
                "DAILY_QFQ_FACTOR_UNAVAILABLE",
                CONTINUITY_UNVERIFIED,
                FEN_MISMATCH,
                "CURRENT_QUOTE_BASIS_UNVERIFIED",
                "PRICE_BASIS_UNVERIFIED",
            }:
                return False
            evidence = head["payload"].get("daily_evidence")
            if evidence is None:
                return False
            try:
                series = DailySeries.model_validate(evidence)
            except ValueError:
                return False
            if (series.cutoff > event.evaluated_at
                or head["payload"].get("official_trade_date") != str(
                    series.bars[-1].trade_date)
                or rule.confirmation.kind == "OFFICIAL_DAILY_CLOSE" and
                    str(series.bars[-1].trade_date) != str(event.confirmed_trade_date)):
                return False
        minute_required = (rule.confirmation.kind == "COMPLETED_BAR_CLOSE"
            or requires_minutes(rule.condition))
        required_history = max((leaf.window_bars for leaf in condition_leaves(rule.condition)
            if leaf.type == "MINUTE_VOLUME_TO_MEAN_GTE"), default=0)
        accounting = DailyAccounting(repo)
        inventory = (_alert_inventory(event.symbol) if _alert_only(plan)
            else accounting.snapshot(event.symbol, now.date()))
        if not accounting.evaluation_current(
            head["payload"], plan_version_id=event.plan_version_id,
            content_hash=review["payload"]["content_hash"], inventory=inventory,
            now=now, require_daily_data=False,
        ) or minute_required and not minute_source_current(
            session, head["payload"], now, required_history=required_history):
            return False
        return (
            any(alert.get("cause_id") == event.cause_id
                and alert.get("rule_id") == event.rule_id
                and alert.get("alert_kind") == event.alert_kind
                and alert.get("outcome") == "SATISFIED"
                and alert.get("confirmed_trade_date") == str(event.confirmed_trade_date)
                for alert in head["payload"].get("alerts", ()))
            and event.evaluated_at <= now < event.evaluated_at + timedelta(minutes=5)
        )
    if event.signal_type == "RISK_EXIT":
        risk = repo.get(event.cause_id)
        if (
            risk is None
            or risk["payload"]["status"] != "CONFIRMED"
            or risk["payload"].get("confirmed_trade_date") != str(event.confirmed_trade_date)
            or event.created_at > now
        ):
            return False
        head = repo.get("evaluation-head-" + event.symbol)
        if head is None or head["payload"]["plan_version_id"] != event.plan_version_id:
            return False
        quote_data = head["payload"].get("quote")
        try:
            quote = (
                None
                if quote_data is None
                else DailyExecutionQuote.model_validate({**quote_data, "evaluated_at": now})
            )
        except ValueError:
            return False
        market_clock = now.time().replace(tzinfo=None)
        in_session = time(9, 30) <= market_clock < time(11, 30) or time(13) <= market_clock < time(
            15
        )
        tradable = (
            in_session
            and quote is not None
            and quote.tradable
            and quote.special_state_verified
            and quote.liquidity_available
        )
        accounting = DailyAccounting(repo)
        inventory = accounting.snapshot(event.symbol, now.date())
        if not accounting.evaluation_current(
            head["payload"],
            plan_version_id=event.plan_version_id,
            content_hash=review["payload"]["content_hash"],
            inventory=inventory,
            now=now,
            require_daily_data=False,
        ):
            return False
        risks = tuple(
            {**r["payload"], "revision": r["revision"]}
            for r in source.basis.risk_rows
        )
        current = risk_execution(
            risks,
            plan=plan,
            inventory=inventory,
            evaluated_at=now,
            tradable=tradable,
            lots=accounting.lots(event.symbol, now.date()),
        )
        return (
            current == event.risk_scope
            and (event.quantity is None or event.quantity > 0)
            and (event.evaluated_at <= now < event.evaluated_at + timedelta(minutes=5))
        )
    from trade_plan_monitor.state.inventory_review import inventory_paused

    if inventory_paused(repo, event.symbol):
        return False
    signal = repo.get(event.cause_id)
    if signal is None or signal["payload"]["state"] not in {"READY"}:
        return False
    s = signal["payload"]
    from trade_plan_monitor.runtime.market_exceptions import exception_signal_current
    if not exception_signal_current(repo, s, now):
        return False
    if s["simulated_qty"] != event.simulated_qty or s.get("executable_qty") != event.quantity:
        return False
    if str(now.date()) != s["execution_date"] or not time(9, 30) <= now.time().replace(
        tzinfo=None
    ) < time(15):
        return False
    if time(11, 30) <= now.time().replace(tzinfo=None) < time(13):
        return False
    risks = repo.list(symbol=event.symbol, kind="RISK")
    if any(blocks_new_entry(r["payload"], now.date()) for r in risks):
        return False
    inventory = DailyAccounting(repo).snapshot(event.symbol, now.date())
    if not inventory["known"]:
        return False
    head = repo.get("evaluation-head-" + event.symbol)
    if head is None or head["payload"]["plan_version_id"] != event.plan_version_id:
        return False
    if event.signal_type == "BUY":
        if risk_exit_buy_locked(repo, plan, event.plan_version_id, now):
            return False
        if s["rule_id"] in rule_revocation_blockers(session, plan, event.plan_version_id, now):
            return False
        allowed, _, facts = _buy_suspension_status(source.work, plan, now,
            buy_suspension_current,
            expected_revision=head["payload"].get("buy_suspension_revision"))
        if not allowed or facts and facts["buy_suspension_revision"] != head["payload"].get(
                "buy_suspension_revision"):
            return False
    from trade_plan_monitor.state.market_linkage_authority import linked_index_current
    if s.get("market_linkage") and not linked_index_current(session, head["payload"], now):
        return False
    if head["payload"].get("minute_target") is not None and not minute_source_current(
        session, head["payload"], now
    ):
        return False
    if not DailyAccounting(repo).evaluation_current(
        head["payload"],
        plan_version_id=event.plan_version_id,
        content_hash=review["payload"]["content_hash"],
        inventory=inventory,
        now=now,
        require_daily_data=True,
        ordinary_rule_id=s["rule_id"],
    ):
        return False
    try:
        quote = DailyExecutionQuote.model_validate(
            {**head["payload"]["quote"], "evaluated_at": now}
        )
    except ValueError, TypeError:
        return False
    capital_arguments = {}
    if plan.schema_version == 9:
        from trade_plan_monitor.state.p3_current import current_capital_inputs
        capital_arguments = {"capital_inputs": current_capital_inputs(
            DailyAccounting(repo), plan.symbol, now)}
    checked = (check_execution if isinstance(plan, UnifiedTradePlan) else check_daily_execution)(
        plan,
        s,
        inventory=inventory,
        quote_fen=quote.price_fen,
        evaluated_at=now,
        tradable=quote.tradable and quote.special_state_verified and quote.liquidity_available,
        risk_blocked=False,
        risk_known=head["payload"].get("risk_input_known",
            head["payload"].get("daily_evidence") is not None or not plan.risk_branches),
        **capital_arguments,
        buy_suspension_allowed=True,
        **({"session_open": head["payload"].get("session_open"),
            "entry_attempts": read_entry_route_attempts(repo, plan, event.plan_version_id)}
           if isinstance(plan, UnifiedTradePlan) else {}),
    )
    return checked[
        "executable_qty"
    ] == event.quantity and event.evaluated_at <= now < event.evaluated_at + timedelta(minutes=5)
