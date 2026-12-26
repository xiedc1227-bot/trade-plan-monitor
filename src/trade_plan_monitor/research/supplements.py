"""Local, dated research supplements. No market access or vendor credentials."""

import calendar
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field
from pydantic.alias_generators import to_camel

from trade_plan_monitor.market_data.sessions import SHANGHAI
from trade_plan_monitor.market_index.identity import (
    BOARD_LABELS,
    board_for_label,
    resolve_board_reference,
)


class SupplementError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class _Input(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
        hide_input_in_errors=True,
        str_strip_whitespace=True,
        alias_generator=to_camel,
        serialize_by_alias=True,
    )


def _iso(value: str) -> str:
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        date.fromisoformat(value)
    elif "T" not in value or datetime.fromisoformat(value).utcoffset() is None:
        raise ValueError("use YYYY-MM-DD or an ISO date-time with an explicit offset")
    return value


def _array(value: Any) -> Any:
    return tuple(value) if isinstance(value, list) else value


def _public_source(value: str) -> str:
    """Keep public labels and bare HTTP(S) references safe to persist and display."""
    error = "expected a public source label or a plain HTTP(S) URL"
    if not value.isprintable() or re.match(
        r"(?i)^(?:bearer|basic|authorization|(?:access[-_ ]?)?token|api[-_ ]?key)\s", value
    ):
        raise ValueError(error)
    if "://" not in value:
        if not re.fullmatch(r"[\w.·,，、()（）&+ /-]+", value):
            raise ValueError(error)
        return value
    try:
        parsed = urlsplit(value)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.query
            or parsed.fragment
            or re.search(r"[\\\s@=]", value)
        ):
            raise ValueError(error)
    except ValueError:
        raise ValueError(error) from None
    return value


_Symbol = Annotated[str, Field(pattern=r"^[0-9]{6}\.(SH|SZ)$")]
_Text = Annotated[str, Field(min_length=1, max_length=128)]
_Source = Annotated[_Text, AfterValidator(_public_source)]
_Date = Annotated[str, Field(max_length=40), AfterValidator(_iso)]
_Number = Annotated[str, Field(pattern=r"^-?[0-9]{1,24}(\.[0-9]{1,18})?$")]
_MAX_FINANCIALS = 100


class CompanyIn(_Input):
    name: _Text
    board: _Text
    source: _Source
    as_of: _Date | None = None
    exchange: Literal["SSE", "SZSE"] | None = None


class _Published(_Input):
    source: _Source
    published_on: _Date | None = None
    published_at: _Date | None = None


class FinancialIn(_Published):
    metric: Literal[
        "market_cap",
        "profit_margin",
        "revenue_growth",
        "roe",
        "pe_ratio",
        "pb_ratio",
        "debt_to_equity",
        "current_ratio",
        "free_cash_flow",
    ]
    value: _Number | None = None
    unit: _Text
    period: _Text | None = None
    as_of: _Date | None = None


class NewsIn(_Published):
    symbol: _Symbol
    title: Annotated[str, Field(min_length=1, max_length=300)]
    summary: Annotated[str, Field(min_length=1, max_length=2000)] | None = None
    asset_relevance: Literal["direct", "material", "general", "unverified", "unrelated"] = (
        "unverified"
    )


class SupplementIn(_Input):
    schema_version: Literal["research-supplement-v1"]
    symbol: _Symbol
    company: CompanyIn | None = None
    financials: Annotated[
        tuple[FinancialIn, ...], Field(max_length=_MAX_FINANCIALS), BeforeValidator(_array)
    ] = ()
    news: Annotated[tuple[NewsIn, ...], Field(max_length=100), BeforeValidator(_array)] = ()

    def require_symbol(self, symbol: str) -> None:
        expected_exchange = "SSE" if self.symbol.endswith(".SH") else "SZSE"
        if symbol != self.symbol or (
            self.company and self.company.exchange not in (None, expected_exchange)
        ):
            raise SupplementError("RESEARCH_IDENTITY_CONFLICT")


@dataclass
class AdmittedSupplement:
    identity: dict[str, str]
    company: dict[str, str] = field(default_factory=dict)
    fundamental: dict[str, Any] = field(default_factory=dict)
    financials: list[dict] = field(default_factory=list)
    news: list[dict] = field(default_factory=list)
    news_status: str = "not_configured"
    diagnostics: list[dict[str, str]] = field(default_factory=list)
    conflicting_metrics: set[str] = field(default_factory=set)

    def reject(self, path: str, code: str) -> None:
        self.diagnostics.append({"field": path, "code": code})


_UNITS = {
    "market_cap": "CNY",
    "free_cash_flow": "CNY",
    "revenue_growth": "percent",
    "profit_margin": "percent",
    "roe": "percent",
    "pe_ratio": "multiple",
    "pb_ratio": "multiple",
    "debt_to_equity": "multiple",
    "current_ratio": "multiple",
}


def _available(
    raw: str | None,
    cutoff: datetime,
    path: str,
    result: AdmittedSupplement,
) -> datetime | None:
    """An undated hour becomes admissible only after the whole Shanghai day has elapsed."""
    if not raw:
        result.reject(path, "MISSING_TIMESTAMP")
        return None
    if len(raw) == 10:
        day = date.fromisoformat(raw)
        if day >= cutoff.date():
            result.reject(path, "DEFER_DATE_ONLY" if day == cutoff.date() else "FUTURE_OBSERVATION")
            return None
        return datetime.combine(day + timedelta(days=1), time.min, SHANGHAI)
    stamp = datetime.fromisoformat(raw).astimezone(SHANGHAI)
    if stamp > cutoff:
        result.reject(path, "FUTURE_OBSERVATION")
        return None
    return stamp


def _publication(
    row: _Published,
    path: str,
    cutoff: datetime,
    result: AdmittedSupplement,
) -> datetime | None:
    if row.published_at:
        stamp = _available(row.published_at, cutoff, path + ".publishedAt", result)
        if stamp and row.published_on and row.published_on != stamp.date().isoformat():
            result.reject(path + ".publishedOn", "CONFLICTING_DATES")
            return None
        return stamp
    return _available(row.published_on, cutoff, path + ".publishedOn", result)


def _period_end(period: str | None) -> date | None:
    match = re.fullmatch(r"([1-9][0-9]{3})(?:Q([1-4])(?:_YTD|_TTM)?|FY)", period or "")
    if not match:
        return None
    year, month = int(match[1]), int(match[2] or 4) * 3
    return date(year, month, calendar.monthrange(year, month)[1])


def _financials(
    entries: tuple[FinancialIn, ...], cutoff: datetime, result: AdmittedSupplement
) -> None:
    # Keep each period for audit. Choose one actual observation per core metric.
    groups: dict[tuple, FinancialIn] = {}
    latest: dict[str, tuple[datetime, FinancialIn]] = {}
    ambiguous: dict[str, str] = {}
    conflicts = result.conflicting_metrics
    for i, row in enumerate(entries):
        path = f"financials[{i}]"
        if row.unit != _UNITS[row.metric]:
            result.reject(path + ".unit", "UNIT_MISMATCH")
            continue
        if row.value is None or (row.metric == "market_cap" and Decimal(row.value) <= 0):
            result.reject(path + ".value", "MISSING_OR_INVALID_VALUE")
            continue
        if row.metric in {"market_cap", "pe_ratio", "pb_ratio"}:
            if row.period is not None:
                result.reject(path + ".period", "INVALID_PERIOD")
                continue
            stamp = _available(row.as_of, cutoff, path + ".asOf", result)
            if stamp and (row.published_at or row.published_on):
                release = _publication(row, path, cutoff, result)
                stamp = max(stamp, release) if release else None
            end = None
        else:
            stamp = _publication(row, path, cutoff, result)
            end = _period_end(row.period)
            if stamp and (
                not end or end.isoformat() > (row.published_on or stamp.date().isoformat())
            ):
                result.reject(path + ".period", "INVALID_PERIOD")
                continue
            if stamp and row.as_of:
                observed = _available(row.as_of, cutoff, path + ".asOf", result)
                stamp = max(stamp, observed) if observed else None
        if stamp is None:
            continue
        key = (row.metric, row.period if end else row.as_of)
        if prior := groups.get(key):
            if Decimal(prior.value) != Decimal(row.value):
                conflicts.add(row.metric)
                result.reject(path + ".value", "CONFLICTING_VALUES")
            else:
                result.reject(path, "DUPLICATE")
            continue
        groups[key] = row
        result.financials.append(
            {**row.model_dump(exclude_none=True), "availableAt": stamp.isoformat()}
        )
        if row.metric not in latest or stamp > latest[row.metric][0]:
            latest[row.metric] = (stamp, row)
            ambiguous.pop(row.metric, None)
        elif stamp == latest[row.metric][0]:
            ambiguous[row.metric] = path + ".period"
    result.financials = [r for r in result.financials if r["metric"] not in conflicts]
    for metric, (stamp, row) in latest.items():
        if metric in conflicts:
            continue
        if metric in ambiguous:
            result.reject(ambiguous[metric], "AMBIGUOUS_PERIOD")
            continue
        end = _period_end(row.period)
        result.fundamental[metric] = row.value
        result.fundamental.setdefault("field_metadata", {})[metric] = {
            "source": row.source,
            "unit": row.unit,
            "as_of": stamp.isoformat(),
            "currency": "CNY" if row.unit == "CNY" else None,
            "period_type": row.period,
            "period_end": end.isoformat() if end else None,
        }


def _news(entries: tuple[NewsIn, ...], cutoff: datetime, result: AdmittedSupplement) -> None:
    seen = set()
    for i, item in enumerate(entries):
        path = f"news[{i}]"
        if item.symbol != result.identity["symbol"]:
            result.reject(path + ".symbol", "FOREIGN_SYMBOL")
            continue
        if item.asset_relevance not in {"direct", "material"}:
            result.reject(path + ".assetRelevance", "UNRELATED_NEWS")
            continue
        stamp = _publication(item, path, cutoff, result)
        if not stamp:
            continue
        key = (item.source, item.title, stamp)
        if key in seen:
            result.reject(path, "DUPLICATE")
            continue
        seen.add(key)
        result.news.append(
            {
                "symbol": item.symbol,
                "title": item.title,
                "source": item.source,
                "summary": item.summary,
                "asset_relevance": item.asset_relevance,
                "published_at": stamp.isoformat(),
                "published_on": item.published_on,
            }
        )
    if not result.news:
        result.news_status = "no_matches"
    elif any(item["summary"] for item in result.news):
        result.news_status = "available"
    else:
        result.news_status = "headline_only"


def _checked_board(symbol: str, label: str, *, required: bool = True) -> str | None:
    """Return the canonical board label, fail on contradictions, ``None`` if unknown."""
    try:
        expected = resolve_board_reference(symbol).board
        board = board_for_label(symbol, label)
    except ValueError:
        raise SupplementError("RESEARCH_IDENTITY_CONFLICT") from None
    if board is None and not required:
        return None
    if board != expected:
        raise SupplementError("RESEARCH_IDENTITY_CONFLICT")
    return BOARD_LABELS[expected]


def admit_supplement(
    supplement: SupplementIn | None,
    *,
    symbol: str,
    cutoff: datetime,
    identity: dict[str, str],
) -> AdmittedSupplement:
    if cutoff.utcoffset() is None:
        raise SupplementError("RESEARCH_TIME_INVALID")
    cutoff = cutoff.astimezone(SHANGHAI)
    if not re.fullmatch(r"[0-9]{6}\.(SH|SZ)", symbol):
        raise SupplementError("RESEARCH_IDENTITY_CONFLICT")
    exchange = "SSE" if symbol.endswith(".SH") else "SZSE"
    if (identity.get("symbol") or symbol) != symbol or (
        identity.get("exchange") or exchange
    ) != exchange:
        raise SupplementError("RESEARCH_IDENTITY_CONFLICT")
    info = {"symbol": symbol, "exchange": exchange}
    for key in ("name", "board", "source"):
        if text := identity.get(key):
            if not isinstance(text, str):
                raise SupplementError("RESEARCH_IDENTITY_CONFLICT")
            info[key] = text.strip()
    if "board" in info:
        # A caller-verified identity must already agree with the closed code mapping.
        info["board"] = _checked_board(symbol, info["board"])
    result = AdmittedSupplement(identity=info)
    if supplement is None:
        return result
    supplement.require_symbol(symbol)
    if company := supplement.company:
        board = _checked_board(symbol, company.board, required=False)
        details = {"name": company.name}
        if board is not None:
            details["board"] = board
        details["exchange"] = company.exchange or exchange
        if any(key in info and info[key] != value for key, value in details.items()):
            raise SupplementError("RESEARCH_IDENTITY_CONFLICT")
        if board is None:
            # Unknown labels cannot be checked against the code, so never display them.
            result.reject("company.board", "BOARD_UNVERIFIED")
        stamp = _available(company.as_of, cutoff, "company.asOf", result)
        if stamp:
            info.update(details)
            info.setdefault("source", company.source)
            info["asOf"] = company.as_of
            result.company = {**details, "source": company.source, "as_of": stamp.isoformat()}
    _financials(supplement.financials, cutoff, result)
    if "news" in supplement.model_fields_set:
        _news(supplement.news, cutoff, result)
    return result


def combine_sources(symbol: str, samples: dict[str, SupplementIn]) -> SupplementIn | None:
    """Keep a dated name ahead of current metadata. Empty news and absent news differ."""
    if not samples:
        return None
    combined = {"schemaVersion": "research-supplement-v1", "symbol": symbol}
    financials = []
    for source, item in samples.items():
        item.require_symbol(symbol)
        if item.company and (source == "namechange" or "company" not in combined):
            combined["company"] = item.company
        financials.extend(item.financials)
        if source == "anns_d":
            combined["news"] = item.news
    if len(financials) > _MAX_FINANCIALS:
        # Vendors repeat whole rows. Fold only exact copies; validation still rejects the rest.
        financials = list(dict.fromkeys(financials))
    combined["financials"] = financials
    return SupplementIn.model_validate(combined)
