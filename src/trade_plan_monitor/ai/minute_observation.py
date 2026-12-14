"""Preserve the exact minute, price field and inclusive bound of a reminder."""

import json
import re
from decimal import Decimal

_NATURAL = re.compile(
    r"(?:观察|监控|提醒|当|如果|若|每个交易日首次|每日首次|盘中|已完成的|按)*"
    r"(?:1|一)分钟(?:K线)?(?:的)?(收盘价?|最高价?|最低价?)"
    r"(大于等于|不低于|至少|>=|≥|小于等于|不高于|至多|<=|≤)"
    r"(\d+(?:\.\d{1,2})?)元?(?:时|则|就|只|仅|请|价格|做|发出|，|,)*"
    r"(?:观察提醒|提醒|通知|预警)(?:我)?(?:一次)?[。；;.!！]?"
)


def _natural_match(text, condition):
    match = _NATURAL.fullmatch(re.sub(r"\s+", "", text))
    if not match:
        return False
    field, bound, price = match.groups()
    return (
        {"最高": "HIGH", "最低": "LOW", "收盘": "CLOSE"}[field[:2]] == condition.field
        and ("GTE" if bound in {"大于等于", "不低于", "至少", ">=", "≥"} else "LTE")
        == condition.operator and Decimal(price) * 100 == condition.price_fen
    )


def explicit_observation(draft, mapped, bindings):
    """One complete reminder clause may prove only its own alert and no other policy."""
    if (not mapped.paths or mapped.disposition != "POLICY"
            or not mapped.paths[0].startswith("alert_rules[")):
        return False
    for index, rule in enumerate(getattr(draft, "alert_rules", ())):
        if getattr(rule.condition, "type", None) != "MINUTE_PRICE_THRESHOLD":
            continue
        root = f"alert_rules[{index}]."
        required = {root + "condition." + key for key in rule.condition.model_dump()}
        required.update({root + "kind", root + "confirmation.kind",
                         root + "confirmation.timeframe_minutes"})
        if not required <= set(mapped.paths) <= required | {root + "rule_id"}:
            continue
        return (
            getattr(rule.confirmation, "timeframe_minutes", None) == 1
            and rule.kind == "RISK_ALERT"
            and all(path in bindings and bindings[path].clause_ids == (mapped.clause_id,)
                    and bindings[path].origin in {"SOURCE", "SOURCE_SEMANTIC",
                                                  "SOURCE_INTERPRETATION"}
                    for path in mapped.paths)
            and _natural_match(mapped.excerpt, rule.condition)
        )
    return False


def observation_issues(draft, mapping):
    for index, rule in enumerate(draft.alert_rules):
        condition = rule.condition
        if getattr(condition, "type", None) != "MINUTE_PRICE_THRESHOLD":
            continue
        root = f"alert_rules[{index}]"
        cited = {identity for b in mapping.bindings if b.path.startswith(root + ".condition.")
                 for identity in b.clause_ids}
        fragments = [c.excerpt for c in mapping.clauses if c.clause_id in cited]
        # Native authoring also accepts independently bound, exact path assignments.
        declared = {f"{root}.condition.{name}": value
                    for name, value in condition.model_dump(mode="json").items()}
        if all(any(re.fullmatch(re.escape(path) + r"\s*=\s*" + re.escape(json.dumps(value)),
                                fragment.strip()) for fragment in fragments)
               for path, value in declared.items()):
            continue
        if not _natural_match("".join(fragments), condition):
            yield {
                "path": root + ".condition",
                "code": "MINUTE_OBSERVATION_SOURCE_REQUIRED",
                "reason": "Verify the explicit one-minute reminder, field and inclusive price.",
            }
