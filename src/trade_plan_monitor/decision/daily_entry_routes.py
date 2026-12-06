"""Confirm an explicitly dated A1 route from completed, certified daily bars."""

from bisect import bisect_left


def _evidence(series, outcome, reason, bars=(), operands=()):
    sessions = (() if not bars else tuple(
        day for day in series.session_dates if bars[0].trade_date <= day <= bars[-1].trade_date
    ))
    return {
        "outcome": outcome,
        "reason": reason,
        "basis_id": None if series is None else series.basis_id,
        "bar_ids": tuple(bar.bar_id for bar in bars),
        "session_dates": sessions,
        "operands": tuple(str(value) for value in operands),
    }


def evaluate_daily_entry_route(condition, series):
    """Return evidence fields for a route, including proof of a verified negative."""
    if series is None:
        return _evidence(None, "MISSING_INPUT", "PRICE_BASIS_UNVERIFIED")
    bars = series.bars
    if bars[-1].trade_date < condition.start_date:
        return _evidence(series, "UNSATISFIED", "DAILY_ROUTE_NOT_STARTED", bars[-1:])
    by_date = {bar.trade_date: bar for bar in bars}
    dates = tuple(by_date)
    start = bisect_left(dates, condition.start_date)
    if dates[0] > condition.start_date and (
        not series.session_dates or series.session_dates[0] > condition.start_date
        or any(day not in series.suspended_dates for day in series.session_dates
               if condition.start_date <= day < dates[0])
    ):
        return _evidence(series, "MISSING_INPUT", "DAILY_ROUTE_HISTORY_REQUIRED")
    if condition.type == "DAILY_PULLBACK_ROUTE":
        return _pullback(condition, series, by_date, start)
    if condition.type == "DAILY_BREAKOUT_RETEST_ROUTE":
        return _breakout_retest(condition, series, by_date, start)
    raise TypeError("unsupported daily entry route")


def _prior_days(series, day, count):
    index = bisect_left(series.session_dates, day)
    return series.session_dates[max(0, index - count):index]


def _pullback(condition, series, by_date, start):
    bars = series.bars
    latest = bars[-1]
    history = bars[start:]
    floor = condition.close_floor_fen
    breached = next((bar for bar in history if bar.close < floor), None)
    if breached is not None:
        return _evidence(series, "UNSATISFIED", "DAILY_PULLBACK_CLOSE_INVALIDATED",
                         (breached,), (breached.close, floor))
    if latest.low > condition.entry_low_max_fen:
        return _evidence(series, "UNSATISFIED", "DAILY_PULLBACK_NOT_TOUCHED",
                         (latest,), (latest.low, condition.entry_low_max_fen))
    baseline = by_date.get(condition.volume_reference_date)
    if baseline is None:
        return _evidence(series, "MISSING_INPUT", "DAILY_VOLUME_DATE_REQUIRED", (latest,))
    baseline_index = bisect_left(tuple(by_date), condition.volume_reference_date)
    proof = bars[min(baseline_index, max(0, start - 1)):]
    if baseline.volume_shares == 0:
        return _evidence(series, "MISSING_INPUT", "ZERO_VOLUME_BASELINE", proof)
    max_volume = baseline.volume_shares * condition.max_volume_ratio
    if latest.volume_shares > max_volume:
        return _evidence(series, "UNSATISFIED", "DAILY_PULLBACK_NOT_CONTRACTED",
                         proof, (latest.volume_shares, baseline.volume_shares, max_volume))
    amplitude = latest.high - latest.low
    long_lower_wick = amplitude > 0 and (
        min(latest.open, latest.close) - latest.low >= amplitude * condition.min_lower_wick_ratio
    )
    previous_day, = _prior_days(series, latest.trade_date, 1) or (None,)
    previous = by_date.get(previous_day)
    if latest.low < floor:
        reason = "DAILY_PULLBACK_RECLAIMED"
    elif long_lower_wick:
        reason = "DAILY_PULLBACK_LOWER_WICK"
    elif latest.close > latest.open and previous is None:
        return _evidence(series, "MISSING_INPUT", "DAILY_PREVIOUS_CLOSE_REQUIRED", proof)
    elif previous is not None and latest.close > max(latest.open, previous.close):
        reason = "DAILY_PULLBACK_BULLISH"
    else:
        return _evidence(series, "UNSATISFIED", "DAILY_PULLBACK_NOT_CONFIRMED", proof,
                         (latest.open, latest.close))
    return _evidence(series, "SATISFIED", reason, proof,
                     (latest.low, latest.close, floor, latest.volume_shares,
                      baseline.volume_shares, max_volume))


def _breakout_retest(condition, series, by_date, start):
    bars = series.bars
    window = condition.breakout_volume_window
    proof = bars[max(0, start - window):]
    for index in range(start, len(bars)):
        bar = bars[index]
        if bar.close <= condition.breakout_close_fen:
            continue
        prior = _prior_days(series, bar.trade_date, window)
        if len(prior) < window or any(day not in by_date for day in prior):
            return _evidence(series, "MISSING_INPUT", "DAILY_BREAKOUT_VOLUME_HISTORY_REQUIRED",
                             proof)
        volume_total = sum(by_date[day].volume_shares for day in prior)
        if volume_total == 0:
            return _evidence(series, "MISSING_INPUT", "ZERO_VOLUME_BASELINE", proof)
        if bar.volume_shares * window >= condition.min_breakout_volume_ratio * volume_total:
            return _retest_after_breakout(condition, series, by_date, index, proof)
    return _evidence(series, "UNSATISFIED", "DAILY_BREAKOUT_NOT_CONFIRMED", proof,
                     (bars[-1].close, condition.breakout_close_fen))


def _retest_after_breakout(condition, series, by_date, start, proof):
    bars = series.bars
    breakout = bars[start]
    current = bars[-1]
    sessions = tuple(day for day in series.session_dates
                     if breakout.trade_date < day <= current.trade_date)
    valid_days = set(sessions[:condition.retest_sessions])
    max_volume = breakout.volume_shares * condition.max_retest_volume_ratio
    retest = None
    for bar in bars[start + 1:]:
        if bar.trade_date not in valid_days:
            break
        if bar.close < condition.retest_close_floor_fen:
            return _evidence(series, "UNSATISFIED", "DAILY_BREAKOUT_CLOSE_INVALIDATED",
                             proof, (bar.close, condition.retest_close_floor_fen))
        if (retest is not None and bar.trade_date == current.trade_date
                and bar.close >= condition.confirmation_close_floor_fen):
            prior_day, = _prior_days(series, bar.trade_date, 1)
            previous = by_date.get(prior_day)
            if previous is None:
                return _evidence(series, "MISSING_INPUT", "DAILY_PREVIOUS_HIGH_REQUIRED", proof)
            if bar.close > previous.high:
                return _evidence(series, "SATISFIED", "DAILY_BREAKOUT_RETEST_CONFIRMED", proof,
                                 (breakout.volume_shares, retest.volume_shares, max_volume,
                                  bar.close, previous.high))
        if (retest is None and bar.low <= condition.retest_low_max_fen
                and bar.volume_shares <= max_volume):
            retest = bar
    if len(sessions) >= condition.retest_sessions:
        reason = "DAILY_BREAKOUT_WINDOW_EXPIRED"
    else:
        reason = ("DAILY_BREAKOUT_RETEST_REQUIRED" if retest is None
                  else "DAILY_BREAKOUT_STRENGTHENING_REQUIRED")
    return _evidence(series, "UNSATISFIED", reason, proof)
