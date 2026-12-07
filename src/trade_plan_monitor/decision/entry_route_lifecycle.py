"""Two bounded A1 attempts under a reviewed plan-version lifecycle."""

from datetime import date, time

from trade_plan_monitor.decision.confirmation_index_gate import confirmation_index_proof_matches
from trade_plan_monitor.decision.unified_conditions import (
    condition_evidence_matches,
    entry_route_index,
    frozen_signal_root,
)
from trade_plan_monitor.domain.daily_hash import daily_hash


def entry_lifecycle_rule(plan):
    """Resolve the exact opted-in first rule, without changing old rule scopes."""
    policy = getattr(plan, "buy_lifecycle", None)
    if (policy is None or not plan.ordinary_rules
            or plan.ordinary_rules[0].rule_id != policy.entry_rule_id):
        return None
    return plan.ordinary_rules[0]


def lifecycle_scopes_buy(plan, rule):
    first = entry_lifecycle_rule(plan)
    return first is not None and rule.side == "BUY" and (rule == first or (
        rule.independent_signal.mode == "AFTER_RULE_COMPLETED"
        and rule.independent_signal.prior_rule_id == first.rule_id
    ))


def lifecycle_signal_id(plan, rule, version_id, *, route=None):
    """Leave the legacy occurrence hash alone and seal each opted-in owner."""
    return daily_hash("daily-buy-lifecycle-occurrence-v1", {
        "symbol": plan.symbol,
        "lineage": plan.plan_id,
        "plan_version_id": version_id,
        "rule_id": rule.rule_id,
        "role": "A1" if route is not None else "A2",
        "route": route,
    })


def lifecycle_route_ids(plan, rule, version_id):
    return tuple(lifecycle_signal_id(plan, rule, version_id, route=i) for i in (0, 1))


def route_attempts_are_owned(plan, rule, version_id, attempts):
    if attempts is None:
        return False
    allowed = lifecycle_route_ids(plan, rule, version_id)
    seen = set()
    for signal in attempts:
        identity = signal["signal_id"]
        if (identity not in allowed or identity in seen
                or signal["rule_id"] != rule.rule_id
                or signal["plan_version_id"] != version_id
                or signal["lineage"] != plan.plan_id
                or signal["side"] != "BUY" or signal["bucket"] != "TACTICAL"
                or signal["planned_qty"] != rule.quantity
                or signal["confirmation_kind"] != "OFFICIAL_DAILY_CLOSE"
                or signal["execution_window"] != "NEXT_EXCHANGE_SESSION_ONLY"):
            return False
        seen.add(identity)
    return True


def _expired_before(rule, signal, *, route, day):
    root = frozen_signal_root(rule, signal)
    return (root is not None and entry_route_index(rule, root) == route
            and signal["state"] == "EXPIRED" and not signal.get("risk_invalidated")
            and signal["simulated_qty"] == 0 and signal["execution_date"] is not None
            and date.fromisoformat(signal["execution_date"]) <= day)


def _known_branch(rule, root, selected):
    """A selected remaining branch needs its own price proof, not its retired sibling."""
    return (root is not None and rule.condition.type == "ANY"
            and len(root.children) == len(rule.condition.conditions) == 2
            and root.outcome == "SATISFIED"
            and condition_evidence_matches(rule.condition, root, verify_negative=True)
            and root.children[selected].outcome == "SATISFIED")


def next_entry_route(plan, rule, version_id, attempts, root, *, review_id, day, execution,
                     evaluated_at):
    """First verified branch wins; one expired attempt can restore its sibling."""
    if (evaluated_at is None or evaluated_at.date() < day
            or (evaluated_at.date() == day and evaluated_at.time() < time(15))
            or execution is None or evaluated_at.date() > execution
            or (evaluated_at.date() == execution and evaluated_at.time() >= time(15))
            or not route_attempts_are_owned(plan, rule, version_id, attempts)):
        return None
    if not attempts:
        return entry_route_index(rule, root)
    if len(attempts) != 1 or attempts[0]["review_id"] != review_id:
        return None
    siblings = lifecycle_route_ids(plan, rule, version_id)
    expired = siblings.index(attempts[0]["signal_id"])
    selected = 1 - expired
    if _expired_before(rule, attempts[0], route=expired, day=day):
        return selected if _known_branch(rule, root, selected) else None
    return None


def frozen_entry_route(plan, rule, signal, attempts, root):
    """Revalidate a stored attempt's branch identity before fill or risk attribution."""
    if not route_attempts_are_owned(plan, rule, signal["plan_version_id"], attempts):
        return None
    identities = lifecycle_route_ids(plan, rule, signal["plan_version_id"])
    own = next((attempt for attempt in attempts
                if attempt["signal_id"] == signal["signal_id"]), None)
    if own is None or any(own[field] != signal[field] for field in (
        "review_id", "confirmed_trade_date", "execution_date", "evidence_fingerprint",
    )):
        return None
    selected = identities.index(signal["signal_id"])
    others = tuple(row for row in attempts if row["signal_id"] != signal["signal_id"])
    if not others:
        return selected if root is not None and entry_route_index(rule, root) == selected else None
    day = date.fromisoformat(signal["confirmed_trade_date"])
    if (len(others) == 1 and others[0]["review_id"] == signal["review_id"]
            and _expired_before(rule, others[0], route=1 - selected, day=day)
            and _known_branch(rule, root, selected)):
        return selected
    return None


def completed_lifecycle_entry(plan, version_id, attempts, evaluated_at):
    """Only one full A1 fill of this exact version can unlock its dependent buy."""
    rule = entry_lifecycle_rule(plan)
    if rule is None or not route_attempts_are_owned(plan, rule, version_id, attempts):
        return None
    fills = [signal for signal in attempts if signal["state"] == "SIMULATED"]
    if len(fills) != 1:
        return None
    signal = fills[0]
    if (signal["simulated_qty"] == rule.quantity and signal["execution_date"] is not None
            and evaluated_at is not None
            and signal["execution_date"] <= str(evaluated_at.date())
            and confirmation_index_proof_matches(plan, rule, signal, evaluated_at)
            and frozen_entry_route(plan, rule, signal, attempts,
                                   frozen_signal_root(rule, signal)) is not None):
        return signal
    return None
