"""Deterministic evidence required before adopting a model's clause treatment."""

import re
from decimal import Decimal, InvalidOperation

_QUANTIFIABLE = frozenset({
    "DAILY_VOLUME_RATIO", "DAILY_CANDLE_RATIO", "DAILY_CLOSE_SEQUENCE",
    "MINUTE_VOLUME_TO_MEAN_GTE", "DAILY_INDICATOR_COMPARE",
})
_DIRECTIVE = re.compile(
    r"买入|卖[出掉光]|抛售|加仓|减仓|止损|清仓|平仓|追买|不买|禁止|不得|再考虑|"
    r"(?:逢高|择机|分批|先|才|全)卖|卖\s*(?:全部|所有|一半|半仓|[0-9一二两三四五六七八九十百千]+\s*[股手成])|"
    r"\b(?:buy|sell)\b(?![- ]side\b)",
    re.IGNORECASE,
)
# Match a prohibition on the order itself. A negative constraint on a volume
# metric can still be part of a genuine technical entry condition.
_CN_ORDER = r"(?:追买|买(?!方|盘|点)|购入|加仓|补仓|建仓|开(?:新)?仓|做多|增持|交易|下单|操作)"
_EN_ORDER = (
    r"(?:buy(?:s|ing)?(?![- ]side\b)|purchas(?:e|es|ing)|long positions?|"
    r"go(?:ing)? long|trad(?:e|es|ing))"
)
# An order can follow a time or market qualifier. Stop at a new predicate
# or punctuation, including quotes delimiting independent declaration values.
_CN_QUALIFIER = r'(?:(?!且|但|方可|才可|可以|允许)[^，。；！？、,;!?"\n]){0,512}?'
_BUY_PROHIBITION = re.compile(
    r"禁买|"
    r"(?:严禁|禁止|不得|不允许|不许|不准|不可|不能|不应(?:该)?|不要|勿|(?<![分特])别|暂停|停止)"
    rf"{_CN_QUALIFIER}{_CN_ORDER}|"
    rf"不\s*(?:(?:再|继续|当天|当日|追高)\s*)*{_CN_ORDER}|"
    rf"{_CN_ORDER}(?:入|进|操作)?(?:一律|均)?(?:被?禁止|被?暂停)|"
    r"\b(?:no|never|not|cannot|don['’]t|avoid|stop|suspend|prohibit)\s+"
    r"(?:(?:under|during|until|before|after)\s+(?:\w+\s+){1,8})?"
    r"(?:(?:ever|place|submit|execute|enter|make|open)\s+)?"
    rf"(?:(?:a|an|any|all|new|further|additional|more)\s+)*{_EN_ORDER}\b|"
    rf"\b{_EN_ORDER}\s+(?:orders?\s+)?(?:(?:is|are|remains?)\s+)?"
    r"(?:prohibited|forbidden|banned|not (?:allowed|permitted))\b",
    re.IGNORECASE,
)
_NUMBER = re.compile(r"(?<![\d.\-])\d+(?:\.\d+)?(?![\d.])")
_ROUTE_LINE = re.compile(r"\.route_stop\.lines_fen\[[01]\]\Z")


_TRADE_TOUCH = re.compile(
    r"逐笔(?:成交|监测|监控|价格|行情|触[及达])|(?:每一?笔成交价|实时触[及达])|"
    r"(?:(?:一旦?|盘中)(?:价格|股价|成交价)?|价格|股价|成交价)触[及达碰][^。；]{0,48}?"
    r"(?:立刻|立即|马上|即刻|即提醒|就提醒)|"
    r"\b(?:tick[- ]by[- ]tick|every tick|each trade price)\b",
    re.IGNORECASE,
)


def trade_touch_required(excerpt: str, following: str = "") -> bool:
    """Identify explicit tick requirements without inferring them from a price alone."""
    context = excerpt + (following[:64] if excerpt.endswith(("，", ",")) else "")
    for match in _TRADE_TOUCH.finditer(context):
        if match.start() >= len(excerpt):
            break
        before = excerpt[:match.start()].rstrip()
        if re.search(r"(?:不要求|不需要|无需|不用|不按|忽略|不使用|不依赖|非|"
                     r"without|ignore|do not use|no)\s*$", before, re.IGNORECASE):
            continue
        if re.search(r"提醒|通知|预警|买入|卖出|监测|监控|必须|要求|\b(?:alert|notify|monitor)\b",
                     context, re.IGNORECASE):
            return True
    return False


def trading_directive(excerpt: str) -> bool:
    return bool(_DIRECTIVE.search(excerpt) or _BUY_PROHIBITION.search(excerpt))


def literal_supports(path: str, value: object, excerpt: str, *, unit: object = None) -> bool:
    """Match whole yuan or whole-lot quantities within the cited clause."""
    if path.endswith("_fen") or _ROUTE_LINE.search(path) or (
        path.endswith(".reference.value") and unit == "FEN"
    ):
        try:
            fen = Decimal(str(value))
        except InvalidOperation:
            return False
        return any(Decimal(token) * 100 == fen for token in _NUMBER.findall(excerpt))
    if path.endswith(("_qty", ".quantity")):
        if type(value) is not int or value < 0:
            return False
        forms = [f"{value}股"]
        if value % 100 == 0:
            forms.append(f"{value // 100}手")
        return bool(re.search(r"(?<![\d.\-])(?:" + "|".join(forms) + ")", excerpt))
    return True


def proposal_allowed(path, values):
    if (path.endswith(("_fen", "_qty", ".quantity")) or _ROUTE_LINE.search(path)
            or path.endswith(".reference.value")
            and values.get(path.removesuffix("value") + "unit") == "FEN"):
        return False
    parent = path.rpartition(".")[0]
    while parent:
        if values.get(parent + ".type") in _QUANTIFIABLE:
            return True
        parent = parent.rpartition(".")[0]
    return False


def binding_supported(mapped, bindings, values, declared, *, source_excerpt, quantification=False):
    if _BUY_PROHIBITION.search(source_excerpt):
        return False
    if mapped.disposition != "POLICY" or not declared or not set(declared) <= set(mapped.paths):
        return False
    proposed = False
    for path in mapped.paths:
        binding = bindings.get(path)
        if (binding is None or mapped.clause_id not in binding.clause_ids
                or binding.value != values.get(path)):
            return False
        if binding.origin == "AI_PROPOSED":
            if not quantification or not proposal_allowed(path, values):
                return False
            proposed = True
        elif (binding.origin not in {"SOURCE", "SOURCE_INTERPRETATION", "SOURCE_SEMANTIC"}
              or not literal_supports(path, binding.value, mapped.excerpt,
                                      unit=values.get(path.removesuffix("value") + "unit"))):
            return False
    return proposed if quantification else True
