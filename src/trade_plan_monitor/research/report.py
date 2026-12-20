"""Build and gate a read-only report from the exact M1 snapshot approved for dispatch."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from .adapter import FrozenResearch, build_cn_prompt, restore_research, validate_research_analysis
from .cn_prompt import InputTooLong


class ReportError(ValueError):
    """Do not include model responses, evidence text or credentials in an error."""

    def __init__(self, code: str):
        self.code = code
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
    r"开空|做空|融券卖出|建立空头|卖空|\b(?:go|sell|open)\s+(?:a\s+)?short\b", re.I
)
_QUOTED_LEVEL = re.compile(
    # Consume the ATR period atomically so that a bare "ATR 14" cannot backtrack
    # into an assertion that the actual value of the indicator is 14 yuan.
    r"(?P<label>支撑|前低|压力|阻力|前高|ATR(?:\s*(?:14(?!\d|\.\d)|\(\s*14\s*\)))?+|止损|目标)"
    r"\s*+(?:位|价|线|值)?\s*+(?:约为|位于|设为|在|为|是|至)?\s*+[:：=]?\s*+约?\s*+[¥￥]?\s*+"
    r"(?P<value>[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:e[+-]?\d+)?)",
    re.I,
)


def _unsupported_level(texts: list[str], research: FrozenResearch, allowed: frozenset[str]) -> bool:
    """Match the kind and exact yuan value against authorized M1 facts, never a nearby price."""
    values: dict[str, set[Decimal]] = {"low": set(), "high": set(), "atr": set()}
    try:
        for item in research.snapshot.observations:
            if item.evidence_id not in allowed:
                continue
            if item.metric.startswith("structure.prior_low."):
                values["low"].add(Decimal(str(item.value)))
            elif item.metric.startswith("structure.prior_high."):
                values["high"].add(Decimal(str(item.value)))
            elif item.metric == "indicator.atr.value":
                values["atr"].add(Decimal(str(item.value)))
        for text in texts:
            for match in _QUOTED_LEVEL.finditer(text):
                label = match["label"]
                if label in {"止损", "目标"}:
                    # Stops and targets are never issued by the M1 evidence builder.
                    return True
                if label.upper().startswith("ATR"):
                    kind = "atr"
                else:
                    kind = "low" if label in {"支撑", "前低"} else "high"
                if Decimal(match["value"]) not in values[kind]:
                    return True
    except InvalidOperation:
        return True
    return False


def finalize_report(snapshot: dict, response: dict, evidence_ids: Iterable[str]) -> dict:
    """Limit claims to the intersection of admitted and actually previewed evidence.

    No level, position, order or plan action is accepted from the model. The only price
    levels available to a reader are the dated, deterministic levels on the M1 document.
    """
    research = _read(snapshot)
    if not isinstance(response, dict):
        raise ReportError("RESEARCH_RESPONSE_INVALID")
    allowed = research.evidence_ids.intersection(evidence_ids)
    result = validate_research_analysis(research, response, evidence_ids=allowed)
    contract = result["_llm_contract"]
    warnings = contract["warnings"]
    texts = [
        result["summary"],
        *result["analysis"].values(),
        *result["risks"],
        *(claim["text"] for claim in result["evidence_claims"]),
    ]
    if (
        not contract["valid"]
        or not result["summary"]
        or any(w.startswith("unknown_llm_field:") for w in warnings)
        or any(_SHORT_ENTRY.search(text) for text in texts)
        or _unsupported_level(texts, research, allowed)
    ):
        raise ReportError("RESEARCH_RESPONSE_INVALID")

    supported = "missing_supported_thesis" not in result["gate_reasons"]
    claims = [
        {"kind": c["kind"], "text": c["text"], "evidenceRefs": c["evidence_refs"]}
        for c in result["evidence_claims"]
    ]
    # Don't reintroduce a rejected thesis through unstructured model commentary.
    if not supported:
        result["summary"] = "核心观点缺少有效引用，仅保留可核验的证据。"
        result["analysis"] = {"technical": "", "fundamental": "", "sentiment": ""}
        result["risks"] = [c["text"] for c in claims if c["kind"] in ("risk", "counter_argument")]
    return {
        "rawDecision": result["raw_decision"],
        "rawConfidence": float(result["raw_confidence"]),
        "decision": result["decision"],
        "confidence": float(result["confidence"]),
        "directionalAllowed": supported and research.quality.directional_conclusion_allowed,
        "gateReasons": result["gate_reasons"],
        "warnings": warnings,
        "summary": result["summary"],
        "analysis": result["analysis"],
        "risks": result["risks"],
        "evidenceClaims": claims,
    }
