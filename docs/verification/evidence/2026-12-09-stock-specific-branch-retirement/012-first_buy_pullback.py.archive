"""Replayable first-buy technical predicates over completed, dated evidence."""

from datetime import datetime, time, timedelta
from fractions import Fraction

from trade_plan_monitor.decision.first_buy_stock_volume import (
    VOLUME_SESSIONS,
    StockVolumeUnavailable,
    is_declining_with_volume,
    same_slot_volume_ratio,
)
from trade_plan_monitor.domain.daily_hash import daily_hash
from trade_plan_monitor.market_data.sessions import expected_minute_ends

EMA_OBSERVATIONS = 60
MINUTE_WARMUP = VOLUME_SESSIONS * 48
_FIVE_MINUTES = timedelta(minutes=5)
_CONFIRMATION_BARS = 3
_EXECUTION_BARS = 2


class _Unavailable(ValueError):
    pass


def _ends(day):
    return expected_minute_ends(day, is_open=True)[4::5]


def first_buy_execution_end(target):
    ends = _ends(target.date())
    if target not in ends:
        return None
    return ends[min(ends.index(target) + _EXECUTION_BARS, len(ends) - 1)]


def _after_activation(end, effective_from):
    return end - _FIVE_MINUTES >= effective_from


def _entered(zone, bar, previous):
    return (previous.close_fen if previous is not None else bar.open_fen) > zone.high_fen and zone.contains(bar.close_fen)


def _episode(condition, day_ends, minute, end):
    current = day_ends.index(end)
    start = max(0, current - _CONFIRMATION_BARS + 1)
    for index in range(current, start - 1, -1):
        if not _after_activation(day_ends[index], condition.effective_from):
            continue
        point = minute(day_ends[index])
        previous = minute(day_ends[index - 1]) if index else None
        if _entered(condition.zone, point, previous):
            return tuple(minute(value) for value in day_ends[index:current + 1]), previous
    return (), None


def _shape(bar, previous, ratio):
    span = bar.high_fen - bar.low_fen
    wick = min(bar.open_fen, bar.close_fen) - bar.low_fen
    if previous is not None and bar.close_fen > bar.open_fen and bar.close_fen >= previous.close_fen:
        return True
    return Fraction(wick, span) >= Fraction(ratio) if span else None


def _a_shape(episode, previous, condition):
    lows = [i for i in range(1, len(episode)) if episode[i].low_fen < episode[i - 1].low_fen]
    first = lows[-1] if lows else 0
    candidates = []
    for index in range(first, len(episode)):
        bar = episode[index]
        candidates.append(_shape(bar, episode[index - 1] if index else previous,
                                 condition.lower_wick_ratio))
        if bar.low_fen < condition.reclaim_fen and any(
            p.close_fen >= condition.reclaim_fen for p in episode[index:index + 2]
        ):
            return True
    return True if True in candidates else None if None in candidates else False


def _ema10(history):
    ema = sum(Fraction(bar.close) for bar in history[:10]) / 10
    for bar in history[10:]:
        ema = (ema * 9 + Fraction(bar.close) * 2) / 11
    return ema


def _a_confirmation(condition, episode, previous, minute_ratio, daily_history):
    last = episode[-1]
    prior = previous
    for bar in episode:
        if is_declining_with_volume(
            bar.close_fen, None if prior is None else prior.close_fen,
            lambda bar=bar: minute_ratio(bar), condition.a_decline_volume_gt,
        ):
            return "A_DECLINING_WITH_VOLUME"
        prior = bar
    if len(episode) < 2 or last.low_fen < episode[-2].low_fen:
        return "A_LOW_NOT_STABILIZED"
    shape = _a_shape(episode, previous, condition)
    if shape is None:
        raise _Unavailable("ZERO_CANDLE_RANGE")
    if not shape:
        return "A_STABILIZATION_NOT_CONFIRMED"
    if minute_ratio(last) >= condition.a_volume_lt:
        return "A_CONTRACTION_NOT_CONFIRMED"
    ema = _ema10(daily_history(EMA_OBSERVATIONS))
    if abs(last.low_fen - ema) > condition.ema_tolerance_fen or last.close_fen < ema:
        return "A_EMA10_SUPPORT_NOT_CONFIRMED"
    return None


def _breakout(condition, sessions, current, daily, minute):
    effective = condition.effective_from
    candidates = [index for index, day in enumerate(sessions[:current])
                  if datetime.combine(day, time(15), effective.tzinfo) >= effective]
    if condition.board_gate is not None:
        candidates = [index for index in candidates if sessions[index] == effective.date()]
    for index in candidates:
        day = sessions[index]
        point = daily(day)
        if point.close <= condition.breakout_fen:
            continue
        prior = sessions[max(0, index - VOLUME_SESSIONS):index]
        if len(prior) != VOLUME_SESSIONS:
            raise _Unavailable("BREAKOUT_DAILY_HISTORY_REQUIRED")
        total = sum(daily(d).volume_shares for d in prior)
        if not total:
            raise _Unavailable("ZERO_VOLUME_BASELINE")
        if Fraction(point.volume_shares * VOLUME_SESSIONS, total) < condition.breakout_volume_gte:
            continue
        # A later print cannot extend a previously sealed breakout's window.
        if current - index > 3:
            return None, "B_BREAKOUT_WINDOW_EXPIRED"
        for scanned_day in sessions[candidates[0]:index + 1]:
            previous = None
            ends = _ends(scanned_day)
            if condition.board_gate is not None:
                ends = ends[:-1]  # The A episode cannot start at the exclusive 15:00 cutoff.
            for position, end in enumerate(ends):
                if not _after_activation(end, condition.effective_from):
                    continue
                if previous is None and position:
                    previous = minute(ends[position - 1])
                bar = minute(end)
                if _entered(condition.a_entry_zone, bar, previous):
                    return None, "B_BLOCKED_BY_A_ENTRY"
                previous = bar
        return point, None
    return None, "B_PRIOR_BREAKOUT_NOT_CONFIRMED"


def _board_gate(condition, episode, sessions, day_ends, market, cutoff):
    if len(sessions) < 2:
        raise _Unavailable("BK0968_UNVERIFIED")
    visible = {}
    for bar in market:
        known = bar.known_at
        if bar.index_code == condition.board_gate.index_code and known is not None and known <= cutoff:
            visible.setdefault((bar.interval, bar.bar_end), []).append(bar)
    used = {}

    def point(interval, end):
        rows = visible.get((interval, end), ())
        if len(rows) != 1 or (interval == "FIVE_MINUTE" and (
                rows[0].volume is None or rows[0].volume_unit is None)):
            raise _Unavailable("BK0968_UNVERIFIED")
        used[(interval, end)] = rows[0]
        return rows[0]

    prior = point("OFFICIAL_DAILY", _ends(sessions[-2])[-1])

    def minute(end):
        bar = point("FIVE_MINUTE", end)
        if bar.source != prior.source:
            raise _Unavailable("BK0968_UNVERIFIED")
        return bar

    limit = Fraction(condition.board_gate.return_limit)
    target = episode[-1].bar_end
    unit = minute(target).volume_unit
    if condition.route == "A":
        baseline = sessions[:-1][-VOLUME_SESSIONS:]
        if len(baseline) != VOLUME_SESSIONS:
            raise _Unavailable("BK0968_UNVERIFIED")
        observed = tuple(bar.bar_end for bar in episode)
        count = day_ends.index(target) + 1
        previous = [tuple(minute(end) for end in _ends(day)[:count]) for day in baseline]
        today = [minute(end) for end in day_ends[:count]]
        if any(bar.volume_unit != unit for day in (*previous, today) for bar in day):
            raise _Unavailable("BK0968_UNVERIFIED")
        selloff = False
        for end in observed:
            size = day_ends.index(end) + 1
            total = sum((Fraction(bar.volume) for day in previous for bar in day[:size]))
            if not total:
                raise _Unavailable("BK0968_UNVERIFIED")
            ratio = sum(Fraction(bar.volume) for bar in today[:size]) * VOLUME_SESSIONS / total
            change = Fraction(minute(end).close_points) / Fraction(prior.close_points) - 1
            if change <= limit and ratio >= Fraction(condition.board_gate.selloff_volume_gte):
                selloff = True
        reason = "BK0968_A_VOLUME_SELLOFF" if selloff else None
    else:
        index = day_ends.index(target)
        if not index:
            raise _Unavailable("BK0968_UNVERIFIED")
        now, previous = minute(target), minute(day_ends[index - 1])
        if previous.volume_unit != unit:
            raise _Unavailable("BK0968_UNVERIFIED")
        change = Fraction(now.close_points) / Fraction(prior.close_points) - 1
        weak = change < limit or now.close_points < previous.close_points
        reason = "BK0968_B_WEAK" if weak else None
    identities = tuple(daily_hash("first-buy-board-bar-v1", bar.model_dump(mode="json"))
                       for bar in used.values())
    return reason, identities, max(bar.known_at for bar in used.values())


def evaluate_first_buy_pullback(condition, series, *, bars, target, trading_calendar,
                                first_buy_board_bars=(), evaluated_at=None):
    def evidence(outcome, reason=None, **fields):
        return dict(outcome=outcome, reason=reason, condition=condition, **fields)

    if target is None:
        return evidence("MISSING_INPUT", "COMPLETE_5M_BAR_WINDOW")
    gate = condition.board_gate
    cutoff = target if evaluated_at is None else evaluated_at
    if gate is not None:
        permitted = (condition.effective_from.date(),) if condition.route == "A" else gate.retest_dates
        if (target.date() not in permitted or cutoff >= gate.expires_at
                or cutoff.date() != target.date()):
            return evidence("UNSATISFIED", "FIRST_BUY_OUTSIDE_REVIEWED_WINDOW")
    if cutoff < target:
        return evidence("MISSING_INPUT", "COMPLETE_5M_BAR_WINDOW")
    if not bars:
        return evidence("MISSING_INPUT", "COMPLETE_5M_BAR_WINDOW")
    if not _after_activation(target, condition.effective_from):
        return evidence("UNSATISFIED", "FIRST_BUY_NOT_EFFECTIVE")
    if (
        series is None
        or series.adjustment_as_of > target.date()
        or any(bar.symbol != series.symbol for bar in bars)
    ):
        return evidence("MISSING_INPUT", "PRICE_BASIS_UNVERIFIED")
    exchange = {"SZ": "SZSE", "SH": "SSE", "BJ": "BSE"}.get(series.symbol[-2:])
    open_days = sorted((row for row in trading_calendar if row.exchange == exchange and row.is_open
                        and row.cal_date <= target.date()), key=lambda row: row.cal_date)
    sessions = tuple(row.cal_date for row in open_days)
    calendar_gap = any(right.previous_trade_date != left.cal_date
                       for left, right in zip(open_days, open_days[1:], strict=False))
    if (not sessions or sessions[-1] != target.date() or condition.effective_from.date() not in sessions
            or calendar_gap):
        return evidence("MISSING_INPUT", "FIRST_BUY_CALENDAR_HISTORY_REQUIRED")
    overlap_start = max(sessions[0], series.session_dates[0])
    overlap_end = min(sessions[-1], series.session_dates[-1])
    exchange_history = tuple(day for day in sessions if overlap_start <= day <= overlap_end)
    series_history = tuple(
        day for day in series.session_dates if overlap_start <= day <= overlap_end
    )
    if exchange_history != series_history:
        return evidence("MISSING_INPUT", "FIRST_BUY_CALENDAR_HISTORY_REQUIRED")
    if gate is not None and condition.route == "B" and tuple(
            day for day in sessions if day > condition.effective_from.date()
    ) != tuple(day for day in gate.retest_dates if day <= target.date()):
        return evidence("MISSING_INPUT", "FIRST_BUY_RETEST_CALENDAR_UNVERIFIED")
    day_ends = _ends(target.date())
    if target not in day_ends:
        return evidence("MISSING_INPUT", "COMPLETE_5M_BAR_WINDOW")
    by_end = {bar.bar_end: bar for bar in bars if bar.bar_end <= target}
    if len(by_end) != sum(bar.bar_end <= target for bar in bars):
        return evidence("MISSING_INPUT", "AMBIGUOUS_5M_BAR_WINDOW")
    daily_by_date = {bar.trade_date: bar for bar in series.bars
                     if bar.trade_date < target.date() and bar.received_at <= target}
    used_minutes, used_daily = {}, {}

    def minute(end):
        if end not in by_end:
            raise _Unavailable("FIRST_BUY_MINUTE_HISTORY_REQUIRED")
        used_minutes[end] = by_end[end]
        return by_end[end]

    def daily(day):
        if day not in daily_by_date:
            raise _Unavailable("FIRST_BUY_DAILY_HISTORY_REQUIRED")
        used_daily[day] = daily_by_date[day]
        return daily_by_date[day]

    def daily_history(count):
        days = sessions[:-1][-count:]
        if len(days) != count:
            raise _Unavailable("FIRST_BUY_DAILY_HISTORY_REQUIRED")
        return tuple(daily(day) for day in days)

    def minute_ratio(bar):
        return same_slot_volume_ratio(
            bar.bar_end, bar.volume_shares, sessions[:-1], lambda end: minute(end).volume_shares,
        )

    breakout = None
    board_ids, board_known_at = (), None
    try:
        if condition.route == "B":
            breakout, reason = _breakout(condition, sessions, len(sessions) - 1, daily, minute)
            if reason:
                return evidence("UNSATISFIED", reason)
        episode, previous = _episode(condition, day_ends, minute, target)
        if not episode or not condition.zone.contains(episode[-1].close_fen):
            return evidence("UNSATISFIED", "FIRST_BUY_ENTRY_OR_CONFIRMATION_WINDOW")
        if condition.route == "A":
            reason = _a_confirmation(condition, episode, previous, minute_ratio, daily_history)
        else:
            retest_start = episode[0].bar_end - _FIVE_MINUTES
            # Breakout proof includes the official close and its five volume baseline bars.
            if gate is not None and any(
                bar.received_at > retest_start for bar in used_daily.values()
            ):
                return evidence("MISSING_INPUT", "FIRST_BUY_BREAKOUT_NOT_YET_KNOWN_AT_RETEST")
            if any(bar.low_fen < condition.zone.low_fen for bar in episode):
                return evidence("UNSATISFIED", "B_RETEST_BROKEN")
            shape = _shape(episode[-1], episode[-2] if len(episode) > 1 else previous,
                           condition.lower_wick_ratio)
            if shape is None:
                raise _Unavailable("ZERO_CANDLE_RANGE")
            reason = (None if shape and minute_ratio(episode[-1]) <= condition.b_retest_volume_lte
                      else "B_STABILIZATION_OR_CONTRACTION_NOT_CONFIRMED")
        if reason is None and gate is not None:
            reason, board_ids, board_known_at = _board_gate(
                condition, episode, sessions, day_ends, first_buy_board_bars, cutoff,
            )
    except (_Unavailable, StockVolumeUnavailable) as error:
        return evidence("MISSING_INPUT", str(error))
    if reason:
        return evidence("UNSATISFIED", reason, bar_ids=board_ids, board_known_at=board_known_at)
    expires_at = first_buy_execution_end(target)
    if gate is not None:
        expires_at = min(expires_at, gate.expires_at)
    if expires_at <= (cutoff if gate is not None else target):
        return evidence("UNSATISFIED", "FIRST_BUY_EXECUTION_WINDOW_CLOSED")
    return evidence("SATISFIED", basis_id=series.basis_id, execution_expires_at=expires_at,
                    board_known_at=board_known_at,
                    bar_ids=(*[day.isoformat() for day in sorted(used_minutes)],
                             *[bar.bar_id for _, bar in sorted(used_daily.items())], *board_ids),
                    session_dates=() if breakout is None else (breakout.trade_date,))
