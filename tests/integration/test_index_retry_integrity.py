"""A second transaction must see even a same-size edit to an unselected index row."""

import asyncio
from dataclasses import replace

import pytest
from test_monitor_evidence_sharing import seed
from test_persistent_monitor_read_service import _NOW, _setup

from trade_plan_monitor.runtime.status_authority import RuntimeReadAuthority
from trade_plan_monitor.state.database import create_session_factory
from trade_plan_monitor.web.errors import ApiError
from trade_plan_monitor.web.runtime_status_read_service import RuntimeStatusReadService


@pytest.mark.parametrize("tamper", [False, True])
def test_single_reader_revalidates_history_between_authority_attempts(tmp_path, tamper):
    engine, _, _, health = _setup(tmp_path)
    sessions = create_session_factory(engine)
    owner = RuntimeReadAuthority(
        token="initial", lifecycle="STOPPED", progress=None, health=health, owner_absent=True,
    )
    reads = 0

    def authority():
        nonlocal reads
        reads += 1
        return owner if reads == 1 else replace(owner, token="next")

    reader = RuntimeStatusReadService(sessions, authority, clock=lambda: _NOW)
    original = reader._identities

    def reread():
        if tamper and reads == 1:
            with engine.begin() as connection:
                changed = connection.exec_driver_sql(
                    "UPDATE market_index_snapshot SET formula_definition_hash=? "
                    "WHERE snapshot_hash=?", ("0" * 64, oldest.snapshot_hash),
                )
                assert changed.rowcount == 1
        return original()

    async def scenario():
        reader._identities = reread
        try:
            if tamper:
                with pytest.raises(ApiError):
                    await reader.get_dashboard()
            else:
                assert (await reader.get_dashboard()).market_indexes
            stats = reader._index_verifier.snapshot()
            assert reads == (3 if tamper else 4)
            assert stats["physical_validations"] == (2 if tamper else 1)
            assert stats["retry_reuses"] == (0 if tamper else 1)
            assert stats["retained_bytes"] == 0
        finally:
            await reader.stop()

    try:
        oldest = seed(sessions, _NOW, 3)[0]
        asyncio.run(scenario())
    finally:
        engine.dispose()
