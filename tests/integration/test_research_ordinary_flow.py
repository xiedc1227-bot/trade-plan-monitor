"""M4-06 offline proposal, full v14 extraction and daily execution checks."""

import asyncio
from datetime import datetime, time

import pytest
from research_proposal_fixture import (
    OfflineModel,
    configure,
    confirm,
    decisions,
    pending,
    read,
    submit_proposal,
    transfer,
)
from research_report_fixture import post, report_client
from sqlalchemy import delete
from test_research_snapshots import API, payload, wait_job
from test_research_snapshots import runtime as runtime
from tests.integration.test_a1_execution_session_open import _opening
from tests.integration.test_daily_a1_routes_runtime import (
    BREAKOUT,
    BULLISH,
    DAY_1,
    DAY_2,
    REFERENCE,
    START,
    _calendar,
    _evaluate,
)
from tests.integration.test_daily_plan_chain import SH, SYMBOL, Chain
from tests.integration.test_market_linkage_review import source_mapping
from tests.unit.test_ai_plan_extraction_v4 import _REQUEST_ID, _config, _StaticProvider

from trade_plan_monitor.ai.daily_review import build_daily_review
from trade_plan_monitor.ai.extraction import extract_plan
from trade_plan_monitor.ai.models import PlanExtractionStatus
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.ai.source_ordinary_plan import ordinary_plan_id
from trade_plan_monitor.domain.daily_hash import canonical
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_json, load_daily_draft_json
from trade_plan_monitor.market_data.daily_data import DailySeries
from trade_plan_monitor.research.ordinary_rules import (
    entry_quantities,
    ordinary_candidates,
    ordinary_draft,
)
from trade_plan_monitor.research.plan_inputs import ordinary_state
from trade_plan_monitor.state.daily_models import DailyRecord


def extraction_response(draft) -> str:
    """Emit a normal full v14 answer, never the compact official-close response."""
    _, mapping = source_mapping(draft)
    mapped = mapping.model_dump(mode="json")
    return canonical(
        dict(
            draft=draft.executable_payload(), clauses=mapped["clauses"], bindings=mapped["bindings"]
        )
    )


def ordinary_config(runtime, tmp_path):
    path = configure(runtime, tmp_path)
    runtime.research_configuration = runtime.research_configuration.model_copy(
        update={"ordinary_rules_enabled": True}
    )
    path.write_text(
        path.read_text("utf-8")
        .replace("proposal_enabled: true", "proposal_enabled: true\n  ordinary_rules_enabled: true")
        .replace("50000", "100000"),
        encoding="utf-8",
    )
    return path


def _extract(source, answer):
    return asyncio.run(
        extract_plan(
            request_id=_REQUEST_ID,
            source_text=source,
            provider=_StaticProvider(answer),
            config=_config().model_copy(
                update={
                    "prompt_version": "plan-extract-v14",
                    "max_input_chars": 100_000,
                }
            ),
        )
    )


@pytest.mark.parametrize(
    "tactical, purposes",
    [
        (0, ["A1", "A2"]),
        (600, ["SEVERE_EXIT", "REDUCE"]),
        (1200, ["SEVERE_EXIT", "REDUCE"]),
    ],
)
def test_ordinary_proposal_round_trip(runtime, tmp_path, tactical, purposes):
    with report_client(runtime, ordinary_config(runtime, tmp_path), OfflineModel()) as client:
        data = pending(client, coreQty=600, currentQty=600 + tactical)
        assert [item["purpose"] for item in data["candidates"]] == purposes
        if tactical == 0:
            subset = decisions(data)
            subset["excludedCandidateIds"] = [subset["selectedCandidates"].pop(0)["candidateId"]]
            post(client, f"plan-inputs/{data['inputId']}/confirm", subset, status=422)
        confirmed = confirm(client, data)
        result = read(client, wait_job(client, submit_proposal(client, confirmed)))
        assert result["importable"], result
        assert "仅演示严重风险与观察提醒" not in result["sectionB"]
        report = client.get(f"{API}/reports/{result['reportId']}").json()
        draft = ordinary_draft(report, data["position"], result["rules"])
        assert draft.plan_id == ordinary_plan_id(result["sectionA"])
        source, mapping = source_mapping(draft)
        assert result["sectionA"] == source == transfer(client, result)["sourceText"]
        assert not build_daily_review(draft, mapping, source).issues
        assert not assess_source_coverage(
            draft, mapping, source, rules_version="source-coverage-rules-v2"
        ).issues
        answer = extraction_response(draft)
        extracted = _extract(source, answer)
        assert extracted.status is PlanExtractionStatus.SUCCEEDED
        assert extracted.draft == load_daily_draft_json(daily_draft_json(draft))
        if tactical == 0:
            assert [rule.quantity for rule in draft.ordinary_rules] == [600, 600]
            for i in (0, 1):
                cap = f"ordinary_rules[{i}].execution_open_max_fen = 950"
                assert cap in source
                altered = source.replace(cap, cap[:-1] + "1")
                assert _extract(altered, answer).status is not PlanExtractionStatus.SUCCEEDED


def test_model_cannot_unlock_second_without_first(runtime, tmp_path):
    model = OfflineModel()
    model.edit = lambda data: data["choices"].pop(0)
    with report_client(runtime, ordinary_config(runtime, tmp_path), model) as client:
        view = confirm(client, pending(client, coreQty=600, currentQty=600))
        job = wait_job(client, submit_proposal(client, view))
        assert job["status"] == "FAILED" and job["errorCode"] == "RESEARCH_RESPONSE_INVALID"
        assert job["resultId"] is None


@pytest.mark.parametrize("field,value", [("high", 1101), ("low", 949), ("close", 1019)])
def test_decline_or_breakout_blocks_confirmed_buy(runtime, field, value):
    history = payload(runtime.now())["series"]
    history["bars"][-1][field] = value
    position = dict(coreQty=600, tacticalQty=0, maxQty=1800, activePlanVersionId=None)
    with runtime.research_sessions() as session:
        state = ordinary_state(session, position, DailySeries.model_validate(history))
        assert not state["entryAllowed"]
        assert not entry_quantities({**position, "ordinary": state})


def test_disabling_ordinary_invalidates_pending_confirmation(runtime, tmp_path):
    model = OfflineModel()
    config = ordinary_config(runtime, tmp_path)
    with report_client(runtime, config, model) as client:
        data = pending(client, coreQty=600, currentQty=600)
    runtime.research_configuration = runtime.research_configuration.model_copy(
        update={"ordinary_rules_enabled": False}
    )
    config.write_text(
        config.read_text("utf-8").replace(
            "ordinary_rules_enabled: true", "ordinary_rules_enabled: false"
        ),
        encoding="utf-8",
    )
    with report_client(runtime, config, model) as client:
        confirm(client, data, status=409)
        assert not model.calls


def _approved_plan(tactical=0, status="NONE"):
    report = dict(
        reportId="offline",
        symbol=SYMBOL,
        tradeDate=str(START),
        decision="BUY",
        confidence=80.0,
        directionalAllowed=True,
        snapshot={"identity": {"name": "示例股份"}},
    )
    position = dict(
        currentQty=600 + tactical,
        coreQty=600,
        tacticalQty=tactical,
        maxQty=1800,
        ordinary=dict(firstFill=status, riskExited=False, entryAllowed=True),
    )
    levels = [
        dict(
            structure="prior_low" if price < 2000 else "prior_high",
            priceFen=price,
            tradeDate=str(REFERENCE),
            direction="LT",
            volumeMultiple=None,
            levelId=f"level-{price}",
            evidenceRefs=[f"level-{price}", "atr"],
        )
        for price in (1880, 1920, 2100)
    ]
    rules = [
        dict(candidateId=f"candidate-{i}", **r)
        for i, r in enumerate(ordinary_candidates(levels, "BUY", position))
    ]
    draft = ordinary_draft(report, position, rules)
    source, mapping = source_mapping(draft)
    assert not build_daily_review(draft, mapping, source).issues
    assert not assess_source_coverage(
        draft, mapping, source, rules_version="source-coverage-rules-v2"
    ).issues
    return _extract(source, extraction_response(draft)).draft.to_executable()


def _start(chain, tactical=0, status="NONE"):
    chain.plan = _approved_plan(tactical, status)
    chain.now = datetime.combine(START, time(8), SH)
    chain.activate()
    calendar = _calendar(chain)
    chain.position(core=600, tactical=tactical)
    return calendar


def _close(chain, calendar, through, overrides):
    chain.now = datetime.combine(through, time(16), SH)
    return _evaluate(chain, calendar, through=through, overrides=overrides)


def _open(chain, calendar, day, prior, bars, *, price=1920, opening=1920, as_of=None):
    chain.now = datetime.combine(day, time(10), SH)
    return _evaluate(
        chain,
        calendar,
        through=prior,
        overrides=bars,
        official=False,
        price=price,
        session_open=_opening(chain, opening, day=as_of or day),
    )


def _chain(tmp_path):
    chain = Chain(tmp_path)
    path = tmp_path / "v14.yaml"
    path.write_text("ai:\n  accept_ai_clause_treatments: true\n", encoding="utf-8")
    chain.plans._config_path = path
    return chain


def test_both_open_caps_and_fill_dependency_survive_restart(tmp_path):
    chain = _chain(tmp_path)
    bars = {START: BULLISH, BREAKOUT: BULLISH}
    with chain.client:
        calendar = _start(chain)
        (first,) = _close(chain, calendar, START, bars)["signals"]
        assert first["rule_id"] == "A1" and first["planned_qty"] == 600
        (rejected,) = _open(chain, calendar, BREAKOUT, START, bars, opening=1921)["signals"]
        assert (
            not rejected["executable_qty"] and "A1_OPEN_PRICE_ABOVE_LIMIT" in rejected["blockers"]
        )
        chain.simulate(rejected, quantity=600, status=409)
        (ready,) = _open(chain, calendar, BREAKOUT, START, bars)["signals"]
        assert ready["executable_qty"] == 600
        receipt = chain.simulate(ready, actual_price_fen=1920)
        assert receipt["inventory"]["tacticalQty"] == 600
        with chain.plans._unit_of_work() as work:
            position = dict(
                positionSource="REGISTERED",
                activePlanVersionId=chain.version["id"],
                inventoryRevision=receipt["inventory"]["revision"],
                coreQty=600,
                tacticalQty=600,
                maxQty=1800,
            )
            history = payload(datetime(2026, 11, 2, 16, 30, tzinfo=SH))["series"]
            history["symbol"] = SYMBOL
            for bar in history["bars"]:
                bar["symbol"] = SYMBOL
            series = DailySeries.model_validate(history)
            ordinary = ordinary_state(work.daily.session, position, series, clock=lambda: chain.now)
            assert ordinary == {"firstFill": "COMPLETE", "riskExited": False, "entryAllowed": True}
            half = _approved_plan(600, ordinary["firstFill"])
            assert [(r.rule_id, r.quantity) for r in half.ordinary_rules] == [
                ("A2", 600),
                ("REDUCE", 600),
            ]
            assert half.ordinary_rules[0].execution_open_max_fen == 1920
            position["inventoryRevision"] += 1
            changed = ordinary_state(work.daily.session, position, series, clock=lambda: chain.now)
            assert changed["firstFill"] == "UNKNOWN"
        version = chain.version
    restarted = _chain(tmp_path)
    with restarted.client:
        restarted.version = version
        restarted.plan = chain.plan
        snapshot = _close(restarted, calendar, BREAKOUT, bars)
        assert {s["rule_id"] for s in snapshot["signals"]} == {"A1", "A2"}
        for kwargs, blocker in [
            ({"as_of": BREAKOUT}, "A1_OPEN_PRICE_UNVERIFIED"),
            ({"opening": 1921}, "A1_OPEN_PRICE_ABOVE_LIMIT"),
        ]:
            state = _open(restarted, calendar, DAY_1, BREAKOUT, bars, **kwargs)
            second = next(s for s in state["signals"] if s["rule_id"] == "A2")
            assert not second["executable_qty"] and blocker in second["blockers"]
            restarted.simulate(second, quantity=600, status=409)
        snapshot = _open(restarted, calendar, DAY_1, BREAKOUT, bars)
        second = next(s for s in snapshot["signals"] if s["rule_id"] == "A2")
        assert second["executable_qty"] == 600
        receipt = restarted.simulate(second, actual_price_fen=1920)
        assert receipt["inventory"]["totalQty"] == 1800
        restarted.simulate(second, quantity=600, status=409)


def _activate_half(chain, *, status=200):
    """Review and activate the half-position draft as the replacing plan version."""
    chain.plan = _approved_plan(600, "COMPLETE")
    assert [(r.rule_id, r.independent_signal.mode) for r in chain.plan.ordinary_rules] == [
        ("A2", "ONCE_PER_RULE"),
        ("REDUCE", "ONCE_PER_RULE"),
    ]
    original = chain.post

    def final(path, data, **kwargs):
        if path == "plan-activations":
            kwargs["status"] = status
        return original(path, data, **kwargs)

    chain.post = final
    try:
        return chain.activate(activation_revision=1)
    finally:
        del chain.post


def _half_second(snapshot, version_id):
    return [
        s
        for s in snapshot["signals"]
        if s["rule_id"] == "A2" and s["plan_version_id"] == version_id
    ]


def _reverse_first(chain, receipt):
    version_id = chain.version["id"]
    response = chain.client.get(f"/api/v1/trade-reconciliations/{version_id}")
    assert response.status_code == 200, response.text
    (entry,) = response.json()
    assert entry["action"] == "REVERSE" and entry["blocker"] is None
    assert entry["simulationId"] == receipt["simulationId"]
    result = chain.post(
        "trade-reconciliations",
        {
            "planVersionId": version_id,
            "causeId": entry["causeId"],
            "expectedCauseRevision": entry["causeRevision"],
            "expectedInventoryRevision": entry["inventoryRevision"],
            "quantity": entry["quantity"],
            "action": "REVERSE",
            "simulationId": entry["simulationId"],
            "reason": "误点确认，交易软件未成交",
        },
    )
    assert result["inventory"]["tacticalQty"] == 0


@pytest.mark.parametrize(
    "case",
    [
        "VALID",
        "REVERSED",
        "RECEIPT_MISSING_AT_CLOSE",
        "RECEIPT_MISSING_AT_OPEN",
        "FIRST_INVALIDATED_AT_OPEN",
    ],
)
def test_half_position_a2_requires_current_cross_version_first_fill(tmp_path, case):
    """F01: a ONCE_PER_RULE half-position A2 still rechecks the earlier A1 receipt."""
    chain = _chain(tmp_path)
    bars = {START: BULLISH, BREAKOUT: BULLISH}
    with chain.client:
        calendar = _start(chain)
        assert [s["rule_id"] for s in _close(chain, calendar, START, bars)["signals"]] == ["A1"]
        (ready,) = _open(chain, calendar, BREAKOUT, START, bars)["signals"]
        assert ready["rule_id"] == "A1" and ready["executable_qty"] == 600
        receipt = chain.simulate(ready, actual_price_fen=1920)
        assert receipt["inventory"]["tacticalQty"] == 600
        revision = receipt["inventory"]["revision"]
        original = chain.version["id"]
        if case == "REVERSED":
            _reverse_first(chain, receipt)
            _activate_half(chain, status=409)
            with chain.plans._unit_of_work() as work:
                assert work.daily.get(ready["signal_id"])["payload"]["state"] == "INVALIDATED"
                assert work.plans.get_active(SYMBOL).plan_version_id == original
                buys = [
                    row["id"]
                    for row in work.daily.list(symbol=SYMBOL, kind="SIMULATION")
                    if row["payload"]["side"] == "BUY"
                ]
                assert buys == [receipt["simulationId"]]
            return
        _activate_half(chain)
        half = chain.version["id"]
        assert half != original

        def drop_receipt():
            with chain.plans._unit_of_work() as work:
                work.daily.session.execute(
                    delete(DailyRecord).where(DailyRecord.id == receipt["simulationId"])
                )
                work.commit()

        if case == "RECEIPT_MISSING_AT_CLOSE":
            drop_receipt()
        closed = _close(chain, calendar, BREAKOUT, bars)
        if case == "RECEIPT_MISSING_AT_CLOSE":
            assert not _half_second(closed, half)
            return
        (confirmed,) = _half_second(closed, half)
        assert confirmed["planned_qty"] == 600
        if case == "RECEIPT_MISSING_AT_OPEN":
            drop_receipt()
        elif case == "FIRST_INVALIDATED_AT_OPEN":
            with chain.plans._unit_of_work() as work:
                row = work.daily.get(ready["signal_id"])
                work.daily.save(
                    row["id"],
                    kind="SIGNAL",
                    symbol=SYMBOL,
                    lineage=row["lineage"],
                    expected_revision=row["revision"],
                    payload={
                        **row["payload"],
                        "state": "INVALIDATED",
                        "simulated_qty": 0,
                        "executable_qty": 0,
                        "blockers": ["INVALIDATED"],
                    },
                )
                work.commit()
        (second,) = _half_second(_open(chain, calendar, DAY_1, BREAKOUT, bars), half)
        if case == "VALID":
            assert second["state"] == "READY" and second["executable_qty"] == 600
            filled = chain.simulate(second, actual_price_fen=1920)
            assert filled["inventory"]["totalQty"] == 1800
            chain.simulate(second, quantity=600, status=409)
            return
        assert not second["executable_qty"] and second["state"] != "READY"
        assert "ENTRY_ROUTE_UNVERIFIED" in second["blockers"]
        chain.simulate(second, quantity=600, status=409)
        inventory = chain.client.get(
            "/api/v1/simulation-position-inventory",
            params={"symbol": SYMBOL, "asOfTradeDate": str(DAY_1)},
        ).json()["snapshot"]
        assert inventory["totalQty"] == 1200 and inventory["revision"] == revision


@pytest.mark.parametrize(
    "breach,expected", [(1900, "ORDINARY_TECHNICAL"), (1850, "SEVERE_TECHNICAL")]
)
def test_two_close_stop_retains_core_and_severe_wins(tmp_path, breach, expected):
    chain = _chain(tmp_path)
    bars = {START: (1910, 1920, 1890, 1900, 1000), BREAKOUT: (1900, 1920, 1840, breach, 1000)}
    with chain.client:
        calendar = _start(chain, 1200, "UNKNOWN")
        _close(chain, calendar, START, bars)
        _close(chain, calendar, BREAKOUT, bars)
        snapshot = _open(chain, calendar, DAY_1, BREAKOUT, bars, price=breach)
        action = snapshot["risk_action"]
        assert action["branch"] == expected and action["tactical_qty"] == 1200
        quantity = 1800 if expected == "SEVERE_TECHNICAL" else 1200
        receipt = chain.simulate(action, quantity)
        assert receipt["inventory"]["totalQty"] == 1800 - quantity


def test_exit_blocks_new_entries_after_recovery(tmp_path):
    chain = _chain(tmp_path)
    bars = {START: (1870, 1880, 1850, 1860, 1000), BREAKOUT: BULLISH, DAY_1: BULLISH}
    with chain.client:
        calendar = _start(chain)
        _close(chain, calendar, START, bars)
        snapshot = _open(chain, calendar, BREAKOUT, START, bars, price=1860)
        receipt = chain.simulate(snapshot["risk_action"], 600)
        assert receipt["inventory"]["totalQty"] == 0
        _close(chain, calendar, BREAKOUT, bars)
        _close(chain, calendar, DAY_1, bars)
        recovered = _open(chain, calendar, DAY_2, DAY_1, bars)
        assert not recovered["signals"]
        assert "BUY_LOCKED_AFTER_RISK_EXIT" in recovered["data_blockers"]


def test_unfilled_first_entry_does_not_unlock_a2(tmp_path):
    chain = _chain(tmp_path)
    bars = {START: BULLISH, BREAKOUT: BULLISH}
    with chain.client:
        calendar = _start(chain)
        _close(chain, calendar, START, bars)
        _open(chain, calendar, BREAKOUT, START, bars, opening=1921)
        _close(chain, calendar, BREAKOUT, bars)
        snapshot = _open(chain, calendar, DAY_1, BREAKOUT, bars)
        (first,) = snapshot["signals"]
        assert first["rule_id"] == "A1" and first["state"] == "EXPIRED"
        assert not first["executable_qty"]


def test_unfilled_ordinary_exit_expires_without_carrying_forward(tmp_path):
    chain = _chain(tmp_path)
    bars = dict.fromkeys((START, BREAKOUT), (1910, 1920, 1890, 1900, 1000))
    with chain.client:
        calendar = _start(chain, 1200, "UNKNOWN")
        _close(chain, calendar, START, bars)
        _close(chain, calendar, BREAKOUT, bars)
        action = _open(chain, calendar, DAY_1, BREAKOUT, bars)["risk_action"]
        assert action["tactical_qty"] == 1200
        late = _open(chain, calendar, DAY_2, BREAKOUT, bars)
        ordinary = next(r for r in late["risks"] if r["kind"] == "ORDINARY_TECHNICAL")
        assert ordinary["status"] == "CLEAR"
        assert ordinary["blockers"] == ["ORDINARY_RISK_WINDOW_EXPIRED"]
        assert late["risk_action"]["status"] == "NONE"
        chain.simulate(action, 1200, status=409)
