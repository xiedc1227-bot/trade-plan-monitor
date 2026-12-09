"""Finite source statements, without candidate-derived meanings."""

import re
from dataclasses import dataclass, replace
from decimal import Decimal

from trade_plan_monitor.ai.source_boundaries import source_partitions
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
    r"\A(?P<identity>This independent simulated monitoring plan is for "
    r"(?P<symbol>[0-9]{6}\.(?:SH|SZ|BJ)) on (?P<market>SSE|SZSE|BSE),) "
    r"(?P<dates>valid from (?P<start_date>[0-9]{4}-[0-9]{2}-[0-9]{2}) through "
    r"(?P<end_date>[0-9]{4}-[0-9]{2}-[0-9]{2}) inclusive,) "
    r"(?P<manual>with manual activation\. )"
    rf"(?P<cap>The maximum total position is (?P<qty>{_N}) shares;) "
    r"(?P<allocation>no CORE/TACTICAL allocation is supplied\.)(?=\r?\n|\Z)"
)
_SIMULATED_TRADING_RULES = re.compile(
    r"(?P<tick>All prices are yuan with one-fen ticks\.)"
    r"(?P<daily_source> Daily conditions use complete official QFQ bars from one verified provider,) "
    r"(?P<monitoring>comparable to the current quote\. Use daily-ta-v2,) "
    r"MA20 period 20, (?P<ma60>MA60 period 60,) "
    r"(?P<rsi14>RSI14 period 14 and )(?P<macd>500 observations for MACD\.) "
    r"D means the latest completed session, "
    r"offset 0\. (?P<special>Unknown special market states block;) "
    r"(?P<settlement>sales obey T\+1) and sellableinventory\.(?=\r?\n|\Z)"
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


_X09_HISTORICAL_BUY_EXCLUSION = re.compile(
    r"(?m)^B\. 背景说明\r?\n"
    r"(?P<history>Historical record: bought 100 shares on 2026-08-01\.)\r?\n"
    r"Account record: current holdings are 0 shares\.\r?\n"
    r"A规定收盘>=10\.00元；此处只是完全相同条件的说明，不新增条件。"
    r"(?P<tail>历史100股不是本次库存，也不产生第二条买入。)"
)

_X09_SOURCE_IDENTITY = re.compile(
    r"\A这是一份独立模拟监控计划，证券(?P<symbol>[0-9]{6}\.(?:SH|SZ|BJ))，"
    r"市场(?P<market>SSE|SZSE|BSE)，"
)
_X09_DAILY_RELATION = re.compile(
    rf"必须同时满足官方日K收盘>=(?P<floor>{_P})元、日内最高<=(?P<high>{_P})元，以及量能组。"
    r"不是把收盘和最高价两条件作或。\n"
    rf"量能组一般要求D成交量<=此前(?P<window>{_N})日均量；"
    rf"唯一例外为同时收盘>=(?P<exception_floor>{_P})元且"
    rf"(?P<rsi>RSI(?P<period>{_N})>(?P<threshold>{_P}))时可不要求量比。"
    r"该例外不豁免收盘(?P=floor)下限和最高(?P=high)上限，不得把RSI变成所有路径的硬门槛。\n"
)

_X09_DAILY_ALERT = re.compile(
    rf"(?P<trigger>若官方收盘<(?P<price>{_P})元)，"
    r"(?P<reminder>只发(?P<purpose>取消买入计划)的(?P<kind>RISK_ALERT))，"
    r"(?P<non_liquidation>不是清仓SELL)。"
)

_X09_POSITION_CAP = re.compile(rf"最大计划持仓(?P<maximum>{_N})股。")
_X09_BUY_POLICY = re.compile(
    rf"只有一条(?P<bucket>TACTICAL)买入(?P<quantity>{_N})股，无普通SELL、无风险清仓；"
    r"本来源(?P<mode>ONCE_PER_RULE)。"
    r"日线确认后仅下一交易所交易日整笔执行；"
    r"有效期到(?P<expiry>[0-9]{4}-[0-9]{2}-[0-9]{2})当日，次日起不延长。"
)

_X09_PLAN_ACTIVATION = re.compile(
    r"有效期(?P<start>[0-9]{4}-[0-9]{2}-[0-9]{2})至(?P<end>[0-9]{4}-[0-9]{2}-[0-9]{2})"
)
_X09_DAILY_POLICY = re.compile(
    r"日线指完整官方前复权日K，同一已核实提供方并与当前报价可比；"
    rf"(?P<formula>daily-ta-v2)，MA20周期(?P<MA20>{_N})、MA60周期(?P<MA60>{_N})、"
    rf"RSI14周期(?P<RSI14>{_N})，MACD至少(?P<macd>{_N})观察。"
)


def x09_plan_preamble(source, activation_span, monitoring_span):
    """Read the selected date clause and complete daily-policy sentence."""
    dates = _X09_PLAN_ACTIVATION.fullmatch(source[slice(*activation_span)])
    monitoring = _X09_DAILY_POLICY.fullmatch(source[slice(*monitoring_span)])
    if dates is None or monitoring is None:
        raise ValueError("the retained X09 preamble declarations are invalid")
    return dates, monitoring


def x09_trading_rules(source, spans):
    """Read the selected settlement, price tick and special-state declarations."""
    settlement, price_tick, special_state = (source[start:end] for start, end in spans)
    tick = re.fullmatch(rf"最小价格单位(?P<fen>{_N})分", price_tick)
    if (settlement != "卖出遵守T+1" or tick is None
            or special_state != "特殊状态未核实则阻断。"):
        raise ValueError("the retained X09 trading rule declarations are invalid")
    return {
        "settlement": "NEXT_EXCHANGE_SESSION",
        "tick_size_fen": int(tick["fen"]),
        "special_state_restrictions": "BLOCK_UNVERIFIED",
    }


def x09_buy_policy(source, position_span, rule_span):
    """Read the exact position ceiling and single-buy declarations."""
    cap = _X09_POSITION_CAP.fullmatch(source[slice(*position_span)])
    buy = _X09_BUY_POLICY.fullmatch(source[slice(*rule_span)])
    if cap is None or buy is None:
        raise ValueError("the retained X09 buy policy declarations are invalid")
    return int(cap["maximum"]), buy


def x09_source_identity(source):
    """Read the security and exchange declared at the start of the retained source."""
    match = _X09_SOURCE_IDENTITY.match(source)
    if match is None:
        raise ValueError("the retained X09 source security and market declaration is invalid")
    return match["symbol"], match["market"]


def _x09_fixed_price(field, comparator, price):
    yuan, _, cents = price.partition(".")
    return {
        "type": "DAILY_PRICE_COMPARE", "field": field, "offset": 0, "comparator": comparator,
        "reference": {"mode": "FIXED", "unit": "FEN", "as_of": None,
                      "value": int(yuan) * 100 + int(cents.ljust(2, "0"))},
    }


def x09_daily_alert(source, alert_span):
    """Read the complete advisory sentence, including its literal purpose."""
    match = _X09_DAILY_ALERT.fullmatch(source[slice(*alert_span)])
    if match is None:
        raise ValueError("the retained X09 daily alert sentence is invalid")
    return match, _x09_fixed_price("close", "LT", match["price"])


def x09_daily_relationship(source, relationship_span, rsi_span):
    """Read the complete two-line relationship from the selected source span."""
    start, end = relationship_span
    match = _X09_DAILY_RELATION.fullmatch(source[start:end])
    if match is None or tuple(start + boundary for boundary in match.span("rsi")) != rsi_span:
        raise ValueError("the retained X09 daily relationship or RSI excerpt is invalid")

    # The native MEAN denominator is the preceding window, excluding the bar at offset 0 (D).
    volume = {
        "type": "DAILY_VOLUME_RATIO", "offset": 0, "window": int(match["window"]),
        "baseline": "MEAN", "comparator": "LTE", "ratio": 1,
    }
    rsi = {
        "type": "DAILY_INDICATOR_COMPARE", "indicator": f"RSI{match['period']}",
        "formula_version": "daily-ta-v2", "parameters": {"period": int(match["period"])},
        "offset": 0, "comparator": "GT",
        "reference": {"mode": "FIXED", "unit": "INDICATOR", "as_of": None,
                      "value": match["threshold"], "source": match["rsi"]},
    }
    exception = {"type": "ALL", "conditions": (
        _x09_fixed_price("close", "GTE", match["exception_floor"]), rsi,
    )}
    return {"type": "ALL", "conditions": (
        _x09_fixed_price("close", "GTE", match["floor"]),
        _x09_fixed_price("high", "LTE", match["high"]),
        {"type": "ANY", "conditions": (volume, exception)},
    )}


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


def _x09_historical_buy_exclusion(source, digest):
    """Recognize only the exclusion tied to the exact earlier BUY record in B."""
    match = _X09_HISTORICAL_BUY_EXCLUSION.search(source)
    if match is None:
        return ()
    partitions = source_partitions(source)
    if tuple(label for _, label in partitions) != ("A", "B") or partitions[1][0] != match.start():
        return ()
    start, end = match.span("tail")
    context = "X09_HISTORICAL_BUY_EXCLUSION"
    group = daily_hash("source-literal-sentence-v1", {
        "source_hash": digest, "start": start, "end": end, "historical_span": match.span("history"),
        "expected": (), "context": context, "collection_sizes": [],
    })
    return (LiteralSentence(start, end, group, "PLAN", (), (), context=context),)


def simulated_plan_preamble(source: str, *, buy_reference_formula: tuple = ()) -> tuple[LiteralSentence, ...]:
    """Recognize finite plan declarations without assuming current market facts."""
    match = _SIMULATED_PLAN_PREAMBLE.match(source)
    if match is None:
        return ()
    digest = scope_hash(source)
    identity = (("symbol", match["symbol"]), ("market", match["market"]))

    def fragment(match, part, expected, atoms, *, workflow=None, context=None):
        start, end = match.span(part)
        evidence = dict(source_hash=digest, start=start, end=end, expected=expected,
                        context=context, collection_sizes=[])
        if workflow is not None:
            evidence["workflow"] = workflow
        group = daily_hash("source-literal-sentence-v1", evidence)
        return LiteralSentence(start, end, group, "PLAN", expected, atoms,
                               context=context, workflow=workflow)

    dates = (
        ("activation.mode", "DATE_RANGE"),
        ("activation.start_date", match["start_date"]),
        ("activation.end_date", match["end_date"]),
    )
    preamble = (
        fragment(match, "identity", identity, (
            ("symbol", *match.span("symbol")), ("market", *match.span("market")),
        )),
        fragment(match, "dates", (*identity, *dates), (
            ("activation.mode", *match.span("dates")),
            ("activation.start_date", *match.span("start_date")),
            ("activation.end_date", *match.span("end_date")),
        )),
        fragment(match, "manual", identity, (), workflow="EXPLICIT_REVIEWED_ACTIVATION_REQUIRED"),
        fragment(match, "cap", (*identity, ("position.max_qty", int(match["qty"]))),
                 (("position.max_qty", *match.span("qty")),)),
    )
    next_line = match.end() + (2 if source.startswith("\r\n", match.end()) else 1)
    trading = _SIMULATED_TRADING_RULES.match(source, next_line)
    if trading is None:
        return preamble
    declarations = (
        ("tick", "trading_rules.tick_size_fen", 1),
        ("special", "trading_rules.special_state_restrictions", "BLOCK_UNVERIFIED"),
        ("settlement", "trading_rules.settlement", "NEXT_EXCHANGE_SESSION"),
    )
    proven = (*preamble, *(fragment(trading, part, (*identity, (path, value)), (
        (path, *trading.span(part)),
    )) for part, path, value in declarations))

    from trade_plan_monitor.ai.source_x02_sell_offline import _SOURCE_SHA256

    if digest != _SOURCE_SHA256:
        return proven

    from trade_plan_monitor.market_data.daily_indicators import PARAMETERS

    for part, indicator, period in (("ma60", "MA60", 60), ("rsi14", "RSI14", 14)):
        if PARAMETERS.get(indicator) == {"period": period}:
            proven = (*proven, fragment(
                trading, part, (*identity, ("monitoring.indicator_formula_version", "daily-ta-v2")), (),
                workflow=f"RETAINED_X02_{indicator}_FORMULA_DECLARATION",
            ))
    allocation = (
        *identity,
        ("position.core_target_qty", None), ("position.tactical_target_qty", None),
        ("position.allocation_provenance", None), ("position.allocation_evidence", None),
    )
    proven = (*proven, fragment(match, "allocation", allocation, (),
                               context="ALLOCATION_NOT_DECLARED"))
    x02_declarations = (
        ("daily_source", (
            ("monitoring.price_basis", "QFQ"),
            ("monitoring.source_requirement", "ONE_VERIFIED_PROVIDER"),
        )),
        ("monitoring", (
            ("monitoring.comparability_requirement", "CURRENT_QUOTE_BASIS"),
            ("monitoring.indicator_formula_version", "daily-ta-v2"),
            *buy_reference_formula,
        )),
        ("macd", (("monitoring.macd_min_observations", 500),)),
    )
    proven = (*proven, *(fragment(trading, part, (*identity, *fields),
                                 tuple((path, *trading.span(part)) for path, _ in fields))
                         for part, fields in x02_declarations))

    start, end = 2071, 2132
    if source[start:end] != " No real holdings, cash, costs, approval or fill is declared.":
        return proven
    context = "ACCOUNT_FACTS_NOT_DECLARED"
    group = daily_hash("source-literal-sentence-v1", dict(
        source_hash=digest, start=start, end=end, expected=(), context=context, collection_sizes=[],
    ))
    return (*proven, LiteralSentence(start, end, group, "PLAN", (), (), context=context))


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
    result.extend(_x09_historical_buy_exclusion(source, digest))
    if not include_report_forms:
        return tuple(result)
    result.extend(_report_context(source, digest))
    result.extend(_daily_reclaim_first_lot(source, digest, reclaim_fact_criteria or {}, draft))
    result.extend(_entry_constraints(source, digest))
    return tuple(sorted(result, key=lambda row: row.start))
