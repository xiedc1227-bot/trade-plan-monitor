"""Cache identities describe local data, never raw requests."""

from dataclasses import FrozenInstanceError, replace

import pytest

from trade_plan_monitor.cache.keys import CacheKey, Namespace
from trade_plan_monitor.cache.policies import expires_on
from trade_plan_monitor.config import CacheConfiguration


def test_keys_are_immutable_and_separate_every_input() -> None:
    key = CacheKey(Namespace.INDICATORS, "fixture", revision=1)
    changes = dict(
        namespace=Namespace.SERIES,
        identity="fixture2",
        revision=2,
        source="other",
        interval="DAILY",
        cutoff="2026-10-30",
        basis_id="20261030",
        series_hash="abc",
        formula_version="ta-v1",
        parameters=(("period", "20"),),
        warmup_start="2026-01-01",
        access_scope="approved",
        period="2026Q3",
        disclosed_at="2026-10-01",
        schema_version="2",
        document_type="REPORT",
    )
    distinct = {replace(key, **{name: value}) for name, value in changes.items()}
    assert len(distinct | {key}) == len(changes) + 1
    with pytest.raises(FrozenInstanceError):
        key.revision = 2


@pytest.mark.parametrize("value", [True, -1, "", "   ", 1.2])
def test_invalid_revision_cannot_alias_a_valid_version(value) -> None:
    with pytest.raises(ValueError):
        CacheKey(Namespace.SERIES, "fixture", revision=value)


def test_only_known_namespaces_and_immutable_parameters() -> None:
    with pytest.raises(ValueError):
        CacheKey("custom", "fixture")
    with pytest.raises(ValueError):
        CacheKey(Namespace.DOCUMENT, " ")
    with pytest.raises(ValueError):
        CacheKey(Namespace.INDICATORS, "fixture", parameters=[("period", "20")])


def test_mutable_and_coercible_scope_values_are_rejected() -> None:
    for fields in ({"access_scope": True}, {"source": []}, {"interval": 5}):
        with pytest.raises(ValueError):
            CacheKey(Namespace.SERIES, "fixture", **fields)


def test_ttl_is_bounded_by_original_expiry_and_local_policy() -> None:
    cfg = CacheConfiguration(news_ttl_seconds=100)
    assert expires_on(cfg, Namespace.NEWS, 10, 900) == 110
    assert expires_on(cfg, Namespace.NEWS, 10, 50) == 50
    assert expires_on(cfg, Namespace.DOCUMENT, None, None) is None
    for fetched, end in [(None, 90), (0, None), (90, 89), (float("nan"), 99), (0, float("inf"))]:
        with pytest.raises(ValueError):
            expires_on(cfg, Namespace.COMPANY, fetched, end)
