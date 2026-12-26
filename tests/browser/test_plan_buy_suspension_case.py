"""PBS fixture isolation and fixed-input validation, without launching a service."""

import tempfile
from contextvars import Context
from pathlib import Path

import pytest
from tests.browser import pbs_distribution
from tests.browser.pbs_distribution import isolated_pbs_distribution, validate_static
from tests.browser.plan_buy_suspension_case import source_case
from tests.browser.plan_readiness_server import REPOSITORY, create_fixture_app


@pytest.fixture(scope="module")
def distribution():
    with isolated_pbs_distribution() as directory:
        yield directory


@pytest.mark.parametrize("directory", [None, REPOSITORY / "web/dist",
    REPOSITORY / "src/trade_plan_monitor/web/dist"])
def test_pbs_rejects_implicit_or_shared_static(directory):
    with pytest.raises(ValueError, match="exact isolated"):
        validate_static(directory)


def test_pbs_frozen_distribution_is_exact(distribution):
    validate_static(distribution)


def test_pbs_active_scope_rejects_other_paths(distribution):
    for directory in (None, REPOSITORY / "web/dist",
            REPOSITORY / "src/trade_plan_monitor/web/dist", distribution.parent,
            distribution / ".." / distribution.name):
        with pytest.raises(ValueError, match="exact isolated"):
            validate_static(directory)


def test_pbs_rejects_distribution_outside_active_context(distribution):
    with pytest.raises(ValueError, match="exact isolated"):
        Context().run(validate_static, distribution)


def test_pbs_rejects_extra_asset(distribution):
    extra = distribution / "unexpected.js"
    extra.write_text("synthetic")
    try:
        with pytest.raises(ValueError, match="assets changed"):
            validate_static(distribution)
    finally:
        extra.unlink()
    validate_static(distribution)


def test_pbs_rejects_changed_asset(distribution):
    index = distribution / "index.html"
    original = index.read_bytes()
    index.write_bytes(original + b"<!-- synthetic -->")
    try:
        with pytest.raises(ValueError, match="assets changed"):
            validate_static(distribution)
    finally:
        index.write_bytes(original)
    validate_static(distribution)


def test_pbs_rejects_source_drift(distribution, monkeypatch):
    monkeypatch.setattr(pbs_distribution, "_source_hashes", lambda: {"src": "drifted"})
    with pytest.raises(ValueError, match="sources changed after"):
        validate_static(distribution)


def test_pbs_rejects_source_drift_during_build(monkeypatch):
    snapshots = iter(({"src": "before"}, {"src": "after"}))
    built: list[Path] = []
    monkeypatch.setattr(pbs_distribution, "_source_hashes", lambda: next(snapshots))
    monkeypatch.setattr(pbs_distribution, "_build", built.append)
    with pytest.raises(ValueError, match="sources changed during"):
        with isolated_pbs_distribution():
            pytest.fail("a drifting build must not be exposed")
    assert len(built) == 1 and not built[0].parent.exists()


def test_pbs_scope_resets_and_cleans_up_after_failure(monkeypatch):
    def build(directory):
        (directory / "index.html").write_text("synthetic")
        (directory / "monitor-contract.json").write_text('{"monitorContractVersion":2}')

    monkeypatch.setattr(pbs_distribution, "_source_hashes", lambda: {"src": "same"})
    monkeypatch.setattr(pbs_distribution, "_build", build)
    with pytest.raises(RuntimeError, match="synthetic failure"):
        with isolated_pbs_distribution() as directory:
            raise RuntimeError("synthetic failure")
    assert not directory.parent.exists()
    with pytest.raises(ValueError, match="exact isolated"):
        validate_static(directory)


def test_pbs_rejects_nonempty_database_root(distribution):
    cache = REPOSITORY / ".pytest_cache/pbs/t12/a11"
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="nonempty-", dir=cache) as temporary:
        root = Path(temporary)
        (root / "occupied.txt").write_text("must not touch")
        with pytest.raises(ValueError, match="fresh isolated"):
            create_fixture_app(root, scenario="buy-suspension", static_directory=distribution)
        assert (root / "occupied.txt").read_text() == "must not touch"


def test_pbs_rejects_database_outside_project_cache(distribution):
    with pytest.raises(ValueError, match="project-local"):
        create_fixture_app(REPOSITORY / "build/pbs/t12/forbidden-database",
            scenario="buy-suspension", static_directory=distribution)


def test_pbs_sources_do_not_pregrant_guard_supplements():
    for replacement in (False, True):
        draft, source, mapping = source_case(replacement=replacement)
        assert draft.schema_version == 10 and draft.buy_suspension is not None
        assert "再次跌破24.20" in source
        assert mapping.supplements == ()
        assert not any(b.path.startswith("buy_suspension.") for b in mapping.bindings)


def test_pbs_offline_v13_output_uses_actual_extraction_parser():
    import asyncio
    from uuid import uuid4

    from tests.browser.plan_buy_suspension_case import PBSExtraction

    from trade_plan_monitor.ai.extraction import extract_plan

    async def scenario():
        service = PBSExtraction(config_path=REPOSITORY / "never-read.yaml")
        await service.start()
        try:
            for replacement in (False, True):
                _, source, _ = source_case(replacement=replacement)
                result = await extract_plan(request_id=uuid4(), source_text=source,
                    config=service._binding.config, provider=service._binding.provider)
                assert result.status.value == "SUCCEEDED", result.model_dump(mode="json")
        finally:
            await service.stop()
    asyncio.run(scenario())
