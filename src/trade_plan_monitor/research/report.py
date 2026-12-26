"""Build and gate a read-only report from the exact M1 snapshot approved for dispatch."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from .adapter import FrozenResearch, build_cn_prompt, restore_research, validate_research_analysis
from .cn_prompt import InputTooLong


class ReportError(ValueError):
    """Do not include model responses, evidence text or credentials in an error."""

    def __init__(self, code: str, reasons: tuple[str, ...] = ()):
        self.code = code
        # Fixed literals only, see ``SCHEMA_REJECTED`` and ``_narrative_rejections``.
        self.reasons = reasons
        super().__init__(code)


@dataclass(frozen=True, slots=True)
class ReportPrompt:
    system: str
    evidence: str
    omissions: tuple[str, ...]
    evidence_ids: frozenset[str]


def _read(snapshot: dict) -> FrozenResearch:
    try:
        return restore_research(snapshot)
    except KeyError, TypeError, ValueError:
        raise ReportError("RESEARCH_EVIDENCE_INVALID") from None


def build_report_prompt(snapshot: dict, max_input_chars: int) -> ReportPrompt:
    """Project the frozen document once, before the user confirms the actual messages."""
    research = _read(snapshot)
    try:
        prompt = build_cn_prompt(research, max_input_chars=max_input_chars)
    except InputTooLong:
        raise ReportError("RESEARCH_INPUT_TOO_LONG") from None
    except KeyError, TypeError, ValueError:
        raise ReportError("RESEARCH_EVIDENCE_INVALID") from None
    # A withheld observation was never previewed, so it cannot support a claim.
    return ReportPrompt(
        prompt.system,
        prompt.evidence,
        prompt.omissions,
        research.evidence_ids - prompt.withheld_ids,
    )


_SHORT_ENTRY = re.compile(
    r"开空|做空|加空|追空|抛空|翻空|融券(?:卖出|做空)|建立空头|卖空|沽空|空单"
    r"|空头(?:头寸|仓位|持仓)"
    r"|\b(?:go|sell|open|add|enter)\s+(?:a\s+)?short\b"
    r"|\bshort(?:ing|\s+(?:position|sale|selling|entry))\b|\bshort[\s-]+sell"
    r"|\bshort\s+(?:it|the\s+stock|shares)\b",
    re.I,
)

# Every label is matched as a whole word for English and as a substring for Chinese.
# The M1 builder never issues a stop, target, order or entry, so any number bound to
# one of these words is an unverifiable trade instruction.
_ACTION = (
    r"止损|止盈|目标|看至|看到|看向|上看|下看|买入|卖出|建仓|加仓|减仓|补仓|清仓|平仓"
    r"|入场|进场|离场|出场|挂单|买点|卖点|低吸|高抛|抄底"
    r"|\bstop(?:[\s-]*loss)?\b|\btake[\s-]*profit\b|\btargets?\b|\bentry\b|\bexit\b"
)
# A sentence with one of these words and any price-like number is an instruction even
# when the number is neither adjacent nor written in yuan ("跌到 9.60 时就止损").
# Words that also describe flows ("资金净买入") stay adjacency-bound in ``_ACTION``.
_STRICT_ACTION = re.compile(
    r"止损|止盈|目标|看至|上看|下看|挂单|建仓|加仓|补仓|减仓|清仓|平仓|入场|进场|离场|出场"
    r"|买点|卖点|低吸|高抛|抄底"
    r"|\bstop[\s-]*loss\b|\btake[\s-]*profit\b|\btargets?\b|\bentry\b",
    re.I,
)
# Each label names exactly one authorized metric. A number is accepted only when it is
# the value of the metric its own label names, so "开盘价" can never quote the close.
_LABELS = (
    rf"(?P<action>{_ACTION})"
    r"|(?P<day_high>日内高点|当日最高价?|最高价?|\bday(?:'s)?\s+high\b)"
    r"|(?P<day_low>日内低点|当日最低价?|最低价?|\bday(?:'s)?\s+low\b)"
    r"|(?P<low>支撑|前低|下沿|(?:前期|阶段|近期)?低点|\bsupport\b|\bprior\s+low\b)"
    r"|(?P<high>压力|阻力|前高|上沿|(?:前期|阶段|近期)?高点|\bresistance\b|\bprior\s+high\b)"
    r"|(?P<atr>ATR|真实波幅)"
    r"|(?P<open>开盘价?|开于|今开|\bopen(?:ing)?(?:\s+price)?\b)"
    r"|(?P<close>收盘价?|收于|报收|现价|最新价|股价|\bclose[ds]?\b|\blast\s+price\b)"
    r"|(?P<ma20>(?<![A-Za-z])MA\s*20(?![0-9])|20\s*日(?:均线|线|移动平均线?)|二十日均线)"
    r"|(?P<ma60>(?<![A-Za-z])MA\s*60(?![0-9])|60\s*日(?:均线|线|移动平均线?)|六十日均线)"
    r"|(?P<boll_upper>布林(?:带|线)?上轨|BOLL[\s_]*(?:上轨|UPPER)|上轨)"
    r"|(?P<boll_middle>布林(?:带|线)?中轨|BOLL[\s_]*(?:中轨|MIDDLE)|中轨)"
    r"|(?P<boll_lower>布林(?:带|线)?下轨|BOLL[\s_]*(?:下轨|LOWER)|下轨)"
    r"|(?P<nonprice>RSI|MACD|DIF|DEA|量比|成交量|换手率?|市盈率|市净率|市值|\bvolume\b)"
)
_BEFORE = re.compile(
    rf"(?:{_LABELS})\s*+(?:位|价|线|值|区)?\s*+"
    r"(?:约为|位于|设为|设在|放在|看至|看到|在|为|是|至|到|于)?\s*+[:：=]?\s*+(?:约|大约)?\s*+"
    r"[¥￥]?\s*+$",
    re.I,
)
# The number may also come first: "9.60 元止损" or "5.50 元附近的前高".
_AFTER = re.compile(
    r"\s*+(?:元|块)?\s*+(?:附近|一线|一带|左右|上下|上方|下方|之上|之下|处)?\s*+"
    r"(?:的|是|为|作为|即|形成|构成|设为)?\s*+(?:强|关键|重要|短期|中期|近期)?\s*+"
    rf"(?:{_LABELS})",
    re.I,
)
# Remove tokens that name a period, a date or a time and never state a price.
_ATR_PERIOD = re.compile(r"(ATR)\s*+(?:14(?!\d|\.\d)|[(（]\s*14\s*[)）])", re.I)
_PARAMETERS = re.compile(
    r"(?<![A-Za-z])(RSI|MACD|KDJ|BOLL|EMA|MA)\s*+[(（]\s*(\d+)((?:\s*[,，]\s*\d+)*)\s*[)）]", re.I
)
_DATE_TIME = re.compile(
    r"\d{4}\s*[-/年]\s*\d{1,2}\s*[-/月]\s*\d{1,2}\s*日?|\d{1,2}:\d{2}(?::\d{2})?"
)
_NUMBER = re.compile(r"(?<![A-Za-z0-9_.])[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:e[+-]?\d+)?(?![0-9])", re.I)
_COUNT = re.compile(
    r"\s*(?:[%％]|个|日|天|周|月|年|倍|只|家|次|期|分钟|小时|万|亿|手|股|条|项|季|bps?\b)", re.I
)
_YUAN = re.compile(r"\s*(?:元|块|\bcny\b|\brmb\b)", re.I)
_SENTENCES = re.compile(r"[^。；;！!？?\n]+")

_REJECT, _UNVERIFIED, _INSTRUCTION = "reject", "unverified", "instruction"

# Each authorized metric feeds exactly the label category that names it.
_METRIC_KIND = {
    "quote.price": "close",
    "indicator.atr.value": "atr",
    "indicator.ma20": "ma20",
    "indicator.ma60": "ma60",
    "indicator.boll_upper": "boll_upper",
    "indicator.boll_middle": "boll_middle",
    "indicator.boll_lower": "boll_lower",
}
_BAR_KIND = {"open": "open", "high": "day_high", "low": "day_low", "close": "close"}
# Only price levels may back an unlabeled yuan amount. ATR is a distance, and volume,
# ratios, RSI, MACD and fundamentals are never prices.
_PRICE_KINDS = frozenset(
    {"low", "high", "open", "day_high", "day_low", "close", *list(_METRIC_KIND.values())}
) - {"atr"}
_STRUCTURAL = frozenset({"low", "high", "atr"})
_KINDS = (*sorted(_PRICE_KINDS | _STRUCTURAL), "nonprice", "any")


def _decimal(raw: object) -> Decimal | None:
    if isinstance(raw, bool) or not isinstance(raw, int | float | str | Decimal):
        return None
    try:
        value = Decimal(str(raw))
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def _values(observations: Iterable) -> dict[str, set[Decimal]]:
    """Index authorized numeric facts by the one metric category a reader cites them under."""
    values: dict[str, set[Decimal]] = {k: set() for k in _KINDS}
    for item in observations:
        metric, raw = item.metric, item.value
        if metric.startswith("structure.prior_low."):
            pairs = [("low", raw)]
        elif metric.startswith("structure.prior_high."):
            pairs = [("high", raw)]
        elif metric in _METRIC_KIND:
            pairs = [(_METRIC_KIND[metric], raw)]
        elif metric == "ohlcv.latest_bar" and isinstance(raw, dict):
            pairs = [(kind, raw.get(field)) for field, kind in _BAR_KIND.items()]
        else:
            # Volume, ratios, oscillators, fundamentals and news never authorize a price.
            continue
        for kind, value in pairs:
            number = _decimal(value)
            if number is None:
                continue
            values[kind].add(number)
            if kind in _PRICE_KINDS:
                values["any"].add(number)
    return values


def _mask(text: str) -> str:
    def parameters(match: re.Match) -> str:
        name = match[1]
        single = name.upper() in ("MA", "EMA") and not match[3]
        return name + match[2] if single else name

    text = _PARAMETERS.sub(parameters, _ATR_PERIOD.sub(r"\1", text))
    return _DATE_TIME.sub("日期", text)


def _scan(text: str, values: dict[str, set[Decimal]], *, labeled_only: bool = False) -> str | None:
    """Bind every quoted number to its category in either word order and verify it.

    Returns ``_INSTRUCTION`` for a priced stop, target or order, ``_REJECT`` for a level
    that is not the authorized value of its own category, ``_UNVERIFIED`` for a price
    that cannot be traced and ``None`` when every price-like number is an exact fact.
    """
    worst = None
    for sentence in _SENTENCES.finditer(_mask(text)):
        part = sentence[0]
        strict = _STRICT_ACTION.search(part) is not None
        for match in _NUMBER.finditer(part):
            start, end = match.span()
            tail = part[end:]
            if _COUNT.match(tail):
                continue
            if strict:
                # Any remaining number beside a stop, target or order word is its price.
                return _INSTRUCTION
            yuan = _YUAN.match(tail) is not None or part[:start].rstrip().endswith(("¥", "￥"))
            before = _BEFORE.search(part[max(0, start - 32) : start])
            after = _AFTER.match(tail)
            kinds = list(dict.fromkeys(m.lastgroup for m in (before, after) if m))
            if "action" in kinds:
                return _INSTRUCTION
            if not kinds and not yuan:
                continue
            number = _decimal(match[0])
            for kind in kinds or ["any"]:
                if kind == "nonprice":
                    # A volume, ratio or oscillator is never a yuan price.
                    if not yuan:
                        continue
                elif number is not None and number in values.get(kind, ()):
                    continue
                if kind in _STRUCTURAL:
                    worst = _REJECT
                elif worst is None and (kinds or not labeled_only):
                    worst = _UNVERIFIED
    return worst


SCHEMA_REJECTED = "response_rejected:schema"
_SCAN_REJECTIONS = {_REJECT: "unsupported_level", _INSTRUCTION: "priced_instruction"}
_ANALYSIS_FIELDS = frozenset({"technical", "fundamental", "sentiment"})


def _narrative_rejections(result: dict, values: dict[str, set[Decimal]]) -> tuple[str, ...]:
    """Match each text against authorized M1 facts, never a nearby price.

    Only the failed gate and field are named, never the rejected content.
    """
    located = [
        ("summary", result["summary"]),
        *(
            (f"analysis.{name}" if name in _ANALYSIS_FIELDS else "analysis", text)
            for name, text in result["analysis"].items()
        ),
        *(("risks", text) for text in result["risks"]),
        *(("evidence_claims.text", claim["text"]) for claim in result["evidence_claims"]),
    ]
    reasons = set()
    for field, text in located:
        if _SHORT_ENTRY.search(text):
            reasons.add(f"response_rejected:short_entry:{field}")
        category = _SCAN_REJECTIONS.get(_scan(text, values))
        if category:
            reasons.add(f"response_rejected:{category}:{field}")
    return tuple(sorted(reasons))


def report_prose(report: dict) -> list[str]:
    """Collect every narrative string a stored report can display."""
    analysis = report.get("analysis")
    claims = report.get("evidenceClaims")
    texts = [report.get("summary"), *(analysis.values() if isinstance(analysis, dict) else ())]
    texts.extend(report.get("risks") or ())
    texts.extend(c.get("text") for c in claims or () if isinstance(c, dict))
    return [text for text in texts if isinstance(text, str)]


def instructs_trade(report: dict) -> bool:
    """Detect a short entry or a priced stop, target or order in a stored report's prose.

    Reports saved before the structured gate existed may still carry such words. They
    must never authorize an actionable plan rule, regardless of the stored flags.
    """
    empty = _values(())
    return any(
        _SHORT_ENTRY.search(text) or _scan(text, empty) == _INSTRUCTION
        for text in report_prose(report)
    )


_SCRUBBED = {
    "missing_supported_thesis": "核心观点缺少有效引用，仅保留可核验的证据。",
    "unverified_report_value": "报告正文含无法核验的数值，仅保留可核验的证据。",
}


def finalize_report(snapshot: dict, response: dict, evidence_ids: Iterable[str]) -> dict:
    """Limit claims to the intersection of admitted and actually previewed evidence.

    No level, position, order or plan action is accepted from the model. The only price
    levels available to a reader are the dated, deterministic levels on the M1 document.
    """
    research = _read(snapshot)
    if not isinstance(response, dict):
        raise ReportError("RESEARCH_RESPONSE_INVALID", (SCHEMA_REJECTED,))
    allowed = research.evidence_ids.intersection(evidence_ids)
    result = validate_research_analysis(research, response, evidence_ids=allowed)
    contract = result["_llm_contract"]
    warnings = list(contract["warnings"])
    prose = [result["summary"], *result["analysis"].values(), *result["risks"]]
    if (
        not contract["valid"]
        or not result["summary"]
        or any(w.startswith("unknown_llm_field:") for w in warnings)
    ):
        raise ReportError("RESEARCH_RESPONSE_INVALID", (SCHEMA_REJECTED,))
    observations = [o for o in research.snapshot.observations if o.evidence_id in allowed]
    values = _values(observations)
    rejections = _narrative_rejections(result, values)
    if rejections:
        raise ReportError("RESEARCH_RESPONSE_INVALID", rejections)

    claims = []
    for index, claim in enumerate(result["evidence_claims"]):
        # A claim may only quote a category and value of the evidence it cites itself.
        own = _values(o for o in observations if o.evidence_id in claim["evidence_refs"])
        if _scan(claim["text"], values) or _scan(claim["text"], own, labeled_only=True):
            warnings.append(f"claim_{index}_dropped_unverified_value")
            continue
        claims.append(
            {"kind": claim["kind"], "text": claim["text"], "evidenceRefs": claim["evidence_refs"]}
        )

    reasons = list(result["gate_reasons"])
    decision, confidence = result["decision"], result["confidence"]
    if "missing_supported_thesis" not in reasons and not any(c["kind"] == "thesis" for c in claims):
        reasons.append("missing_supported_thesis")
    if any(_scan(text, values) for text in prose):
        # Uncited narrative cannot carry a price that the reader is unable to trace.
        reasons.append("unverified_report_value")
    blocked = next((r for r in _SCRUBBED if r in reasons), None)
    # Don't reintroduce a rejected thesis through unstructured model commentary.
    if blocked:
        decision, confidence = "HOLD", min(confidence, 35)
        result["summary"] = _SCRUBBED[blocked]
        # Keep only technical sentences whose every number is an exact, labeled M1 fact
        # and that carry no advice; plain or unverified commentary is still cleared.
        empty: dict[str, set[Decimal]] = {k: set() for k in values}
        advice = re.compile(rf"{_ACTION}|建议|考虑|可以|应当|不妨|关注|留意|宜", re.I)
        pieces = re.findall(r"[^。；;！!？?\n]+[。；;！!？?\n]*", result["analysis"]["technical"])
        technical = "".join(
            piece
            for piece in pieces
            if _scan(piece, values) is None
            and _scan(piece, empty, labeled_only=True) is not None
            and not _SHORT_ENTRY.search(piece)
            and not advice.search(piece)
        ).strip()
        result["analysis"] = {"technical": technical, "fundamental": "", "sentiment": ""}
        result["risks"] = [c["text"] for c in claims if c["kind"] in ("risk", "counter_argument")]
    return {
        "rawDecision": result["raw_decision"],
        "rawConfidence": float(result["raw_confidence"]),
        "decision": decision,
        "confidence": float(confidence),
        "directionalAllowed": not blocked and research.quality.directional_conclusion_allowed,
        "gateReasons": reasons,
        "warnings": warnings,
        "summary": result["summary"],
        "analysis": result["analysis"],
        "risks": result["risks"],
        "evidenceClaims": claims,
    }
