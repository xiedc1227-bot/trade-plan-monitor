"""Share full, versioned daily studies between snapshots and local chart reads."""

from decimal import Decimal

from anyio import to_thread
from sqlalchemy.orm import Session, sessionmaker

from trade_plan_monitor.cache import CacheKey, CacheManager, Namespace
from trade_plan_monitor.market_data.daily_data import DailySeries
from trade_plan_monitor.market_data.daily_indicators import PARAMETERS, calculate_daily_ta_v2
from trade_plan_monitor.market_data.series_store import is_current
from trade_plan_monitor.state.research_repository import content_hash

DAILY_FORMULA = "daily-ta-v2"


async def daily_indicators(
    sessions: sessionmaker[Session],
    cache: CacheManager,
    series: DailySeries,
    revision: int | None,
    digest: str,
) -> tuple[dict[str, Decimal | None], ...]:
    """A pinned digest is immutable. Current reads must also fence the SQLite revision."""

    def verify() -> bool:
        with sessions() as session:
            return is_current(session, series.symbol, revision, digest)

    async def calculate() -> tuple:
        return await to_thread.run_sync(calculate_daily_ta_v2, series)

    key = CacheKey(
        Namespace.INDICATORS,
        series.symbol,
        revision=revision if revision is not None else digest,
        source=series.provider,
        interval="DAILY",
        cutoff=series.cutoff.isoformat(),
        basis_id=series.basis_id,
        series_hash=digest,
        formula_version=DAILY_FORMULA,
        warmup_start=series.bars[0].trade_date.isoformat(),
        parameters=(("parameters", content_hash(PARAMETERS)),),
    )
    return await cache.get_or_load(key, calculate, verify=verify if revision is not None else None)
