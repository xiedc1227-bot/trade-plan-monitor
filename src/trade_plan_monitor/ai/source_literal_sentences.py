"""Finite source statements, without candidate-derived meanings."""

import re
from dataclasses import dataclass, replace
from decimal import Decimal

from trade_plan_monitor.ai.review import server_source_clauses
from trade_plan_monitor.ai.source_boundaries import source_partitions
from trade_plan_monitor.ai.source_close_plan import close_plan_proof
from trade_plan_monitor.ai.source_context import historical_purchase_quantity
from trade_plan_monitor.ai.source_exit_review import position_evidence
from trade_plan_monitor.domain.daily_hash import canonical, daily_hash
from trade_plan_monitor.domain.daily_scope import scope_hash

_N = r"[1-9][0-9]{0,8}"
_P = r"[0-9]{1,9}(?:\.[0-9]{1,2})?"
_DAY = r"(?:[1-9]|[12][0-9]|3[01])日"
_DATE = rf"(?:(?:[1-9]|1[0-2])月)?{_DAY}"
_ITEM = r"(?:(?:[1-9][0-9]{0,2}[.、)]|[-+])[ \t]+)?"
_IF = r"(?:如果|若)"
_BAND_SEPARATOR = r"(?:[—–－-]|至|到)"
_STRICT_BELOW = r"(?:跌破|低于)"
_OFFICIAL_CLOSE = r"(?:日线|日K线?)?收盘"
_FLAT = r"(?:继续0股|继续空仓|保持空仓|维持空仓)"
_NO_CHASE = r"(?:不追(?:高|涨)?|禁止追涨)"
_WITHDRAW = r"(?:取消|撤销)"
_LOW_BUY = r"(?:低吸|买入|入场)"
_NO_UNUSUAL_VOLUME = r"(?:量能不能|成交量不得|量能不|成交不|成交量不)异常放大"
_TABLE_DIVIDER = r"[ \t]*\|[ \t]*"
_LINE_END = r"(?=\r?$)"
_TABLE_BAND = rf"(?:\*\*)?(?P<low>{_P}){_BAND_SEPARATOR}(?P<high>{_P})(?:元)?(?:\*\*)?"
_TABLE_PRICE = rf"(?:\*\*)?(?P<price>{_P})(?:元)?(?:\*\*)?"
_RISK_LINE_ROLE = r"(?:核心)?风险线"
_DO_NOT_LOWER = r"(?:不下移|不得下移|禁止下移)"
_RANGE = (
    rf"当(?P<one>一根)?已完成的?(?P<tf>{_N})分钟K线收盘价"
    rf"(?P<range>处于)(?P<low>{_P})至(?P<high>{_P})元之间，\s*"
    r"(?P<inclusive>包含两端边界)"
)
_VOLUME = (
    rf"，(?P<and>且)该根成交量(?P<gte>不低于)前(?P<window>{_N})根"
    rf"已完成(?P<vtf>{_N})分钟K线\s*平均成交量的(?P<ratio>{_P})倍"
)
_TRADE = re.compile(_RANGE + rf"(?:{_VOLUME})?时，(?P<side>提醒买入|提醒卖出)(?P<qty>{_N})股。")
_ALERT = re.compile(
    rf"当已完成(?P<tf>{_N})分钟K线收盘价(?P<lt>低于)(?P<price>{_P})元时，"
    r"(?P<alert>发出风险提醒)。"
)
_SIMULATED_PLAN_PREAMBLE = re.compile(
    r"\A(?P<identity>(?:This (?:independent )?simulated monitoring plan is"
    r"|Simulated monitoring plan)"
    r" for (?P<symbol>[0-9]{6}\.(?:SH|SZ|BJ)) on (?P<market>SSE|SZSE|BSE),) "
    r"(?P<dates>valid from (?P<start_date>[0-9]{4}-[0-9]{2}-[0-9]{2}) (?:through|to) "
    r"(?P<end_date>[0-9]{4}-[0-9]{2}-[0-9]{2}) inclusive,) "
    r"(?P<manual>with (?:manual|explicit human) activation\. )"
    rf"(?P<cap>[Tt]he maximum (?:total )?position is (?P<qty>{_N}) shares[.;])"
    r"(?: no CORE/TACTICAL allocation is supplied\.)?(?=\r?\n|\Z)"
)
_SIMULATED_TRADING_DECLARATIONS = (
    (r"(?:All )?[Pp]rices are (?:in )?yuan with (?:one|1)-fen ticks\.",
     "trading_rules.tick_size_fen", 1),
    (r"Unknown special market states block (?:new )?trades\.",
     "trading_rules.special_state_restrictions", "BLOCK_UNVERIFIED"),
    (r"(?:Sales obey T\+1|Sales settle in the next exchange session)\.",
     "trading_rules.settlement", "NEXT_EXCHANGE_SESSION"),
)
_CAP = re.compile(rf"最大计划持仓(?P<qty>{_N})股。")
_REPORTED_CAP = re.compile(
    rf"(?m)^(?:\*\*(?:等待|观望)。)?(?P<account>(?:\*\*)?(?:你目前|当前账户(?:为)?)"
    r"(?:\*\*)?(?:0股持仓|持仓0股|空仓)，)"
    rf"(?P<cap>(?:最大计划(?:持仓)?|持仓上限)(?P<qty>{_N})股(?:\*\*)?。)"
)
_PRESSURE_ROW = re.compile(
    rf"(?m)^{_TABLE_DIVIDER}(?:主要)?(?:压力|反压)区{_TABLE_DIVIDER}{_TABLE_BAND}"
    rf"{_TABLE_DIVIDER}(?:原多次支撑区；|[0-9]{{1,2}}/[0-9]{{1,2}}日横盘平台，|{_LINE_END})"
)
_LOW_BUY_ROW = re.compile(
    rf"(?m)^{_TABLE_DIVIDER}低吸(?:观察)?区{_TABLE_DIVIDER}"
    rf"(?:\*\*)?(?:暂不设置|未设定)(?:\*\*)?{_TABLE_DIVIDER}"
    rf"(?:{_P}已被收盘跌破，|{_LINE_END})"
)
_LOW_BUY_BAND_ROW = re.compile(
    rf"(?m)^{_TABLE_DIVIDER}低吸(?:观察)?区{_TABLE_DIVIDER}{_TABLE_BAND}{_TABLE_DIVIDER}"
    rf"(?:{_DATE}低{_P}、收{_P}，|{_LINE_END})"
)
_RISK_PRICE_ROW = re.compile(
    rf"(?m)^{_TABLE_DIVIDER}{_RISK_LINE_ROLE}{_TABLE_DIVIDER}{_TABLE_PRICE}{_TABLE_DIVIDER}"
    rf"(?:中期结构底线，|(?:[1-9]|1[0-2])月核心低点；|"
    rf"(?={_DO_NOT_LOWER}{_TABLE_DIVIDER}{_LINE_END})|{_LINE_END})"
)
_ORDINARY_CLOSES = re.compile(
    rf"(?m)^{_ITEM}{_IF}(?:仍有持仓|仍持仓|尚有持仓)，"
    rf"(?P<first>(?:{_DATE}(?:属于|构成))?(?:\*\*)?首次(?:普通)?{_OFFICIAL_CLOSE}"
    rf"{_STRICT_BELOW}[ \t]*(?P<price>{_P})(?:元)?(?:\*\*)?(?:触发普通风险)?："
    r"(?:(?:按你原定规则|按既有规则|按原规则)，)?)"
    r"(?P<stop>(?:停止|暂停)(?:加仓|新增仓位)[，；])"
    rf"(?P<second>下一交易日{_OFFICIAL_CLOSE}(?:若|如)(?:仍未收回|仍低于)"
    rf"[ \t]*(?P<next_price>{_P})(?:元)?，)"
    r"(?P<exit>(?:才|方可)确认普通风险退出[；。])"
)
_OLD_LOW_BUY = (
    rf"(?:原|既有)[ \t]*(?P<low>{_P}){_BAND_SEPARATOR}(?P<high>{_P})(?:元)?"
    rf"{_LOW_BUY}计划(?:正式)?{_WITHDRAW}。"
)
_DAILY_NO_CHASE = re.compile(
    rf"^(?P<range>{_ITEM}{_IF}?(?:直接)?(?:反弹至|进入|触及)(?:反压区|压力区)?"
    rf"(?:\*\*)?[ \t]*(?P<low>{_P}){_BAND_SEPARATOR}(?P<high>{_P})"
    r"(?:元)?(?:\*\*)?(?:时)?，)"
    rf"(?P<no_chase>(?:则)?(?:\*\*)?{_NO_CHASE}(?:\*\*)?[。；])"
    rf"(?:(?:这是|该区间是){_DATE}跌破后的(?:反压|压力)区域。)?(?=\r?$)",
    re.MULTILINE,
)
_DAILY_LEFT_SIDE_CANCEL = re.compile(
    rf"^(?P<close>{_ITEM}{_IF}(?:重新|再次)?{_OFFICIAL_CLOSE}"
    rf"{_STRICT_BELOW}(?:\*\*)?[ \t]*(?P<price>{_P})(?:元)?(?:\*\*)?，)"
    rf"(?P<flat>(?:则)?{_FLAT}，)"
    rf"(?P<cancel>{_WITHDRAW}(?:原)?(?:左侧)?{_LOW_BUY}计划。){_LINE_END}",
    re.MULTILINE,
)
_RISK_LINE_NOT_LOWERED = re.compile(
    rf"(?m)^{_TABLE_DIVIDER}{_RISK_LINE_ROLE}{_TABLE_DIVIDER}{_TABLE_PRICE}{_TABLE_DIVIDER}"
    rf"(?:中期结构底线，)?(?P<retain>{_DO_NOT_LOWER}{_TABLE_DIVIDER}){_LINE_END}"
)
_CLOSE_CANCELLATION = re.compile(
    rf"^(?:风险更新[，：])?"
    rf"(?:\*\*)?{_DATE}首次{_OFFICIAL_CLOSE}{_STRICT_BELOW}"
    rf"[ \t]*(?P<line>{_P})(?:元)?{_RISK_LINE_ROLE}，"
    rf"(?P<cancel>{_OLD_LOW_BUY})(?:\*\*)?{_LINE_END}", re.MULTILINE,
)
_REPEATED_CANCELLATION = re.compile(
    rf"^(?P<below>{_ITEM}(?:\*\*)?(?:若在)?(?P<line>{_P})(?:元)?"
    rf"以下(?:运行|交易)：{_FLAT}，)"
    r"(?P<stay_flat>(?:不接刀|不买入)。)"
    rf"(?P<cancel>(?:\*\*)?{_OLD_LOW_BUY}){_LINE_END}", re.MULTILINE,
)
_RECOVERY_OBSERVATION = re.compile(
    rf"^(?P<reclaim>{_ITEM}{_IF}(?:后续)?(?:重新|再次)?{_OFFICIAL_CLOSE}"
    rf"(?:重新)?(?:站回|站稳|收复)(?:\*\*)?[ \t]*(?P<price>{_P})(?:元)?(?:\*\*)?，)"
    r"(?P<relief>(?:只代表|只说明|仅表明)(?:风险原因开始缓解|风险减轻|风险缓解)，)"
    r"(?P<no_buy>(?:\*\*)?(?:仍不立即(?:买入|买)|仍须等待)(?:\*\*)?；)"
    r"(?P<evidence>(?:还需|需要|须有)新的(?:止跌平台|企稳结构)(?:和|及)量价确认。)(?=\r?$)",
    re.MULTILINE,
)
_FIRST_LOT_ASSESSMENT = re.compile(
    rf"^(?P<reclaim>{_ITEM}{_IF}(?:进一步)?(?:收回|收复)并(?:站稳|守住)"
    rf"(?:\*\*)?[ \t]*(?P<low>{_P}){_BAND_SEPARATOR}(?P<high>{_P})"
    r"(?:元)?(?:\*\*)?，)"
    rf"(?P<facts>(?:且|并)(?:出现)?(?:回踩不破|回测守住)[、且]{_NO_UNUSUAL_VOLUME}，)"
    rf"(?P<assessment>(?:再)?重新(?:设置|划定|确定){_LOW_BUY}区(?:并|后)"
    rf"(?:评估|审核)(?:第一笔|首笔)(?:\*\*)?(?P<shares>{_N})股(?:\*\*)?。)(?=\r?$)",
    re.MULTILINE,
)
_NEW_LOW_ENTRY_RESTRICTION = re.compile(
    rf"^(?P<new_low>{_ITEM}{_IF}(?:后续)?(?:继续创新低|再次出现新低)，)"
    rf"(?P<flat>(?:则)?{_FLAT}，)"
    r"(?P<new_base>等待新的(?:结构底形成|底部结构)；)"
    rf"(?P<keep_line>(?:不把(?P<price>{_P})(?:元)?风险线向下移动|"
    rf"不得下移(?P<lower_price>{_P})(?:元)?风险线)"
    r"来制造(?:买点|入场点)。)(?=\r?$)", re.MULTILINE,
)
_HOLDINGS = re.compile(
    rf"(?P<symbol>[0-9]{{6}}\.(?:SZ|SH|BJ))当前持仓{_N}股，"
    r"均为测试日前已持有且当日可卖；"
)
_NO_FILL = "提醒及确认收到提醒不代表成交，未登记成交时持仓不变。"


_REPORT_HEADING = re.compile(
    rf"(?m)^(?P<heading>## [1-9][0-9]?\. (?:当前结论与行情摘要|三个核心价格位置|"
    rf"{_DAY}买点／卖点|更新后的执行计划|{_DAY}行情与结论|三个位置更新|"
    rf"{_DAY}有没有买点/卖点|更新后的交易计划|行情摘要|持仓与市场回顾|价格观察))(?=\r?$)"
)
_PRICE_TABLE_FRAME = re.compile(
    rf"(?m)^(?P<header>{_TABLE_DIVIDER}(?:位置|价位){_TABLE_DIVIDER}价格"
    rf"{_TABLE_DIVIDER}(?:当前含义|说明){_TABLE_DIVIDER})\r?\n"
    rf"(?P<separator>{_TABLE_DIVIDER}:?---+:?{_TABLE_DIVIDER}:?---+:?"
    rf"{_TABLE_DIVIDER}:?---+:?{_TABLE_DIVIDER}){_LINE_END}"
)
_CLOSED_ZERO_BUY_REPORT = re.compile(
    rf"(?m)^(?P<zero>(?:当日结果|{_DATE}(?:执行|成交)结果)：(?:实际)?买入0股。)(?=\r?$)"
)


_HISTORICAL_BUY_EXCLUSION = re.compile(
    rf"历史(?P<quantity>{_N})股(?:不是本次库存|不计入本次初始持仓)，"
    r"(?:也不产生|不新增)(?:第二条)?买入(?:规则)?。"
)


@dataclass(frozen=True, slots=True)
class EntryConstraint:
    semantics_json: str
    reason: str
    split_span: bool = False


@dataclass(frozen=True, slots=True)
class LiteralSentence:
    start: int
    end: int
    group_id: str
    scope: str
    expected: tuple
    atoms: tuple
    context: str | None = None
    collection_sizes: tuple = ()
    workflow: str | None = None
    constraint: EntryConstraint | None = None

    def matched(self, payload, metadata):
        from trade_plan_monitor.ai.source_obligations import MISSING, value_at

        return all((actual := value_at(metadata if path == "symbol" else payload, path))
                   is not MISSING and canonical(actual) == canonical(value)
                   for path, value in self.expected) and all(
                       isinstance(actual := value_at(payload, path), list) and len(actual) == size
                       for path, size in self.collection_sizes)

    def paths_at(self, start, end):
        return tuple(path for path, begin, stop in self.atoms if begin < end and stop > start)


def _ordinary_close_sequences(source):
    for match in _ORDINARY_CLOSES.finditer(source):
        price, next_price = (int(Decimal(match[key]) * 100) for key in ("price", "next_price"))
        if price == next_price and price > 0:
            yield match, price


def _price_policy_fragments(source, digest, draft):
    """Bind only the stated price roles and the linked ordinary close sequence."""
    def fragment(span, expected, paths, scope, group_span=None):
        start, end = span
        group_start, group_end = span if group_span is None else group_span
        group = daily_hash("source-literal-sentence-v1", dict(
            source_hash=digest, start=group_start, end=group_end, expected=expected,
            context=None, collection_sizes=[],
        ))
        return LiteralSentence(start, end, group, scope, expected,
                               tuple((path, start, end) for path in paths))

    for pattern, role in ((_PRESSURE_ROW, "pressure"), (_LOW_BUY_BAND_ROW, "low_buy")):
        for match in pattern.finditer(source):
            low, high = (int(Decimal(match[field]) * 100) for field in ("low", "high"))
            if 0 < low <= high:
                expected = ((f"levels.{role}.low_fen", low), (f"levels.{role}.high_fen", high))
                yield fragment(match.span(), expected, (path for path, _ in expected), "PLAN")
    for match in _LOW_BUY_ROW.finditer(source):
        yield fragment(match.span(), (("levels.low_buy", None),), ("levels.low_buy",), "PLAN")
    for match in _RISK_PRICE_ROW.finditer(source):
        price = int(Decimal(match["price"]) * 100)
        if price > 0:
            yield fragment(match.span(), (("levels.risk_line_fen", price),),
                           ("levels.risk_line_fen",), "RISK")
    owners = [] if draft is None else [
        index for index, risk in enumerate(draft.risk_branches)
        if risk.kind == "ORDINARY_TECHNICAL" and risk.evidence_mode == "TWO_OFFICIAL_CLOSES"
    ]
    if len(owners) != 1:
        return
    owner, = owners
    comparator = "levels.risk_comparison"
    kind = f"risk_branches[{owner}].kind"
    mode = f"risk_branches[{owner}].evidence_mode"
    for match, price in _ordinary_close_sequences(source):
        expected = (("levels.risk_line_fen", price), (comparator, "LT"),
                    (kind, "ORDINARY_TECHNICAL"), (mode, "TWO_OFFICIAL_CLOSES"))
        for part, paths in (("first", (comparator, kind, mode)), ("second", (mode,)),
                            ("exit", (kind, mode))):
            yield fragment(match.span(part), expected, paths, "RISK", match.span())


def _report_context(source, digest):
    """Recognize exact formatting and reported outcomes without adding policy fields."""
    forms = (
        (_REPORT_HEADING, ("heading",), "REPORT_SECTION_HEADING"),
        (_PRICE_TABLE_FRAME, ("header", "separator"), "OBSERVATION_TABLE_FRAME"),
        (_REPORTED_CAP, ("account",), "REPORTED_EMPTY_HOLDINGS"),
        (_CLOSED_ZERO_BUY_REPORT, ("zero",), "DATED_ZERO_BUY_REPORT"),
    )
    for pattern, parts, treatment in forms:
        for match in pattern.finditer(source):
            group = daily_hash("source-literal-sentence-v1", dict(
                source_hash=digest, start=match.start(), end=match.end(), expected=(),
                context=treatment, collection_sizes=[],
            ))
            for part in parts:
                start, end = match.span(part)
                if start >= 0:
                    yield LiteralSentence(start, end, group, "PLAN", (), (), context=treatment)


def _entry_constraints(source, digest):
    """Retain exact non-authorizing BUY constraints until their owners are proved."""
    def parts(match, names, meaning, reason, *, scope="BUY", split_span=False):
        semantics = canonical(meaning)
        group_id = daily_hash("source-entry-constraint-v1", dict(
            source_hash=digest, start=match.start(), end=match.end(), semantics=semantics,
        ))
        constraint = EntryConstraint(semantics, reason, split_span=split_span)
        for name in names:
            start, end = match.span(name)
            yield LiteralSentence(start, end, group_id, scope, (), (), constraint=constraint)

    for match in _DAILY_NO_CHASE.finditer(source):
        low, high = (int(Decimal(match[key]) * 100) for key in ("low", "high"))
        if 0 < low < high:
            meaning = dict(treatment="PRESSURE_NO_CHASE", outcome="DO_NOT_CHASE",
                           range_fen=[low, high], include_low=None, include_high=None)
            yield from parts(match, ("range", "no_chase"), meaning,
                             "No-chase needs reviewed pressure boundaries and trigger scope.")
    for match in _DAILY_LEFT_SIDE_CANCEL.finditer(source):
        price = int(Decimal(match["price"]) * 100)
        if price > 0:
            meaning = dict(treatment="LEFT_SIDE_BUY_CANCELLATION", price_fen=price,
                           event="OFFICIAL_DAILY_CLOSE", comparator="LT",
                           outcome="REMAIN_FLAT_AND_CANCEL", requires_rule_owner=True)
            yield from parts(match, ("close", "flat", "cancel"), meaning,
                             "The cancellation needs its exact BUY rule and validity scope.")
    for match in _RISK_LINE_NOT_LOWERED.finditer(source):
        price = int(Decimal(match["price"]) * 100)
        if price > 0:
            yield from parts(
                match, ("retain",),
                dict(treatment="PRESERVE_RISK_LINE", price_fen=price, outcome="DO_NOT_LOWER"),
                "The protection needs the stable risk rule and holding scope.",
                scope="RISK",
            )

    for match, price in _ordinary_close_sequences(source):
        meaning = dict(
            treatment="STOP_ADDING_ON_FIRST_RISK_CLOSE",
            risk_kind="ORDINARY_TECHNICAL",
            trigger=dict(requires_existing_holdings=True, comparator="LT", price_fen=price,
                         event="FIRST_OFFICIAL_DAILY_CLOSE_BELOW_RISK_LINE"),
        )
        # The colon before this stop does not split the canonical source clause.
        yield from parts(
            match, ("stop",), meaning,
            "Stop-adding needs the reviewed ordinary risk owner and holding scope.",
            split_span=True,
        )

    for pattern, occurrence in ((_CLOSE_CANCELLATION, "FIRST_CLOSE_BREAK"),
                                (_REPEATED_CANCELLATION, "RESTATED_CANCELLATION")):
        for match in pattern.finditer(source):
            low, high, line = (int(Decimal(match[key]) * 100) for key in ("low", "high", "line"))
            if 0 < low <= high and line > 0:
                meaning = dict(treatment="CANCEL_PRIOR_LOW_BUY", occurrence=occurrence,
                               prior_low_buy_fen=[low, high], referenced_risk_line_fen=line)
                yield from parts(match, ("cancel",), meaning,
                    "Cancellation needs a unique bound LOW_BUY rule in the current predecessor.")
                if pattern is _REPEATED_CANCELLATION:
                    restriction = dict(treatment="FLAT_WHILE_BELOW_RISK_REFERENCE",
                        outcome="REMAIN_FLAT_NO_ENTRY", requires_flat_position=True,
                        price_fen=line, source_comparison="以下", comparator=None)
                    yield from parts(match, ("below", "stay_flat"), restriction,
                        "Flat-position restraint needs a reviewed boundary and current scope.")

    for match in _RECOVERY_OBSERVATION.finditer(source):
        price = int(Decimal(match["price"]) * 100)
        if price > 0:
            meaning = dict(
                treatment="BUY_RECOVERY_OBSERVATION", price_fen=price,
                outcome="RELIEF_ONLY_NO_IMMEDIATE_BUY",
                requires=[
                    "DAILY_CLOSE_RECLAIM", "NEW_STABILIZATION_BASE", "PRICE_VOLUME_CONFIRMATION",
                ],
            )
            yield from parts(match, ("reclaim", "relief", "no_buy", "evidence"), meaning,
                "Recovery needs reviewed observation criteria and no-entry coverage.")

    for match in _FIRST_LOT_ASSESSMENT.finditer(source):
        low, high = (int(Decimal(match[key]) * 100) for key in ("low", "high"))
        if 0 < low <= high:
            meaning = dict(
                treatment="BUY_RECOVERY_FIRST_LOT_ASSESSMENT", range_fen=[low, high],
                outcome="ASSESS_FIRST_LOT_ONLY", shares=int(match["shares"]),
                follows="BUY_RECOVERY_OBSERVATION",
                requires=["RECLAIM_AND_HOLD_RANGE", "RETEST_HOLDS", "VOLUME_NOT_ABNORMAL"],
            )
            yield from parts(match, ("reclaim", "facts", "assessment"), meaning,
                "First-lot assessment needs reviewed qualitative evidence and range boundaries.")

    for match in _NEW_LOW_ENTRY_RESTRICTION.finditer(source):
        price = int(Decimal(match["price"] or match["lower_price"]) * 100)
        if price > 0:
            meaning = dict(treatment="NEW_LOW_REMAIN_FLAT", outcome="REMAIN_FLAT_NO_ENTRY",
                           requires_flat_position=True, preserve_risk_line_fen=price,
                           requires=["NEW_LOW", "WAIT_FOR_NEW_BASE"])
            yield from parts(
                match,
                ("new_low", "flat", "new_base", "keep_line"),
                meaning,
                "A new-low restraint needs reviewed observation criteria "
                "and the original risk owner.",
            )


def _historical_buy_exclusion(source, digest):
    """Recognize an explicit non-policy exclusion tied to one earlier purchase in B."""
    partitions = source_partitions(source)
    if tuple(label for _, label in partitions) != ("A", "B"):
        return ()
    background = partitions[1][0]
    matches = tuple(_HISTORICAL_BUY_EXCLUSION.finditer(source, background))
    if len(matches) != 1:
        return ()
    match, = matches
    start, end = match.span()
    if source[start - 1] not in "\r\n。；":
        return ()
    purchases = []
    for line in re.compile(r"[^\r\n]+").finditer(source, background, start):
        quantity = historical_purchase_quantity(line.group().strip())
        if quantity is not None:
            purchases.append((quantity, line.span()))
    if len(purchases) != 1 or purchases[0][0] != int(match["quantity"]):
        return ()
    context = "HISTORICAL_BUY_EXCLUDED_FROM_CURRENT_PLAN"
    group = daily_hash("source-literal-sentence-v1", {
        "source_hash": digest, "start": start, "end": end, "historical_span": purchases[0][1],
        "expected": (), "context": context, "collection_sizes": [],
    })
    return (LiteralSentence(start, end, group, "PLAN", (), (), context=context),)


def simulated_plan_preamble(source: str) -> tuple[LiteralSentence, ...]:
    """Recognize finite plan declarations without assuming current market facts."""
    match = _SIMULATED_PLAN_PREAMBLE.match(source)
    if match is None:
        return ()
    digest = scope_hash(source)
    identity = (("symbol", match["symbol"]), ("market", match["market"]))

    def fragment(part, expected, atoms, *, workflow=None):
        start, end = match.span(part)
        evidence = dict(source_hash=digest, start=start, end=end, expected=expected,
                        context=None, collection_sizes=[])
        if workflow is not None:
            evidence["workflow"] = workflow
        group = daily_hash("source-literal-sentence-v1", evidence)
        return LiteralSentence(start, end, group, "PLAN", expected, atoms,
                               workflow=workflow)

    dates = (
        ("activation.mode", "DATE_RANGE"),
        ("activation.start_date", match["start_date"]),
        ("activation.end_date", match["end_date"]),
    )
    preamble = (
        fragment("identity", identity, (
            ("symbol", *match.span("symbol")), ("market", *match.span("market")),
        )),
        fragment("dates", (*identity, *dates), (
            ("activation.mode", *match.span("dates")),
            ("activation.start_date", *match.span("start_date")),
            ("activation.end_date", *match.span("end_date")),
        )),
        fragment("manual", identity, (), workflow="EXPLICIT_REVIEWED_ACTIVATION_REQUIRED"),
        fragment("cap", (*identity, ("position.max_qty", int(match["qty"]))),
                 (("position.max_qty", *match.span("qty")),)),
    )
    trading_rules = []
    for line in re.compile(r"(?m)^[^\r\n]+").finditer(source, match.end()):
        for pattern, path, value in _SIMULATED_TRADING_DECLARATIONS:
            if re.fullmatch(pattern, line.group()):
                start, end = line.span()
                expected = (*identity, (path, value))
                group = daily_hash("source-literal-sentence-v1", dict(
                    source_hash=digest, start=start, end=end, expected=expected,
                    context=None, collection_sizes=[],
                ))
                trading_rules.append(LiteralSentence(
                    start, end, group, "PLAN", expected, ((path, start, end),),
                ))
    return (*preamble, *trading_rules)


def _close_plan_sentences(source, digest, proof):
    """Retain exact clause ownership and the cardinality of the closed policy graph."""
    sizes = (
        ("ordinary_rules", 0),
        ("risk_branches", sum(k.endswith(".kind") and k.startswith("risk_branches[")
                              for k in proof.values)),
        ("alert_rules", sum(k.endswith(".rule_id") and k.startswith("alert_rules[")
                            for k in proof.values)),
        *((path + ".conditions", 2) for path, value in proof.values.items()
          if path.endswith(".condition") and value == "ALL"),
    )
    group = daily_hash("official-close-source-v1", dict(
        source_hash=digest, values=proof.values, collection_sizes=sizes,
    ))
    for clause in server_source_clauses(source):
        paths = tuple(p for p, ids in proof.citations.items() if clause.clause_id in ids)
        scope = ("RISK" if any(p.startswith("risk_branches[") for p in paths) else
                 "ALERT" if any(p.startswith("alert_rules[") for p in paths) else "PLAN")
        # A logical parent is bound as ALL, but the executable payload is a tree.
        # Its separate .type and collection size prove that representation.
        expected = tuple((p, proof.values[p]) for p in paths if not p.endswith(".condition"))
        yield LiteralSentence(
            clause.start, clause.end, group, scope, expected,
            tuple((p, clause.start, clause.end) for p in paths),
            context=None if paths else "OFFICIAL_CLOSE_PLAN_HEADING", collection_sizes=sizes,
        )


def literal_sentences(source, *, draft=None, include_report_forms=True):
    """Unrecognized sentences and every unknown suffix remain outside this registry."""
    result, ordinary_index, alert_index = [], 0, 0
    digest = scope_hash(source)
    if draft is not None and draft.schema_version == 5:
        proof = close_plan_proof(source)
        if proof is not None:
            return tuple(_close_plan_sentences(source, digest, proof))
    for sentence in re.finditer(r"[^。；]*(?:[。；]|\Z)", source):
        text = sentence.group().lstrip()
        start = sentence.start() + len(sentence.group()) - len(text)
        expected, atoms, context, scope = [], [], None, "PLAN"
        collection_sizes = []

        def atom(path, value, capture, *, expected=expected, atoms=atoms, start=start):
            expected.append((path, value))
            atoms.append((path, start + match.start(capture), start + match.end(capture)))

        if (match := _HOLDINGS.fullmatch(text)) is not None:
            expected.append(("symbol", match["symbol"]))
            context = "REPORTED_INVENTORY_WITHOUT_INITIALIZATION"
        elif text == _NO_FILL:
            context = "REMINDER_ACKNOWLEDGMENT_DOES_NOT_RECORD_A_FILL"
        elif (match := _CAP.fullmatch(text)) is not None:
            atom("position.max_qty", int(match["qty"]), "qty")
        elif (match := _TRADE.fullmatch(text)) is not None:
            if match["vtf"] is not None and (match["tf"] != match["vtf"]
                    or Decimal(match["ratio"]) <= 0):
                continue
            if Decimal(match["low"]) > Decimal(match["high"]):
                continue
            root = f"ordinary_rules[{ordinary_index}]"
            ordinary_index += 1
            scope = "BUY" if match["side"] == "提醒买入" else "SELL"
            condition = root + ".condition"
            if match["and"] is not None:
                collection_sizes.append((condition + ".conditions", 2))
                atom(condition + ".type", "ALL", "and")
                volume = condition + ".conditions[1]"
                condition += ".conditions[0]"
                atom(volume + ".type", "MINUTE_VOLUME_TO_MEAN_GTE", "gte")
                atom(volume + ".timeframe_minutes", int(match["vtf"]), "vtf")
                atom(volume + ".window_bars", int(match["window"]), "window")
                atom(volume + ".minimum_ratio", format(Decimal(match["ratio"]).normalize(), "f"),
                     "ratio")
            atom(root + ".side", scope, "side")
            atom(root + ".quantity", int(match["qty"]), "qty")
            atom(condition + ".type", "MINUTE_CLOSE_IN_RANGE", "range")
            atom(condition + ".timeframe_minutes", int(match["tf"]), "tf")
            atom(condition + ".low_fen", int(Decimal(match["low"]) * 100), "low")
            atom(condition + ".high_fen", int(Decimal(match["high"]) * 100), "high")
            atom(condition + ".include_low", True, "inclusive")
            atom(condition + ".include_high", True, "inclusive")
            atom(root + ".confirmation.kind", "COMPLETED_BAR_CLOSE", "tf")
            atom(root + ".confirmation.timeframe_minutes", int(match["tf"]), "tf")
        elif (match := _ALERT.fullmatch(text)) is not None:
            root = f"alert_rules[{alert_index}]"
            alert_index += 1
            scope = "ALERT"
            atom(root + ".kind", "RISK_ALERT", "alert")
            atom(root + ".condition.type", "MINUTE_CLOSE_BELOW", "lt")
            atom(root + ".condition.timeframe_minutes", int(match["tf"]), "tf")
            atom(root + ".condition.price_fen", int(Decimal(match["price"]) * 100), "price")
            atom(root + ".confirmation.kind", "COMPLETED_BAR_CLOSE", "tf")
            atom(root + ".confirmation.timeframe_minutes", int(match["tf"]), "tf")
        else:
            continue
        end = sentence.end()
        identity = daily_hash("source-literal-sentence-v1", dict(
            source_hash=digest, start=start, end=end, expected=expected, context=context,
            collection_sizes=collection_sizes))
        result.append(LiteralSentence(start, end, identity, scope,
                                      tuple(expected), tuple(atoms), context,
                                      tuple(collection_sizes)))
    # This finite grammar describes a closed literal rule graph. Additional
    # context cannot cancel its cardinality. Other policy grammars may require
    # an explicit future composition adapter; unknown text still blocks.
    if ordinary_index or alert_index:
        sizes = (("ordinary_rules", ordinary_index), ("alert_rules", alert_index),
                 ("risk_branches", 0))
        result = [replace(row,
                          group_id=daily_hash("source-literal-complete-v1", dict(
                              group_id=row.group_id,
                              collection_sizes=(*row.collection_sizes, *sizes))),
                          collection_sizes=(*row.collection_sizes, *sizes))
                  if row.context is None else row for row in result]
    if draft is not None:
        for clause, fields in position_evidence(source, draft.schema_version):
            group = daily_hash("source-position-v1", dict(
                source_hash=digest, clause_id=clause.clause_id, fields=fields,
            ))
            result.append(LiteralSentence(
                clause.start, clause.end, group, "PLAN", tuple(fields.items()),
                tuple((p, clause.start, clause.end) for p in fields),
            ))
    result.extend(_historical_buy_exclusion(source, digest))
    if not include_report_forms:
        return tuple(result)
    result.extend(_schema10_report_sentences(source, digest, draft))
    return tuple(sorted(result, key=lambda row: row.start))


def _schema10_report_sentences(source, digest, draft):
    result = []
    for match in _REPORTED_CAP.finditer(source):
        start, end = match.span("cap")
        expected = (("position.max_qty", int(match["qty"])),)
        group = daily_hash("source-literal-sentence-v1", dict(
            source_hash=digest, start=start, end=end, expected=expected,
            context=None, collection_sizes=[],
        ))
        result.append(LiteralSentence(start, end, group, "PLAN", expected, (
            ("position.max_qty", *match.span("qty")),
        )))
    result.extend(_price_policy_fragments(source, digest, draft))
    result.extend(_report_context(source, digest))
    result.extend(_entry_constraints(source, digest))
    return result
