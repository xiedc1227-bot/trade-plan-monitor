"""Daily commands share the normal plan lifecycle, idempotency store and inventory UOW."""

import json
from datetime import datetime, timedelta

from trade_plan_monitor.decision.unified_conditions import requires_daily
from trade_plan_monitor.decision.unified_lifecycle import supports_ordinary_condition_facts
from trade_plan_monitor.domain.daily_hash import daily_hash
from trade_plan_monitor.domain.daily_plan_validation import (
    daily_draft_content_sha256,
    load_daily_draft_json,
)
from trade_plan_monitor.domain.plan_codec import load_plan_json
from trade_plan_monitor.domain.plan_hash import plan_sha256
from trade_plan_monitor.domain.reviewed_fact_targets import (
    list_reviewed_fact_targets,
    resolve_reviewed_fact_target,
)
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.market_data.aggregation import aggregate_five_minute_bar
from trade_plan_monitor.market_data.daily_data import DailySeries
from trade_plan_monitor.state.daily_accounting import DailyAccounting
from trade_plan_monitor.state.daily_state_models import (
    DailyEvaluationState,
    ReviewedFactObservation,
    reviewed_fact_observation_source_hash,
)
from trade_plan_monitor.state.inventory_review import (
    block_ordinary,
    change_review,
    inventory_paused,
)
from trade_plan_monitor.state.repositories import (
    PlanSaveBlockedError,
    PlanVersionNotFoundError,
    RevisionConflictError,
)
from trade_plan_monitor.state.simulation import (
    SimulationAuthorityError,
    SimulationCommand,
    simulate_inventory,
)
from trade_plan_monitor.state.source_action_reads import ActionOwnerReader
from trade_plan_monitor.state.source_coverage_authority import require_current_coverage
from trade_plan_monitor.state.trade_reconciliation import reconcile
from trade_plan_monitor.web.idempotency import claim_replay, complete_replay
from trade_plan_monitor.web.routers.daily_plans import (
    DailyEvaluationApiView,
    DailyInventoryApiView,
    DailyInventoryResource,
    DailyMutationReceipt,
    DailyObsoleteRiskApiView,
    DailySimulationReceipt,
    DailyStateView,
    InventoryReviewView,
    TradeReconciliationReceipt,
)


def _declares_reviewed_fact(condition, kind):
    if condition.type in {"ALL", "ANY"}:
        return any(_declares_reviewed_fact(child, kind) for child in condition.conditions)
    return condition.type == "REVIEWED_FACT" and condition.fact_kind == kind


def _minute_reviewed_fact_scope(details, command, head, now):
    """A human fact may follow a certified completed minute confirmation."""
    if head is None or head["payload"].get("plan_version_id") != details.id:
        return False
    data = head["payload"]
    raw_target = data.get("minute_target")
    bars = data.get("five_minute_bars") or ()
    if raw_target is None or not bars or bars[-1].get("bar_end") != raw_target:
        return False
    target = datetime.fromisoformat(raw_target)
    if target.date() != command.trade_date or target > now:
        return False
    plan = load_plan_json(details.payload_json)
    if not isinstance(plan, UnifiedTradePlan):
        return False
    return any(
        rule.confirmation.kind == "COMPLETED_BAR_CLOSE"
        and not requires_daily(rule.condition)
        and _declares_reviewed_fact(rule.condition, command.kind)
        for rule in (*plan.ordinary_rules, *plan.alert_rules)
    )


def mutate_daily(lifecycle, *, operation_name, command, context, request_hash):
    operation = operation_name
    with lifecycle._unit_of_work() as work:
        from trade_plan_monitor.state.repositories import IdempotencyKeyReuseError

        try:
            replay = claim_replay(
                work,
                context=context,
                request_hash=request_hash,
                model_type={
                    "SIMULATION": DailySimulationReceipt,
                    "INVENTORY_REVIEW": InventoryReviewView,
                    "RECONCILIATION": TradeReconciliationReceipt,
                }.get(operation, DailyMutationReceipt),
            )
        except IdempotencyKeyReuseError:
            if operation in {"SIMULATION", "POSITION", "RECONCILIATION", "INVENTORY_REVIEW"}:
                _conflict("DAILY_SIMULATION_IDEMPOTENCY_CONFLICT")
            raise
        if replay is not None:
            return replay
        now = lifecycle._clock()
        try:
            if operation == "SUPPLEMENT":
                draft = load_daily_draft_json(command.candidate_json)
                digest = daily_draft_content_sha256(draft)
                if digest != command.content_hash:
                    raise ValueError("supplement candidate changed")
                from trade_plan_monitor.ai.daily_review import semantic_values

                values = semantic_values(draft)
                from trade_plan_monitor.state.source_coverage_authority import (
                    validate_buy_suspension_replacement_intent,
                    validate_source_bound_clarifications,
                )

                validate_source_bound_clarifications(draft, command.supplements,
                                                     command.source_text)
                intent = command.buy_suspension_replacement_intent
                if intent is not None:
                    validate_buy_suspension_replacement_intent(draft, intent, command.source_text)
                if (len({s.supplement_id for s in command.supplements}) != len(command.supplements)
                        or len({s.path for s in command.supplements}) != len(command.supplements)):
                    raise ValueError("supplement identities and paths must be unique")
                for item in command.supplements:
                    if (
                        item.candidate_content_hash != digest
                        or item.path not in values
                        or type(item.value) is not type(values[item.path])
                        or item.value != values[item.path]
                    ):
                        raise ValueError("supplement is not scoped to this current policy")
                identity = daily_hash(
                    "daily-human-supplements-v1", {"symbol": draft.symbol, "content_hash": digest}
                )
                work.daily.lock_symbol(draft.symbol)
                row = work.daily.save(
                    identity,
                    kind="DRAFT",
                    symbol=draft.symbol,
                    lineage=digest,
                    expected_revision=command.expected_revision,
                    payload={
                        "content_hash": digest,
                        "source": "EXPLICIT_HUMAN_OPERATION",
                        "supplements": [s.model_dump(mode="json") for s in command.supplements],
                        **({"buy_suspension_replacement_intent": intent.model_dump(mode="json")}
                           if intent is not None else {}),
                    },
                )
            elif operation == "POSITION":
                accounting = DailyAccounting(work.daily)
                work.daily.lock_symbol(command.symbol)
                if accounting.legacy_reason(command.symbol):
                    _conflict("DAILY_SIMULATION_LEGACY_DATA_UNSUPPORTED")
                row = accounting.initialize(
                    symbol=command.symbol,
                    core_qty=command.core_qty,
                    tactical_qty=command.tactical_qty,
                    expected_revision=command.expected_revision,
                    now=now,
                )
            elif operation == "INVENTORY_REVIEW":
                result = InventoryReviewView.model_validate(change_review(work, command, now))
                complete_replay(work, context=context, request_hash=request_hash, response=result)
                work.commit()
                return result
            elif operation == "RECONCILIATION":
                try:
                    result = TradeReconciliationReceipt.model_validate(
                        reconcile(work, command, now)
                    )
                except SimulationAuthorityError as error:
                    _conflict(error.reason)
                complete_replay(work, context=context, request_hash=request_hash, response=result)
                work.commit()
                return result
            elif operation == "SIMULATION":
                try:
                    receipt = simulate_inventory(
                        work,
                        SimulationCommand.model_validate(command.model_dump(mode="python")),
                        now,
                        buy_suspension_current=lifecycle._buy_suspension_current,
                    )
                except SimulationAuthorityError as error:
                    _conflict(error.reason)
                result = DailySimulationReceipt.model_validate(receipt.model_dump(mode="python"))
                complete_replay(work, context=context, request_hash=request_hash, response=result)
                work.commit()
                return result
            else:
                details = work.plans.get_version_details(str(command.plan_version_id))
                if details is None:
                    raise PlanVersionNotFoundError("daily version was not found")
                if details.daily_mapping is None or details.content_hash != command.content_hash:
                    raise ValueError("fact requires the exact daily content binding")
                work.daily.lock_symbol(details.symbol)
                alert_only_fact = False
                if operation == "FACT":
                    fact_plan = load_plan_json(details.payload_json)
                    alert_only_fact = (
                        isinstance(fact_plan, UnifiedTradePlan)
                        and bool(fact_plan.alert_rules)
                        and not fact_plan.ordinary_rules
                        and not fact_plan.risk_branches
                    )
                if not alert_only_fact and DailyAccounting(work.daily).legacy_reason(
                    details.symbol
                ):
                    _conflict("DAILY_SIMULATION_LEGACY_DATA_UNSUPPORTED")
                if operation == "FACT":
                    selection = command.condition_selection
                    row = _record_fact(work, details, command, now,
                        fact_selection=None if selection is None else (
                            selection.owner_kind, selection.owner_id, selection.condition_path))
                elif operation == "REASSESSMENT":
                    if (
                        details.symbol != command.symbol
                        or details.review_id is None
                        or details.daily_issues
                    ):
                        raise ValueError(
                            "risk reassessment requires a current reviewed daily policy"
                        )
                    official = command.removal_evidence
                    from trade_plan_monitor.domain.daily_scope import require_technical_text

                    require_technical_text(official)
                    risk = work.daily.get(command.risk_id)
                    if risk is None or risk["kind"] != "RISK" or risk["symbol"] != command.symbol:
                        raise ValueError("risk obligation was not found")
                    if risk["revision"] != command.expected_revision:
                        raise RevisionConflictError(risk["revision"])
                    plan = load_daily_draft_json(details.payload_json).to_executable()
                    rule_id = risk["payload"].get("rule_id")
                    branches = [b for b in plan.risk_branches
                        if b.kind == risk["payload"]["kind"] and (
                            rule_id is None or getattr(b, "rule_id", None) == rule_id)]
                    if len(branches) != 1:
                        raise ValueError("risk reassessment requires one exact reviewed branch")
                    branch = branches[0]
                    if (
                        branch.target_core_qty,
                        branch.target_tactical_qty,
                        branch.involves_core,
                        branch.scope_evidence,
                    ) != (
                        command.target_core_qty,
                        command.target_tactical_qty,
                        command.involves_core,
                        command.scope_evidence,
                    ):
                        raise ValueError("new risk scope/targets must match the reviewed policy")
                    identity = daily_hash(
                        "daily-risk-reassessment-v1",
                        {"risk": risk["id"], "revision": risk["revision"]},
                    )
                    row = work.daily.save(
                        identity,
                        kind="REASSESSMENT",
                        symbol=command.symbol,
                        lineage=details.plan_id,
                        expected_revision=0,
                        payload={
                            "prior_risk": risk,
                            "new_plan_version_id": details.id,
                            "content_hash": details.content_hash,
                            "removal_evidence": official,
                        },
                    )
                    # CLEAR has no cause origin; the complete prior reference stays in the audit.
                    work.daily.save(
                        risk["id"],
                        kind="RISK",
                        symbol=command.symbol,
                        lineage=risk["lineage"],
                        expected_revision=risk["revision"],
                        payload={
                            **({"rule_id": branch.rule_id}
                               if getattr(branch, "rule_id", None) is not None else {}),
                            **({"holding_scope": branch.holding_scope.model_dump(mode="json")}
                               if getattr(branch, "holding_scope", None) is not None else {}),
                            "kind": branch.kind,
                            "status": "CLEAR",
                            "priority": branch.priority,
                            "target_core_qty": branch.target_core_qty,
                            "target_tactical_qty": branch.target_tactical_qty,
                            "involves_core": branch.involves_core,
                            "scope_evidence": branch.scope_evidence,
                            "evidence_ids": [],
                            "earliest_execution_date": None,
                            "blockers": [],
                            "reassessment_id": identity,
                            "cause_cutover_date": str(now.date()),
                            "cause_cutover_at": now.isoformat(),
                            "consumed_evidence_ids": sorted(
                                set(risk["payload"].get("consumed_evidence_ids", ()))
                                | set(risk["payload"].get("evidence_ids", ()))
                            ),
                        },
                    )
                else:
                    raise ValueError("unsupported daily operation")
        except ValueError as error:
            if operation == "POSITION" and str(error) == "TRADING_CALENDAR_MISSING":
                from trade_plan_monitor.web.plan_calendar import calendar_error

                raise calendar_error("TRADING_CALENDAR_MISSING", field="symbol") from None
            raise PlanSaveBlockedError("Daily evidence or quantity is invalid") from error
        result = DailyMutationReceipt(id=row["id"], revision=row["revision"], recorded_at=now)
        complete_replay(work, context=context, request_hash=request_hash, response=result)
        work.commit()
        return result


def read_daily(lifecycle, *, symbol, trade_date):
    from trade_plan_monitor.runtime.status_authority import pre_activation_close_snapshot
    from trade_plan_monitor.web.plan_service import _shanghai_datetime

    with lifecycle._unit_of_work() as work:
        accounting = DailyAccounting(work.daily)
        active = work.plans.get_active(symbol)
        active_plan = None
        if active is not None:
            details = work.plans.get_version_details(active.plan_version_id)
            if details is not None:
                active_plan = load_plan_json(details.payload_json)
        alert_only = (
            isinstance(active_plan, UnifiedTradePlan)
            and bool(active_plan.alert_rules)
            and not active_plan.ordinary_rules
            and not active_plan.risk_branches
        )
        if accounting.legacy_reason(symbol) and (trade_date is not None or not alert_only):
            reason = "DAILY_SIMULATION_LEGACY_DATA_UNSUPPORTED"
            if trade_date is not None:
                return DailyInventoryResource(
                    symbol=symbol,
                    evaluated_at=_shanghai_datetime(lifecycle._clock()),
                    status="UNSUPPORTED",
                    reason=reason,
                    snapshot=None,
                )
            return DailyStateView(
                symbol=symbol,
                evaluated_at=None,
                status="UNSUPPORTED",
                reason=reason,
                snapshot=None,
                risks=tuple(
                    DailyObsoleteRiskApiView.model_validate_json(json.dumps(v))
                    for v in accounting.obsolete_risks(symbol)
                ),
            )
        if trade_date is not None:
            position, reason = accounting.snapshot_with_reason(symbol, trade_date)
            view = DailyInventoryApiView.model_validate_json(json.dumps(position))
            return DailyInventoryResource(
                symbol=symbol,
                evaluated_at=_shanghai_datetime(lifecycle._clock()),
                status="CURRENT",
                reason=reason,
                snapshot=view,
            )
        if active is not None:
            if not isinstance(active_plan, UnifiedTradePlan):
                return DailyStateView(
                    symbol=symbol,
                    evaluated_at=None,
                    status="UNSUPPORTED",
                    reason="PLAN_REVIEW_REQUIRED",
                    snapshot=None,
                )
        head = work.daily.get("evaluation-head-" + symbol)
        current = (
            head is not None
            and active is not None
            and head["payload"].get("plan_version_id") == active.plan_version_id
        )
        if current and pre_activation_close_snapshot(
                active_plan, active.activated_at, head["payload"]):
            head = None
            current = False
        snapshot = None if head is None else head["payload"]
        if snapshot is not None and inventory_paused(work.daily, symbol):
            snapshot = {**snapshot, "signals": block_ordinary(snapshot["signals"])}
            if snapshot.get("next_action") == "CONFIRM_SIMULATED_TRADE":
                snapshot["next_action"] = "WAIT_FOR_VERIFIED_INPUT_OR_NEXT_SESSION"
        if snapshot is not None and "exception_candidates" in snapshot:
            from trade_plan_monitor.runtime.market_exceptions import (
                current_exception_authority,
                exception_signal_current,
            )
            from trade_plan_monitor.state.market_exception_models import ExceptionCandidate
            from trade_plan_monitor.state.market_exception_repository import ExceptionRepository
            from trade_plan_monitor.state.market_exception_service import ExceptionAuthorityError

            resources = []
            for row in ExceptionRepository(work.daily).list(symbol):
                candidate = ExceptionCandidate.model_validate(row["payload"])
                blockers = ()
                if candidate.state in {"PENDING", "APPROVED"}:
                    try:
                        blockers = current_exception_authority(
                            work, candidate, lifecycle._clock()).blockers
                    except ExceptionAuthorityError as error:
                        blockers = (error.reason,)
                resources.append({"candidate": row["payload"], "revision": row["revision"],
                                  "blockers": blockers})
            snapshot = {**snapshot, "exception_candidates": resources,
                "signals": [signal if exception_signal_current(
                    work.daily, signal, lifecycle._clock()) or signal["state"] == "SIMULATED"
                    else {**signal, "executable_qty": 0,
                          "blockers": [*signal["blockers"], "EXCEPTION_AUTHORITY_ENDED"]}
                    for signal in snapshot["signals"]]}
        from trade_plan_monitor.state.market_linkage_authority import linked_index_current
        linked_stale = snapshot is not None and not linked_index_current(
            work.daily.session, snapshot, lifecycle._clock())
        if linked_stale:
            snapshot = {
                **snapshot,
                "signals": [
                    {
                        **signal,
                        "executable_qty": 0,
                        "blockers": list(
                            dict.fromkeys([*signal["blockers"], "MARKET_LINKAGE_SOURCE_CHANGED"])
                        ),
                    }
                    if signal.get("market_linkage")
                    else signal
                    for signal in snapshot["signals"]
                ],
            }
        return DailyStateView(
            symbol=symbol,
            evaluated_at=None
            if head is None
            else _shanghai_datetime(datetime.fromisoformat(head["updated_at"])),
            status="CURRENT" if current else "AWAITING_EVALUATION" if active else "INACTIVE",
            reason="MARKET_LINKAGE_SOURCE_CHANGED" if linked_stale else None,
            snapshot=None
            if head is None
            else DailyEvaluationApiView.model_validate_json(
                __import__("json").dumps(snapshot)
            ),
        )


def read_daily_supplements(lifecycle, *, candidate_json):
    from trade_plan_monitor.ai.daily_review import DailySupplement, semantic_values

    draft = load_daily_draft_json(candidate_json)
    digest = daily_draft_content_sha256(draft)
    values = semantic_values(draft)
    identity = daily_hash(
        "daily-human-supplements-v1", {"symbol": draft.symbol, "content_hash": digest}
    )
    with lifecycle._unit_of_work() as work:
        row = work.daily.get(identity)
        if row is None:
            return {"content_hash": digest, "revision": 0, "supplements": []}
        supplements = tuple(
            DailySupplement.model_validate(s) for s in row["payload"]["supplements"]
        )
        if any(
            s.candidate_content_hash != digest
            or s.path not in values
            or type(s.value) is not type(values[s.path])
            or s.value != values[s.path]
            for s in supplements
        ):
            raise ValueError("stored supplement differs from its exact candidate")
        return {
            "content_hash": digest,
            "revision": row["revision"],
            "supplements": [s.model_dump(mode="json") for s in supplements],
            **({"buy_suspension_replacement_intent": row["payload"][
                "buy_suspension_replacement_intent"]}
               if row["payload"].get("buy_suspension_replacement_intent") is not None else {}),
        }


def _conflict(reason):
    from trade_plan_monitor.web.errors import ApiError
    from trade_plan_monitor.web.schemas import ApiErrorCode, ErrorDetail

    raise ApiError(
        ApiErrorCode.CONFLICT,
        details=(
            ErrorDetail(
                location=("body", "causeId"),
                code=reason,
                message="Simulation authority is unavailable",
            ),
        ),
    )


def _private_fact_target(work, details, command, now, selection):
    """Derive native target and optional actual observation under the existing writer."""
    if not isinstance(selection, tuple) or len(selection) != 3 or selection[0] != "ORDINARY_RULE":
        raise ValueError("private fact selection requires an ordinary confirmation owner")
    reads = ActionOwnerReader(work)
    actual = reads.details(str(command.plan_version_id))
    if (actual.id, actual.symbol, actual.plan_id, actual.content_hash) != (
            details.id, details.symbol, details.plan_id, command.content_hash):
        raise ValueError("private fact requires its exact original version and content")
    reads.coverage(actual)
    require_current_coverage(work, actual, require_review=True)
    plan = load_plan_json(actual.payload_json)
    if not isinstance(plan, UnifiedTradePlan):
        raise ValueError("private fact requires a current native condition plan")
    matches = tuple(t for t in list_reviewed_fact_targets(plan, plan_version_id=actual.id,
                    content_hash=actual.content_hash)
                    if (t.owner_kind, t.owner_id, t.condition_path) == selection)
    if len(matches) != 1:
        raise ValueError("private fact selection does not identify one native leaf")
    target = matches[0]
    ref = resolve_reviewed_fact_target(plan, target, plan_version_id=actual.id)
    rule = next(r for r in plan.ordinary_rules if r.rule_id == ref.owner_id)
    if command.condition_selection is not None and (
        not supports_ordinary_condition_facts(plan, rule) or ref.validity_scope != "TRADE_DATE"
    ):
        raise ValueError("public selection requires a supported ordinary TRADE_DATE confirmation")
    if (ref.fact_kind != command.kind
            or json.loads(ref.observation_context)["purpose"] != "ORDINARY_CONFIRMATION"):
        raise ValueError("private fact kind or observation purpose differs")
    if rule.validity.mode == "DATE_RANGE" and not (
            rule.validity.start_date <= command.trade_date <= rule.validity.end_date):
        raise ValueError("private fact lies outside its rule validity")
    row = reads.daily("evaluation-head-" + actual.symbol)
    if row is None or row["kind"] != "EVALUATION" or row["symbol"] != actual.symbol:
        raise ValueError("private fact requires its actual observation head")
    head = DailyEvaluationState.model_validate(row["payload"])
    if (head.symbol, head.plan_version_id, head.content_hash, head.plan_hash, head.review_id) != (
            actual.symbol, actual.id, actual.content_hash, plan_sha256(plan), actual.review_id
    ) or head.evaluated_at > now:
        raise ValueError("private fact observation owner differs")
    observation = None
    if rule.confirmation.kind == "OFFICIAL_DAILY_CLOSE":
        series = head.daily_evidence
        complete = (head.official_trade_date == command.trade_date and series is not None
                    and series.symbol == actual.symbol
                    and series.bars[-1].trade_date == command.trade_date and series.cutoff <= now)
    else:
        end = head.minute_target
        complete = (not requires_daily(rule.condition) and end is not None
                    and end.date() == command.trade_date and end <= now
                    and bool(head.five_minute_bars) and head.five_minute_bars[-1].bar_end == end
                    and head.five_minute_bars[-1].symbol == actual.symbol)
        if complete:
            prefix = tuple(b for b in head.minute_prefix
                           if end - timedelta(minutes=5) < b.bar_end <= end)
            complete = (all(b.received_at <= head.evaluated_at for b in prefix)
                        and aggregate_five_minute_bar(prefix, bucket_end=end, is_open=True)
                        == head.five_minute_bars[-1])
    if not complete:
        raise ValueError("private fact requires its exact completed confirmation period")
    if rule.confirmation.kind == "COMPLETED_BAR_CLOSE":
        observation = ReviewedFactObservation(bar_end=end,
            source_hash=reviewed_fact_observation_source_hash(prefix, head.five_minute_bars[-1])
        ).model_dump(mode="json")
    if ref.validity_scope == "SIGNAL" and command.signal_id is None:
        raise ValueError("private fact requires its exact signal")
    if command.signal_id is not None:
        signal = reads.daily(command.signal_id)
        value = {} if signal is None else signal["payload"]
        if (signal is None or signal["kind"] != "SIGNAL" or signal["symbol"] != actual.symbol
                or (value.get("signal_id"), value.get("plan_version_id"), value.get("review_id"),
                    value.get("rule_id"), value.get("side"), value.get("lineage"),
                    value.get("confirmed_trade_date"), value.get("confirmation_kind")) != (
                        command.signal_id, actual.id, actual.review_id, rule.rule_id, rule.side,
                        actual.plan_id, str(command.trade_date), rule.confirmation.kind)
                or value.get("state") not in {"CONFIRMED", "READY"}
                or rule.confirmation.kind == "COMPLETED_BAR_CLOSE"
                and value.get("confirmed_at") != head.minute_target.isoformat()):
            raise ValueError("private fact signal owner or observation period differs")
    return target.model_dump(mode="json"), observation


def _record_fact(work, details, command, now, *, evidence_head=None, fact_selection=None):
    """Shared scoped fact admission/write; research may provide its frozen current source head."""
    identity = daily_hash("daily-human-fact-v1",
                          {"symbol": details.symbol, "fact_id": command.fact_id})
    target, observation = None, None
    with work.daily.session.no_autoflush:
        old = ActionOwnerReader(work).daily(identity)
        previous = {} if old is None else old["payload"]
        if "reviewed_fact_target" in previous and fact_selection is None:
            raise ValueError("a bound FACT requires the same explicit private selection")
        if fact_selection is not None:
            if evidence_head is not None:
                raise ValueError("private fact selection cannot borrow a replay observation head")
            target, observation = _private_fact_target(work, details, command, now, fact_selection)
            if old is not None and (
                previous.get("reviewed_fact_target") != target
                or previous.get("reviewed_fact_observation") != observation
                or tuple(previous.get(k) for k in ("kind", "trade_date", "signal_id")) != (
                    command.kind, str(command.trade_date), command.signal_id)
            ):
                raise ValueError("an existing FACT cannot erase, move or widen its target binding")
    if command.trade_date > now.date():
        raise ValueError("future evidence is not available")
    official = command.official_evidence
    if official is not None and not official.published_at <= official.verified_at <= now:
        raise ValueError("official evidence publication/verification is future or inconsistent")
    if command.signal_id is not None:
        signal = work.daily.get(command.signal_id)
        if signal is None or signal["symbol"] != details.symbol or signal["kind"] != "SIGNAL":
            raise ValueError("fact signal scope does not exist")
    if command.kind not in {
        "TRADABILITY",
        "FULL_SESSION_SUSPENSION",
        "INDEPENDENT_EVENT",
        "SIGNAL_INVALIDATION",
    }:
        head = (
            evidence_head
            if evidence_head is not None
            else work.daily.get("evaluation-head-" + details.symbol)
        )
        series = (
            None
            if head is None or head["payload"].get("daily_evidence") is None
            else DailySeries.model_validate(head["payload"]["daily_evidence"])
        )
        daily_match = series is not None and any(
            b.trade_date == command.trade_date for b in series.bars
        )
        minute_match = _minute_reviewed_fact_scope(details, command, head, now)
        if not daily_match and not minute_match:
            raise ValueError(
                "qualitative evidence requires its exact completed confirmation period"
            )
    row = work.daily.save(
        identity,
        kind="FACT",
        symbol=details.symbol,
        lineage=details.plan_id,
        expected_revision=command.expected_revision,
        payload={
            "plan_version_id": details.id,
            "content_hash": details.content_hash,
            "kind": command.kind,
            "trade_date": str(command.trade_date),
            "signal_id": command.signal_id,
            "evidence": command.evidence,
            "verified": True,
            "satisfied": command.satisfied,
            "prior_signal_id": command.signal_id if command.kind == "INDEPENDENT_EVENT" else None,
            "verified_at": now.isoformat(),
            "available_at": now.isoformat(),
            "official_evidence": None if official is None else official.model_dump(mode="json"),
            **({"reviewed_fact_target": target} if target is not None else {}),
            **({"reviewed_fact_observation": observation} if observation is not None else {}),
        },
    )
    return row
