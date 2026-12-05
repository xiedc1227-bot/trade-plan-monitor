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
_NUMBER = re.compile(r"(?<![\d.\-])\d+(?:\.\d+)?(?![\d.])")


def trading_directive(excerpt: str) -> bool:
    return bool(_DIRECTIVE.search(excerpt))


def literal_supports(path: str, value: object, excerpt: str, *, unit: object = None) -> bool:
    """Match whole yuan or whole-lot quantities within the cited clause."""
    if path.endswith("_fen") or (path.endswith(".reference.value") and unit == "FEN"):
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
    if (path.endswith(("_fen", "_qty", ".quantity"))
            or path.endswith(".reference.value")
            and values.get(path.removesuffix("value") + "unit") == "FEN"):
        return False
    parent = path.rpartition(".")[0]
    while parent:
        if values.get(parent + ".type") in _QUANTIFIABLE:
            return True
        parent = parent.rpartition(".")[0]
    return False


def binding_supported(mapped, bindings, values, declared, *, quantification=False):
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
