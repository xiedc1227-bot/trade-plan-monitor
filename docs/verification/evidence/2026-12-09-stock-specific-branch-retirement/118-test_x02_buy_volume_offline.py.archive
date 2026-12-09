"""Independent X02 fixed-session volume checks on certified local test series."""

import json
from dataclasses import asdict
from datetime import date, datetime, time, timedelta
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError
from tests.unit.test_daily_conditions import _x09_series
from tests.unit.test_x02_buy_source_offline import _x02_buy_raw

from trade_plan_monitor.domain.plan_codec import load_plan_json
from trade_plan_monitor.domain.plan_hash import unified_plan_content_sha256
from trade_plan_monitor.market_data.daily_data import CertifiedDailyBar, DailySeries

_SOURCE_SHA256 = "de189ccc330601cdb9349f295497f388483dc847f6ee2ee9c18794b63ed11b28"
_SHANGHAI = ZoneInfo("Asia/Shanghai")
# These dates are only a local calendar fixture.
_SESSIONS = tuple(date(2026, 11, 2) + timedelta(days=i) for i in range(35)
                  if i % 7 < 5)


@pytest.fixture(scope="module")
def source():
    raw = (Path(__file__).parents[1] / "fixtures/plan_assurance/pma-x02-source.txt").read_bytes()
    assert len(raw) == 2285 and sha256(raw).hexdigest() == _SOURCE_SHA256
    return raw


@pytest.fixture(scope="module")
def plan():
    return load_plan_json(json.dumps(_x02_buy_raw()))


def _series(sessions, volumes, *, cutoff=None, suspended=(), symbol="600000.SH"):
    if cutoff is None:
        cutoff = datetime.combine(sessions[-1], time(16), _SHANGHAI)
    template = _x09_series([1000] * len(volumes), 100).model_dump()
    for item, session in zip(template["bars"], sorted(volumes), strict=True):
        available = datetime.combine(session, time(15), _SHANGHAI)
        item.update(
            symbol=symbol, trade_date=session, adjustment_as_of=cutoff.date(),
            bar_id=f"x02-test-bar-{session}", volume_shares=volumes[session],
            available_at=available, received_at=available,
        )
    template.update(symbol=symbol, cutoff=cutoff, adjustment_as_of=cutoff.date(),
                    session_dates=sessions, suspended_dates=suspended)
    return DailySeries.model_validate(template)


def _evaluate(plan, source, series, digest=_SOURCE_SHA256):
    from trade_plan_monitor.ai.source_x02_buy_volume_offline import (
        evaluate_x02_buy_volume_offline,
    )

    return evaluate_x02_buy_volume_offline(plan, source, series, source_sha256=digest)


@pytest.mark.parametrize(("prior_oldest", "prior_other", "current", "expected"), [
    (100, 100, 100, "SATISFIED"),
    (100, 100, 101, "UNSATISFIED"),
    (99, 100, 100, "UNSATISFIED"),
    (0, 0, 0, "SATISFIED"),
    (0, 0, 1, "UNSATISFIED"),
])
def test_x02_fixed_volume_compares_exact_means_and_certified_zeroes(
    plan, source, prior_oldest, prior_other, current, expected,
):
    sessions = _SESSIONS[:21]
    inputs = dict(zip(sessions, [prior_oldest, *([prior_other] * 19), current], strict=True))
    data = _series(sessions, inputs)
    result = _evaluate(plan, source, data)
    assert result == _evaluate(plan, source, data)
    assert result.outcome == expected and result.reason is None
    assert result.source_sha256 == _SOURCE_SHA256
    assert result.candidate_content_hash == unified_plan_content_sha256(plan)
    assert result.volume_path == "ordinary_rules[0].condition.conditions[1].conditions[1]"
    assert result.volume_span == (743, 800) and result.offset_context_span == (473, 520)
    assert result.cutoff == data.cutoff and result.provider == data.provider
    assert result.basis_id == data.basis_id
    assert result.target_session == sessions[-1] and result.prior_sessions == sessions[:-1]
    assert result.target_observation.bar_id == data.bars[-1].bar_id
    assert result.target_observation.volume_shares == current
    assert result.target_observation.available_at == data.bars[-1].available_at
    assert tuple(o.bar_id for o in result.prior_observations) == tuple(
        bar.bar_id for bar in data.bars[:-1]
    )
    assert tuple(o.volume_shares for o in result.prior_observations) == (
        prior_oldest, *([prior_other] * 19),
    )
    assert result.prior_sum_shares == prior_oldest + prior_other * 19
    assert result.missing_observation_sessions == ()
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False


def test_x02_fixed_volume_never_backfills_a_suspended_prior_session(plan, source):
    sessions = _SESSIONS[:22]
    suspended = sessions[7]
    volumes = {day: 100 for day in sessions if day != suspended}
    volumes[sessions[0]] = 1_000_000
    data = _series(sessions, volumes, suspended=(suspended,))
    result = _evaluate(plan, source, data)

    assert len(data.bars) == 21  # A last-20-bars algorithm would use the extra oldest bar.
    assert result.outcome == "MISSING_INPUT" and result.reason == "PRIOR_DAILY_VOLUME_UNVERIFIED"
    assert result.prior_sessions == sessions[1:-1]
    assert result.missing_observation_sessions == (suspended,)
    assert len(result.prior_observations) == 19 and result.prior_sum_shares is None
    assert sessions[0] not in {o.trade_date for o in result.prior_observations}
    assert result.target_observation.trade_date == sessions[-1]


@pytest.mark.parametrize("target_suspended", [False, True])
def test_x02_fixed_volume_missing_does_not_fall_back_to_an_older_bar(
    plan, source, target_suspended,
):
    sessions = _SESSIONS[:22]
    target = sessions[-1]
    volumes = dict.fromkeys(sessions[:-1], 100)
    data = _series(sessions, volumes, suspended=(target,) if target_suspended else ())
    result = _evaluate(plan, source, data)

    assert data.bars[-1].trade_date == sessions[-2]
    assert result.target_session == target and result.target_observation is None
    assert result.outcome == "MISSING_INPUT" and result.reason == "CURRENT_DAILY_VOLUME_UNVERIFIED"
    assert result.missing_observation_sessions == (target,)
    assert result.prior_sessions == sessions[1:-1]
    assert result.prior_sum_shares == 2000


def test_x02_fixed_volume_needs_twenty_prior_certified_calendar_sessions(plan, source):
    sessions = _SESSIONS[:20]
    data = _series(sessions, dict.fromkeys(sessions, 100))
    result = _evaluate(plan, source, data)

    assert result.target_session == sessions[-1]
    assert result.prior_sessions == sessions[:-1] and len(result.prior_observations) == 19
    assert result.outcome == "MISSING_INPUT" and result.reason == "PRIOR_SESSION_HISTORY_REQUIRED"
    assert result.prior_sum_shares is None


@pytest.mark.parametrize(("clock", "include_today", "target_index", "outcome"), [
    (time(14, 59, 59), False, 20, "SATISFIED"),
    (time(15), False, 21, "MISSING_INPUT"),
    (time(15), True, 21, "SATISFIED"),
])
def test_x02_fixed_volume_cutoff_selects_last_completed_session_only(
    plan, source, clock, include_today, target_index, outcome,
):
    sessions = _SESSIONS[:24]
    today = sessions[21]
    cutoff = datetime.combine(today, clock, _SHANGHAI)
    data = _series(sessions, dict.fromkeys(sessions[:22 if include_today else 21], 100),
                   cutoff=cutoff)
    result = _evaluate(plan, source, data)

    assert result.target_session == sessions[target_index]
    assert result.prior_sessions == sessions[target_index - 20:target_index]
    assert result.outcome == outcome and all(day <= today for day in result.prior_sessions)
    assert result.missing_observation_sessions == ((today,) if outcome == "MISSING_INPUT" else ())


def test_x02_fixed_volume_revalidates_certified_shape_and_rejects_other_symbol(plan, source):
    sessions = _SESSIONS[:21]
    volumes = dict.fromkeys(sessions, 100)
    data = _series(sessions, volumes)
    with pytest.raises(TypeError, match="certified DailySeries"):
        _evaluate(plan, source, data.model_dump())
    with pytest.raises(ValueError, match="X02 plan security"):
        _evaluate(plan, source, _series(sessions, volumes, symbol="600001.SH"))

    wrong_provider = CertifiedDailyBar.model_validate(
        data.bars[0].model_dump() | {"provider": "different-provider"}
    )
    constructed = DailySeries.model_construct(
        **(dict(data) | {"bars": (wrong_provider, *data.bars[1:])})
    )
    with pytest.raises(ValidationError, match="mixes identities or adjustment bases"):
        _evaluate(plan, source, constructed)


def test_x02_fixed_volume_uses_binding_checks_and_real_candidate_leaf_path(plan, source):
    sessions = _SESSIONS[:21]
    data = _series(sessions, dict.fromkeys(sessions, 100))
    forged = source.replace(b"3000 shares", b"4000 shares")
    assert forged != source and forged[596:1023] == source[596:1023]
    with pytest.raises(ValueError, match="retained X02 UTF-8 source"):
        _evaluate(plan, forged, data, sha256(forged).hexdigest())

    raw = _x02_buy_raw()
    alternatives = raw["ordinary_rules"][0]["condition"]["conditions"][1]["conditions"]
    alternatives[1]["window"] = 19
    with pytest.raises(ValueError, match="X02 BUY prior-volume"):
        _evaluate(load_plan_json(json.dumps(raw)), source, data)

    alternatives[1]["window"] = 20
    alternatives.reverse()
    reordered = load_plan_json(json.dumps(raw))
    proof = _evaluate(reordered, source, data)
    assert proof.volume_path == "ordinary_rules[0].condition.conditions[1].conditions[0]"
    assert proof.candidate_content_hash == unified_plan_content_sha256(reordered)
    assert proof.candidate_content_hash != unified_plan_content_sha256(plan)


def test_x02_fixed_volume_evidence_is_never_formal_source_coverage(plan, source):
    from trade_plan_monitor.ai.source_coverage_models import CoverageAssessment

    sessions = _SESSIONS[:21]
    data = _series(sessions, dict.fromkeys(sessions, 100))
    proof = _evaluate(plan, source, data)
    for value in (proof, asdict(proof)):
        with pytest.raises(ValidationError):
            CoverageAssessment.model_validate(value)


def test_x02_fixed_volume_requires_full_observation_history_even_with_calendar(plan, source):
    sessions = _SESSIONS[:21]
    data = _series(sessions, dict.fromkeys(sessions[1:], 100))
    result = _evaluate(plan, source, data)

    assert result.prior_sessions == sessions[:-1]
    assert result.missing_observation_sessions == (sessions[0],)
    assert result.outcome == "MISSING_INPUT" and result.reason == "PRIOR_DAILY_VOLUME_UNVERIFIED"
    assert result.prior_sum_shares is None


def test_x02_fixed_volume_rejects_a_bar_not_available_by_cutoff(plan, source):
    sessions = _SESSIONS[:21]
    data = _series(sessions, dict.fromkeys(sessions, 100))
    cutoff = datetime.combine(sessions[-1], time(14, 59, 59), _SHANGHAI)
    constructed = DailySeries.model_construct(**(dict(data) | {"cutoff": cutoff}))
    with pytest.raises(ValidationError, match="unavailable at evaluation cutoff"):
        _evaluate(plan, source, constructed)
