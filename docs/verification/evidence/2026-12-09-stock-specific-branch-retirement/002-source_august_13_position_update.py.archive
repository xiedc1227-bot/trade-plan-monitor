"""Independent field spans for the archived Yuegui August 13 report format."""

import re
from decimal import Decimal

from trade_plan_monitor.ai.source_literal_sentences import LiteralSentence
from trade_plan_monitor.domain.daily_hash import daily_hash
from trade_plan_monitor.domain.daily_scope import scope_hash


_QTY = r"[1-9][0-9]{0,6}"
_PRICE = r"[0-9]{1,5}(?:\.[0-9]{1,2})?"
_TITLE = re.compile(r"(?m)^粤桂股份（000833）交易计划更新(?=\r?$)")
_BASIS = re.compile(
    rf"(?m)^基准：2026-08-13收盘｜现持{_QTY}股｜原成本{_PRICE}元｜"
    rf"(?P<cap>最大(?P<qty>{_QTY})股)(?=\r?$)"
)
_SECTIONS = tuple(re.compile(r"(?m)^" + heading + r"(?=\r?$)") for heading in (
    r"3\. 三个核心价格位置", rf"4\. 现在{_QTY}股仓位怎么管理",
    rf"5\. 第一笔(?P<qty>{_QTY})股什么时候买回来？",
    rf"6\. 什么时候重新满仓{_QTY}股？", r"7\. 8月14日执行规则",
))
_PRICE_TABLE = re.compile(
    rf"(?m)^位置\t新价格\t依据\t主要动作\r?\n"
    rf"(?P<pressure>压力区\t(?P<pl>{_PRICE})–(?P<ph>{_PRICE}))\t[^\r\n\t]+\t[^\r\n\t]+\r?\n"
    rf"(?P<low_buy>低吸区\t(?P<bl>{_PRICE})–(?P<bh>{_PRICE}))\t[^\r\n\t]+\t[^\r\n\t]+\r?\n"
    rf"(?P<risk>风险线\t(?P<risk_price>{_PRICE}))\t[^\r\n\t]+\t[^\r\n\t]+(?=\r?$)"
)
_CORE = re.compile(rf"(?m)^(?P<shares>核心底仓(?P<qty>{_QTY})股)：继续持有。(?=\r?$)")
_ROUTE_A = re.compile(r"(?m)^路径A：回踩低吸——优先选择(?=\r?$)")
_ROUTE_B = re.compile(r"(?m)^路径B：不给低吸，直接突破(?=\r?$)")
_PRICE_RANGE = rf"(?P<range>(?P<low>{_PRICE})–(?P<high>{_PRICE}))"
_PRICE_LINE = re.compile(rf"(?m)^{_PRICE_RANGE}(?=\r?$)")
_A_ENTRY = re.compile(
    rf"(?m)^如果回落至：\r?\n(?:[ \t]*\r?\n)*{_PRICE_RANGE}\r?\n"
    r"(?:[ \t]*\r?\n)*并出现：(?=\r?$)"
)
_B_BREAKOUT = re.compile(rf"(?m)^放量收盘站上(?P<price>{_PRICE})(?=\r?$)")
_B_RETEST = re.compile(rf"(?m)^随后如果回踩：\r?\n(?:[ \t]*\r?\n)*{_PRICE_RANGE}(?=\r?$)")
_B_QUANTITY_NOTE = re.compile(
    rf"(?m)^即使突破(?P<price>{_PRICE})，也只买(?P<qty>{_QTY})，不一次买{_QTY}。(?=\r?$)"
)
_SECOND_STEP = re.compile(r"(?m)^第二步(?=\r?$)")
_BUY_A = re.compile(rf"(?m)^→ 买回(?P<qty>{_QTY})股。(?=\r?$)")
_BUY_B = re.compile(rf"(?m)^(?P<buy>→ 买(?P<qty>{_QTY})股)，恢复{_QTY}股。(?=\r?$)")
_FINAL_BUY = re.compile(rf"(?m)^(?P<buy>→ 最后买(?P<qty>{_QTY})股)，{_QTY} → {_QTY}股满仓。(?=\r?$)")
_CLOSE_CANCEL = re.compile(rf"(?m)(?:^|；)收盘跌破(?P<price>{_PRICE})则全部加仓计划取消。(?=\r?$)")


def _unique(pattern, source, start=0, end=None):
    matches = pattern.finditer(source, start, len(source) if end is None else end)
    match = next(matches, None)
    return match if next(matches, None) is None else None


def _fen(text):
    return int(Decimal(text) * 100)


def august_13_report_fields(source):
    """Prove declarations without consuming their neighboring trading instructions."""
    title, basis = (_unique(pattern, source) for pattern in (_TITLE, _BASIS))
    levels, position, first, final, execution = (_unique(pattern, source) for pattern in _SECTIONS)
    ordered = (title, basis, levels, position, first, final, execution)
    if any(row is None for row in ordered) or any(
        left.end() >= right.start() for left, right in zip(ordered, ordered[1:])
    ):
        return ()

    fields = []
    digest = scope_hash(source)

    def add(span, expected, scope="PLAN", *, owner=()):
        start, end = span
        atoms = tuple((path, start, end) for path, _ in expected)
        expected = (*expected, *owner)
        group = daily_hash("source-literal-sentence-v1", dict(
            source_hash=digest, start=start, end=end, expected=expected,
            context=None, collection_sizes=[],
        ))
        fields.append(LiteralSentence(start, end, group, scope, expected, atoms))

    add(title.span(), (("symbol", "000833.SZ"), ("market", "SZSE")))
    add(basis.span("cap"), (("position.max_qty", int(basis["qty"])),))
    core = _unique(_CORE, source, position.end(), first.start())
    if core:
        add(core.span("shares"), (("position.core_target_qty", int(core["qty"])),))

    table = _unique(_PRICE_TABLE, source, levels.end(), position.start())
    cancellation = _unique(_CLOSE_CANCEL, source, execution.end())
    if table:
        for role, low_name, high_name in (("pressure", "pl", "ph"), ("low_buy", "bl", "bh")):
            low, high = (_fen(table[name]) for name in (low_name, high_name))
            if 0 < low <= high:
                add(table.span(role), ((f"levels.{role}.low_fen", low), (f"levels.{role}.high_fen", high)))
        risk_price = _fen(table["risk_price"])
        if risk_price > 0:
            add(table.span("risk"), (("levels.risk_line_fen", risk_price),), "RISK")
            if cancellation:
                add(cancellation.span("price"), (("levels.risk_line_fen", _fen(cancellation["price"])),), "RISK")

    route_a = _unique(_ROUTE_A, source, first.end(), final.start())
    route_b = _unique(_ROUTE_B, source, first.end(), final.start())
    if route_a and route_b and route_a.end() < route_b.start():
        buy_a = _unique(_BUY_A, source, route_a.end(), route_b.start())
        buy_b = _unique(_BUY_B, source, route_b.end(), final.start())
        for index, (route, pattern, start, end, buy) in enumerate((
            ("A", _A_ENTRY, route_a.end(), route_b.start(), buy_a),
            ("B", _B_RETEST, route_b.end(), final.start(), buy_b),
        )):
            if not buy or buy["qty"] != first["qty"]:
                continue
            entry = _unique(pattern, source, start, buy.start())
            if entry and _unique(_PRICE_LINE, source, start, end):
                low, high = _fen(entry["low"]), _fen(entry["high"])
                if 0 < low <= high:
                    path = f"ordinary_rules[0].condition.conditions[{index}]"
                    owner = (("ordinary_rules[0].side", "BUY"),
                             ("ordinary_rules[0].condition.type", "ANY"),
                             (f"{path}.type", "MINUTE_FIRST_BUY_PULLBACK"),
                             (f"{path}.route", route))
                    add(entry.span("range"), ((f"{path}.zone.low_fen", low),
                                              (f"{path}.zone.high_fen", high)), "BUY",
                        owner=owner)
                    if route == "B":
                        breakout = _unique(_B_BREAKOUT, source, start, end)
                        if (breakout and breakout.end() < entry.start()
                                and (price := _fen(breakout["price"])) > 0):
                            add(breakout.span("price"), ((f"{path}.breakout_fen", price),),
                                "BUY", owner=owner)
                            note = _unique(_B_QUANTITY_NOTE, source, start, end)
                            if (note and buy.end() < note.start()
                                    and source[buy.end():note.start()].strip() == "注意："
                                    and _fen(note["price"]) == price
                                    and note["qty"] == buy["qty"]):
                                add(note.span("qty"), (("ordinary_rules[0].quantity",
                                                        int(note["qty"])),), "BUY", owner=owner)
        if buy_a and buy_b and buy_a["qty"] == buy_b["qty"] == first["qty"]:
            first_buy = (("ordinary_rules[0].side", "BUY"), ("ordinary_rules[0].quantity", int(first["qty"])))
            add(buy_a.span(), first_buy, "BUY")
            add(buy_b.span("buy"), first_buy, "BUY")

    second_step = _unique(_SECOND_STEP, source, final.end(), execution.start())
    if second_step and (buy := _unique(_FINAL_BUY, source, second_step.end(), execution.start())):
        add(buy.span("buy"), (("ordinary_rules[1].side", "BUY"),
                             ("ordinary_rules[1].quantity", int(buy["qty"]))), "BUY")
    return tuple(fields)


# This group records the already confirmed stock clause for the exact registered v3.
_B_RETEST_STOCK_FIELDS = {
    "ordinary_rules[0].condition.conditions[1].zone.low_fen": 2075,
    "ordinary_rules[0].condition.conditions[1].lower_wick_ratio": "0.50",
    "ordinary_rules[0].condition.conditions[1].b_retest_volume_lte": "0.80",
}
B_RETEST_STOCK_SPAN = (1500, 1516)
B_RETEST_STOCK_CLAUSE_ID = "clause-a838c353be2e920e"
B_RETEST_STOCK_OBLIGATION_ID = "3c19c1fe9afe2fc64a6f11b7179523553f93ec4c98519c21184f514d6bc3b1e1"
_B_RETEST_SOURCE = "e229e46fa20a6cb3530318f4992520b84bc8abaf967bda0c36afff318c51d0df"
_B_RETEST_CONTENT = "b04a8c676b11cbd6dc52df45f2ba26a4b416fe071a170de11019fb89c9ceb2b9"


def is_august_13_b_retest_stock_path(path):
    return path in _B_RETEST_STOCK_FIELDS


def verified_august_13_b_retest_supplements(draft, source, supplements):
    """Accept the three source-bound fields together for the exact approved candidate."""
    from trade_plan_monitor.domain.daily_plan_validation import daily_draft_content_sha256

    scoped = tuple(item for item in supplements
                   if item.source_hash is not None and is_august_13_b_retest_stock_path(item.path))
    selected = {item.path: item for item in scoped}
    if (len(scoped) != len(_B_RETEST_STOCK_FIELDS)
            or selected.keys() != _B_RETEST_STOCK_FIELDS.keys()
            or len({item.supplement_id for item in scoped}) != len(scoped)
            or (draft.schema_version, draft.plan_id, draft.version, draft.symbol)
            != (10, "yuegui-0813-source-review", 3, "000833.SZ")
            or scope_hash(source) != _B_RETEST_SOURCE
            or daily_draft_content_sha256(draft) != _B_RETEST_CONTENT):
        return ()
    for path, value in _B_RETEST_STOCK_FIELDS.items():
        item = selected[path]
        if ((item.source_hash, item.candidate_content_hash, item.obligation_id)
                != (_B_RETEST_SOURCE, _B_RETEST_CONTENT, B_RETEST_STOCK_OBLIGATION_ID)
                or type(item.value) is not type(value) or item.value != value):
            return ()
    return tuple(selected[path] for path in _B_RETEST_STOCK_FIELDS)


def bound_august_13_b_retest_supplements(draft, source, mapping):
    """Find the complete proof on the original pathless source clause and bindings."""
    supplements = verified_august_13_b_retest_supplements(draft, source, mapping.supplements)
    if not supplements:
        return ()
    clause = next((row for row in mapping.clauses
                   if row.clause_id == B_RETEST_STOCK_CLAUSE_ID), None)
    if (clause is None or (clause.start, clause.end) != B_RETEST_STOCK_SPAN
            or clause.disposition != "UNRESOLVED" or clause.paths or clause.exclusions
            or clause.remainders or clause.semantic_role is not None):
        return ()
    bindings = tuple(binding for binding in mapping.bindings
                     if is_august_13_b_retest_stock_path(binding.path))
    if (len(bindings) != len(supplements)
            or any(sum(row.supplement_id == item.supplement_id for row in mapping.supplements) != 1
                   for item in supplements)):
        return ()
    by_path = {binding.path: binding for binding in bindings}
    for supplement in supplements:
        binding = by_path.get(supplement.path)
        if (binding is None or binding.origin != "HUMAN_SUPPLEMENT" or binding.clause_ids
                or binding.supplement_id != supplement.supplement_id
                or type(binding.value) is not type(supplement.value)
                or binding.value != supplement.value):
            return ()
    return supplements
