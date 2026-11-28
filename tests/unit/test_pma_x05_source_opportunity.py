"""Verify that an isolated X05 replay uses the retained BUY opportunity only once."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_signal_quantity_freeze import _SIGNAL_ID, _candidate, _confirm
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import X05OfflineSourceOpportunityReplay

_SPAN = (821, 838)


@pytest.fixture
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


@pytest.fixture
def signal(schema12_plan, retained_source):
    return _confirm(
        schema12_plan, retained_source, confirmed_quantity=_candidate(schema12_plan, 60),
    )


def test_x05_first_pass_uses_the_exact_source_opportunity_once(
    schema12_plan, retained_source, signal,
):
    oracle = json.loads((FIXTURES / "pma-x05-whole-capacity-truth.json").read_bytes())
    opportunity = oracle["source_opportunity"]
    span = opportunity["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    rule, = schema12_plan.ordinary_rules
    assert rule.independent_signal.mode == opportunity["occurrence_mode"] == "ONCE_PER_RULE"
    assert opportunity["same_occurrence_reopen"] is False

    replay = X05OfflineSourceOpportunityReplay(
        schema12_plan, retained_source, opportunity_span=_SPAN,
    )
    first = replay.evaluate(signal)
    repeated = replay.evaluate(signal)

    assert first.triggered is True and repeated.triggered is False
    for result in (first, repeated):
        assert result.spans == ((span["start"], span["end"]),) == (_SPAN,)
        assert result.supporting_spans == ((802, 808),)
        assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
        assert result.candidate_content_hash == CANDIDATE_SHA256
        assert result.relation_id == oracle["atom_id"] == "X05-R-WHOLE-FROZEN-ONCE"
        assert result.rule_id == rule.rule_id == "x05-buy"
        assert result.signal_id == _SIGNAL_ID and result.planned_quantity == 100
        assert result.status == "PARTIAL_OFFLINE"
        assert result.authority_granted is oracle["authority_granted"] is False


def test_x05_refresh_or_recreated_signal_id_cannot_reopen_the_same_source_opportunity(
    schema12_plan, retained_source, signal,
):
    replay = X05OfflineSourceOpportunityReplay(
        schema12_plan, retained_source, opportunity_span=_SPAN,
    )
    first = replay.evaluate(signal)
    recalculated = _candidate(schema12_plan, 40)
    assert recalculated == 200
    refresh = signal.check_refresh(
        signal_id=_SIGNAL_ID, recalculated_quantity=recalculated, reported_planned_quantity=100,
    )
    recreated = _confirm(
        schema12_plan, retained_source, signal_id="x05-refreshed-id",
        confirmed_quantity=recalculated,
    )
    refresh_result = replay.evaluate(refresh)
    recreate_result = replay.evaluate(recreated)
    assert first.triggered is True
    assert refresh_result == recreate_result == replace(first, triggered=False)
    assert first.signal_id == _SIGNAL_ID and first.planned_quantity == 100


def test_x05_overlapping_evaluations_record_only_one_use(schema12_plan, retained_source, signal):
    replay = X05OfflineSourceOpportunityReplay(
        schema12_plan, retained_source, opportunity_span=_SPAN,
    )
    start = Barrier(2, timeout=5)

    def evaluate(frozen_signal):
        start.wait()
        return replay.evaluate(frozen_signal)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(evaluate, (signal, signal)))
    assert sorted(result.triggered for result in results) == [False, True]
    for result in results:
        assert result.signal_id == _SIGNAL_ID and result.planned_quantity == 100


@pytest.mark.parametrize("span", [(802, 808), (809, 820), (840, 859), (809, 838), (821, 830)])
def test_x05_misbound_clause_cannot_use_the_source_opportunity(
    schema12_plan, retained_source, span,
):
    with pytest.raises(ValueError, match="retained X05 source opportunity span"):
        X05OfflineSourceOpportunityReplay(schema12_plan, retained_source, opportunity_span=span)


def test_x05_source_opportunity_rejects_different_retained_source(
    schema12_plan, retained_source,
):
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        X05OfflineSourceOpportunityReplay(
            schema12_plan, retained_source + b"\n", opportunity_span=_SPAN,
        )


def test_x05_source_opportunity_requires_its_own_frozen_signal(
    schema12_plan, retained_source, signal,
):
    replay = X05OfflineSourceOpportunityReplay(
        schema12_plan, retained_source, opportunity_span=_SPAN,
    )
    changed = replace(signal, candidate_content_hash="0" * 64)
    with pytest.raises(ValueError, match="retained X05 frozen signal"):
        replay.evaluate(changed)
    assert replay.evaluate(signal).triggered is True
