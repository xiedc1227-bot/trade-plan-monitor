"""Engineering fixtures for the durable rule owner and reviewed replacement."""

import asyncio
import json
from datetime import date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from tests.integration.test_market_linkage_review import source_mapping
from tests.integration.test_unified_runtime import _real_pipeline_for_expired_risk_test
from tests.unit.test_plan_buy_suspension_contract import suspension_payload

from trade_plan_monitor.ai.daily_review import (
    DailyFieldBinding,
    DailySupplement,
    daily_source_clauses,
)
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.decision.official_close_revocation import CLOSE_REQUIRED, RULE_REVOKED
from trade_plan_monitor.domain.daily_plan_validation import (
    daily_draft_content_sha256,
    daily_draft_json,
)
from trade_plan_monitor.domain.plan_validation import PlanValidationResult
from trade_plan_monitor.domain.unified_plan_validation import BuySuspensionPlanDraft
from trade_plan_monitor.market_data.models import DailyBar, TradingDay
from trade_plan_monitor.runtime.daily_service import (
    DailyRuntimeEvaluationService,
    DailyRuntimeInputs,
)
from trade_plan_monitor.runtime.production import _unified_daily_required
from trade_plan_monitor.state.daily_review_store import confirm_daily_review, save_daily_draft
from trade_plan_monitor.state.models import FrozenRuleRecovery, OfficialCloseRuleWithdrawal
from trade_plan_monitor.state.official_close_revocation import (
    RECOVERY_REQUIRED,
    revocation_record_id,
    rule_revocation_blockers,
)
from trade_plan_monitor.state.repositories import PlanActivationBlockedError
from trade_plan_monitor.state.source_coverage_authority import read_version_coverage
from trade_plan_monitor.web.daily_service import mutate_daily
from trade_plan_monitor.web.idempotency import operation_hash
from trade_plan_monitor.web.plan_service import PersistentPlanWebLifecycle
from trade_plan_monitor.web.routers.daily_plans import DailySupplementCommand
from trade_plan_monitor.web.schemas import MutationContext

DAY = date(2026, 9, 24)
CLOSE = datetime(2026, 9, 24, 15, tzinfo=ZoneInfo("Asia/Shanghai"))
REVOCATION = {"trade_date": DAY.isoformat(), "price_fen": 2599}
PATH = "ordinary_rules[0].official_close_revocation"
RULE = "fixture-first-lot"


def draft_with_rule(rule_id, *, version=1, revocation=None, recovery=None):
    payload = suspension_payload()
    payload.update(version=version, buy_suspension=None, risk_branches=[])
    payload["ordinary_rules"][0].update(
        rule_id=rule_id, official_close_revocation=revocation, revocation_recovery=recovery,
    )
    return BuySuspensionPlanDraft.model_validate(payload)


def owner_source(draft):
    definition = draft.ordinary_rules[0].official_close_revocation
    threshold = Decimal(definition.price_fen) / 100
    directive = f"如果重新收盘跌破**{threshold:.2f}**，继续0股，取消左侧低吸计划。"
    rule = draft.ordinary_rules[0].model_copy(update={"official_close_revocation": None})
    bare = draft.model_copy(update={"ordinary_rules": (rule, *draft.ordinary_rules[1:])})
    source, mapping = source_mapping(bare)
    source += "\r\n" + directive + "\r\n"
    digest = daily_draft_content_sha256(draft)
    statements = daily_source_clauses(source)[len(mapping.clauses):]
    mapping = mapping.model_copy(update={
        "candidate_content_hash": digest,
        "clauses": (*mapping.clauses, *(row.model_copy(update={
            "disposition": "POLICY", "paths": (PATH,), "reason": "Exact reviewed fixture",
        }) for row in statements)),
    })
    missing = assess_source_coverage(draft, mapping, source, origin="HUMAN")
    parts = [row for row in missing.obligations if row.start >= source.index(directive)]
    assert len(parts) == 3 and all(row.state == "UNRESOLVED" for row in parts)
    supplement = DailySupplement(
        supplement_id="fixture-official-close-revocation",
        path=PATH, value=definition.model_dump(mode="json"), candidate_content_hash=digest,
        source_hash=missing.source_hash,
        obligation_id=parts[0].obligation_id, reason="Fixture confirms the dated whole-rule scope.",
    )
    binding = DailyFieldBinding(path=PATH, value=supplement.value, origin="HUMAN_SUPPLEMENT",
        unit="JSON", clause_ids=(), supplement_id=supplement.supplement_id)
    return source, mapping.model_copy(update={
        "bindings": (*mapping.bindings, binding), "supplements": (supplement,),
    })


def confirm(lifecycle, draft, source, mapping):
    if mapping.supplements:
        command = DailySupplementCommand(candidate_json=daily_draft_json(draft),
            content_hash=mapping.candidate_content_hash, supplements=mapping.supplements,
            expected_revision=0, source_text=source)
        mutate_daily(lifecycle, operation_name="SUPPLEMENT", command=command,
            context=MutationContext(request_id=uuid4().hex, idempotency_key=uuid4().hex),
            request_hash=operation_hash("DAILY_SUPPLEMENT", command))
    with lifecycle._unit_of_work() as work:
        version_id = save_daily_draft(work, draft, mapping=mapping, source_text=source,
                                      clock=lifecycle._clock)
        details = work.plans.get_version_details(version_id)
        proof = read_version_coverage(work, details).assessment
        assert proof.coverage_complete, proof.issues
        reviewed = confirm_daily_review(work, SimpleNamespace(
            plan_version_id=version_id, content_hash=details.content_hash,
            source_hash=details.source_hash, review_evidence_hash=details.review_evidence_hash,
            resolutions=(), expected_revision=0, coverage_evidence_hash=proof.evidence_hash,
            coverage_rules_version=proof.rules_version,
        ), clock=lifecycle._clock)
        work.commit()
        return reviewed.id


def write_close(work, plan, price, *, receipt, official, trade_date=DAY):
    work.history.upsert_daily_bars((DailyBar(
        symbol=plan.symbol, trade_date=trade_date, open_fen=2600, high_fen=2670, low_fen=2550,
        close_fen=price, volume_shares=100, amount_yuan=Decimal(2500),
        is_official=official, received_at=receipt,
    ),))


def activate(lifecycle, plan, revision):
    with lifecycle._unit_of_work() as work:
        work.plans.activate(plan, expected_revision=revision, validation=PlanValidationResult())
        work.commit()


@pytest.mark.parametrize("case", (
    "available", "fallback", "provisional", "pre-close", "future-receipt", "wrong-symbol", "closed",
))
def test_production_adapter_consumes_only_bound_raw_official_close(tmp_path, monkeypatch, case):
    now = CLOSE - timedelta(hours=1)
    lifecycle = PersistentPlanWebLifecycle(database_path=tmp_path / "revocation.sqlite3",
                                           clock=lambda: now)
    lifecycle._start_sync()
    try:
        draft = draft_with_rule(RULE, revocation=REVOCATION)
        plan = draft.to_executable()
        owner_id = confirm(lifecycle, draft, *owner_source(draft))
        activate(lifecycle, plan, 0)
        now = CLOSE + timedelta(days=1)
        with lifecycle._unit_of_work() as work:
            work.references.upsert_trading_days((TradingDay(
                exchange=plan.market, cal_date=DAY, is_open=case != "closed",
                previous_trade_date=DAY - timedelta(days=1),
            ),))
            work.commit()
        pipeline, _, _ = _real_pipeline_for_expired_risk_test(
            SimpleNamespace(now=now, plans=lifecycle), tmp_path, monkeypatch,
        )
        receipt_time = {"pre-close": CLOSE - timedelta(seconds=1),
                        "future-receipt": now + timedelta(seconds=1)}.get(case, now)
        symbol = plan.symbol
        if case == "wrong-symbol":
            symbol = ("1" if symbol[0] == "0" else "0") + symbol[1:]
        raw = DailyBar(symbol=symbol, trade_date=DAY, open_fen=2600,
            high_fen=2670, low_fen=2550, close_fen=2569, volume_shares=100,
            amount_yuan=Decimal(2500), is_official=case != "provisional", received_at=receipt_time)
        provider = type(pipeline.provider)
        requests = []

        def historical_daily_bars(_provider, symbol, start, end):
            requests.append((symbol, start, end))
            return [] if case in {"fallback", "wrong-symbol"} and len(requests) == 1 else [raw]

        monkeypatch.setattr(provider, "historical_daily_bars", historical_daily_bars)
        # This factor makes the nominal close and the adjusted close diverge.
        monkeypatch.setattr(provider, "daily_adjustment_factors",
                            lambda *_: ({DAY: Decimal(2), now.date(): Decimal(1)}, now))
        runtime = DailyRuntimeEvaluationService(lifecycle._unit_of_work,
            prepare_inputs=pipeline.prepare_daily_inputs, clock=lambda: now)
        result = asyncio.run(runtime.run_target(plan=plan, evaluated_at=now,
                                                official_trade_date=DAY))
        assert result.snapshot["signals"] == []
        if case == "fallback":
            assert requests[-1] == (plan.symbol, DAY, DAY) and len(requests) == 2
        verified = case in {"available", "fallback"}
        with lifecycle._unit_of_work() as work:
            identity = revocation_record_id(owner_id, RULE)
            receipt = work.daily.session.get(OfficialCloseRuleWithdrawal, identity)
            blockers = rule_revocation_blockers(work.daily.session, plan, owner_id, now)
            assert blockers == {RULE: RULE_REVOKED if verified else CLOSE_REQUIRED}
            if verified:
                assert json.loads(receipt.evidence_json)["official_close"]["close_fen"] == 2569
            else:
                assert receipt is None
    finally:
        lifecycle._stop_sync()


def test_rule_revocation_alone_enables_daily_acquisition():
    draft = draft_with_rule(RULE)
    raw = draft.executable_payload()
    ordinary = raw["ordinary_rules"][0]
    raw["ordinary_rules"] = [ordinary]
    raw["alert_rules"] = []
    ordinary.update(confirmation={"kind": "COMPLETED_BAR_CLOSE", "timeframe_minutes": 5},
        execution_window="CURRENT_SESSION",
        condition={"type": "MINUTE_CLOSE_BELOW", "timeframe_minutes": 5, "price_fen": 2700})
    plain = BuySuspensionPlanDraft.model_validate(raw).to_executable()
    assert not _unified_daily_required(plain)
    ordinary["official_close_revocation"] = REVOCATION
    guarded = BuySuspensionPlanDraft.model_validate(raw).to_executable()
    assert _unified_daily_required(guarded)


def test_durable_rule_withdrawal_and_exact_frozen_recovery(tmp_path):
    now = CLOSE - timedelta(hours=1)
    lifecycle = PersistentPlanWebLifecycle(database_path=tmp_path / "revocation.sqlite3",
                                           clock=lambda: now)
    lifecycle._start_sync()
    try:
        draft = draft_with_rule(RULE, revocation=REVOCATION)
        original = draft.to_executable()
        owner_id = confirm(lifecycle, draft, *owner_source(draft))
        activate(lifecycle, original, 0)
        identity = revocation_record_id(owner_id, RULE)

        now = CLOSE
        with lifecycle._unit_of_work() as work:
            work.daily.lock_symbol(original.symbol)
            work.references.upsert_trading_days((TradingDay(
                exchange=original.market, cal_date=DAY, is_open=True,
                previous_trade_date=DAY - timedelta(days=1),
            ),))
            write_close(work, original, 2569, receipt=CLOSE, official=False)
            assert rule_revocation_blockers(work.daily.session, original, owner_id, now,
                                            record=True) == {RULE: CLOSE_REQUIRED}
            assert work.daily.session.get(OfficialCloseRuleWithdrawal, identity) is None
            write_close(work, original, 2569, receipt=CLOSE, official=True)
            work.commit()
        runtime = DailyRuntimeEvaluationService(lifecycle._unit_of_work, clock=lambda: now)
        result = runtime.run_inputs(plan=original, inputs=DailyRuntimeInputs(
            evaluated_at=now, official_trade_date=DAY, series=None, session_dates=(DAY,),
            suspended_dates=(), quote=None, data_blockers=(),
        ))
        assert not result.snapshot["signals"]
        with lifecycle._unit_of_work() as work:
            row = work.daily.session.get(OfficialCloseRuleWithdrawal, identity)
            assert row is not None
            evidence_hash = row.evidence_hash
            assert work.positions.list_open_lots(original.symbol) == ()
        now += timedelta(days=1)
        with lifecycle._unit_of_work() as work:
            write_close(work, original, 2600, receipt=now, official=True)
            assert rule_revocation_blockers(work.daily.session, original, owner_id, now,
                                            record=True) == {RULE: RULE_REVOKED}
            assert work.daily.session.get(OfficialCloseRuleWithdrawal, identity).evidence_hash == (
                evidence_hash
            )
            work.commit()
        with pytest.raises(PlanActivationBlockedError, match=RULE_REVOKED):
            activate(lifecycle, original, 1)

        unbound = draft_with_rule("unbound-first-lot", version=2)
        confirm(lifecycle, unbound, *source_mapping(unbound))
        with pytest.raises(PlanActivationBlockedError, match=RECOVERY_REQUIRED):
            activate(lifecycle, unbound.to_executable(), 1)

        reviewed = draft_with_rule("reviewed-first-lot", version=3, recovery={
            "predecessor_plan_version_id": owner_id, "revocation_record_id": identity,
        })
        successor = confirm(lifecycle, reviewed, *source_mapping(reviewed))
        with lifecycle._unit_of_work() as work:
            frozen = work.daily.session.get(FrozenRuleRecovery, successor)
            assert frozen is not None
            frozen_hash = frozen.binding_hash
            frozen.binding_hash = "0" * 64
            work.commit()
        with pytest.raises(PlanActivationBlockedError, match=RECOVERY_REQUIRED):
            activate(lifecycle, reviewed.to_executable(), 1)
        with lifecycle._unit_of_work() as work:
            work.daily.session.get(FrozenRuleRecovery, successor).binding_hash = frozen_hash
            work.commit()
        activate(lifecycle, reviewed.to_executable(), 1)
        with lifecycle._unit_of_work() as work:
            assert work.plans.get_active(original.symbol).plan_version_id == successor
            assert work.daily.session.get(OfficialCloseRuleWithdrawal, identity).evidence_hash == (
                evidence_hash
            )
    finally:
        lifecycle._stop_sync()


def test_second_withdrawal_does_not_grant_unreviewed_multi_owner_recovery(tmp_path):
    now = CLOSE - timedelta(hours=1)
    lifecycle = PersistentPlanWebLifecycle(database_path=tmp_path / "revocation.sqlite3",
                                           clock=lambda: now)
    lifecycle._start_sync()
    try:
        def record(plan, owner_id):
            day = now.date()
            rule_id = plan.ordinary_rules[0].rule_id
            with lifecycle._unit_of_work() as work:
                work.daily.lock_symbol(plan.symbol)
                work.references.upsert_trading_days((TradingDay(
                    exchange=plan.market, cal_date=day, is_open=True,
                    previous_trade_date=day - timedelta(days=1),
                ),))
                write_close(work, plan, 2569, receipt=now, official=True, trade_date=day)
                assert rule_revocation_blockers(work.daily.session, plan, owner_id, now,
                                                record=True) == {rule_id: RULE_REVOKED}
                work.commit()
            return revocation_record_id(owner_id, rule_id)

        initial = draft_with_rule(RULE, revocation=REVOCATION)
        initial_id = confirm(lifecycle, initial, *owner_source(initial))
        activate(lifecycle, initial.to_executable(), 0)
        now = CLOSE
        first = record(initial.to_executable(), initial_id)

        second_date = DAY + timedelta(days=1)
        second = draft_with_rule("fixture-second-rule", version=2, revocation={
            **REVOCATION, "trade_date": second_date.isoformat(),
        }, recovery={"predecessor_plan_version_id": initial_id, "revocation_record_id": first})
        second_id = confirm(lifecycle, second, *owner_source(second))
        activate(lifecycle, second.to_executable(), 1)
        now = CLOSE + timedelta(days=1)
        second_withdrawal = record(second.to_executable(), second_id)

        successor = draft_with_rule("fixture-third-rule", version=3, recovery={
            "predecessor_plan_version_id": second_id, "revocation_record_id": second_withdrawal,
        })
        confirm(lifecycle, successor, *source_mapping(successor))
        with pytest.raises(PlanActivationBlockedError, match=RECOVERY_REQUIRED):
            activate(lifecycle, successor.to_executable(), 2)
        with lifecycle._unit_of_work() as work:
            assert work.plans.get_active(successor.symbol).plan_version_id == second_id
            assert work.daily.session.get(OfficialCloseRuleWithdrawal, first) is not None
            second_receipt = work.daily.session.get(OfficialCloseRuleWithdrawal, second_withdrawal)
            assert second_receipt is not None
    finally:
        lifecycle._stop_sync()
