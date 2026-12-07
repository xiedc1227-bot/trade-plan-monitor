"""Protect reviewed nominal price levels when a QFQ window spans a real factor change."""
from trade_plan_monitor.domain.unified_plan_models import condition_leaves

NOMINAL_PRICE_REVIEW_REQUIRED = "DAILY_NOMINAL_PRICE_REVIEW_REQUIRED"
_FIXED_PRICE_TYPES = {
    "DAILY_BREAKOUT_RETEST_ROUTE",
    "DAILY_PRICE_IN_RANGE",
    "DAILY_PRIOR_CLOSE",
    "DAILY_PULLBACK_ROUTE",
    "MINUTE_CLOSE_BELOW",
    "MINUTE_CLOSE_IN_RANGE",
    "MINUTE_FIRST_BUY_PULLBACK",
}


def uses_nominal_condition(condition):
    return any(
        leaf.type in _FIXED_PRICE_TYPES
        or (getattr(reference := getattr(leaf, "reference", None), "mode", None) == "FIXED"
            and reference.unit == "FEN")
        for leaf in condition_leaves(condition)
    )


def nominal_price_review_rules(plan, corporate_action):
    if not corporate_action:
        return frozenset()
    return frozenset(
        rule.rule_id for rule in plan.ordinary_rules
        if (getattr(rule, "zone", None) is not None
            or getattr(rule, "execution_open_max_fen", None) is not None
            or (getattr(rule, "condition", None) is not None
                and uses_nominal_condition(rule.condition))
            or (getattr(policy := getattr(rule, "independent_signal", None),
                        "reset_condition", None) is not None
                and uses_nominal_condition(policy.reset_condition)))
    )


def data_blockers_for_rule(snapshot, rule_id):
    blockers = snapshot.get("data_blockers", ())
    affected = snapshot.get("nominal_price_review_rules")
    if rule_id is None or not affected or rule_id in affected:
        return blockers
    return tuple(code for code in blockers if code != NOMINAL_PRICE_REVIEW_REQUIRED)
