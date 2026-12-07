"""Protect reviewed nominal price levels from later corporate actions."""

import re
from datetime import date

from trade_plan_monitor.domain.unified_plan_models import condition_leaves
from trade_plan_monitor.market_data.sessions import SHANGHAI

NOMINAL_PRICE_REVIEW_REQUIRED = "DAILY_NOMINAL_PRICE_REVIEW_REQUIRED"
_DATE = (
    r"(?P<date>[0-9]{4}(?:-[0-9]{1,2}-[0-9]{1,2}|/[0-9]{1,2}/[0-9]{1,2}"
    r"|年[0-9]{1,2}月[0-9]{1,2}日))"
)
_PREFIX = r"^[ \t]*(?:#{1,6}[ \t]+|[-*][ \t]+)?(?:\*\*)?"
_SUFFIX = r"(?:\*\*)?[ \t]*[。.]*[ \t]*(?=\r?$)"
_DATE_ASSIGNMENT = rf'(?:\*\*)?[ \t]*[:：=](?:\*\*)?[ \t]*(?P<quote>"?){_DATE}(?P=quote)'


def _date_field(label):
    return re.compile(rf"(?im){_PREFIX}(?:{label}){_DATE_ASSIGNMENT}{_SUFFIX}")


_HEADER_EFFECTIVE = _date_field(r"生效日期|生效日|effective date")
_HEADER_WRITTEN = _date_field(r"写作日期|撰写日期|编制日期|报告日期|written date")
_PLAN_EFFECTIVE = _date_field(r"(?:交易)?计划(?:生效日期|生效日)|plan effective date")
_PLAN_WRITTEN = _date_field(r"(?:交易)?计划(?:写作日期|撰写日期|编制日期|日期)|plan written date")
_EFFECTIVE_SENTENCE = re.compile(
    rf"(?m){_PREFIX}本(?:交易)?计划[ \t]*(?:自|于)[ \t]*{_DATE}[ \t]*(?:起)?生效{_SUFFIX}"
)
_WRITTEN_SENTENCE = re.compile(
    rf"(?m){_PREFIX}本(?:交易)?计划[ \t]*(?:写于|撰写于|编制于)[ \t]*{_DATE}{_SUFFIX}"
)
_ACTIVATION = re.compile(
    rf"(?m)^[ \t]*activation\.(?P<field>start_date|trading_day)[ \t]*=[ \t]*"
    rf'"{_DATE}"[ \t]*(?=\r?$)'
)
_SOURCE_SECTION = re.compile(
    r"(?im)^[ \t]*(?:#{1,6}[ \t]+)?"
    r"(?:(?:[一二三四五六七八九十]+、|(?:one|two|three|four|five)\.)[ \t]*)?"
    r"(?:(?P<executable>A[.、:：][ \t]*"
    r"(?:执行计划|Executable plan|精简提取正文|compact extraction source))[ \t]*(?=\r?$)"
    r"|(?:[A-Z0-9]+[.、):：][ \t]*)?"
    r"(?:附录|附件|背景说明|原始(?:研究)?报告|(?:历史|过往|上一版)(?:报告|计划|行情|复盘|回顾|记录)"
    r"|按需人工研究附件|on-demand human research appendix\b"
    r"|appendix\b|background\b|historical (?:report|context)\b|previous plan\b))"
)
_RULE_HEADING = (
    r"[(（]?(?:[0-9]+|[一二三四五六七八九十]+)[.．、)）]"
    r"|[AaBb][1-9][0-9]*(?=[ \t.、:：)\u4e00-\u9fff]|$)"
    r"|(?:ordinary_rules|risk_branches|alert_rules)[\[.]"
    r"|(?:交易规则|交易条件|买入规则|卖出规则|风控规则)(?=[ \t:：\r\n]|$)"
)
_SUBSECTION = re.compile(
    rf"(?m)^[ \t]*(?:(?P<heading>#{{1,6}})[ \t]+(?P<title>[^\r\n]+)|{_RULE_HEADING})"
)
_RULE_HEADING_START = re.compile(_RULE_HEADING)
_PLAN_TITLE = re.compile(r"交易计划|监控计划|交易方案|交易策略|(?:trade|trading|monitoring) plan\b",
                         re.IGNORECASE)
_FIXED_PRICE_TYPES = {
    "DAILY_BREAKOUT_RETEST_ROUTE",
    "DAILY_PRICE_IN_RANGE",
    "DAILY_PRIOR_CLOSE",
    "DAILY_PULLBACK_ROUTE",
    "MINUTE_CLOSE_BELOW",
    "MINUTE_CLOSE_IN_RANGE",
    "MINUTE_FIRST_BUY_PULLBACK",
}


def _source_date_spans(matches):
    dates = {}
    for match in matches:
        try:
            day = date(*map(int, re.findall(r"[0-9]+", match["date"])))
        except ValueError:
            continue
        dates.setdefault(day, match.span())
    return dates


def _executable_source_ranges(source_text):
    start = 0
    for section in _SOURCE_SECTION.finditer(source_text):
        if section["executable"] is not None:
            if start is not None and start < section.start():
                yield start, section.start()
            start = section.end()
        elif start is not None:
            yield start, section.start()
            start = None
    if start is not None:
        yield start, len(source_text)


def _header_end(source_text, plan_start, plan_end):
    for section in _SUBSECTION.finditer(source_text, plan_start, plan_end):
        start = section.start()
        title = section["title"]
        if title is None or _RULE_HEADING_START.match(title):
            return start
        document_title = (not source_text[plan_start:start].strip()
                          and (section["heading"] == "#" or _PLAN_TITLE.search(title)))
        if not (document_title or any(
            pattern.match(source_text, start, plan_end)
            for pattern in (_HEADER_EFFECTIVE, _HEADER_WRITTEN, _PLAN_EFFECTIVE, _PLAN_WRITTEN)
        )):
            return start
    return plan_end


def _activation_date_spans(source_text, activation, header_start, header_end):
    if getattr(activation, "mode", None) == "DATE_RANGE":
        field = "start_date"
    elif getattr(activation, "mode", None) == "TRADING_DAY":
        field = "trading_day"
    else:
        return {}
    matches = (match for match in _ACTIVATION.finditer(source_text, header_start, header_end)
               if match["field"] == field)
    dates = _source_date_spans(matches)
    # A structured source date also needs to be the reviewed whole-plan activation date.
    return dates if dates.keys() == {getattr(activation, field)} else {}


def build_nominal_price_basis_evidence(
    proof, *, plan_activation, source_text, source_hash, review_id,
    review_confirmed_at, evaluated_at,
):
    """Record which authenticated date governs the active plan's nominal prices."""
    if not proof or proof.get("blocker") is not None:
        return None
    if not review_id or review_confirmed_at is None or review_confirmed_at > evaluated_at:
        raise ValueError("nominal price basis requires a bound completed review")

    review_time = review_confirmed_at.astimezone(SHANGHAI)
    evaluation_date = evaluated_at.astimezone(SHANGHAI).date()
    effective_dates, written_dates = {}, {}
    for start, end in _executable_source_ranges(source_text):
        header_end = _header_end(source_text, start, end)
        effective_dates.update(
            _source_date_spans(_HEADER_EFFECTIVE.finditer(source_text, start, header_end))
            | _source_date_spans(_PLAN_EFFECTIVE.finditer(source_text, start, end))
            | _source_date_spans(_EFFECTIVE_SENTENCE.finditer(source_text, start, end))
            | _activation_date_spans(source_text, plan_activation, start, header_end)
        )
        written_dates.update(
            _source_date_spans(_HEADER_WRITTEN.finditer(source_text, start, header_end))
            | _source_date_spans(_PLAN_WRITTEN.finditer(source_text, start, end))
            | _source_date_spans(_WRITTEN_SENTENCE.finditer(source_text, start, end))
        )
    basis_date, origin, span = review_time.date(), "REVIEW_CONFIRMED_AT", None
    for dates, source_origin in (
        (effective_dates, "SOURCE_EFFECTIVE_DATE"), (written_dates, "SOURCE_WRITTEN_DATE"),
    ):
        if len(dates) == 1:
            ((day, declaration_span),) = dates.items()
            if day <= evaluation_date:
                basis_date, origin, span = day, source_origin, declaration_span
                break

    return {
        "basis_date": basis_date.isoformat(),
        "basis_origin": origin,
        "source_span": list(span) if span is not None else None,
        "source_hash": source_hash,
        "review_id": review_id,
        "review_confirmed_at": review_time.isoformat(),
        "corporate_action_dates": [
            day for day in proof.get("corporate_action_dates", ())
            if date.fromisoformat(day) > basis_date
        ],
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
