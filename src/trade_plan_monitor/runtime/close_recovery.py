"""Re-admit completed close observations without replaying decisions or deliveries."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from json import dumps

from sqlalchemy import select

from trade_plan_monitor.decision.models import OfficialCloseEvaluationTarget
from trade_plan_monitor.decision.unified_conditions import (
    UnifiedConditionEvidence,
    condition_evidence_matches,
    evaluate_unified_condition,
)
from trade_plan_monitor.domain.plan_hash import plan_sha256
from trade_plan_monitor.domain.risk_scope import risk_identity
from trade_plan_monitor.domain.unified_plan_models import configured_confirmation_index_gates
from trade_plan_monitor.market_data.daily_data import DailySeries
from trade_plan_monitor.runtime.daily_service import (
    _action_source,
    _alert_inventory,
    _alert_only,
    _risk_sources,
)
from trade_plan_monitor.runtime.official_close_window import eligible_close, is_close_only
from trade_plan_monitor.runtime.status_authority import (
    ConditionInputStamp,
    PlanCompletionProof,
    RevalidatedClose,
    _condition_state,
    _fingerprint,
    condition_plan_completion_matches,
    condition_status_target,
)
from trade_plan_monitor.state.daily_accounting import DailyAccounting
from trade_plan_monitor.state.daily_models import DailyRecord
from trade_plan_monitor.state.repositories import MarketReferenceRepository


@dataclass(frozen=True, slots=True)
class _CloseBinding:
    immutable_id: str
    state_fingerprint: str
    head_revision: int
    source_generation: dict


def _completed(snapshot, plan, active, day):
    """Only a definite observation for this activation consumes a close attempt."""
    alerts = snapshot.get("alerts", ())
    ordinary = snapshot.get("ordinary_evaluations") or ()
    return (
        snapshot["plan_version_id"] == active.plan_version_id
        and snapshot["activation_revision"] == active.revision
        and snapshot["plan_hash"] == plan_sha256(plan)
        and snapshot["official_trade_date"] == str(day)
        and snapshot.get("minute_target") is None
        and not snapshot["data_blockers"]
        and snapshot["daily_evidence"] is not None
        and snapshot["daily_evidence"]["bars"][-1]["trade_date"] == str(day)
        and (not plan.risk_branches or snapshot.get("risk_input_known") is True)
        and len(ordinary) == len(plan.ordinary_rules)
        and {r["rule_id"] for r in ordinary} == {r.rule_id for r in plan.ordinary_rules}
        and all(r["target"] == {"kind": "OFFICIAL_CLOSE", "trade_date": str(day)}
                and r["evidence"]["outcome"] in {"SATISFIED", "UNSATISFIED"} for r in ordinary)
        and len(alerts) == len(plan.alert_rules)
        and {a["rule_id"] for a in alerts} == {r.rule_id for r in plan.alert_rules}
        and all(a["confirmed_trade_date"] == str(day)
                and a["outcome"] in {"SATISFIED", "UNSATISFIED"} for a in alerts)
    )


def _recorded_evidence(snapshot, plan, target):
    """An old CLEAR obligation alone cannot prove a negative comparison."""
    risks = snapshot.get("risk_evaluations") or ()
    if {r["risk_identity"] for r in risks} != {risk_identity(b) for b in plan.risk_branches}:
        return False
    if any(r["target"] != target.model_dump(mode="json") or (
            r["evidence"] is not None and r["evidence"]["outcome"] == "MISSING_INPUT")
            for r in risks):
        return False
    return all(r["confirmation_kind"] == "OFFICIAL_DAILY_CLOSE" and len(r["evidence"]) == 1
               and r["evidence"][0].get("outcome") == r["outcome"]
               for r in snapshot.get("alerts", ()))


def _following_session(work, plan, day):
    days = work.references.list_trading_days(plan.market, day, day + timedelta(days=32))
    following = next((d for d in days if d.is_open and d.cal_date > day), None)
    if following and following.previous_trade_date == day:
        return str(following.cal_date)
    return None


def _waiting_overnight(work, plan, snapshot, day):
    """Only reuse a confirmed exit before its verified next-session window."""
    action = snapshot["risk_action"]
    if action["status"] != "WAITING" or action["blockers"]:
        return False
    following = _following_session(work, plan, day)
    locked = [r for r in snapshot["risks"] if r["status"] in {"PENDING", "CONFIRMED"}]
    return bool(following and locked and all(
        r["status"] == "CONFIRMED" and r.get("execution_window") == "NEXT_EXCHANGE_SESSION_ONLY"
        and r.get("confirmed_trade_date") == str(day)
        and r["earliest_execution_date"] == following
        and not r["blockers"] for r in locked))


def _signal_work_due(work, plan, snapshot, day, now):
    """Preserve execution, expiry and invalidation work for existing signals."""
    if _alert_only(plan):
        return False
    rows = work.daily.current_signals(symbol=plan.symbol)
    signals = [{**row["payload"], "revision": row["revision"]} for row in rows]
    if signals != snapshot["signals"]:
        return True
    for signal in signals:
        if signal["state"] in {"EXPIRED", "INVALIDATED", "SIMULATED"}:
            continue
        if (day != now.date() or signal["state"] != "CONFIRMED" or signal["executable_qty"]
                or signal["confirmed_trade_date"] != str(day)
                or signal.get("execution_window") != "NEXT_EXCHANGE_SESSION_ONLY"
                or not signal["execution_date"]
                or signal["execution_date"] != _following_session(work, plan, day)):
            return True
    return False


def _immutable_id(session, plan, head):
    # The current head is a mutable copy. Never infer its immutable ID from time.
    ids = session.scalars(select(DailyRecord.id).where(
        DailyRecord.symbol == plan.symbol, DailyRecord.kind == "EVALUATION",
        DailyRecord.lineage == plan.plan_id, DailyRecord.revision == 1,
        DailyRecord.id != head.id, DailyRecord.payload_json == head.payload_json,
    ).limit(2)).all()
    return ids[0] if len(ids) == 1 else None


def _recorded_inputs(proof, *, basis, bars, ordered_ids, facts):
    """Reject missing operands of a compound rule even when a sibling was decisive."""
    if proof.outcome == "MISSING_INPUT":
        return False
    if proof.children:
        return all(_recorded_inputs(child, basis=basis, bars=bars, ordered_ids=ordered_ids,
                                    facts=facts)
                   for child in proof.children)
    if proof.condition.type == "REVIEWED_FACT":
        return bool(proof.fact_ids) and all(key in facts for key in proof.fact_ids)
    condition = proof.condition
    if condition.type in {"DAILY_PRICE_COMPARE", "DAILY_PRICE_IN_RANGE", "DAILY_VOLUME_RATIO"}:
        index = len(ordered_ids) - 1 - condition.offset
        if index < 0 or proof.bar_ids[:1] != (ordered_ids[index],):
            return False
        if condition.type == "DAILY_VOLUME_RATIO":
            start = index - condition.window
            if start < 0 or proof.bar_ids[1:] != ordered_ids[start:index]:
                return False
    return (proof.basis_id == basis and bool(proof.bar_ids)
            and tuple(bars.get(key) for key in proof.bar_ids) == proof.session_dates
            and None not in proof.session_dates)


def _closed_session_rules(
    plan, snapshot, target, *, risk_outcomes=("UNSATISFIED",), verify_series=None,
):
    """Require actual comparisons, including negative risk and reminder outcomes.

    Only the read-only coverage audit also accepts proven positive risk outcomes.
    """
    if not _recorded_evidence(snapshot, plan, target):
        return False
    risks = snapshot.get("risk_evaluations") or ()
    if len(risks) != len(plan.risk_branches) or any(
        not row["evidence"] or row["evidence"]["outcome"] not in risk_outcomes for row in risks
    ):
        return False
    risk_rules = {risk_identity(branch): branch for branch in plan.risk_branches}
    ordinary = {rule.rule_id: rule for rule in plan.ordinary_rules}
    alerts = {rule.rule_id: rule for rule in plan.alert_rules}
    comparisons = [
        *((risk_rules[r["risk_identity"]], r["evidence"]) for r in risks),
        *((ordinary[r["rule_id"]], r["evidence"])
          for r in snapshot.get("ordinary_evaluations") or ()),
        *((alerts[r["rule_id"]], r["evidence"][0]) for r in snapshot.get("alerts", ())),
    ]
    series = snapshot["daily_evidence"]
    bars = {bar["bar_id"]: bar["trade_date"] for bar in series["bars"]}
    if len(bars) != len(series["bars"]) or not all(bar["official"] for bar in series["bars"]):
        return False
    ordered_ids = tuple(bars)
    facts = {row["id"] for row in snapshot["fact_revisions"]}
    for rule, raw in comparisons:
        try:
            proof = UnifiedConditionEvidence.model_validate_json(dumps(raw))
        except (ValueError, TypeError, RecursionError):
            return False
        if rule.condition is None or not condition_evidence_matches(
            rule.condition, proof, verify_negative=True
        ) or not _recorded_inputs(proof, basis=series["basis_id"], bars=bars,
                                  ordered_ids=ordered_ids, facts=facts):
            return False
        if verify_series is not None:
            # Persisted session_dates are ISO strings. Compare like representations.
            computed = evaluate_unified_condition(rule.condition, verify_series)
            if computed.model_dump(mode="json") != proof.model_dump(mode="json"):
                return False
    return bool(comparisons)


def closed_session_completion(repo, *, plan, version, active, snapshot, target, now):
    """Historical display only. Never issue a completion proof or authorize execution."""
    if (not isinstance(target, OfficialCloseEvaluationTarget) or not is_close_only(plan)
            or (plan.ordinary_rules and plan.schema_version != 5)
            or configured_confirmation_index_gates(plan)
            or snapshot.get("market_linkage") or snapshot.get("linked_index_source")):
        return False
    day = target.trade_date
    gap = (now.date() - day).days
    if (not 0 < gap <= 32 or day.weekday() >= 5
            or not eligible_close(plan, active.activated_at, day)):
        return False
    days = MarketReferenceRepository(repo.session).list_trading_days(plan.market, day, now.date())
    if (len(days) != gap + 1 or not days[0].is_open
            or any(d.is_open or d.previous_trade_date != day for d in days[1:])):
        return False
    if (not _completed(snapshot, plan, active, day)
            or snapshot["review_id"] != version.review_id or not snapshot.get("runtime_generation")
            or datetime.fromisoformat(snapshot["evaluated_at"]).date() != day
            or snapshot["daily_evidence"]["adjustment_as_of"] != str(day)
            or snapshot["daily_evidence"]["symbol"] != plan.symbol
            or snapshot["next_action"] != "WAIT_FOR_VERIFIED_INPUT_OR_NEXT_SESSION"
            or snapshot.get("buy_suspension_blocker") or snapshot.get("nominal_price_review_rules")
            or snapshot["risk_action"]["status"] != "NONE" or snapshot["risk_action"]["blockers"]
            or any(r["status"] != "CLEAR" or r["blockers"] for r in snapshot["risks"])
            or not _closed_session_rules(plan, snapshot, target)):
        return False

    # Rebuild the original day's inventory with today's revisions. Holiday sellability
    # is unknown and cannot stand in for, or grant authority from, Friday's values.
    accounting = DailyAccounting(repo)
    alert_only = _alert_only(plan)
    inventory = (_alert_inventory(plan.symbol) if alert_only
                 else accounting.snapshot(plan.symbol, day))
    if not alert_only:
        if (not inventory["known"] or inventory["sellable_core"] is None
                or inventory["sellable_tactical"] is None):
            return False
        rows = repo.list(symbol=plan.symbol, kind="RISK")
        risks = {r["id"]: {**r["payload"], "revision": r["revision"]} for r in rows}
        if risks != {r["risk_id"]: r for r in snapshot["risks"]}:
            return False
        rows = repo.current_signals(symbol=plan.symbol)
        signals = [{**r["payload"], "revision": r["revision"]} for r in rows]
        if signals != snapshot["signals"] or any(
            s["state"] not in {"EXPIRED", "INVALIDATED", "SIMULATED"} for s in signals
        ):
            return False
    if (snapshot["inventory"] != inventory or not accounting.evaluation_current(
            snapshot, plan_version_id=version.id, content_hash=version.content_hash,
            inventory=inventory, now=now, require_daily_data=not alert_only)):
        return False
    head = repo.session.get(DailyRecord, "evaluation-head-" + plan.symbol)
    return (head is not None and head.kind == "EVALUATION" and head.symbol == plan.symbol
            and head.lineage == plan.symbol and _immutable_id(repo.session, plan, head) is not None)


def _binding(work, plan, snapshot, target, now):
    """Check the same read dependencies on both sides of the provider await."""
    session = work.daily.session
    active = work.plans.get_active(plan.symbol)
    if (active is None or active.plan_version_id != snapshot["plan_version_id"]
            or active.revision != snapshot["activation_revision"]
            or condition_status_target(session, plan=plan, now=now,
                activated_at=active.activated_at) != target):
        return None
    version = work.plans.get_version_details(active.plan_version_id)
    if (version is None or version.review_id != snapshot["review_id"]
            or version.plan_hash != snapshot["plan_hash"]):
        return None
    accounting = DailyAccounting(work.daily)
    alert_only = _alert_only(plan)
    inventory = (_alert_inventory(plan.symbol) if alert_only
                 else accounting.snapshot(plan.symbol, now.date()))
    if (snapshot["inventory"] != inventory or not accounting.evaluation_current(
            snapshot, plan_version_id=version.id, content_hash=version.content_hash,
            inventory=inventory, now=now, require_daily_data=not alert_only)):
        return None
    source, generation = _action_source(work, version.id, activation_revision=active.revision)
    if source is None or source.basis != "CURRENT":
        return None
    if not alert_only:
        rows = work.daily.list(symbol=plan.symbol, kind="RISK")
        risks = {r["id"]: {**r["payload"], "revision": r["revision"]} for r in rows}
        if risks != {r["risk_id"]: r for r in snapshot["risks"]}:
            return None
        _, causes, denied = _risk_sources(
            work, version.id, rows, activation_revision=active.revision)
        if denied:
            return None
        generation = {**generation, "causes": causes}
    head = session.get(DailyRecord, "evaluation-head-" + plan.symbol)
    if (head is None or head.kind != "EVALUATION" or head.symbol != plan.symbol
            or head.lineage != plan.symbol or work.daily.get(head.id)["payload"] != snapshot):
        return None
    immutable_id = _immutable_id(session, plan, head)
    if immutable_id is None:
        return None
    return _CloseBinding(immutable_id,
        _fingerprint("condition-state-v1", _condition_state(session, plan.symbol)),
        head.revision, generation)


def _market_values(series):
    # Each new receipt changes bar_id (it hashes the raw timestamp), even for
    # identical values. Keep all sessions, suspensions, OHLC, volume and QFQ basis.
    return series.model_dump(exclude={
        "cutoff": True, "bars": {"__all__": {"received_at", "available_at", "bar_id"}},
    })


def _factor_values(evidence):
    # The opt-in continuity policy records the source factors and their resolution.
    # window_sha256 includes receipt times. Compare the actual window separately.
    if evidence is None:
        return None
    return {key: value for key, value in evidence.items()
            if key not in {"source_received_at", "cutoff", "window_sha256"}}


async def reuse_completed_close(pipeline, plan, day, now):
    """Return True for a finished target even when it must remain cached.

    Executions and locked risks have their own time-dependent maintenance.
    A missing or incomplete observation still follows normal evaluation.
    """
    if (day is None or not is_close_only(plan)
            or plan.ordinary_rules and plan.schema_version != 5):
        # Linked and capital-controlled entries need their own dependency checks.
        return False
    target = OfficialCloseEvaluationTarget(trade_date=day)
    with pipeline._work() as work:
        active = work.plans.get_active(plan.symbol)
        head = work.daily.get("evaluation-head-" + plan.symbol)
        if active is None or head is None:
            return False
        snapshot = head["payload"]
        if not _completed(snapshot, plan, active, day):
            return False
        if _signal_work_due(work, plan, snapshot, day, now):
            return False
        maintenance = DailyAccounting(work.daily).has_latched_risk(plan.symbol)
        if maintenance and (day != now.date() or not _waiting_overnight(work, plan, snapshot, day)):
            return False
        if not maintenance and snapshot["risk_action"]["status"] != "NONE":
            return False
        if (day != now.date() or not snapshot.get("runtime_generation")
                or not pipeline._runtime_status_enabled or not pipeline._decision_commit_current()):
            return True
        if not _recorded_evidence(snapshot, plan, target):
            return True
        proof = pipeline._runtime_status_proofs.get(plan.symbol)
        if (proof is not None and proof.runtime_generation == pipeline._runtime_generation
                and proof.configuration_revision == pipeline._recovery_configuration_revision
                and proof.target == target and condition_plan_completion_matches(
                    work.daily.session, plan=plan, proof=proof, snapshot=snapshot,
                    admission=pipeline._daily_source_current(plan, now), now=now)):
            return True
        binding = _binding(work, plan, snapshot, target, now)
        if binding is None:
            return not maintenance
    epoch = pipeline._recovery_authority_epoch()
    # An explicit target forces a full window + adjustment-factor acquisition.
    # Never promote the stored series via the normal historical reuse shortcut.
    inputs = await pipeline.prepare_daily_inputs(plan, now, day, ())
    now = pipeline._clock.now()
    admission = pipeline._daily_source_current(plan, now)
    if (inputs.data_blockers or not inputs.trading_calendar or inputs.series is None
            or admission is None or admission.official_target != target
            or admission.series_fingerprint != _fingerprint(
                "condition-daily-source-v1", inputs.series)
            or inputs.runtime_generation != str(pipeline._runtime_generation)
            or inputs.official_trade_date != day or now.date() != day
            or epoch != pipeline._recovery_authority_epoch()
            or not pipeline._decision_commit_current()):
        return True
    recorded = DailySeries.model_validate(snapshot["daily_evidence"])
    if (_market_values(recorded) != _market_values(inputs.series)
            or _factor_values(snapshot.get("qfq_factor_evidence"))
            != _factor_values(inputs.qfq_factor_evidence)
            or not recorded.cutoff <= datetime.fromisoformat(snapshot["evaluated_at"]) <= now):
        return True
    calendar = inputs.trading_calendar
    stamp = ConditionInputStamp(
        binding.immutable_id, calendar[0].cal_date, calendar[-1].cal_date,
        _fingerprint("condition-calendar-v1", calendar),
        _fingerprint("condition-minute-v1", ()), _fingerprint("condition-five-v1", ()),
        binding.state_fingerprint, admission, RevalidatedClose(snapshot["runtime_generation"],
            _fingerprint("condition-daily-source-v1", snapshot["daily_evidence"])),
    )
    proof = PlanCompletionProof(
        pipeline._runtime_generation, pipeline._recovery_configuration_revision, plan.symbol,
        "CONDITION_PLAN", active.plan_version_id, snapshot["plan_hash"], active.revision,
        target, _fingerprint("condition-result-v1", snapshot), stamp,
    )
    with pipeline._work() as work:
        if (_binding(work, plan, snapshot, target, now) != binding
                or _signal_work_due(work, plan, snapshot, day, now)
                or maintenance and not _waiting_overnight(work, plan, snapshot, day)
                or not condition_plan_completion_matches(work.daily.session, plan=plan, proof=proof,
                    snapshot=snapshot, admission=admission, now=now)):
            return True
    if epoch == pipeline._recovery_authority_epoch() and pipeline._decision_commit_current():
        pipeline._runtime_status_proofs[plan.symbol] = proof
        pipeline._runtime_status_revision += 1
    return True
