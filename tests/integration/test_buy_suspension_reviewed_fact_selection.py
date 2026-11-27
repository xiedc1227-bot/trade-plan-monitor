"""Schema10 daily exact testimony + guard on real isolated SQL/public review.

FIELD sources and explicit synthetic human evidence are engineering fixtures,
not original-source or automatic extraction acceptance. SDK HTTP is the existing
offline double; no user store, external provider or notification is exercised.
"""

from copy import deepcopy
from datetime import datetime, time, timedelta

import pytest
from tests.integration.test_daily_plan_chain import FRIDAY, TUESDAY, WEDNESDAY
from tests.integration.test_plan_buy_suspension_activation import (
    guard_draft,
    public_activate,
)
from tests.integration.test_plan_buy_suspension_recovery import advance, pipeline
from tests.integration.test_plan_buy_suspension_recovery import chain as chain
from tests.integration.test_plan_buy_suspension_simulation import command as simulation_command
from tests.integration.test_reviewed_fact_public_selection import _post, _profile
from tests.integration.test_reviewed_fact_target_authority import _check, _register
from tests.integration.test_reviewed_fact_target_registration import _command, _plan, _snapshot
from tests.integration.test_reviewed_fact_target_runtime import _signals

from trade_plan_monitor.decision.unified_lifecycle import confirm_signal
from trade_plan_monitor.market_data.daily_data import DailyExecutionQuote
from trade_plan_monitor.runtime.daily_service import DailyRuntimeInputs
from trade_plan_monitor.state.activation_history import resolve_buy_suspension_context
from trade_plan_monitor.state.source_coverage_store import SourceCoverageStore


def _prepare(chain, *, daily=True, scope="TRADE_DATE", guard="clear"):
    chain.plan = _plan(scope=scope, daily=daily)
    raw = chain.plan.model_dump(mode="python")
    # Exact one-shot ordinary rules: these fixtures must never rearm on refresh.
    for rule in raw["ordinary_rules"]:
        rule["independent_signal"] = {"mode": "ONCE_PER_RULE"}
    chain.plan = type(chain.plan).model_validate(raw)
    public_activate(chain, guard_draft(chain))
    chain.position(core=0, tactical=100)
    owner = pipeline(chain)
    chain.runtime = owner.daily_evaluations
    chain.now = chain.now.replace(hour=16, minute=35)
    if guard != "unknown":
        if guard == "latched":
            chain.sdk.breach = chain.now.replace(hour=9, minute=35, second=0, microsecond=0)
        row = advance(chain)
        assert row["state"].outcome == (
            "LATCHED" if guard == "latched" else "CLEAR_THROUGH_TARGET")
    _run(chain)
    return owner


def _run(chain, *, price=None):
    with chain.plans._unit_of_work() as work:
        context = resolve_buy_suspension_context(work.plans, chain.plan.symbol)
        guard = work.daily.get_buy_suspension(
            symbol=chain.plan.symbol, owner_plan_version_id=context.owner.id,
        ) if context.owner is not None else None
    quote = None if price is None else DailyExecutionQuote(
        symbol=chain.plan.symbol, price_fen=price, quote_at=chain.now, available_at=chain.now,
        evaluated_at=chain.now, tradable=True, special_state_verified=True, liquidity_available=True,
    )
    return chain.runtime.run_inputs(plan=chain.plan, inputs=DailyRuntimeInputs(
        evaluated_at=chain.now, official_trade_date=FRIDAY, series=chain.series(FRIDAY),
        session_dates=(FRIDAY, TUESDAY, WEDNESDAY), suspended_dates=(), quote=quote,
        data_blockers=(), buy_suspension_revision=None if guard is None else guard["revision"],
    ))


def _body(chain, index=0, *, owner="low-buy", **changes):
    return {**_command(chain, tradeDate=str(FRIDAY), **changes).model_dump(
        mode="json", by_alias=True), "conditionSelection": {
            "ownerKind": "ORDINARY_RULE", "ownerId": owner,
            "conditionPath": f"condition.conditions[{index}]"}}


def _public(chain, index=0, *, owner="low-buy", satisfied=True, revision=0,
            profile=1, client=None):
    return _post(chain, _body(chain, index, owner=owner,
        factId=f"{owner}-leaf-{index}", satisfied=satisfied, expectedRevision=revision),
        key=f"{owner}-{index}-{revision}-{satisfied}", profile=profile, client=client)


@pytest.mark.parametrize("profile", [1, 2])
def test_schema10_public_daily_a_and_negative_b_keep_exact_positions(chain, profile):
    _prepare(chain)
    with _profile(chain, profile) as client:
        a = _public(chain, profile=profile, client=client)
        assert a.status_code == 200, a.text
        assert _signals(chain) == ()
        b = _public(chain, 1, satisfied=False, profile=profile, client=client)
        assert b.status_code == 200, b.text
        assert _signals(chain) == ()
        positive = _public(chain, 1, revision=1, profile=profile, client=client)
        assert positive.status_code == 200, positive.text
    (signal,) = _run(chain).snapshot["signals"]
    assert [leaf["fact_ids"] for leaf in signal["evidence"][0]["children"]] == [
        [a.json()["id"]], [b.json()["id"]]]
    assert signal["side"] == "BUY" and signal["planned_qty"] == 100
    assert _check(chain, signal["signal_id"])
    with chain.plans._unit_of_work() as work:
        fact = work.daily.get(a.json()["id"])["payload"]
        target = fact["reviewed_fact_target"]
        assert target["plan_version_id"] == chain.version["id"]
        assert target["content_hash"] == chain.version["contentHash"]
        assert target["owner_id"] == "low-buy"
        assert target["condition_path"] == "condition.conditions[0]"
        assert "reviewed_fact_observation" not in fact
    before = _snapshot(chain)
    with _profile(chain, profile) as client:
        replay = _public(chain, 1, revision=1, profile=profile, client=client)
    assert replay.status_code == 200 and replay.json() == positive.json()
    assert _snapshot(chain) == before
    _run(chain)
    assert len(_signals(chain)) == 1


def test_schema10_actual_runtime_consumes_privately_registered_daily_targets(chain):
    _prepare(chain)
    a = _register(chain, 0, tradeDate=str(FRIDAY))
    assert _run(chain).snapshot["signals"] == []
    b = _register(chain, 1, tradeDate=str(FRIDAY))
    (signal,) = _run(chain).snapshot["signals"]
    assert [leaf["fact_ids"] for leaf in signal["evidence"][0]["children"]] == [
        [a["id"]], [b["id"]]]
    assert _check(chain, signal["signal_id"])


def test_schema10_daily_confirmation_accepts_only_exact_native_fact_owner(chain):
    _prepare(chain)
    rows = [_register(chain, index, tradeDate=str(FRIDAY)) for index in range(2)]
    facts = tuple({"id": row["id"], **row["payload"]} for row in rows)
    rule = chain.plan.ordinary_rules[0]
    kwargs = dict(series=chain.series(FRIDAY), facts=(), previous=(),
        session_dates=(FRIDAY,), plan_version_id=chain.version["id"],
        review_id=None, buy_suspension_allowed=True, _condition_facts=facts)
    # Use the actual original review, not a manufactured current owner.
    with chain.plans._unit_of_work() as work:
        kwargs["review_id"] = work.plans.get_version_details(chain.version["id"]).review_id
    owner = (chain.plan, chain.version["id"], "ORDINARY_RULE", rule.rule_id)
    assert confirm_signal(chain.plan, rule, **kwargs, _fact_owner=owner) is not None
    assert confirm_signal(chain.plan, rule, **kwargs,
        _fact_owner=(chain.plan, "wrong-version", "ORDINARY_RULE", rule.rule_id)) is None


@pytest.mark.parametrize("guard", ["clear", "unknown", "latched"])
def test_schema10_daily_manual_buy_obeys_guard_while_sell_is_independent(chain, guard):
    _prepare(chain, guard=guard)
    for owner in ("low-buy", "sell-other"):
        for index in range(2):
            response = _public(chain, index, owner=owner)
            assert response.status_code == 200, response.text
    result = _run(chain)
    signals = result.snapshot["signals"]
    assert {signal["side"] for signal in signals} == (
        {"BUY", "SELL"} if guard == "clear" else {"SELL"})
    assert all(_check(chain, signal["signal_id"]) for signal in signals)
    if guard != "clear":
        assert result.snapshot["buy_suspension_blocker"] == (
            "BUY_SUSPENSION_LATCHED" if guard == "latched" else "BUY_SUSPENSION_UNVERIFIED")


@pytest.mark.parametrize("damage", ["content", "date", "path", "owner", "alert", "risk"])
def test_schema10_wrong_public_binding_has_zero_fact_audit_effect(chain, damage):
    _prepare(chain)
    body = _body(chain)
    if damage == "content":
        body["contentHash"] = "0" * 64
    elif damage == "date":
        body["tradeDate"] = "2026-09-17"
    elif damage == "path":
        body["conditionSelection"]["conditionPath"] = "condition.conditions[99]"
    elif damage == "owner":
        body["conditionSelection"]["ownerId"] = "absent-owner"
    else:
        body["conditionSelection"]["ownerKind"] = (
            "ALERT_RULE" if damage == "alert" else "RISK_BRANCH")
    before = _snapshot(chain)
    response = _post(chain, body)
    assert response.status_code in {409, 422}, response.text
    assert _snapshot(chain) == before


def test_schema10_actual_original_fact_recheck_rejects_changed_stored_target(chain):
    _prepare(chain)
    receipts = [_public(chain, index) for index in range(2)]
    assert all(response.status_code == 200 for response in receipts)
    (signal,) = _run(chain).snapshot["signals"]
    assert _check(chain, signal["signal_id"])
    with chain.plans._unit_of_work() as work:
        row = work.daily.get(receipts[0].json()["id"])
        payload = deepcopy(row["payload"])
        payload["reviewed_fact_target"]["condition_path"] = "condition.conditions[1]"
        work.daily.save(row["id"], kind="FACT", symbol=row["symbol"], lineage=row["lineage"],
            expected_revision=row["revision"], payload=payload)
        work.commit()
    assert not _check(chain, signal["signal_id"])


def test_schema10_current_review_is_required_for_daily_selection(chain):
    _prepare(chain)
    with chain.plans._unit_of_work() as work:
        store = SourceCoverageStore(work.daily.session)
        old = store.latest(chain.version["id"])
        store.append(chain.version["id"], old.assessment, inputs=old.inputs,
            expected_revision=old.revision, command_id="new-unreviewed-coverage", now=chain.now)
        work.commit()
    before = _snapshot(chain)
    response = _public(chain)
    assert response.status_code == 422, response.text
    assert _snapshot(chain) == before


@pytest.mark.parametrize(("field", "value"), [
    ("daily_evidence", None),
    ("official_trade_date", str(FRIDAY - timedelta(days=1))),
    ("plan_version_id", "different-version"),
    ("review_id", "different-review"),
])
def test_schema10_daily_selection_requires_exact_observation_head(chain, field, value):
    _prepare(chain)
    with chain.plans._unit_of_work() as work:
        head = work.daily.get("evaluation-head-" + chain.plan.symbol)
        work.daily.save(head["id"], kind="EVALUATION", symbol=head["symbol"],
            lineage=head["lineage"], expected_revision=head["revision"],
            payload={**head["payload"], field: value})
        work.commit()
    before = _snapshot(chain)
    response = _public(chain)
    assert response.status_code == 422, response.text
    assert _snapshot(chain) == before


def test_schema10_facts_do_not_transfer_to_another_reviewed_version(chain):
    _prepare(chain)
    predecessor = chain.version
    for index in range(2):
        response = _public(chain, index, owner="sell-other")
        assert response.status_code == 200, response.text
    (signal,) = _run(chain).snapshot["signals"]
    assert signal["side"] == "SELL" and _check(chain, signal["signal_id"])

    public_activate(chain, guard_draft(chain, version=2))
    assert chain.version["id"] != predecessor["id"]
    assert chain.version["contentHash"] == predecessor["contentHash"]
    (retained,) = _run(chain).snapshot["signals"]
    assert retained["signal_id"] == signal["signal_id"]
    assert retained["plan_version_id"] == predecessor["id"] and retained["executable_qty"] == 0
    assert "SUCCESSOR_EQUIVALENCE_REVIEW_REQUIRED" in retained["blockers"]
    before = _snapshot(chain)
    response = _post(chain, _body(
        chain, owner="sell-other", planVersionId=predecessor["id"],
        contentHash=predecessor["contentHash"], factId="stale-predecessor",
    ), key="schema10-stale-predecessor")
    assert response.status_code in {409, 422}, response.text
    assert _snapshot(chain) == before


def test_schema10_reviewed_daily_sell_supports_isolated_simulation(chain):
    _prepare(chain)
    for index in range(2):
        response = _public(chain, index, owner="sell-other")
        assert response.status_code == 200, response.text
    (signal,) = _run(chain).snapshot["signals"]
    assert signal["side"] == "SELL" and _check(chain, signal["signal_id"])
    chain.now = datetime.combine(TUESDAY, time(9, 35), chain.now.tzinfo)
    (executable,) = _run(chain, price=2600).snapshot["signals"]
    assert executable["signal_id"] == signal["signal_id"]
    assert executable["executable_qty"] == 100
    command = simulation_command(chain, executable).model_dump(mode="json", by_alias=True)
    receipt = chain.post("simulated-trades", command, key="schema10-reviewed-daily-sell")
    assert receipt["quantity"] == 100 and receipt["inventory"]["totalQty"] == 0
    with chain.plans._unit_of_work() as work:
        consumed = work.daily.get(signal["signal_id"])["payload"]
        assert consumed["state"] == "SIMULATED" and consumed["simulated_qty"] == 100


@pytest.mark.parametrize("daily,scope", [(False, "TRADE_DATE"), (True, "SIGNAL")])
def test_schema10_manual_minute_and_signal_scope_remain_rejected(chain, daily, scope):
    _prepare(chain, daily=daily, scope=scope)
    before = _snapshot(chain)
    response = _public(chain)
    assert response.status_code == 422, response.text
    assert _snapshot(chain) == before
