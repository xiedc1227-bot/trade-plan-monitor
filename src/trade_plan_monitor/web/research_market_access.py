"""Explicit daily preparation under the current monitor's provider admission."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from anyio import to_thread

from trade_plan_monitor.market_data.models import DailyBar, TradingDay
from trade_plan_monitor.market_data.tushare import (
    TushareErrorCode,
    TushareMarketDataProvider,
    TushareProviderError,
)
from trade_plan_monitor.market_data.verified_history import (
    ResearchMarketError,
    closed_sessions,
    exchange_for,
    rebuild_verified_history,
    verify_official_bars,
)
from trade_plan_monitor.runtime.plan_calendar import CalendarBatch
from trade_plan_monitor.runtime.request_control import (
    RequestControlError,
    RequestNotStartedError,
    RequestPriority,
    TushareOperation,
    TushareRequestController,
)
from trade_plan_monitor.state.daily_state_models import DailyFactState
from trade_plan_monitor.state.unit_of_work import SqlAlchemyUnitOfWork


def _history_gaps(
    raw: list[DailyBar], sessions: tuple[date, ...], suspended: tuple[date, ...],
) -> tuple[date, ...]:
    """Sessions after the first bar and before the target with neither a bar nor proof.

    A missing target close is left to ``verify_official_bars``: no suspension record can
    supply the price basis, so it never triggers an extra provider request.
    """
    if not raw or raw[-1].trade_date != sessions[-1]:
        return ()
    present = {bar.trade_date for bar in raw}
    explained = present | set(suspended)
    first = raw[0].trade_date
    return tuple(day for day in sessions if first < day < sessions[-1] and day not in explained)


@dataclass(frozen=True, slots=True)
class ResearchMarketAccess:
    """A generation-bound handle. Construction, clock and commit checks never fetch data."""

    controller: TushareRequestController
    now: Callable[[], datetime]
    check_generation: Callable[[bool], None]
    check_admission: Callable[[bool], None]
    verify_configuration: Callable[[bool], None]
    provider_factory: Callable[[], TushareMarketDataProvider]
    work: Callable[[], SqlAlchemyUnitOfWork]
    supplement_grants: tuple[str, ...] = ()

    def ensure_local_current(self) -> None:
        """Fence local reads and rebuilds without requiring provider credentials or grants."""
        self.check_generation(True)

    def ensure_current(self) -> None:
        """Fence fetched data with both the local generation and provider grants."""
        self.check_admission(True)

    def _check_io(self, research: bool) -> None:
        self.check_admission(research)
        try:
            self.verify_configuration(research)
        except RuntimeError:
            raise ResearchMarketError("MARKET_ADMISSION_CHANGED") from None
        self.check_admission(research)

    async def _request[T](
        self,
        operation: TushareOperation,
        key: str,
        call: Callable[[TushareMarketDataProvider], T],
        *,
        research: bool = True,
        recheck: bool = False,
    ) -> T:
        def checked():
            # The controller can queue or retry a request. Recheck every physical attempt.
            try:
                self._check_io(research)
                provider = self.provider_factory()
                self.check_admission(research)
            except ResearchMarketError:
                raise RequestNotStartedError("market admission changed") from None
            return call(provider)

        self.check_admission(research)
        try:
            if recheck:
                # The permission probe is shared per endpoint, not per security.
                owner, result = await self.controller.recheck_permission(
                    operation, lambda: (key, checked()), work_key=key,
                    priority=RequestPriority.BACKGROUND,
                )
                if owner != key:
                    raise ResearchMarketError("SUPPLEMENT_RECHECK_SHARED")
            else:
                result = await self.controller.execute(
                    operation,
                    checked,
                    work_key=key,
                    priority=RequestPriority.BACKGROUND if research else RequestPriority.RECOVERY,
                )
        except RequestControlError as exc:
            raise ResearchMarketError(f"{operation.name}_{exc.code.value}") from None
        except RequestNotStartedError:
            raise ResearchMarketError("MARKET_ADMISSION_CHANGED") from None
        self.check_admission(research)
        return result

    def check_supplement(self, source: str) -> None:
        if source not in self.supplement_grants:
            raise ResearchMarketError("SUPPLEMENT_BLOCKED_PERMISSION")
        self._check_io(True)
        if self.controller.is_permission_blocked(TushareOperation(source)):
            raise ResearchMarketError("SUPPLEMENT_BLOCKED_PERMISSION")

    def supplement_recheck_due(self, source: str) -> bool:
        if source not in self.supplement_grants:
            return False
        due = self.controller.permission_retry_at(TushareOperation(source))
        return due is not None and self.now() >= due

    async def fetch_supplement(self, source: str, symbol: str, day: date) -> list[dict]:
        recheck = self.supplement_recheck_due(source)
        if not recheck:
            self.check_supplement(source)
        return await self._request(
            TushareOperation(source), f"{source}:{symbol}:{day.isoformat()}",
            lambda provider: provider.research_rows(source, symbol, day),
            recheck=recheck,
        )

    async def _calendar(
        self, exchange: str, start: date, end: date, *, research: bool,
    ) -> tuple[TradingDay, ...]:
        scope = "research" if research else "plan"
        rows = await self._request(
            TushareOperation.TRADING_CALENDAR,
            f"{scope}-calendar:{exchange}:{start}:{end}",
            lambda provider: provider.historical_trading_calendar_for_exchange(
                exchange, start, end,
            ),
            research=research,
        )
        return tuple(rows)

    async def load_plan_calendar(
        self, exchange: str, start: date, end: date, *, no_pipeline: Callable[[], bool],
    ) -> CalendarBatch | None:
        """Calendar-only fallback when there is no monitor calendar owner to publish to."""
        def current() -> bool:
            try:
                self._check_io(False)
            except ResearchMarketError:
                return False
            return no_pipeline()

        try:
            rows = await self._calendar(exchange, start, end, research=False)
        except ResearchMarketError:
            return None
        return CalendarBatch(rows, current)

    def _suspensions(
        self, symbol: str, sessions: tuple[date, ...], cutoff: datetime,
    ) -> tuple[date, ...]:
        """Use the monitor's verified full-session facts only. A gap is never proof."""
        with self.work() as work:
            active = work.plans.get_active(symbol)
            if active is None:
                return ()
            verified = set()
            for record in work.daily.iter_records(symbol=symbol, kind="FACT"):
                payload = record["payload"]
                if (
                    payload.get("kind") != "FULL_SESSION_SUSPENSION"
                    or payload.get("plan_version_id") != active.plan_version_id
                    or "reviewed_fact_target" in payload
                ):
                    continue
                fact = DailyFactState.model_validate(payload)
                if fact.available_at <= cutoff and fact.trade_date in sessions:
                    verified.add(fact.trade_date)
            return tuple(sorted(verified))

    async def _provider_suspensions(
        self, symbol: str, gaps: tuple[date, ...],
    ) -> tuple[date, ...]:
        """Ask ``suspend_d`` about unexplained gaps only, under the daily-bar grant.

        The request shares the DAILY_BARS permission, queue, rate limit and per-attempt
        admission checks. A missing ``suspend_d`` grant is contained here so it can never
        mark DAILY_BARS blocked for the monitor; the gap then stays unverified.
        """
        denied = object()

        def call(provider: TushareMarketDataProvider):
            try:
                return provider.full_session_suspensions(symbol, gaps[0], gaps[-1])
            except TushareProviderError as error:
                if error.code is TushareErrorCode.BLOCKED_PERMISSION:
                    return denied
                raise

        rows = await self._request(
            TushareOperation.DAILY_BARS,
            f"research-suspensions:{symbol}:{gaps[0]}:{gaps[-1]}",
            call,
        )
        if rows is denied:
            raise ResearchMarketError("SUSPENSION_PROOF_BLOCKED_PERMISSION")
        return tuple(day for day in rows if day in gaps)

    async def fetch(self, symbol: str) -> dict:
        """Fetch daily proof only. The job owner controls authorization and publication."""
        exchange = exchange_for(symbol)
        self.ensure_current()
        start_time = self.now()
        today = start_time.date()
        start = today - timedelta(days=800)
        calendar = await self._calendar(exchange, start, today, research=True)
        sessions = closed_sessions(calendar, exchange, start_time)
        if calendar[0].cal_date != start:
            raise ResearchMarketError("DAILY_CALENDAR_GAP")
        first, target = sessions[0], sessions[-1]
        raw = await self._request(
            TushareOperation.DAILY_BARS,
            f"research-bars:{symbol}:{first}:{target}",
            lambda provider: provider.historical_daily_bars(symbol, first, target),
        )
        suspended = await to_thread.run_sync(self._suspensions, symbol, sessions, start_time)
        proven: tuple[date, ...] = ()
        gaps = _history_gaps(raw, sessions, suspended)
        if gaps:
            # A gap is never proof. Only an official full-session record can explain it.
            proven = await self._provider_suspensions(symbol, gaps)
            suspended = tuple(sorted({*suspended, *proven}))
        verify_official_bars(tuple(raw), symbol, sessions, suspended)
        factors, received_at, duplicates = await self._request(
            TushareOperation.DAILY_BARS,
            f"research-factors:{symbol}:{first}:{target}",
            lambda provider: provider.research_adjustment_factors(symbol, first, target),
        )
        if target not in factors:
            raise ResearchMarketError("PRICE_BASIS_UNVERIFIED")
        cutoff = self.now()
        if received_at > cutoff or closed_sessions(calendar, exchange, cutoff) != sessions:
            raise ResearchMarketError("MARKET_CUTOFF_CHANGED")
        payload = {
            "provider": "Tushare",
            "symbol": symbol,
            # Stock metadata is outside the certified SDK surface. Require independent proof.
            "identity": None,
            "calendar": [day.model_dump(mode="json") for day in calendar],
            "calendarThrough": today.isoformat(),
            "raw": [bar.model_dump(mode="json") for bar in raw],
            "suspendedDates": [day.isoformat() for day in suspended],
            **(
                {"providerSuspendedDates": [day.isoformat() for day in proven]}
                if proven else {}
            ),
            "factors": {day.isoformat(): str(factor) for day, factor in factors.items()},
            # Research-only provenance: every returned text of a collapsed same-value date.
            **(
                {"factorDuplicateEvidence": {
                    day.isoformat(): list(forms) for day, forms in sorted(duplicates.items())
                }}
                if duplicates else {}
            ),
            "adjustmentAsOf": target.isoformat(),
            "quoteBasisFactor": str(factors[target]),
            "cutoff": cutoff.isoformat(),
        }
        verified = await to_thread.run_sync(rebuild_verified_history, payload)
        await to_thread.run_sync(self._check_io, True)
        self.ensure_current()
        return verified
