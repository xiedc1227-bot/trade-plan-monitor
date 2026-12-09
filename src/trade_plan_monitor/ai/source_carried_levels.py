"""Report framing for explicitly carried levels that still need predecessor evidence."""

import re

from trade_plan_monitor.market_index.identity import resolve_board_reference

_DAY = r"(?:[1-9]|[12][0-9]|3[01])"
_PRICE = r"[0-9]{1,9}(?:\.[0-9]{1,2})?"
_SECTION = r"[1-9][0-9]{0,2}\. "
_SECTIONS = (
    rf"截至(?P<day>{_DAY})日的当前结论",
    r"核心价格位置(?:不变|沿用)",
    rf"(?P<day>{_DAY})日有没有买点[、/／]卖点",
    r"下一交易日(?:计划|安排)",
)
_FRAME = "DATED_REPORT_FRAMING"
_MARKET = "DATED_REPORT_MARKET_OBSERVATION"
_ACCOUNT = "DATED_REPORT_ACCOUNT_ASSERTION"
_CARRIED_TABLE = re.compile(
    rf"\r?\n(?P<header>位置\t价格\t当前含义)\r?\n"
    rf"主要压力区\t{_PRICE}[—–至]{_PRICE}\t[^\t\r\n]+\r?\n"
    rf"低吸观察区\t{_PRICE}[—–至]{_PRICE}\t[^\t\r\n]+\r?\n"
    rf"核心风险线\t{_PRICE}\t[^\t\r\n]+(?=\r?\n\r?\n|\Z)"
)


def carried_report_context(source, *, instrument, symbol):
    """Recognize complete report-only spans and leave inherited policy to its owner."""
    headings = [tuple(re.finditer(rf"(?m)^{_SECTION}{expr}(?=\r?$)", source))
                for expr in _SECTIONS]
    if any(len(matches) != 1 for matches in headings):
        return {}
    intro, levels, recap, plan = (matches[0] for matches in headings)
    if (not intro.end() < levels.start() < recap.start() < plan.start()
            or intro["day"] != recap["day"]):
        return {}
    table = _CARRIED_TABLE.match(source, levels.end(), recap.start())
    if table is None or source[table.end():recap.start()].strip():
        return {}

    context = {row.span(): _FRAME for row in (intro, levels, recap, plan)}
    context[table.span("header")] = _FRAME
    # Data can describe a reviewed report without proving where carried levels came from.
    if not instrument:
        return context
    try:
        benchmark = resolve_board_reference(symbol).display_name
    except ValueError:
        return context
    name, benchmark_name = re.escape(instrument), re.escape(benchmark)
    quotes = re.compile(
        rf"(?m)^(?P<close>{_DAY}日{name}收{_PRICE}元，)"
        rf"(?P<ohl>开{_PRICE}、高{_PRICE}、低{_PRICE}，)(?P<change>(?:跌|涨){_PRICE}%，)"
        rf"(?P<volume>成交[1-9][0-9]{{0,8}}万股；)"
        rf"(?P<index>同期{benchmark_name}(?:上涨|下跌){_PRICE}%，)"
        r"(?P<relative>个股(?:明显弱于|明显强于)宽基。)(?=\r?$)"
    )
    for match in quotes.finditer(source, intro.end(), levels.start()):
        context.update((match.span(group), _MARKET) for group in match.groupdict())
    account = re.compile(
        rf"(?m)^(?P<account>你(?:目前|当前)实际持仓(?:已经是|为)0股，)"
        rf"最大计划持仓[1-9][0-9]{{0,8}}股。以{intro['day']}日为截止日，"
        rf"交易计划(?:完全)?沿用{_DAY}日收盘后的版本。(?=\r?$)"
    )
    for match in account.finditer(source, intro.end(), levels.start()):
        context[match.span("account")] = _ACCOUNT
    return context
