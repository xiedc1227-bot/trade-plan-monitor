"""Complete-span recognition of a dated market and account report."""

import re
from decimal import Decimal

from trade_plan_monitor.market_index.identity import resolve_board_reference

_PRICE = r"[0-9]{1,5}\.[0-9]{2}"
_SHARES = r"[1-9][0-9]{0,6}"
_DATE = r"(?:[1-9]|[12][0-9]|3[01])日"
_MONTH = r"(?:[1-9]|1[0-2])月"
_NAME = r"[A-Za-z\u3400-\u9fff][A-Za-z0-9\u3400-\u9fff]{0,31}?"
_MARKET = "DATED_REPORT_MARKET_OBSERVATION"
_ASSESSMENT = "DATED_REPORT_REPORTED_ASSESSMENT"
_ACCOUNT = "DATED_REPORT_ACCOUNT_ASSERTION"
_FRAME = "DATED_REPORT_FRAMING"


def _line(body):
    return re.compile(rf"(?m)^{body}(?=\r?$)")


_MIXED_INTRO = _line(
    rf"(?P<date>重新核验{_MONTH}(?P<day>[0-9]{{1,2}})日后，)"
    r"结论是：\*\*等待，继续0股；"
    r"(?P<buy>(?P=day)日没有确认买点，)(?P<sell>也没有可执行卖点。)"
    r"\*\*但有一点值得比上一版说得更严格：\*\*"
    r"(?P=day)日已经出现明显的“压力失败＋相对宽基转弱”信号，"
    r"只是还不足以按你的规则认定为正式卖点。\*\*"
)
_DAILY_PRICES = _line(
    rf"(?P<close>(?P<instrument>{_NAME}){_MONTH}(?P<day>{_DATE})收 \*\*{_PRICE}元，)"
    rf"(?P<change>-{_PRICE}%\*\*，)[ \t]*"
    rf"(?P<ohl>开{_PRICE}、高{_PRICE}、低{_PRICE}，)[ \t]*"
    rf"(?P<volume>成交约\*\*{_SHARES}万股\*\*。)"
    rf"(?P<prior>前一日收{_PRICE}，)"
    r"所以(?P=day)几乎是“开在前收附近后一路走低，"
    r"(?P<near_low>收盘接近日低”。):chatgpt-content-reference\{index=\"0\"\}"
)
_VOLUME_COMMENT = _line(
    rf"(?P<comparison>成交量相比{_DATE}约{_SHARES}万股只是\*\*小幅缩量\*\*，)"
    r"(?P<assessment>并非放量杀跌。)(?P<frame>也就是说：)\r?\n\r?\n"
    r"(?P<structure>> \*\*价格结构明显转弱，)"
    r"(?P<summary>但暂时不是“放量破位”。)\*\*"
)
_BENCHMARK_REPORT = _line(
    rf"(?P<close>同期(?P<benchmark>{_NAME})收\*\*{_PRICE}，)(?P<change>-{_PRICE}%\*\*，)"
    rf"(?P<relative>(?P<alias>{_NAME})单日跑输宽基约\*\*{_PRICE}个百分点\*\*；)"
    r"(?P<market>市场本身偏弱，)(?P<stock>但个股弱得更多。)"
    r":chatgpt-content-reference\{index=\"1\"\}"
)
_OBSERVATION_TABLE = _line(
    rf"\| 低吸观察区 \| \*\*{_PRICE}—{_PRICE}\*\* \| "
    rf"{_DATE}低{_PRICE}、收{_PRICE}，"
    r"(?P<in_range>已经进入，)(?P<assessment>但\*\*尚未企稳\*\* \|)"
)
_BUY_HISTORY = _line(
    rf"(?P<in_range>虽然(?P<day>{_DATE})已经进入{_PRICE}—{_PRICE}，)"
    rf"但它是\*\*一路跌进去的\*\*：{_PRICE}开、{_PRICE}高、{_PRICE}低、{_PRICE}收，"
    r"(?P<shapes>没有长下影回收、止跌阳线或连续不创新低，)"
    r"(?P<assessment>因此不满足你的低吸确认条件。)"
)
_SELL_HISTORY = _line(
    rf"如果你仍持仓，(?P<day>{_DATE})“{_PRICE}压力区开盘→{_PRICE}收盘＋"
    rf"明显跑输(?P<benchmark>{_NAME})”已经属于很明显的压力失败。"
    r"但你的普通卖出规则还要求一项技术指标同步转弱；"
    r"(?P<unavailable>目前我没有取得同口径重算的MACD/RSI，)"
    r"(?P<assessment>因此不把它硬判成正式卖点。)"
    r"(?P<position>你本身已经0股，)(?P<no_sale>也不存在实际卖出动作。)"
)
_BUY_LABEL = _line(r"(?P<report>\*\*买点：没有。)\*\*")
_SELL_LABEL = _line(r"(?P<report>\*\*卖点：没有正式确认；)实际卖出0股。\*\*")
_DATED_SECTION = _line(rf"## 3\. (?P<day>{_DATE})有没有买点/卖点")
_STRATEGY_SECTION = _line(r"## 4\. 更新后的交易计划")
_ANNOUNCEMENT_RECAP = _line(
    rf"(?P<heading>公司公告方面，)当前公开公告列表最新仍是{_MONTH}{_DATE}"
    rf"(?:控股股东(?:一致行动人)?股份质押|股份回购|权益变动)公告，"
    rf"没有{_DATE}新增官方公告改变交易逻辑。"
)
_PRESSURE_COMMENT = _line(
    rf"3\. 如果直接反弹至\*\*{_PRICE}—{_PRICE}\*\*，\*\*不追\*\*；"
    rf"(?P<report>这是{_DATE}跌破后的反压区域。)"
)
_CLOSING_SUMMARY = _line(
    rf"(?P<report>\*\*一句话：{_DATE}是“回到低吸区但没有止跌”，)"
    rf"所以不买；同时{_PRICE}—{_PRICE}已经重新变成明确反压区。\*\*"
)

_PLAIN_SECTIONS = (
    _line(r"1\. 当前结论与行情摘要"), _line(r"2\. 三个核心价格位置"),
    _line(rf"3\. (?P<day>{_DATE})有没有买点、卖点"), _line(r"4\. 更新后的执行计划"),
)
_PLAIN_INTRO = _line(
    rf"主动作：等待。(?P<account>你当前实际持仓为0股，)最大计划{_SHARES}股。"
    rf"(?P<buy>{_MONTH}(?P<day>{_DATE})没有确认买点，)(?P<sell>也没有可执行卖点。)"
)
_PLAIN_QUOTES = _line(
    rf"(?P<close>(?P<instrument>{_NAME})(?P<day>{_DATE})收{_PRICE}元，)"
    rf"(?P<change>[+-]{_PRICE}%，)"
    rf"(?P<ohl>开{_PRICE}、高{_PRICE}、低{_PRICE}，)"
    rf"(?P<volume>成交约{_SHARES}万股、{_PRICE}亿元；)"
    rf"(?P<publisher>{_NAME})与{_NAME}数据基本一致。"
    rf"\r?\n(?P=publisher)\r?\n\+1\r?\n[ \t]*(?P<index>(?P<benchmark>{_NAME})收{_PRICE}，)"
    rf"(?P<index_change>[+-]{_PRICE}%。)\r?\n(?P=publisher)"
)
_PLAIN_BUY_RECAP = _line(
    rf"(?P<low>(?P<day>{_DATE})最低{_PRICE}，)(?P<entry>没有进入{_PRICE}—{_PRICE}低吸区；)"
    rf"(?P<distance>收盘{_PRICE}又距离第一压力只有约{_PRICE}元。)"
    rf"按{_SHARES}股估算，如果{_PRICE}追入，即使{_PRICE}卖出，"
    rf"扣除最低佣金、印花税、过户费和假设双边各{_PRICE}元滑点，净空间(?:有限|只剩十几元)，"
    rf"而到{_PRICE}风险线约有{_PRICE}元/股风险，风险收益明显不合适。"
)
_PLAIN_SELL_RECAP = _line(
    r"(?P<label>\*\*卖点：没有。)(?P<account>\*\*你已经空仓；)(?P<hypothesis>即使假设有仓位，)"
    rf"(?P<entry>(?P<day>{_DATE})最高{_PRICE}尚未真正进入更新后的{_PRICE}—{_PRICE}压力区，)"
    r"(?P<reported_shapes>也没有出现放量滞涨或明显冲高回落组合。)"
)
_NUMBERED_SECTION = _line(r"[1-9][0-9]*\. [^\r\n]+")
_RECAP = _line(rf"1\. (?P<month>{_MONTH})(?P<day>{_DATE})(?:复盘|行情回顾)")
_RECAP_QUOTE = _line(
    rf"(?P<ohlc>(?P<month>{_MONTH})(?P<day>{_DATE})(?P<instrument>{_NAME}) "
    rf"(?P<open>{_PRICE})开、(?P<high>{_PRICE})高、"
    rf"(?P<low>{_PRICE})低、(?P<close>{_PRICE})收，)"
    rf"(?P<change>(?P<signed_change>[+-]{_PRICE})%，)(?P<volume>成交{_SHARES}万股。)"
    rf"(?P<broke_pressure>盘中已经突破原来的(?P<pressure_low>{_PRICE})–"
    rf"(?P<pressure_high>{_PRICE})压力区，)"
    rf"(?P<closed_below>但最终重新收回(?P<return_level>{_PRICE})下方，)"
    rf"(?P<beyond_unbroken>也没有突破(?P<confirmation>{_PRICE})趋势确认线。)"
)
_RECAP_BENCHMARK = _line(
    rf"(?P<index>(?P<month>{_MONTH})(?P<day>{_DATE})(?P<benchmark>{_NAME})最终 "
    rf"-(?P<loss>{_PRICE})%至{_PRICE}点，)"
    rf"(?P<decliners>全市场超过{_SHARES}只股票下跌；)"
    rf"(?P<stock>(?P<instrument>{_NAME})(?:反而)?收涨(?P<gain>{_PRICE})%，)"
    r"(?P<relative>所以当天个股相对宽基明显偏强。)"
)
_RECAP_ACCOUNT = _line(
    rf"(?P<sale>(?:你在|已按) {_PRICE}元卖出{_SHARES}股，)"
    r"(?:我认为这笔操作符合计划，可以接受|此次成交符合计划)。"
    rf"(?:卖价并不漂亮——当天最高到了|当日最高为)(?P<high>{_PRICE})"
    r"(?:——但我们事前制定的条件本来就是“压力区反复不能站稳则减机动仓”，"
    r"而不是追求卖在最高点。更重要的是，|元。)"
    rf"(?P<holding>目前仍保留{_SHARES}股(?:底仓|核心仓)，)"
    r"(?:没有因为一次减仓失去上涨参与权|其余持仓仍按原计划观察)。"
)


def _same_subject(match, instrument, benchmark):
    captured = match.groupdict()
    return ((not instrument or "instrument" not in captured or captured["instrument"] == instrument)
            and (not benchmark or "benchmark" not in captured
                 or captured["benchmark"] == benchmark))


def _benchmark_name(symbol):
    if symbol is None:
        return None
    try:
        return resolve_board_reference(symbol).display_name
    except ValueError:
        return None


def _plain_report_context(source, instrument, benchmark):
    headings = [list(pattern.finditer(source)) for pattern in _PLAIN_SECTIONS]
    if any(len(matches) != 1 for matches in headings):
        return {}
    first, levels, recap, plan = (matches[0] for matches in headings)
    if not first.end() < levels.start() < recap.start() < plan.start():
        return {}
    day = recap["day"]
    result = {m.span(): _FRAME for m in (first, levels, recap, plan)}
    for pattern, start, end, groups in (
        (_PLAIN_INTRO, first.end(), levels.start(),
         {"account": _ACCOUNT, "buy": _ASSESSMENT, "sell": _ASSESSMENT}),
        (_PLAIN_QUOTES, first.end(), levels.start(),
         dict.fromkeys(("close", "change", "ohl", "volume", "index", "index_change"), _MARKET)),
        (_line(r"(?P<header>位置\t更新价格\t判断)"), levels.end(), recap.start(),
         {"header": _FRAME}),
        (_PLAIN_BUY_RECAP, recap.end(), plan.start(),
         dict.fromkeys(("low", "entry", "distance"), _MARKET)),
        (_PLAIN_SELL_RECAP, recap.end(), plan.start(),
         {"label": _ASSESSMENT, "account": _ACCOUNT, "hypothesis": _FRAME, "entry": _MARKET,
          "reported_shapes": _ASSESSMENT}),
        (_line(r"(?P<label>买点：没有。)"), recap.end(), plan.start(), {"label": _ASSESSMENT}),
    ):
        for match in pattern.finditer(source, start, end):
            if (match.groupdict().get("day", day) == day
                    and _same_subject(match, instrument, benchmark)):
                result.update((match.span(group), identity) for group, identity in groups.items())
    return result


def _numbered_recap_context(source, instrument, benchmark_name):
    sections = tuple(_NUMBERED_SECTION.finditer(source))
    if len(sections) < 2:
        return {}
    first, next_section = sections[:2]
    recap = _RECAP.fullmatch(first[0])
    if (
        recap is None
        or not next_section[0].startswith("2. 当前结论：")
        or any(_RECAP.fullmatch(section[0]) for section in sections[1:])
    ):
        return {}
    quotes = tuple(_RECAP_QUOTE.finditer(source))
    if len(quotes) != 1:
        return {}
    quote = quotes[0]
    if (
        (quote["month"], quote["day"]) != (recap["month"], recap["day"])
        or not _same_subject(quote, instrument, benchmark_name)
        or not first.end() < quote.start() < quote.end() < next_section.start()
        or source[first.end():quote.start()].strip()
    ):
        return {}
    result = {quote.span(group): _MARKET for group in ("ohlc", "change", "volume")}
    low, opening, close, high = (Decimal(quote[name]) for name in ("low", "open", "close", "high"))
    pressure_low, pressure_high, return_level, confirmation = (
        Decimal(quote[name])
        for name in ("pressure_low", "pressure_high", "return_level", "confirmation")
    )
    if (
        0 < low <= min(opening, close) <= max(opening, close) <= high
        and 0 < pressure_low <= pressure_high == return_level
        and close < pressure_high < high <= confirmation
    ):
        result.update((quote.span(group), _ASSESSMENT)
                      for group in ("broke_pressure", "closed_below", "beyond_unbroken"))
    accounts = tuple(_RECAP_ACCOUNT.finditer(source, quote.end(), next_section.start()))
    if len(accounts) == 1 and accounts[0]["high"] == quote["high"]:
        result.update((accounts[0].span(group), _ACCOUNT) for group in ("sale", "holding"))
    benchmarks = tuple(_RECAP_BENCHMARK.finditer(source))
    if len(benchmarks) != 1:
        return result
    benchmark = benchmarks[0]
    if (
        quote.end() < benchmark.start() < benchmark.end() < next_section.start()
        and (benchmark["month"], benchmark["day"]) == (quote["month"], quote["day"])
        and _same_subject(benchmark, quote["instrument"], benchmark_name)
        and quote["signed_change"] == f"+{benchmark['gain']}"
    ):
        result.update((benchmark.span(group), _MARKET) for group in ("index", "decliners", "stock"))
        if Decimal(benchmark["loss"]) > 0 and Decimal(benchmark["gain"]) > 0:
            result[benchmark.span("relative")] = _ASSESSMENT
    return result


def benchmark_report_context(source, *, instrument=None, symbol=None):
    """Recognize only the historical comparison immediately following the dated stock report."""
    spans = {}
    benchmark = _benchmark_name(symbol)
    for stock in _DAILY_PRICES.finditer(source):
        if not _same_subject(stock, instrument, benchmark):
            continue
        separator = re.match(r"\r?\n\r?\n", source[stock.end():stock.end() + 4])
        if (separator and (report := _BENCHMARK_REPORT.match(source, stock.end() + separator.end()))
                and _same_subject(report, instrument, benchmark)
                and stock["instrument"].startswith(report["alias"])):
            spans.update((report.span(group), _MARKET) for group in
                         ("close", "change", "relative", "market", "stock"))
    return spans


def dated_report_context(source, *, instrument=None, symbol=None):
    """Return exact positive report spans without attesting their economic or account truth."""
    sections = tuple(_DATED_SECTION.finditer(source))
    strategies = tuple(_STRATEGY_SECTION.finditer(source))
    benchmark = _benchmark_name(symbol)
    table_and_report = (
        (_MIXED_INTRO, {"date": _FRAME, "buy": _ASSESSMENT, "sell": _ASSESSMENT}),
        (_DAILY_PRICES, dict.fromkeys(("close", "change", "ohl", "volume", "prior", "near_low"),
                                     _MARKET)),
        (_VOLUME_COMMENT, {"comparison": _MARKET, "assessment": _ASSESSMENT, "frame": _FRAME,
                           "structure": _ASSESSMENT, "summary": _ASSESSMENT}),
        (_OBSERVATION_TABLE, {"in_range": _MARKET, "assessment": _ASSESSMENT}),
        (_PRESSURE_COMMENT, {"report": _ASSESSMENT}),
        (_CLOSING_SUMMARY, {"report": _ASSESSMENT}),
        (_ANNOUNCEMENT_RECAP, {"heading": _FRAME}),
    )
    result = {
        match.span(group): treatment
        for pattern, groups in table_and_report
        for match in pattern.finditer(source)
        if _same_subject(match, instrument, benchmark)
        for group, treatment in groups.items()
    }
    result.update(_plain_report_context(source, instrument, benchmark))
    result.update(_numbered_recap_context(source, instrument, benchmark))
    if len(sections) != 1 or len(strategies) != 1 or sections[0].end() >= strategies[0].start():
        return result
    section_start, section_end = sections[0].end(), strategies[0].start()
    day = sections[0]["day"]
    dated_assessments = (
        (_BUY_LABEL, {"report": _ASSESSMENT}),
        (_SELL_LABEL, {"report": _ASSESSMENT}),
        (_BUY_HISTORY, {"in_range": _MARKET, "shapes": _ASSESSMENT, "assessment": _ASSESSMENT}),
        (_SELL_HISTORY, {"unavailable": _ASSESSMENT, "assessment": _ASSESSMENT,
                         "position": _ACCOUNT, "no_sale": _ACCOUNT}),
    )
    for pattern, groups in dated_assessments:
        for match in pattern.finditer(source, section_start, section_end):
            if (match.groupdict().get("day", day) != day
                    or not _same_subject(match, instrument, benchmark)):
                continue
            result.update((match.span(group), treatment) for group, treatment in groups.items())
    return result
