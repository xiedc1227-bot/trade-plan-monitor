"""Source correspondence for the dated first-buy board requirements."""

from trade_plan_monitor.domain.daily_plan_validation import daily_draft_content_sha256
from trade_plan_monitor.domain.daily_scope import scope_hash
from trade_plan_monitor.domain.unified_plan_models import MinuteFirstBuyPullback, UnifiedAny

_PATHS = tuple(f"ordinary_rules[0].condition.conditions[{index}].board_gate" for index in range(2))
_CLAUSES = ("固态电池板块没有明显放量杀跌；", "并且BK0968环境不弱：")


def is_first_buy_board_path(path):
    return path in _PATHS


def first_buy_board_obligations(draft, source, obligations, supplement):
    if (
        draft.schema_version != 10
        or not draft.ordinary_rules
        or supplement.path not in _PATHS
        or supplement.source_hash != scope_hash(source)
        or supplement.candidate_content_hash != daily_draft_content_sha256(draft)
    ):
        return ()
    rule = draft.ordinary_rules[0]
    root = rule.condition
    if (
        rule.side != "BUY"
        or not rule.rule_id
        or not isinstance(root, UnifiedAny)
        or len(root.conditions) != 2
        or not all(isinstance(leaf, MinuteFirstBuyPullback) for leaf in root.conditions)
        or tuple(leaf.route for leaf in root.conditions) != ("A", "B")
    ):
        return ()
    index = _PATHS.index(supplement.path)
    gate = root.conditions[index].board_gate
    if gate is None or supplement.value != gate.model_dump(mode="json"):
        return ()
    a = source.find("路径A：回踩低吸")
    b = source.find("路径B：不给低吸，直接突破")
    a_gate = source.find(_CLAUSES[0], a)
    b_gate = source.find(_CLAUSES[1], b)
    if not 0 <= a < a_gate < b < b_gate or any(source.count(text) != 1 for text in _CLAUSES):
        return ()
    start = (a_gate, b_gate)[index]
    return tuple(
        row
        for row in obligations
        if row.obligation_id == supplement.obligation_id
        and row.state == "UNRESOLVED"
        and row.start == start
        and row.end == start + len(_CLAUSES[index])
        and row.excerpt == _CLAUSES[index]
    )
