"""Check the retained X09 BUY only on the requested official trading day."""

import json
from datetime import date, datetime, time, timedelta
from hashlib import sha256

import pytest
from tests.unit.test_daily_conditions import SH, _x09_session_volume_payload
from tests.unit.test_unified_plan_domain import _assert_x09_truth_source, _schema11_x09, _x09_truth

from trade_plan_monitor.decision.daily_conditions import evaluate_schema11_daily_condition
from trade_plan_monitor.domain.daily_plan_validation import load_schema11_draft_json
from trade_plan_monitor.market_data.daily_data import CertifiedDailyBar, DailySeries

_D = date(2026, 11, 9)
_FRIDAY = date(2026, 11, 6)
_CUTOFF = datetime.combine(_D, time(16), SH)
_CANDIDATE_HASH = "226c133fbe45b1328461dad7025bedc6d5aeb1ed4271299e4996b32a6a5a35c7"


def _data():
    first = date(2026, 10, 9)
    days = (first + timedelta(days=i) for i in range((_D - first).days + 1))
    sessions = tuple(day for day in days if day.weekday() < 5)
    assert len(sessions) == 22 and sessions[-2:] == (_FRIDAY, _D)
    data = _x09_session_volume_payload(sessions)
    for bar in data["bars"][:-1]:
        bar.update(open=1125, close=1125, high=1126, low=1124)
    data["bars"][-1].update(open=999, close=999, high=1200, low=998, volume_shares=100)
    return data


def _args():
    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    return load_schema11_draft_json(json.dumps(_schema11_x09())), source


def _analyze(draft, source, series, *, target_session=_D, cutoff=_CUTOFF):
    from trade_plan_monitor.ai.source_x09_buy_daily_offline import (
        evaluate_x09_buy_on_session_offline,
    )

    return evaluate_x09_buy_on_session_offline(
        draft, source, series, source_sha256=sha256(source).hexdigest(),
        target_session=target_session, cutoff=cutoff,
    )


def _condition(draft):
    return draft.to_offline_plan().ordinary_rules[0].condition


def test_x09_missing_d_cannot_reuse_fridays_passing_bar():
    draft, source = _args()
    raw = _data()
    complete = DailySeries.model_validate(raw)
    missing = DailySeries.model_validate({**raw, "bars": raw["bars"][:-1]})
    condition = _condition(draft)
    assert evaluate_schema11_daily_condition(condition, complete).outcome == "UNSATISFIED"
    fallback = evaluate_schema11_daily_condition(condition, missing)
    assert fallback.outcome == "SATISFIED" and fallback.children[0].session_dates == (_FRIDAY,)

    result = _analyze(draft, source, missing)
    assert result.target_session == _D and result.cutoff == _CUTOFF
    assert result.outcome == "MISSING_INPUT" and result.condition_evidence is None
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False


@pytest.mark.parametrize(("close", "outcome"), [(999, "UNSATISFIED"), (1000, "SATISFIED")])
def test_x09_available_d_preserves_native_five_leaf_evidence(close, outcome):
    draft, source = _args()
    raw = _data()
    raw["bars"][-1].update(open=close, close=close, low=close - 1)
    series = DailySeries.model_validate(raw)
    result = _analyze(draft, source, series)

    assert result.source_sha256 == sha256(source).hexdigest()
    assert result.candidate_content_hash == _CANDIDATE_HASH
    assert result.condition_path == "ordinary_rules[0].condition"
    assert result.outcome == outcome
    evidence = result.condition_evidence
    assert evidence == evaluate_schema11_daily_condition(_condition(draft), series)
    floor, high, alternatives = evidence.children
    volume, exception = alternatives.children
    assert len(exception.children) == 2
    assert floor.session_dates == high.session_dates == (_D,)
    assert floor.bar_ids == (series.bars[-1].bar_id,)
    assert volume.session_dates == (_D, *series.session_dates[-21:-1])
    assert volume.session_dates[-1] == _FRIDAY
    assert result.authority_granted is False


def test_x09_unconfirmed_d_cannot_enter_the_evaluator():
    draft, source = _args()
    certified = DailySeries.model_validate(_data())
    last = CertifiedDailyBar.model_construct(**(dict(certified.bars[-1]) | {"official": False}))
    unconfirmed = DailySeries.model_construct(
        **(dict(certified) | {"bars": (*certified.bars[:-1], last)}),
    )
    result = _analyze(draft, source, unconfirmed)
    assert result.outcome == "MISSING_INPUT" and result.condition_evidence is None
    assert result.input_issue == "DAILY_SERIES_UNVERIFIED"


@pytest.mark.parametrize("late_field", ["available_at", "received_at"])
def test_x09_d_available_or_received_late_remains_missing(late_field):
    draft, source = _args()
    raw = _data()
    cutoff = datetime.combine(_D, time(15, 30), SH)
    if late_field == "received_at":
        raw["bars"][-1]["available_at"] = datetime.combine(_D, time(15), SH)
    assert raw["bars"][-1][late_field] > cutoff
    later_series = DailySeries.model_validate(raw)

    result = _analyze(draft, source, later_series, cutoff=cutoff)
    assert result.cutoff == cutoff and result.target_session == _D
    assert result.outcome == "MISSING_INPUT" and result.condition_evidence is None
    assert result.input_issue == "DAILY_OBSERVATION_AFTER_CUTOFF"


def test_x09_d_known_by_cutoff_in_a_later_snapshot_is_usable():
    draft, source = _args()
    raw = _data()
    raw["cutoff"] = _CUTOFF + timedelta(hours=1)
    series = DailySeries.model_validate(raw)
    result = _analyze(draft, source, series)
    assert result.cutoff == _CUTOFF and result.outcome == "UNSATISFIED"
    assert result.condition_evidence.children[0].session_dates == (_D,)


def test_x09_later_adjustment_basis_cannot_certify_d():
    draft, source = _args()
    raw = _data()
    raw["adjustment_as_of"] = _D + timedelta(days=1)
    raw["cutoff"] = _CUTOFF + timedelta(days=1)
    for bar in raw["bars"]:
        bar["adjustment_as_of"] = raw["adjustment_as_of"]
    series = DailySeries.model_validate(raw)
    result = _analyze(draft, source, series, cutoff=series.cutoff)
    assert result.outcome == "MISSING_INPUT" and result.condition_evidence is None
    assert result.input_issue == "TARGET_PRICE_BASIS_UNVERIFIED"


def test_x09_suspended_d_stays_missing_while_history_uses_native_behavior():
    draft, source = _args()
    raw = _data()
    suspended_d = DailySeries.model_validate({
        **raw, "suspended_dates": (_D,), "bars": raw["bars"][:-1],
    })
    result = _analyze(draft, source, suspended_d)
    assert result.outcome == "MISSING_INPUT" and result.condition_evidence is None

    raw["bars"][-1].update(open=1125, close=1125, low=1124)
    suspended_friday = DailySeries.model_validate({
        **raw, "session_dates": raw["session_dates"][1:], "suspended_dates": (_FRIDAY,),
        "bars": (*raw["bars"][1:-2], raw["bars"][-1]),
    })
    result = _analyze(draft, source, suspended_friday)
    native = evaluate_schema11_daily_condition(_condition(draft), suspended_friday)
    assert result.condition_evidence == native
    assert native.children[0].session_dates == (_D,)
    volume = native.children[2].children[0]
    assert (volume.outcome, volume.reason) == ("MISSING_INPUT", "DAILY_HISTORY_MISSING")


@pytest.mark.parametrize("target_session", [date(2026, 11, 8), _FRIDAY],
                         ids=["weekend", "later-bar-shall-not-replace-d"])
def test_x09_selected_session_cannot_be_reassigned(target_session):
    draft, source = _args()
    result = _analyze(draft, source, DailySeries.model_validate(_data()),
                      target_session=target_session)
    assert result.target_session == target_session
    assert result.outcome == "MISSING_INPUT" and result.condition_evidence is None


def test_x09_daily_inputs_must_belong_to_the_pinned_source_and_candidate():
    draft, source = _args()
    series = DailySeries.model_validate(_data())
    changed = source.replace("D是本日".encode(), "D是次日".encode(), 1)
    assert changed != source and len(changed) == len(source)
    with pytest.raises(ValueError, match="retained X09 UTF-8 source and SHA-256"):
        _analyze(draft, changed, series)
    raw = _schema11_x09()
    raw["alert_rules"][0]["condition"]["reference"]["value"] = "901"
    candidate = load_schema11_draft_json(json.dumps(raw))
    with pytest.raises(ValueError, match="exact retained X09 candidate content hash"):
        _analyze(candidate, source, series)
    wrong = _data()
    wrong["symbol"] = "600001.SH"
    for bar in wrong["bars"]:
        bar["symbol"] = wrong["symbol"]
    with pytest.raises(ValueError, match="does not match the retained X09 security"):
        _analyze(draft, source, DailySeries.model_validate(wrong))
