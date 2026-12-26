"""Select supported M1 price levels locally. The model never originates a level."""

from decimal import ROUND_HALF_UP, Decimal
from hashlib import sha256
from importlib.resources import files

from trade_plan_monitor.research.adapter import restore_research
from trade_plan_monitor.research.ordinary_rules import ordinary_candidates
from trade_plan_monitor.state.research_repository import content_hash

TEMPLATE_VERSION = "cn-daily-plan-v1"
TEMPLATE_TEXT = (
    files(__package__).joinpath("templates", TEMPLATE_VERSION + ".txt").read_text(encoding="utf-8")
)
TEMPLATE_HASH = sha256(TEMPLATE_TEXT.encode("utf-8")).hexdigest()

_PRICE_SUPPORT = ("MA20", "BOLL_MIDDLE", "MA60")
_BANDS = (Decimal("0.5"), Decimal(1), Decimal(2))
_ALIASES = {"BOLL_MIDDLE": "MA20", "BOLL_LOWER": "BOLLINGER", "BOLL_UPPER": "BOLLINGER"}


def _support(level: dict, facts: dict, price: Decimal, close: Decimal, as_of) -> dict | None:
    """Keep a single linked class, never two unrelated indicators or two copies of MA20."""
    low = level["kind"] == "prior_low"
    options = {item["name"]: item for item in level["supportingEvidence"]}
    for name in (*_PRICE_SUPPORT, "BOLL_LOWER" if low else "BOLL_UPPER", "ATR14"):
        option = options.get(name)
        metric = "indicator.atr.value" if name == "ATR14" else "indicator." + name.lower()
        fact = facts.get(metric)
        if (
            not option
            or not fact
            or option["evidenceClass"] != _ALIASES.get(name, name)
            or fact.as_of != as_of
            or fact.source != "daily-ta-v2"
            or fact.evidence_id != option["evidenceId"]
            or fact.value != option["valueYuan"]
        ):
            continue
        value = Decimal(fact.value)
        if value <= 0:
            continue
        if name == "ATR14":
            delta = abs(price - close)
            for band in _BANDS:
                if abs(delta - band * value) <= value / 10:
                    return {
                        **option,
                        "rationale": f"结构价与收盘价相距约 {band} 倍 ATR14，偏差不超过 0.1 倍。",
                    }
        elif (value <= close if low else value >= close) and abs(price - value) <= price / 100:
            return {**option, "rationale": f"结构价与同向 {name} 的偏差不超过结构价的 1%。"}
    return None


def _level(level: dict, snapshot: dict, facts: dict, quote) -> dict | None:
    kind = level["kind"]
    if kind not in ("prior_low", "prior_high") or level["basisId"] != snapshot["basisId"]:
        return None
    date = level["tradeDate"]
    structure = facts.get(f"structure.{kind}.{date}")
    side = kind.removeprefix("prior_")
    windows = [
        r["sessions"]
        for r in snapshot["ranges"]
        if r[side + "LevelId"] == level["levelId"]
        and r[side + "Yuan"] == level["priceYuan"]
        and r["basisId"] == level["basisId"]
        and r["startDate"] <= date <= r["endDate"] < snapshot["tradeDate"]
    ]
    if (
        not structure
        or level["windows"] != windows
        or structure.source != quote.source
        or structure.as_of.date().isoformat() != date
        or date >= snapshot["tradeDate"]
        or level["evidenceRefs"] != [structure.evidence_id]
        or level["priceYuan"] != structure.value
        or not level["windows"]
        or not set(level["windows"]).issubset({20, 60})
    ):
        return None
    raw = Decimal(level["rawPriceFen"])
    price = Decimal(structure.value)
    close = Decimal(quote.value)
    rounded = int(raw.to_integral_value(rounding=ROUND_HALF_UP))
    low = kind == "prior_low"
    if (
        price * 100 != raw
        or rounded <= 0
        or (rounded >= close * 100 if low else rounded <= close * 100)
    ):
        return None
    support = _support(level, facts, price, close, quote.as_of)
    if not support:
        return None
    return {
        "levelId": level["levelId"],
        "basisId": level["basisId"],
        "tradeDate": date,
        "windows": list(level["windows"]),
        "rawPriceFen": level["rawPriceFen"],
        "roundingDeltaFen": format(rounded - raw, "f"),
        "priceFen": rounded,
        "evidenceRefs": [structure.evidence_id, support["evidenceId"]],
        "structure": kind,
        "support": support,
        "rationale": support["rationale"],
        "direction": "LT" if low else "GT",
        "volumeMultiple": None if low else "1.5",
    }


def _volume_available(facts: dict, quote) -> bool:
    prior = [
        fact
        for name, fact in facts.items()
        if name.startswith("structure.prior_volume.")
        and fact.source == quote.source
        and fact.as_of < quote.as_of
    ]
    return (
        len({item.as_of.date() for item in prior}) == 5
        and sum(Decimal(item.value) for item in prior) > 0
    )


def build_candidates(report: dict, snapshot: dict, position: dict) -> list[dict]:
    """Produce a stable subset for confirmation from a verified, immutable report pair."""
    if report["status"] != "SUCCEEDED" or any(
        report[key] != snapshot[key]
        for key in ("snapshotId", "symbol", "tradeDate", "asOf", "seriesHash")
    ):
        raise ValueError("report snapshot mismatch")
    research = restore_research(snapshot)
    quality = research.quality
    excluded = set(quality.invalid_evidence_ids) | set(quality.stale_evidence_ids)
    facts = {
        item.metric: item
        for item in research.snapshot.observations
        if not item.quality_flags
        and item.evidence_id not in excluded
        and item.metric not in quality.conflicting_metrics
    }
    quote = facts.get("quote.price")
    if not quote or quote.source != "Tushare" or quote.as_of.isoformat() != snapshot["asOf"]:
        return []
    volume_available = _volume_available(facts, quote)
    levels = {}
    for level in snapshot["levels"]:
        candidate = _level(level, snapshot, facts, quote)
        if candidate and (candidate["direction"] == "LT" or volume_available):
            levels.setdefault(candidate["priceFen"], candidate)

    # A voluntarily cautious report may still protect an existing holding. A
    # quality downgrade, including unsupported theses, has no sell authority.
    directional = (
        report["directionalAllowed"] is True
        and quality.directional_conclusion_allowed
        and report["decision"] in {"BUY", "SELL", "HOLD"}
        and report["decision"] == report["rawDecision"]
    )
    if directional and "ordinary" in position:
        ordinary = ordinary_candidates(
            [levels[p] for p in sorted(levels)], report["decision"], position
        )
        if ordinary:
            return [_identified(snapshot, item) for item in ordinary]
    can_exit = position["currentQty"] > 0 and directional
    result = []
    for price in sorted(levels):
        item = levels[price]
        exit_all = can_exit and not result and item["direction"] == "LT"
        item["purpose"] = "SEVERE_EXIT" if exit_all else "REMINDER"
        item["quantity"] = position["currentQty"] if exit_all else 0
        result.append(_identified(snapshot, item))
    return result


def _identified(snapshot: dict, item: dict) -> dict:
    digest = content_hash([snapshot["snapshotId"], TEMPLATE_HASH, item])
    return {"candidateId": "c_" + digest[:24], **item}
