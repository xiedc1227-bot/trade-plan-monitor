"""Each reviewed signal can register a single fill within its explicit window."""

from datetime import datetime, time

from trade_plan_monitor.decision.confirmation_index_gate import (
    INDEX_PROOF_INVALID,
    INDEX_UNVERIFIED,
    ConfirmationIndexProof,
    confirmation_index_proof_matches,
    evaluate_confirmation_index,
)
from trade_plan_monitor.decision.daily_lifecycle import expire_daily_signal, next_session
from trade_plan_monitor.decision.entry_route_lifecycle import (
    completed_lifecycle_entry,
    entry_lifecycle_rule,
    frozen_entry_route,
    lifecycle_scopes_buy,
    lifecycle_signal_id,
    next_entry_route,
)
from trade_plan_monitor.decision.unified_conditions import (
    entry_route_index,
    evaluate_unified_condition,
    frozen_signal_root,
    requires_daily,
    requires_minutes,
    route_stop_for_entry,
)
from trade_plan_monitor.domain.unified_plan_models import (
    AfterRuleCompleted,
    OncePerRule,
    UnifiedResetPolicy,
    capped_pullback,
    carried_second_entry,
    condition_leaves,
)
from trade_plan_monitor.state.daily_repository import daily_hash
from trade_plan_monitor.state.daily_state_models import permits_partial_signal_fill


def supports_ordinary_condition_facts(plan, rule):
    if plan.schema_version == 5:
        return rule.confirmation.kind in {"OFFICIAL_DAILY_CLOSE", "COMPLETED_BAR_CLOSE"}
    if plan.schema_version != 10 or rule.confirmation.kind != "OFFICIAL_DAILY_CLOSE":
        return False
    scopes = {leaf.validity_scope for leaf in condition_leaves(rule.condition)
              if leaf.type == "REVIEWED_FACT"}
    return scopes == {"TRADE_DATE"}


def _signal_occurrence_id(plan, rule, independent=None):
    return daily_hash(
        "condition-signal-occurrence-v1",
        {
            "lineage": plan.plan_id,
            "symbol": plan.symbol,
            "rule_id": rule.rule_id,
            "side": rule.side,
            "independent": independent or "FIRST",
        },
    )


def _verified_first_fill(plan, attempts, version_id, review_id):
    if not attempts or len(attempts) != 1:
        return None
    prior = attempts[0]
    first = plan.ordinary_rules[0]
    if (prior.get("plan_version_id") == version_id and prior.get("review_id") == review_id
            and prior.get("lineage") == plan.plan_id and prior.get("rule_id") == "A1"
            and prior.get("signal_id") == _signal_occurrence_id(plan, first, version_id)
            and prior.get("state") == "SIMULATED" and prior.get("side") == "BUY"
            and prior.get("bucket") == "TACTICAL" and prior.get("execution_date")
            and prior.get("simulated_qty") == prior.get("planned_qty") == first.quantity):
        return prior
    return None


def _verified_carried_fill(plan, attempts, version_id):
    """A half-position A2 needs the earlier version's still-current, receipted A1 fill."""
    rule = carried_second_entry(plan)
    if rule is None or not attempts or len(attempts) != 1:
        return None
    prior = attempts[0]
    if (prior.get("plan_version_id") and prior.get("plan_version_id") != version_id
            and prior.get("rule_id") == "A1" and prior.get("state") == "SIMULATED"
            and prior.get("side") == "BUY" and prior.get("bucket") == "TACTICAL"
            and prior.get("execution_date") and prior.get("carried_simulation_id")
            and type(prior.get("carried_inventory_revision")) is int
            and prior.get("simulated_qty") == prior.get("planned_qty")
            == plan.position.tactical_target_qty):
        return prior
    return None


def entry_quantity_matches(plan, rule, signal):
    """Bind route attribution to the native fixed quantity or sealed linked-market sizing."""
    from trade_plan_monitor.domain.market_linkage_models import MarketLinkedRule

    if not isinstance(rule, MarketLinkedRule):
        return signal.get("market_linkage") is None and signal["planned_qty"] == rule.quantity
    from trade_plan_monitor.decision.market_exception_decision import parse_linkage_decision
    from trade_plan_monitor.domain.plan_hash import daily_plan_content_sha256

    linked = signal.get("market_linkage")
    if not isinstance(linked, dict):
        return False
    try:
        decision = parse_linkage_decision(linked)
    except ValueError:
        return False
    return (decision.content_hash == daily_plan_content_sha256(plan)
            and decision.rule_id == rule.rule_id
            and str(decision.decision_session) == signal["confirmed_trade_date"]
            and signal["planned_qty"] == decision.calculation.authorized_quantity > 0)


def evaluate_rule_condition(plan, rule, series, *, session_dates=(), session_cutoff=None, **kwargs):
    """Use the exchange close for an opted-in A2, including in replay evidence."""
    ma20_sessions = None
    if (isinstance(getattr(rule, "independent_signal", None), AfterRuleCompleted)
            and lifecycle_scopes_buy(plan, rule)
            and rule.confirmation.kind == "OFFICIAL_DAILY_CLOSE"):
        ma20_sessions = ()
        if session_cutoff is not None:
            day = session_cutoff.date()
            after_close = session_cutoff.time() >= time(15)
            ma20_sessions = tuple(
                session for session in sorted(set(session_dates))
                if session < day or (session == day and after_close)
            )
    return evaluate_unified_condition(rule.condition, series, ma20_sessions=ma20_sessions, **kwargs)


def confirm_signal(
    plan,
    rule,
    *,
    series,
    facts,
    previous,
    session_dates,
    plan_version_id,
    review_id,
    bars=(),
    target=None,
    trading_calendar=(),
    evaluated_at=None,
    linkage=None,
    candidate_only=False,
    _condition_facts=None,
    _fact_owner=None,
    _evaluation_observer=None,
    confirmation_index=None,
    _index_blocker_observer=None,
    buy_suspension_allowed=None,
    entry_attempts=None,
):
    """Optionally observe the actual frozen root without changing admission.

    Pre-evaluation returns produce no observation. A delivered root says nothing
    about later zone, occurrence or execution eligibility.
    """
    from trade_plan_monitor.domain.market_linkage_models import MarketLinkedRule
    from trade_plan_monitor.domain.p2_policy_models import P2Rule

    if rule.side == "BUY" and (buy_suspension_allowed is False or (
        getattr(plan, "buy_suspension", None) is not None and buy_suspension_allowed is not True
    )):
        return None
    pretrade = None
    if isinstance(rule, P2Rule):
        from trade_plan_monitor.decision.p2_composition import prepare_p2_rule
        from trade_plan_monitor.decision.p2_economics import calculate_economics
        from trade_plan_monitor.domain.p2_evidence import freeze_pretrade

        if linkage is None:
            return None
        effective, sizing = prepare_p2_rule(plan, rule, series=series,
            decision_session=linkage.decision_session, cutoff=linkage.evidence_cutoff)
        if effective is None:
            return None
        close = sizing.close_fen
        economics = calculate_economics(rule.pretrade_policy.economics,
            quantity=linkage.calculation.candidate_quantity,
            entry_fen=int(close) if close is not None and close == int(close) else None,
            symbol=plan.symbol, session=linkage.decision_session)
        if not candidate_only and economics.blockers:
            return None
        pretrade = freeze_pretrade(plan, rule, sizing=sizing, economics=economics,
            decision_session=linkage.decision_session, cutoff=linkage.evidence_cutoff)
        rule = effective

    eligible_exception = False
    if candidate_only:
        from trade_plan_monitor.decision.market_exception_decision import MarketExceptionDecision
        eligible_exception = (
            isinstance(linkage, MarketExceptionDecision)
            and linkage.calculation.route is not None
            and linkage.selection.blocker is None
            and linkage.calculation.approval is None
        )
        if not eligible_exception:
            return None
    if isinstance(rule, MarketLinkedRule) and (
        linkage is None or linkage.rule_id != rule.rule_id
        or linkage.calculation.authorized_quantity <= 0 and not eligible_exception
    ):
        return None
    daily = rule.confirmation.kind == "OFFICIAL_DAILY_CLOSE"
    staged = isinstance(rule.independent_signal, OncePerRule | AfterRuleCompleted)
    entry = rule == entry_lifecycle_rule(plan)
    versioned = lifecycle_scopes_buy(plan, rule)
    pullback = rule.side == "BUY" and capped_pullback(plan)
    if staged and not entry and any(
        signal["rule_id"] == rule.rule_id
        and (not (versioned or pullback) or signal["plan_version_id"] == plan_version_id)
        for signal in previous
    ):
        return None
    predecessor = None
    if isinstance(rule.independent_signal, AfterRuleCompleted):
        if pullback:
            predecessor = _verified_first_fill(plan, entry_attempts, plan_version_id, review_id)
        elif versioned:
            predecessor = completed_lifecycle_entry(
                plan, plan_version_id, entry_attempts, evaluated_at
            )
        else:
            predecessor = next((signal for signal in previous
                if signal["rule_id"] == rule.independent_signal.prior_rule_id
                and signal["state"] == "SIMULATED"
                and signal["simulated_qty"] == signal["planned_qty"]), None)
        if predecessor is None or (versioned and predecessor["review_id"] != review_id):
            return None
    elif rule.side == "BUY" and rule == carried_second_entry(plan):
        predecessor = _verified_carried_fill(plan, entry_attempts, plan_version_id)
        if predecessor is None:
            return None
    if daily and series is None or not daily and (target is None or not bars):
        return None
    day = series.bars[-1].trade_date if daily else target.date()
    if isinstance(rule, MarketLinkedRule):
        from trade_plan_monitor.decision.market_exception_decision import parse_linkage_decision
        from trade_plan_monitor.domain.plan_hash import daily_plan_content_sha256

        linkage = parse_linkage_decision(linkage.model_dump(mode="json"))
        if (linkage.content_hash != daily_plan_content_sha256(plan)
                or linkage.decision_session != day
                or linkage.calculation.base_quantity != rule.quantity_policy.base_quantity):
            return None
    if predecessor is not None:
        if not predecessor.get("execution_date") or str(day) < predecessor["execution_date"]:
            return None
        # Intraday fills need a known completion timestamp; never backfill an
        # earlier bar merely because the predecessor is filled at evaluation time.
        if not daily and str(day) == predecessor["execution_date"]:
            completed = predecessor.get("simulated_at")
            if completed is None or datetime.fromisoformat(completed) >= target:
                return None
    if daily and requires_minutes(rule.condition) and (target is None or target.date() != day):
        return None
    if not daily and requires_daily(rule.condition):
        last_official_day = next(
            (
                session
                for session in reversed(session_dates)
                if datetime.combine(session, time(15), target.tzinfo) <= target
            ),
            None,
        )
        if series is None or series.bars[-1].trade_date != last_official_day:
            return None
    if rule.validity.mode == "DATE_RANGE" and not (
        rule.validity.start_date <= day <= rule.validity.end_date
    ):
        return None
    condition_facts, fact_context = facts, {}
    if _condition_facts is not None or _fact_owner is not None:
        if (not supports_ordinary_condition_facts(plan, rule)
                or candidate_only or linkage is not None
                or not isinstance(_condition_facts, tuple)
                or _fact_owner != (plan, plan_version_id, "ORDINARY_RULE", rule.rule_id)
                or rule not in plan.ordinary_rules):
            return None
        condition_facts = _condition_facts
        fact_context = {"_fact_owner": _fact_owner, "_condition_path": "condition"}
    evidence = evaluate_rule_condition(
        plan,
        rule,
        series,
        session_dates=session_dates,
        session_cutoff=evaluated_at,
        facts=condition_facts,
        macd_min_observations=500
        if plan.monitoring is None
        else plan.monitoring.macd_min_observations,
        bars=bars,
        target=target,
        trading_calendar=trading_calendar,
        evaluated_at=evaluated_at,
        **fact_context,
    )
    if _evaluation_observer is not None:
        _evaluation_observer(evidence)
    if evidence.outcome != "SATISFIED":
        return None
    if (not entry and route_stop_for_entry(plan, rule) is not None
            and entry_route_index(rule, evidence) is None):
        return None
    if rule.zone is not None:
        zone = getattr(plan.levels, "low_buy" if rule.zone == "LOW_BUY" else "pressure")
        price = series.bars[-1].close if daily else bars[-1].close_fen
        if not zone.contains(price):
            return None
    old = () if staged else tuple(s for s in previous if s["side"] == rule.side)
    independent = plan_version_id if pullback else None
    if old:
        prior = old[-1]
        if prior["state"] in {"CONFIRMED", "READY"}:
            return None
        if isinstance(rule.independent_signal, UnifiedResetPolicy):
            reset = prior.get("reset_trade_date")
            if reset is None or not prior["confirmed_trade_date"] < reset < str(day):
                return None
            independent = "reset:" + reset
        else:
            event = next(
                (
                    f
                    for f in facts
                    if "reviewed_fact_target" not in f and f.get("kind") == "INDEPENDENT_EVENT"
                    and f.get("prior_signal_id") == prior["signal_id"]
                    and f.get("trade_date") == str(day)
                    and f.get("verified") is True
                ),
                None,
            )
            if event is None:
                return None
            independent = event["id"]
    execution = next_session(day, session_dates) if daily else day
    selected_route = None
    if entry:
        selected_route = next_entry_route(
            plan, rule, plan_version_id, entry_attempts, evidence,
            review_id=review_id, day=day, execution=execution, evaluated_at=evaluated_at,
        )
        if selected_route is None:
            return None
    packed = [evidence.model_dump(mode="json")]
    fingerprint = daily_hash("condition-signal-evidence-v1", packed)
    identity = (lifecycle_signal_id(plan, rule, plan_version_id, route=selected_route)
                if versioned else _signal_occurrence_id(plan, rule, independent))
    index_proof = None
    if (index_gate := getattr(rule, "confirmation_index_gate", None)) is not None:
        if not daily or series.symbol != plan.symbol:
            proof, blocker = None, INDEX_UNVERIFIED
        else:
            proof, blocker = evaluate_confirmation_index(
                index_gate, snapshot=confirmation_index, series=series,
                session_dates=session_dates, cutoff=evaluated_at,
            )
        if blocker is not None:
            if _index_blocker_observer is not None:
                _index_blocker_observer(blocker)
            return None
        index_proof = ConfirmationIndexProof(
            symbol=plan.symbol, rule_id=rule.rule_id, plan_version_id=plan_version_id,
            review_id=review_id, signal_id=identity, condition_evidence_fingerprint=fingerprint,
            **proof,
        ).model_dump(mode="json")
    return {
        **({"confirmation_index_proof": index_proof} if index_proof is not None else {}),
        **({"execution_expires_at": evidence.execution_expires_at.isoformat()}
           if evidence.execution_expires_at is not None else {}),
        **({"pretrade": pretrade.model_dump(mode="json")} if pretrade is not None else {}),
        **({"occurrence_mode": rule.independent_signal.mode} if staged else {}),
        "signal_id": identity,
        "rule_id": rule.rule_id,
        "side": rule.side,
        "bucket": rule.bucket,
        "lineage": plan.plan_id,
        "state": "CONFIRMED",
        "planned_qty": (0 if candidate_only else linkage.calculation.candidate_quantity
                        if isinstance(rule, MarketLinkedRule) else rule.quantity),
        **({"market_linkage": linkage.model_dump(mode="json")}
           if isinstance(rule, MarketLinkedRule) else {}),
        "simulated_qty": 0,
        "confirmed_trade_date": str(day),
        "execution_date": None if execution is None else str(execution),
        "evidence_fingerprint": fingerprint,
        "evidence": packed,
        "plan_version_id": plan_version_id,
        "review_id": review_id,
        "basis_id": series.basis_id if series is not None else "minute-ta-v1",
        "executable_qty": 0,
        "blockers": [],
        "confirmation_kind": rule.confirmation.kind,
        "confirmed_at": None if daily else target.isoformat(),
        "execution_window": rule.execution_window,
    }


def check_execution(
    plan, signal, *, inventory, quote_fen, evaluated_at, tradable, risk_blocked, risk_known,
    capital_inputs=None, buy_suspension_allowed=None, buy_suspension_latched=False,
    rule_revocation_blocker=None, session_open=None, entry_attempts=None,
):
    simulated = signal["simulated_qty"]
    remaining = signal["planned_qty"] - simulated
    if remaining not in {0, signal["planned_qty"]}:
        if not (
            signal["state"] == "SIMULATED" and signal["executable_qty"] == 0
            and type(simulated) is int and 0 < simulated < signal["planned_qty"]
            and simulated % 100 == 0 and permits_partial_signal_fill(plan.schema_version, signal)
        ):
            raise ValueError("signal consumption must be atomic")
        remaining = 0
    signal = expire_daily_signal(signal, evaluated_at)
    state, blockers = signal["state"], []
    if signal["side"] == "BUY" and rule_revocation_blocker is not None:
        from trade_plan_monitor.decision.official_close_revocation import RULE_REVOKED

        blockers.append(rule_revocation_blocker)
        if rule_revocation_blocker == RULE_REVOKED and state != "SIMULATED":
            state = "INVALIDATED"
    if signal["side"] == "BUY" and (buy_suspension_allowed is False or (
        getattr(plan, "buy_suspension", None) is not None and buy_suspension_allowed is not True
    )):
        blockers.append("BUY_SUSPENSION_LATCHED" if buy_suspension_latched
                        else "BUY_SUSPENSION_UNVERIFIED")
        if buy_suspension_latched and state != "SIMULATED":
            state = "INVALIDATED"
    clock = evaluated_at.time().replace(tzinfo=None)
    if state in {"SIMULATED", "INVALIDATED", "EXPIRED"}:
        blockers.append(state)
    in_execution_session = str(evaluated_at.date()) == signal["execution_date"] and (
        time(9, 30) <= clock < time(11, 30) or time(13) <= clock < time(15)
    )
    if not in_execution_session:
        blockers.append("OUTSIDE_EXECUTION_SESSION")
    if not tradable or quote_fen is None:
        blockers.append("TRADABILITY_OR_QUOTE_UNVERIFIED")
    rule = next((r for r in plan.ordinary_rules if r.rule_id == signal["rule_id"]), None)
    if rule is None:
        blockers.append("SIGNAL_RULE_REPLACED")
    elif rule.zone is not None and (
        quote_fen is None
        or not getattr(plan.levels, "low_buy" if rule.zone == "LOW_BUY" else "pressure").contains(
            quote_fen
        )
    ):
        blockers.append("OUTSIDE_PRICE_ZONE")
    if (rule is not None
            and not confirmation_index_proof_matches(plan, rule, signal, evaluated_at)):
        blockers.append(INDEX_PROOF_INVALID)
    max_open_fen = getattr(rule, "execution_open_max_fen", None)
    if (max_open_fen is not None and capped_pullback(plan)
            and state not in {"SIMULATED", "INVALIDATED", "EXPIRED"}):
        version = signal["plan_version_id"]
        if (signal["signal_id"] != _signal_occurrence_id(plan, rule, version)
                or signal["side"] != "BUY" or signal["planned_qty"] != rule.quantity):
            blockers.append("ENTRY_ROUTE_UNVERIFIED")
        if isinstance(rule.independent_signal, AfterRuleCompleted):
            prior = _verified_first_fill(plan, entry_attempts, version, signal["review_id"])
            if prior is None or prior["execution_date"] > signal["confirmed_trade_date"]:
                blockers.append("ENTRY_ROUTE_UNVERIFIED")
        elif rule == carried_second_entry(plan):
            # ONCE_PER_RULE here only names the occurrence; the first fill stays required.
            prior = _verified_carried_fill(plan, entry_attempts, version)
            if (prior is None or prior["execution_date"] > signal["confirmed_trade_date"]
                    or inventory.get("revision") != prior["carried_inventory_revision"]):
                blockers.append("ENTRY_ROUTE_UNVERIFIED")
    if (max_open_fen is not None and signal["side"] == "BUY" and in_execution_session
            and state not in {"SIMULATED", "INVALIDATED", "EXPIRED"}):
        opening = current_session_open(session_open, symbol=plan.symbol, evaluated_at=evaluated_at)
        if opening is None:
            blockers.append("A1_OPEN_PRICE_UNVERIFIED")
        elif opening.price_fen > max_open_fen:
            blockers.append("A1_OPEN_PRICE_ABOVE_LIMIT")
    if rule is not None and route_stop_for_entry(plan, rule) is not None:
        root = frozen_signal_root(rule, signal)
        if rule == entry_lifecycle_rule(plan):
            route_verified = (
                frozen_entry_route(plan, rule, signal, entry_attempts, root) is not None
            )
        else:
            route_verified = (root is not None and entry_route_index(rule, root) is not None
                              and signal["signal_id"] == _signal_occurrence_id(plan, rule))
        if (not route_verified or signal["side"] != rule.side
                or not entry_quantity_matches(plan, rule, signal)):
            blockers.append("ENTRY_ROUTE_UNVERIFIED")
    elif rule is not None and lifecycle_scopes_buy(plan, rule):
        version_id = signal["plan_version_id"]
        prior = completed_lifecycle_entry(plan, version_id, entry_attempts, evaluated_at)
        if (signal["signal_id"] != lifecycle_signal_id(plan, rule, version_id)
                or signal["lineage"] != plan.plan_id or signal["side"] != rule.side
                or not entry_quantity_matches(plan, rule, signal)
                or prior is None or prior["review_id"] != signal["review_id"]
                or prior["execution_date"] > signal["confirmed_trade_date"]):
            blockers.append("ENTRY_ROUTE_UNVERIFIED")
    if risk_blocked:
        blockers.append("HIGHER_PRIORITY_RISK")
    if signal.get("risk_invalidated"):
        blockers.append("CONFIRMED_RISK_INVALIDATED_ORDINARY_SIGNAL")
        if state != "SIMULATED":
            state = "INVALIDATED"
    if not risk_known:
        blockers.append("RISK_INPUT_UNKNOWN")
    if not inventory["known"]:
        blockers.append("POSITION_UNKNOWN")
    elif signal["side"] == "BUY":
        if plan.schema_version != 9 and plan.position.max_qty - inventory["total_qty"] < remaining:
            blockers.append("MAX_QUANTITY_CAPACITY")
    elif inventory.get("sellable_tactical") is None:
        blockers.append("SELLABLE_QUANTITY_UNKNOWN")
    elif min(inventory["tactical_qty"], inventory["sellable_tactical"]) < remaining:
        blockers.append("TACTICAL_SELLABLE_INSUFFICIENT")
    capital = None
    if plan.schema_version == 9 and signal["side"] == "BUY":
        from trade_plan_monitor.decision.p3_capital import assess_capital
        from trade_plan_monitor.decision.p3_composition import CapitalMarketDecision
        from trade_plan_monitor.domain.plan_hash import daily_plan_content_sha256

        capital = assess_capital(plan.position, quantity=signal["planned_qty"],
            price_fen=quote_fen,
            total_qty=inventory["total_qty"] if inventory["known"] else None,
            symbol=plan.symbol, session=evaluated_at.date(),
            inventory_revision=inventory.get("revision"), phase="EXECUTION",
            **(capital_inputs or {"retained_basis_fen": None, "book_revision": None}))
        try:
            frozen_capital = CapitalMarketDecision.model_validate(signal.get("market_linkage"))
            matches_capital = (
                frozen_capital.content_hash == daily_plan_content_sha256(plan)
                and frozen_capital.calculation.capital.policy_hash == capital.policy_hash
                and frozen_capital.calculation.authorized_quantity == signal["planned_qty"])
        except ValueError:
            matches_capital = False
        if not matches_capital:
            blockers.append("P3_FROZEN_POLICY_CHANGED")
            if state != "SIMULATED":
                state = "INVALIDATED"
        blockers.extend(capital.blockers)
    economics = None
    if rule is not None and hasattr(rule, "pretrade_policy"):
        from trade_plan_monitor.decision.p2_economics import calculate_economics
        from trade_plan_monitor.domain.p2_evidence import FrozenPretrade
        from trade_plan_monitor.domain.plan_hash import daily_plan_content_sha256

        frozen = signal.get("pretrade")
        try:
            frozen = FrozenPretrade.model_validate(frozen)
            matches = (frozen.rule_id == rule.rule_id
                       and frozen.content_hash == daily_plan_content_sha256(plan)
                       and frozen.policy == rule.pretrade_policy)
        except ValueError:
            matches = False
        if not matches:
            blockers.append("P2_FROZEN_POLICY_CHANGED")
            if state != "SIMULATED":
                state = "INVALIDATED"
        economics = calculate_economics(rule.pretrade_policy.economics,
            quantity=signal["planned_qty"], entry_fen=quote_fen, symbol=plan.symbol,
            session=evaluated_at.date())
        blockers.extend(economics.blockers)
    if (
        not blockers and remaining > 0 and plan.schema_version == 5
        and signal["side"] == "BUY" and rule is not None and rule.side == "BUY"
        and rule.confirmation.kind == "OFFICIAL_DAILY_CLOSE"
        and rule.execution_window == "NEXT_EXCHANGE_SESSION_ONLY"
    ):
        from trade_plan_monitor.domain import market_quantity_rules
        from trade_plan_monitor.domain.market_linkage_models import legal_quantity_floor

        execution_day = evaluated_at.date()
        grid = market_quantity_rules.official_buy_grid(plan.symbol, execution_day)
        if grid is None:
            if execution_day >= market_quantity_rules.BUY_GRID_EFFECTIVE_FROM:
                blockers.append("MARKET_RULES_UNKNOWN")
        elif legal_quantity_floor(
            remaining, minimum=grid.minimum, increment=grid.increment
        ) != remaining:
            blockers.append("MARKET_QUANTITY_BELOW_MINIMUM" if remaining < grid.minimum
                            else "MARKET_QUANTITY_INCOMPATIBLE")
    if not blockers:
        state = "READY"
    elif state == "READY":
        state = "CONFIRMED"
    return {
        **signal,
        **({"pretrade_execution": economics.model_dump(mode="json")}
           if economics is not None else {}),
        **({"capital_execution": capital.model_dump(mode="json")}
           if capital is not None else {}),
        "state": state,
        "executable_qty": remaining if not blockers else 0,
        "blockers": blockers,
    }


def current_session_open(value, *, symbol, evaluated_at):
    """Read typed opening evidence for the current symbol and session, available by this cutoff."""
    if value is None:
        return None
    from trade_plan_monitor.market_data.opening import OfficialSessionOpen

    if not isinstance(value, OfficialSessionOpen):
        try:
            value = OfficialSessionOpen.model_validate(value)
        except ValueError:
            return None
    if (value.symbol == symbol and value.trade_date == evaluated_at.date()
            and value.available_at <= evaluated_at):
        return value
    return None
