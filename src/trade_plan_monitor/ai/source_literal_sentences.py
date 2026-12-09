"""Finite source statements, without candidate-derived meanings."""

import re
from dataclasses import dataclass, replace
from decimal import Decimal

from trade_plan_monitor.ai.source_boundaries import source_partitions
from trade_plan_monitor.ai.source_context import historical_purchase_quantity
from trade_plan_monitor.domain.daily_hash import canonical, daily_hash
from trade_plan_monitor.domain.daily_scope import scope_hash

_N = r"[1-9][0-9]{0,8}"
_P = r"[0-9]{1,9}(?:\.[0-9]{1,2})?"
_DAY = r"(?:[1-9]|[12][0-9]|3[01])日"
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
    r"\A(?P<identity>(?:This (?:independent )?simulated monitoring plan is|Simulated monitoring plan)"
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
_DAILY_RECLAIM_FIRST_LOT = re.compile(
    rf"^(?P<observation>[1-9]\d{{0,2}}\. \*\*{_DAY}(?:若|如果)(?:继续|仍)在"
    rf"(?P<low>{_P})—(?P<high>{_P})(?:运行|波动)，)"
    r"(?P<wait>(?:先不买|暂缓买入)。)"
    r"(?P<complete_daily>\*\*(?:必须看到|须确认)完整日K(?:线)?止跌，)"
    r"(?P<shapes>(?:例如|包括)明显下影、止跌阳线或连续两个收盘不再下移，)"
    r"(?P<volume>(?:同时|且)量能不能异常放大。)\r?\n"
    r"(?P<dependency>[1-9]\d{0,2}\. 如果(?:上述企稳出现|前述企稳成立)，)"
    r"(?P<close>(?:并且|且)收盘重新站上\*\*(?P=high)\*\*，)"
    rf"(?P<lot>下一交易日(?:才|方可)考虑第一笔\*\*(?P<shares>{_N})股\*\*。)(?=\r?$)",
    re.MULTILINE,
)
_CAP = re.compile(rf"最大计划持仓(?P<qty>{_N})股。")
_DAILY_NO_CHASE = re.compile(
    rf"^(?P<range>3\. 如果直接反弹至\*\*(?P<low>{_P})—(?P<high>{_P})\*\*，)"
    rf"(?P<no_chase>\*\*不追\*\*；)这是{_DAY}跌破后的反压区域。(?=\r?$)",
    re.MULTILINE,
)
_HOLDINGS = re.compile(
    rf"(?P<symbol>[0-9]{{6}}\.(?:SZ|SH|BJ))当前持仓{_N}股，"
    r"均为测试日前已持有且当日可卖；"
)
_NO_FILL = "提醒及确认收到提醒不代表成交，未登记成交时持仓不变。"


_REPORT_HEADING = re.compile(
    rf"(?m)^(?P<heading>## [1-9][0-9]?\. (?:{_DAY}行情与结论|三个位置更新|"
    rf"{_DAY}有没有买点/卖点|更新后的交易计划))(?=\r?$)"
)


_HISTORICAL_BUY_EXCLUSION = re.compile(
    rf"历史(?P<quantity>{_N})股(?:不是本次库存|不计入本次初始持仓)，"
    r"(?:也不产生|不新增)(?:第二条)?买入(?:规则)?。"
)


@dataclass(frozen=True, slots=True)
class EntryConstraint:
    semantics_json: str
    reason: str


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


def _report_context(source, digest):
    for match in _REPORT_HEADING.finditer(source):
        start, end = match.span("heading")
        treatment = "REPORT_SECTION_HEADING"
        group = daily_hash("source-literal-sentence-v1", dict(
            source_hash=digest, start=start, end=end, expected=(),
            context=treatment, collection_sizes=[],
        ))
        yield LiteralSentence(start, end, group, "PLAN", (), (), context=treatment)


def _daily_reclaim_first_lot(source, digest, fact_criteria, draft):
    """Prove the described conditions and timing without attesting fact validity or authority."""
    for match in _DAILY_RECLAIM_FIRST_LOT.finditer(source):
        low, high = (int(Decimal(match[key]) * 100) for key in ("low", "high"))
        if not 0 < low < high:
            continue
        shares = int(match["shares"])
        if draft is None:
            owner, count = 0, 1
        else:
            owners = [i for i, rule in enumerate(draft.ordinary_rules)
                      if rule.side == "BUY" and rule.rule_id and rule.quantity == shares]
            if len(owners) != 1:
                continue
            owner, count = owners[0], len(draft.ordinary_rules)
        rule = f"ordinary_rules[{owner}]"
        condition = f"{rule}.condition"
        base, volume, close = (f"{condition}.conditions[{index}]" for index in range(3))
        wick, candle, sequence = (f"{base}.conditions[{index}]" for index in range(3))
        sizes = (("ordinary_rules", count), (f"{condition}.conditions", 3),
                 (f"{base}.conditions", 3))
        gate = (
            (f"{close}.type", "DAILY_PRICE_COMPARE"),
            (f"{close}.field", "close"),
            (f"{close}.offset", 0),
            (f"{close}.comparator", "GT"),
            (f"{close}.reference.mode", "FIXED"),
            (f"{close}.reference.value", str(high)),
            (f"{close}.reference.unit", "FEN"),
            (f"{close}.reference.source",
             match["close"].removeprefix("并且").removeprefix("且").removesuffix("，")),
            (f"{rule}.confirmation.kind", "OFFICIAL_DAILY_CLOSE"),
        )
        first_lot = (
            (f"{rule}.execution_window", "NEXT_EXCHANGE_SESSION_ONLY"),
            (f"{rule}.quantity", shares),
        )
        shapes = (
            (f"{wick}.type", "REVIEWED_FACT"),
            (f"{wick}.fact_kind", "VOLUME_OR_CANDLE"),
            (f"{wick}.evidence_requirement",
             fact_criteria.get(f"{wick}.evidence_requirement", "明显下影")),
            (f"{candle}.type", "REVIEWED_FACT"),
            (f"{candle}.fact_kind", "VOLUME_OR_CANDLE"),
            (f"{candle}.evidence_requirement",
             fact_criteria.get(f"{candle}.evidence_requirement", "止跌阳线")),
            (f"{sequence}.type", "DAILY_CLOSE_SEQUENCE"),
            (f"{sequence}.offset", 0),
            (f"{sequence}.sessions", 2),
            (f"{sequence}.mode", "PAIRWISE_NONDECREASING"),
        )
        volume_fields = (
            (f"{volume}.type", "REVIEWED_FACT"),
            (f"{volume}.fact_kind", "VOLUME_OR_CANDLE"),
            (f"{volume}.evidence_requirement",
             fact_criteria.get(f"{volume}.evidence_requirement", "量能不能异常放大")),
        )
        complete_criteria = all(f"{p}.evidence_requirement" in fact_criteria
                                for p in (wick, candle, volume))
        # The observed range is a prerequisite context, not an in-band BUY gate.
        expected = (
            ("levels.low_buy.low_fen", low),
            ("levels.low_buy.high_fen", high),
            (f"{rule}.side", "BUY"),
            (f"{rule}.zone", None),
            (f"{condition}.type", "ALL"),
            (f"{base}.type", "ANY"),
            *shapes,
            *volume_fields,
            *gate,
            *first_lot,
            *(((f"{p}.validity_scope", "TRADE_DATE") for p in (wick, candle, volume))
              if complete_criteria else ()),
        )
        group = daily_hash("source-literal-sentence-v1", dict(
            source_hash=digest, start=match.start(), end=match.end(), expected=expected,
            context=None, collection_sizes=sizes,
        ))
        evidence_paths = (
            ("shapes", tuple(path for path, _ in shapes if not path.endswith(".offset"))),
            ("volume", (condition, f"{condition}.type", *(path for path, _ in volume_fields))),
            ("close", tuple(path for path, _ in gate)),
            ("lot", (f"{rule}.side", *(path for path, _ in first_lot))),
        )
        if complete_criteria:
            evidence_paths += (
                ("complete_daily", (f"{rule}.confirmation.kind", f"{base}.type")),
                ("dependency", (f"{condition}.type", f"{base}.type")),
            )
        for part, paths in evidence_paths:
            start, end = match.span(part)
            yield LiteralSentence(start, end, group, "BUY", expected,
                                   tuple((path, start, end) for path in paths),
                                   collection_sizes=sizes)


def _entry_constraints(source, digest):
    """Retain exact non-authorizing BUY constraints until their owners are proved."""
    def parts(match, names, meaning, reason, *, scope="BUY"):
        semantics = canonical(meaning)
        group_id = daily_hash("source-entry-constraint-v1", dict(
            source_hash=digest, start=match.start(), end=match.end(), semantics=semantics,
        ))
        constraint = EntryConstraint(semantics, reason)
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


def literal_sentences(source, *, draft=None, include_report_forms=True, reclaim_fact_criteria=None):
    """Unrecognized sentences and every unknown suffix remain outside this registry."""
    result, ordinary_index, alert_index = [], 0, 0
    digest = scope_hash(source)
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
    result.extend(_historical_buy_exclusion(source, digest))
    if not include_report_forms:
        return tuple(result)
    result.extend(_report_context(source, digest))
    result.extend(_daily_reclaim_first_lot(source, digest, reclaim_fact_criteria or {}, draft))
    result.extend(_entry_constraints(source, digest))
    return tuple(sorted(result, key=lambda row: row.start))
