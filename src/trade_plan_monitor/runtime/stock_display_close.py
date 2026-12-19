"""Optional, owner-local raw closes for display, isolated from daily evaluation."""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import select

from trade_plan_monitor.domain.plan_hash import plan_sha256
from trade_plan_monitor.market_data.models import DailyBar
from trade_plan_monitor.market_data.tushare import TushareErrorCode, TushareProviderError
from trade_plan_monitor.runtime.clock import SHANGHAI
from trade_plan_monitor.runtime.request_control import (
    DEFAULT_SHARED_RATE_LIMIT_COOLDOWN,
    LIVE_TUSHARE_TIMEOUT_SECONDS,
    RequestNotStartedError,
    RequestPriority,
    TushareOperation,
)
from trade_plan_monitor.runtime.scheduler import DEFAULT_OFFICIAL_CLOSE_ATTEMPTS
from trade_plan_monitor.state.models import ActivePlan

if TYPE_CHECKING:
    from trade_plan_monitor.runtime.production import ProductionMonitorPipeline

_LOGGER = logging.getLogger(__name__)
_RETRY = timedelta(minutes=5)
_BEFORE = DEFAULT_SHARED_RATE_LIMIT_COOLDOWN + timedelta(seconds=LIVE_TUSHARE_TIMEOUT_SECONDS)
_AFTER = timedelta(minutes=2)
_DENIED = object()


def latest_close_day(references, exchange: str, now: datetime) -> date | None:
    """Require an explicit calendar row and a matching prior session before close."""
    return _close_session(references, exchange, now)[0]


def _close_session(references, exchange: str, now: datetime) -> tuple[date | None, bool]:
    today = now.date()
    days = references.list_trading_days(exchange, today - timedelta(days=32), today)
    if not days or days[-1].cal_date != today or days[-1].exchange != exchange:
        return None, False
    current = days[-1]
    if current.is_open and today.weekday() >= 5:
        return None, False
    if current.is_open and now.time() >= time(15):
        return today, True
    previous = next((day for day in reversed(days[:-1]) if day.is_open), None)
    if (
        previous is not None
        and previous.exchange == exchange
        and previous.cal_date == current.previous_trade_date
        and previous.cal_date.weekday() < 5
    ):
        return previous.cal_date, current.is_open
    return None, False


def _quiet_window(now: datetime, market_open: bool) -> bool:
    """Leave even a transport timeout and shared cooldown clear of market deadlines."""
    if not market_open or now + _BEFORE < datetime.combine(now.date(), time(9, 30), SHANGHAI):
        return True
    if now.time() < DEFAULT_OFFICIAL_CLOSE_ATTEMPTS[0]:
        return False
    return all(
        not -_BEFORE <= now - datetime.combine(now.date(), at, SHANGHAI) <= _AFTER
        for at in DEFAULT_OFFICIAL_CLOSE_ATTEMPTS
    )


@dataclass(frozen=True, slots=True)
class _Owner:
    identity: tuple
    # Prevent ID recycling without comparing, hashing or logging SDK objects.
    sources: tuple = field(compare=False, repr=False)


@dataclass(frozen=True, slots=True)
class _Target:
    symbol: str
    version_id: str
    plan_hash: str
    revision: int
    day: date
    owner: _Owner
    observed_day: date = field(compare=False)
    market_open: bool = field(compare=False)

    def accepts(self, bar: DailyBar, now: datetime) -> bool:
        return (
            now.date() == self.observed_day
            and (not self.market_open or now.time() < time(15) or self.day == now.date())
            and type(bar) is DailyBar
            and bar.symbol == self.symbol
            and bar.is_official
            and bar.trade_date == self.day
            and datetime.combine(self.day, time(15), SHANGHAI) <= bar.received_at <= now
        )


class StockDisplayCloses:
    """One bounded request per maintenance tick. Only an exact owner may publish."""

    def __init__(self, pipeline: ProductionMonitorPipeline, eligible: Callable):
        self._pipeline = pipeline
        self._eligible = eligible
        self._bars: dict[str, tuple[_Target, DailyBar]] = {}
        self._attempts: dict[str, tuple[_Target, int, datetime]] = {}
        self._completed = None
        self._revisit: datetime | None = None
        self._denied = False
        self._stopped = False
        self._task: asyncio.Task | None = None

    def _owner(self) -> _Owner:
        p = self._pipeline
        client = p.provider._client
        sources = (
            p.provider,
            client,
            getattr(client, "_client", client),
            p._recovery_authority_revoked,
        )
        return _Owner(
            (
                p._runtime_generation,
                p._recovery_configuration_revision,
                p._recovery_authority_epoch(),
                getattr(p._stock_semantics, "semantic_revision", None),
                p.provider._source_time_label,
                *(id(source) for source in sources),
            ),
            sources,
        )

    def _source_current(self) -> bool:
        """Read stock authority without causing a semantic revocation or permission probe."""
        p = self._pipeline
        if (
            self._stopped
            or p._recovery_authority_revoked.is_set()
            or not p._configuration_current()
            or not p._generation_current()
            or p._admission_revoked()
        ):
            return False
        if p._semantic_bindings is not None:
            return p._stock_semantics is not None and p._load_semantic_binding("STOCK") is not None
        return p._stock_certification_current()

    def get(self, active, plan_hash: str, now: datetime) -> DailyBar | None:
        """Snapshot only. The reader also verifies the day in its calendar transaction."""
        item = self._bars.get(active.symbol)
        if (
            item is None
            or self._stopped
            or self._denied
            or self._pipeline._recovery_authority_revoked.is_set()
        ):
            return None
        key, bar = item
        controller = self._pipeline._controller
        if (
            key.version_id == active.plan_version_id
            and key.plan_hash == plan_hash
            and key.revision == active.revision
            and key.owner == self._owner()
            and not controller.is_permission_blocked(TushareOperation.DAILY_BARS)
            and key.accepts(bar, now)
        ):
            return bar
        return None

    def schedule(self) -> None:
        if not self._stopped and not self._denied and (self._task is None or self._task.done()):
            self._task = asyncio.create_task(self._refresh())

    def stop(self) -> None:
        self._stopped = True
        if self._task is not None and not self._task.done():
            self._task.cancel()
        self._bars.clear()
        self._attempts.clear()

    async def drain(self) -> None:
        self.stop()
        if self._task is not None and not self._task.done():
            await asyncio.gather(self._task, return_exceptions=True)

    def _target(self, work, plan, now):
        identity = self._pipeline._recovery_identity(work, plan.symbol, now)
        if identity is None or identity[3] != plan_sha256(plan):
            return None
        day, market_open = _close_session(work.references, plan.market, now)
        if day is None:
            return None
        return _Target(
            plan.symbol,
            identity[2],
            identity[3],
            identity[5],
            day,
            self._owner(),
            now.date(),
            market_open,
        )

    async def _refresh(self) -> None:
        try:
            await self._refresh_one()
        except Exception:
            # An optional display failure cannot stop the liveness heartbeat.
            _LOGGER.warning("Stock close display unavailable, leaving evaluations unchanged")

    async def _refresh_one(self) -> None:
        p = self._pipeline
        now = p._clock.now()
        controller = p._controller
        if (
            self._stopped
            or self._denied
            or p._recovery_authority_revoked.is_set()
            or controller.is_permission_blocked(TushareOperation.DAILY_BARS)
            or p._running_deadline
            or controller.active_count
            or controller.waiting_count
            or controller.cooldown_until is not None
            and controller.cooldown_until > now
        ):
            return
        # Hot activation has no market deadline. A single bounded identity query
        # lets an unchanged heartbeat skip loading plans and their history.
        with p._work() as work:
            pointers = tuple(
                work.daily.session.execute(
                    select(ActivePlan.symbol, ActivePlan.plan_version_id, ActivePlan.revision)
                    .order_by(ActivePlan.symbol)
                    .limit(11)
                )
            )
        marker = (pointers, self._owner(), now.date(), now.time() >= time(15))
        if len(pointers) > 10 or (
            marker == self._completed and (self._revisit is None or now < self._revisit)
        ):
            return
        self._completed = marker
        self._revisit = now + _RETRY
        if not pointers:
            self._bars.clear()
            self._attempts.clear()
            self._revisit = None
            return
        if not self._source_current():
            return
        plans = [plan for plan in p.active_plans() if self._eligible(plan)]
        with p._work() as work:
            targets = {plan.symbol: self._target(work, plan, now) for plan in plans}
            self._bars = {
                s: (targets[s], bar)
                for s, (previous, bar) in self._bars.items()
                if previous == targets.get(s)
            }
            self._attempts = {
                s: v
                for s, v in self._attempts.items()
                if v[0] == targets.get(s) and v[0].observed_day == now.date()
            }
            for plan in plans:
                key = targets[plan.symbol]
                if key is None or key.symbol in self._bars:
                    continue
                _, count, due = self._attempts.get(key.symbol, (key, 0, now))
                rows = work.history.list_daily_bars(key.symbol, start=key.day, end=key.day)
                official = [row for row in rows if key.accepts(row, now)]
                if len(official) == 1:
                    self._bars[key.symbol] = (key, official[0])
                    continue
                if count < 3 and due <= now and _quiet_window(now, key.market_open):
                    break
            else:
                if len(self._bars) == len(plans):
                    self._revisit = None
                return

        provider = p.provider
        self._attempts[key.symbol] = (key, count + 1, now + _RETRY)
        if len(self._bars) + 1 < len(plans):
            self._revisit = now + timedelta(seconds=30)

        def fetch():
            started = p._clock.now()
            if (
                self._stopped
                or p._recovery_authority_revoked.is_set()
                or p._running_deadline
                or started.date() != now.date()
                or not _quiet_window(started, key.market_open)
                or not now <= started <= now + timedelta(seconds=30)
                or key.owner != self._owner()
                or not p._generation_current()
                or p._admission_revoked()
            ):
                raise RequestNotStartedError("stock display owner changed before I/O")
            try:
                return provider.historical_daily_bars(key.symbol, key.day, key.day)
            except TushareProviderError as error:
                # A denied display request disables this display source. It cannot
                # establish or clear the evaluator's shared daily permission.
                if error.code == TushareErrorCode.BLOCKED_PERMISSION:
                    return _DENIED
                if error.code == TushareErrorCode.RATE_LIMITED:
                    raise
                # This cache owns its bounded retry budget. Do not consume any
                # durable retry slots for an optional failed display request.
                return []

        rows = await controller.execute(
            TushareOperation.DAILY_BARS,
            fetch,
            priority=RequestPriority.BACKGROUND,
            work_key=f"stock-display:{key.symbol}:{key.revision}:{key.day}",
        )
        observed = p._clock.now()
        if (
            not self._source_current()
            or key.owner != self._owner()
            or controller.is_permission_blocked(TushareOperation.DAILY_BARS)
            or observed.date() != now.date()
            or observed < now
            or (rows is not _DENIED and (len(rows) != 1 or not key.accepts(rows[0], observed)))
        ):
            return
        with p._work() as work:
            if self._target(work, plan, observed) == key:
                if rows is _DENIED:
                    self._denied = True
                    return
                self._bars[key.symbol] = (key, rows[0])
                if len(self._bars) == len(plans):
                    self._revisit = None
