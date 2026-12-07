"""Continuity and whole-window price proofs for conflicting Tushare factors."""

from datetime import date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from trade_plan_monitor.market_data.models import DailyBar
from trade_plan_monitor.market_data.qfq_factors import (
    QfqFactorBatch,
    QfqFactorResolutionError,
    resolve_qfq_factors,
)
from trade_plan_monitor.market_data.tushare import (
    TushareErrorCode,
    TushareMarketDataProvider,
    TushareProviderError,
)

SYMBOL = "000833.SZ"
SHANGHAI = ZoneInfo("Asia/Shanghai")
THU = date(2026, 12, 3)
FRI = date(2026, 12, 4)
MON = date(2026, 12, 7)


def _bar(day, prices=(1900, 1902, 1898, 1900)):
    opened, high, low, closed = prices
    return DailyBar(
        symbol=SYMBOL, trade_date=day, open_fen=opened, high_fen=high,
        low_fen=low, close_fen=closed, volume_shares=100, amount_yuan=Decimal(0),
        received_at=datetime.combine(day, time(15, 20), SHANGHAI), is_official=True,
    )


def _resolve(rows, *, dates=(THU, FRI, MON), bars=None):
    bars = bars if bars is not None else tuple(_bar(day) for day in dates)
    cutoff = datetime.combine(dates[-1], time(16), SHANGHAI)
    batch = QfqFactorBatch(SYMBOL, dates[0], dates[-1], cutoff, tuple(rows))
    return resolve_qfq_factors(
        batch=batch, raw_bars=bars, session_dates=dates,
        adjustment_as_of=dates[-1], cutoff=cutoff,
    )


def test_factor_matches_adjacent_sessions_even_when_it_has_fewer_decimal_places():
    result = _resolve(((THU, "2.095"), (FRI, "2.0949"), (FRI, "2.095"), (MON, "2.095")))
    assert result.factors[FRI] == Decimal("2.095")
    assert result.corporate_action_dates == ()
    conflict, = result.evidence["conflicts"]
    assert conflict["date"] == str(FRI)
    assert conflict["candidates"] == ["2.0949", "2.095"]
    assert conflict["adjacent"] == {str(THU): ["2.095"], str(MON): ["2.095"]}
    assert conflict["selected"] == "2.095"
    assert len(result.evidence["comparisons"]) == 3


def test_latest_conflict_uses_previous_session_and_candidate_anchor_affects_all_bars():
    result = _resolve(((THU, "2.095"), (FRI, "2.095"), (MON, "2.0949"), (MON, "2.095")))
    conflict, = result.evidence["conflicts"]
    assert conflict["adjacent"] == {str(FRI): ["2.095"]}
    assert result.factors[MON] == Decimal("2.095")
    assert result.evidence["comparisons"][0]["prices"]["close"] == [1900, 1900]

    with pytest.raises(QfqFactorResolutionError) as caught:
        _resolve(((THU, "2.095"), (FRI, "2.095"), (MON, "2.0949"), (MON, "2.095")),
                 bars=(_bar(THU, (1900, 10600, 1800, 1900)), _bar(FRI), _bar(MON)))
    assert caught.value.code == "DAILY_QFQ_FACTOR_FEN_MISMATCH"
    assert caught.value.evidence["comparisons"][0]["prices"]["high"] == [10600, 10601]


def test_one_high_differing_by_a_fen_blocks_the_entire_series():
    with pytest.raises(QfqFactorResolutionError) as caught:
        _resolve(((THU, "2.095"), (FRI, "2.0949"), (FRI, "2.095"), (MON, "2.095")),
                 bars=(_bar(THU), _bar(FRI, (1900, 10500, 1800, 1900)), _bar(MON)))
    assert caught.value.code == "DAILY_QFQ_FACTOR_FEN_MISMATCH"
    assert caught.value.evidence["first_difference"] == {
        "date": str(FRI), "field": "high", "minimum_fen": 10499, "maximum_fen": 10500,
    }


def test_conflict_on_corporate_action_day_blocks_when_adjacent_factors_disagree():
    with pytest.raises(QfqFactorResolutionError) as caught:
        _resolve(((THU, "2.0789"), (FRI, "2.0789"), (FRI, "2.095"), (MON, "2.095")))
    assert caught.value.code == "DAILY_QFQ_FACTOR_CONTINUITY_UNVERIFIED"
    conflict, = caught.value.evidence["conflicts"]
    assert conflict["adjacent"] == {str(THU): ["2.0789"], str(MON): ["2.095"]}
    assert conflict["selected"] is None


def test_adjacent_conflicts_cannot_act_as_each_others_confirmation():
    with pytest.raises(QfqFactorResolutionError) as caught:
        _resolve(((THU, "2.095"), (FRI, "2.0949"), (FRI, "2.095"),
                  (MON, "2.0949"), (MON, "2.095")))
    assert caught.value.code == "DAILY_QFQ_FACTOR_CONTINUITY_UNVERIFIED"
    assert [item["selected"] for item in caught.value.evidence["conflicts"]] == [None, None]


@pytest.mark.parametrize("missing", [FRI, MON])
def test_missing_daily_or_anchor_factor_blocks_with_auditable_date(missing):
    rows = tuple((day, "2.095") for day in (THU, FRI, MON) if day != missing)
    rows += ((THU, "2.0950"),)
    with pytest.raises(QfqFactorResolutionError) as caught:
        _resolve(rows)
    assert caught.value.code == "PRICE_BASIS_UNVERIFIED"
    assert caught.value.evidence["missing_dates"] == [str(missing)]
    assert caught.value.evidence["source_duplicate_rows"] == {str(THU): ["2.095", "2.0950"]}


def test_unique_factor_jump_is_preserved_as_a_corporate_action():
    result = _resolve(((THU, "2.0789"), (FRI, "2.095"), (MON, "2.095")))
    assert result.corporate_action_dates == (FRI,)
    assert result.factors == {THU: Decimal("2.0789"), FRI: Decimal("2.095"),
                              MON: Decimal("2.095")}
    assert result.evidence["corporate_action_dates"] == [str(FRI)]
    assert result.evidence["corporate_action_boundaries"] == [
        {"previous_date": str(THU), "previous_factor": "2.0789", "date": str(FRI),
         "factor": "2.095"},
    ]


def test_corporate_action_on_first_bar_uses_available_prior_session_factor():
    result = _resolve(((THU, "2.0789"), (FRI, "2.095"), (MON, "2.095")),
                      bars=(_bar(FRI), _bar(MON)))
    assert result.corporate_action_dates == (FRI,)
    assert THU not in result.factors


def test_missing_factor_on_session_without_a_bar_blocks_an_adjacent_conflict():
    rows = ((THU, "2.095"), (MON, "2.095"), (MON, "2.0949"))
    with pytest.raises(QfqFactorResolutionError) as caught:
        _resolve(rows, bars=(_bar(THU), _bar(MON)))
    assert caught.value.code == "DAILY_QFQ_FACTOR_CONTINUITY_UNVERIFIED"
    conflict, = caught.value.evidence["conflicts"]
    assert conflict["adjacent"] == {str(FRI): []}


def test_missing_factor_on_session_without_a_bar_and_no_adjacent_conflict_is_allowed():
    result = _resolve(((THU, "2.095"), (MON, "2.095")), bars=(_bar(THU), _bar(MON)))
    assert result.factors == {THU: Decimal("2.095"), MON: Decimal("2.095")}


# December 7 deployment-window projection: actual conflict dates, adjacent SZSE
# sessions and Tushare nominal OHLC. Unaffected bars need no alternative proof
# when the current anchor is unambiguous.
DECEMBER_CONFLICTS = (
    ("20250328", "20250331", "20250401", "2.0581", "2.058", (1190, 1202, 1142, 1172)),
    ("20250429", "20250430", "20250506", "2.0581", "2.058", (1172, 1194, 1169, 1189)),
    ("20250828", "20250829", "20250901", "2.0789", "2.0788", (1245, 1319, 1245, 1304)),
    ("20250929", "20250930", "20251009", "2.0789", "2.0788", (1352, 1406, 1351, 1387)),
    ("20251230", "20251231", "20260105", "2.0789", "2.0788", (1870, 1975, 1840, 1946)),
    ("20260330", "20260331", "20260401", "2.0789", "2.0788", (2678, 2753, 2565, 2580)),
    ("20260428", "20260429", "20260430", "2.0789", "2.0788", (2800, 2949, 2770, 2884)),
    ("20260626", "20260629", "20260630", "2.095", "2.0949", (2400, 2418, 2285, 2346)),
    ("20260929", "20260930", "20261008", "2.095", "2.0949", (1853, 1900, 1843, 1876)),
)


def test_all_nine_december_conflict_dates_resolve_regardless_of_candidate_row_order():
    date_prices = {MON: (1900, 1902, 1898, 1900)}
    rows = [(MON, "2.095")]
    expected = {}
    for pre, current, post, match, alternate, prices in DECEMBER_CONFLICTS:
        before, day, after = tuple(date.fromisoformat(value) for value in (pre, current, post))
        date_prices |= {before: (1900, 1902, 1898, 1900), day: prices,
                        after: (1900, 1902, 1898, 1900)}
        rows.extend(((before, match), (day, alternate), (day, match), (after, match)))
        expected[str(day)] = match
    dates = tuple(sorted(date_prices))
    bars = tuple(_bar(day, date_prices[day]) for day in dates)
    result = _resolve(rows, dates=dates, bars=bars)
    assert {item["date"]: item["selected"] for item in result.evidence["conflicts"]} == expected
    assert result.evidence["first_difference"] is None
    assert result == _resolve(reversed(rows), dates=dates, bars=bars)


def test_candidate_provider_preserves_conflicts_without_relaxing_legacy_parser():
    class Client:
        def adj_factor(self, **_):
            return pd.DataFrame([
                {"ts_code": SYMBOL, "trade_date": "20261203", "adj_factor": "2.095"},
                {"ts_code": SYMBOL, "trade_date": "20261204", "adj_factor": "2.0949"},
                {"ts_code": SYMBOL, "trade_date": "20261204", "adj_factor": "2.0950"},
                {"ts_code": SYMBOL, "trade_date": "20261207", "adj_factor": "2.095"},
            ])

    observed = datetime.combine(MON, time(16), SHANGHAI)
    provider = TushareMarketDataProvider(Client(), now=lambda: observed, is_open_on=lambda _: True)
    candidates = provider.daily_adjustment_factor_candidates(SYMBOL, THU, MON)
    assert candidates.received_at == observed
    assert candidates.rows[1:3] == ((FRI, "2.0949"), (FRI, "2.0950"))
    with pytest.raises(TushareProviderError) as caught:
        provider.daily_adjustment_factors(SYMBOL, THU, MON)
    assert caught.value.code is TushareErrorCode.INVALID_RESPONSE
