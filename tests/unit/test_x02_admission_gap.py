"""Replay one pinned X02 candidate and measure its formal source gap offline."""

from collections import Counter
from datetime import date, datetime, time, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from tests.unit.test_explicit_conditions import _bar
from tests.unit.test_x02_buy_condition_offline import _daily_prices
from tests.unit.test_x02_buy_volume_offline import _SESSIONS, _SHANGHAI

from trade_plan_monitor.ai.daily_review import DailyFieldBinding, DailyMapping, daily_source_clauses
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.ai.source_coverage_core import analyze_source
from trade_plan_monitor.ai.source_x02_buy_condition_offline import (
    evaluate_x02_buy_condition_offline,
)
from trade_plan_monitor.ai.source_x02_buy_offline import analyze_x02_buy_source_offline
from trade_plan_monitor.ai.source_x02_risk_offline import analyze_x02_risk_source_offline
from trade_plan_monitor.ai.source_x02_sell_offline import analyze_x02_sell_source_offline
from trade_plan_monitor.decision.daily_risk import advance_daily_risks, risk_execution
from trade_plan_monitor.decision.unified_conditions import evaluate_unified_condition
from trade_plan_monitor.decision.unified_lifecycle import check_execution, confirm_signal
from trade_plan_monitor.domain.daily_plan_validation import (
    daily_draft_content_sha256,
    load_daily_draft_json,
)
from trade_plan_monitor.domain.plan_codec import dump_plan_json, load_plan_json
from trade_plan_monitor.domain.plan_hash import unified_plan_content_sha256

_FIXTURES = Path(__file__).parents[1] / "fixtures" / "plan_assurance"
_SOURCE_SHA = "de189ccc330601cdb9349f295497f388483dc847f6ee2ee9c18794b63ed11b28"
_CANDIDATE_SHA = "217a70f627e1250b00b45277e68a191aad904deb21cde5136eae74132ce4bbb8"
_CONTENT_SHA = "b6dba5654607d2e08e13888003d935308809bdbe760e7b90133c6201b64e803d"
_KNOWN_LOTS = {"known": True, "total_qty": 200, "core_qty": 100, "tactical_qty": 100,
               "sellable_core": 100, "sellable_tactical": 100}


@pytest.fixture(scope="module")
def pinned():
    source = (_FIXTURES / "pma-x02-source.txt").read_bytes()
    candidate = (_FIXTURES / "pma-x02-candidate.json").read_bytes()
    assert sha256(source).hexdigest() == _SOURCE_SHA
    assert sha256(candidate).hexdigest() == _CANDIDATE_SHA
    plan = load_plan_json(candidate)
    draft = load_daily_draft_json(candidate.decode("utf-8"))
    assert dump_plan_json(plan).encode("utf-8") == candidate
    assert draft.to_executable() == plan
    assert unified_plan_content_sha256(plan) == daily_draft_content_sha256(draft) == _CONTENT_SHA
    return source, plan, draft


def test_same_candidate_for_all_offline_source_bindings(pinned):
    source, plan, _ = pinned
    binders = (analyze_x02_buy_source_offline, analyze_x02_sell_source_offline,
               analyze_x02_risk_source_offline)
    proofs = tuple(bind(plan, source, source_sha256=_SOURCE_SHA) for bind in binders)
    assert tuple(proof.source_span for proof in proofs) == (
        (596, 1023), (1024, 1431), (1432, 1977),
    )
    for proof in proofs:
        assert proof.source_sha256 == _SOURCE_SHA
        assert proof.candidate_content_hash == _CONTENT_SHA
        assert proof.status == "PARTIAL_OFFLINE" and proof.authority_granted is False
    assert proofs[-1].open_checks == ("LATER_RISK_ELIGIBILITY",)


def _execution_quantities(plan, rule, dates, inventory, *, series=None, **inputs):
    signal = confirm_signal(
        plan, rule, series=series, facts=(), previous=(), session_dates=dates,
        plan_version_id="x02-synthetic", review_id="x02-synthetic", **inputs,
    )
    return tuple(check_execution(
        plan, signal, inventory=inventory, quote_fen=949,
        evaluated_at=datetime.combine(day, time(10), _SHANGHAI),
        tradable=True, risk_blocked=False, risk_known=True,
    )["executable_qty"] for day in dates)


def test_same_candidate_buy_keeps_one_D_and_next_session_only(pinned):
    source, plan, _ = pinned
    dates = _SESSIONS[:21]
    series = _daily_prices(dates, dict.fromkeys(dates, 100), prior_close=1100, current_close=1000)
    result = evaluate_x02_buy_condition_offline(plan, source, series, source_sha256=_SOURCE_SHA)
    assert result.target_session == result.volume.target_session == dates[-1]
    assert result.cutoff == result.volume.cutoff == series.cutoff
    assert result.candidate_content_hash == _CONTENT_SHA
    assert result.authority_granted is False
    assert (result.price.outcome, result.ma.outcome, result.volume.outcome, result.outcome) == (
        "SATISFIED", "UNSATISFIED", "SATISFIED", "SATISFIED",
    )

    day = dates[-1]
    execution_dates = day, *_SESSIONS[21:23]
    assert _execution_quantities(
        plan, plan.ordinary_rules[0], execution_dates, {"known": True, "total_qty": 0},
        series=series,
    ) == (0, 100, 0)


def test_same_candidate_sell_keeps_both_leaves_on_the_current_bar(pinned):
    _, plan, _ = pinned
    sell = plan.ordinary_rules[1]
    target = datetime(2026, 11, 5, 9, 50, tzinfo=_SHANGHAI)
    later = target + timedelta(minutes=5)
    history = tuple(_bar(target - timedelta(minutes=i), 100, symbol=plan.symbol)
                    for i in (15, 10, 5))
    matching = (*history, _bar(target, 150, close=949, symbol=plan.symbol))
    price_only = (*history, _bar(target, 100, close=949, symbol=plan.symbol))
    volume_only = (*price_only, _bar(later, 150, close=950, symbol=plan.symbol))

    match = evaluate_unified_condition(sell.condition, None, bars=matching, target=target)
    assert match.outcome == "SATISFIED"
    assert match.children[0].bar_ids[-1] == match.children[1].bar_ids[-1]
    for bars, at, expected in (
        (price_only, target, ("SATISFIED", "UNSATISFIED")),
        (volume_only, later, ("UNSATISFIED", "SATISFIED")),
    ):
        result = evaluate_unified_condition(sell.condition, None, bars=bars, target=at)
        assert result.outcome == "UNSATISFIED"
        assert tuple(leaf.outcome for leaf in result.children) == expected

    dates = target.date(), target.date() + timedelta(days=1)
    assert _execution_quantities(
        plan, sell, dates, _KNOWN_LOTS, bars=matching, target=target,
    ) == (100, 0)


def test_same_candidate_risk_requires_two_verified_strict_closes(pinned):
    _, plan, _ = pinned
    dates = tuple(date(2026, 11, day) for day in (2, 3, 4, 5))

    def advance(previous, session, price, suspended=()):
        return advance_daily_risks(
            plan, previous=previous, close_date=dates[session], close_fen=price,
            basis_id="x02-synthetic", session_dates=dates, suspended_dates=suspended, facts=(),
        )

    first = advance((), 0, 899)
    paired = advance(first, 1, 898)
    assert first[0]["status"] == "PENDING"
    assert advance(first, 1, 900)[0]["status"] == "OBSERVATION"
    (gap,) = advance(first, 2, 898)
    assert gap["status"] == "PENDING"
    assert gap["blockers"] == ["NEXT_OFFICIAL_CLOSE_UNVERIFIED"]
    (resumed,) = advance(first, 2, 898, dates[1:2])
    assert resumed["status"] == "CONFIRMED"
    assert resumed["earliest_execution_date"] == str(dates[3])
    assert paired[0]["status"] == "CONFIRMED"
    assert paired[0]["earliest_execution_date"] == str(dates[2])
    assert (paired[0]["target_core_qty"], paired[0]["target_tactical_qty"]) == (0, 0)
    assert tuple(risk_execution(
        paired, plan=plan, inventory=_KNOWN_LOTS, tradable=True,
        evaluated_at=datetime.combine(day, time(10), _SHANGHAI),
    )["status"] for day in dates[1:3]) == ("WAITING", "RISK_EXIT")


def test_same_candidate_formal_gap_stays_blocked_after_one_exact_claim(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    clauses = daily_source_clauses(source)
    baseline = DailyMapping(mapping_version="daily-mapping-v1", candidate_content_hash=_CONTENT_SHA,
                            clauses=clauses, bindings=(), supplements=())
    cap, = (clause for clause in clauses if (clause.start, clause.end) == (120, 186))
    assert "The maximum total position is 3000 shares" in cap.excerpt
    path = "position.max_qty"
    trial = baseline.model_copy(update={
        "clauses": tuple(clause.model_copy(update={"disposition": "POLICY", "paths": (path,)})
                         if clause == cap else clause for clause in clauses),
        "bindings": (DailyFieldBinding(path=path, value=3000, origin="SOURCE", unit="SHARES",
                                       clause_ids=(cap.clause_id,), supplement_id=None),),
    })
    for mapping in (baseline, trial):
        analysis = analyze_source(draft, mapping, source)
        result = assess_source_coverage(draft, mapping, source)
        assert result.source_hash == _SOURCE_SHA and result.content_hash == _CONTENT_SHA
        assert result.status == "BLOCKED" and result.authority_granted is False
        assert Counter(row.state for row in analysis.obligations) == {"UNRESOLVED": 31}
        assert not analysis.proven_paths
        issues = Counter(issue.code for issue in result.issues)
        assert issues["SOURCE_CONTEXT_UNVERIFIED"] == 31
        if mapping is baseline:
            assert issues["DAILY_SOURCE_BINDING_REQUIRED"] == 94
            assert issues["DAILY_SOURCE_CLAUSE_REQUIRED"] == 31
        else:
            assert issues["DAILY_SOURCE_BINDING_REQUIRED"] == 93
            assert issues["DAILY_SOURCE_CLAUSE_REQUIRED"] == 30
            assert any(issue.path == path and issue.code == "SOURCE_RELATION_MISMATCH"
                       for issue in result.issues)
