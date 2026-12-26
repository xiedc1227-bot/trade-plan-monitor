"""Compare research input authority against both public reads on real simulation records."""

from datetime import timedelta

import pytest
from pydantic import ValidationError
from tests.integration.test_daily_plan_chain import FRIDAY, SYMBOL, Chain, activated_chain

from trade_plan_monitor.research.plan_inputs import PlanInputCommand, freeze_position
from trade_plan_monitor.research.report_store import ConfirmationRequired
from trade_plan_monitor.state.daily_models import DailyRecord
from trade_plan_monitor.state.models import TradingCalendar


def command(**overrides):
    return PlanInputCommand.model_validate(
        {
            "reportId": "38a17913-b7f0-433a-8c19-f99541160963",
            "reportHash": "a" * 64,
            "positionSource": "REGISTERED",
            "providerId": "00000000-0000-4000-8000-0000000000d5",
            "modelBindingHash": "b" * 64,
            "asOfTradeDate": FRIDAY.isoformat(),
            "inventoryRevision": 1,
            "currentQty": 900,
            "coreQty": 700,
            "maxQty": 1800,
            "costFen": None,
            "templateVersion": "cn-daily-plan-v1",
            **overrides,
        }
    )


def manual(**overrides):
    return command(positionSource="MANUAL", inventoryRevision=None, coreQty=None, **overrides)


def inventory(chain, day=FRIDAY):
    response = chain.client.get(
        "/api/v1/simulation-position-inventory",
        params={"symbol": SYMBOL, "asOfTradeDate": day.isoformat()},
    )
    assert response.status_code == 200, response.text
    return response.json()


def frozen(chain, request):
    with chain.plans._unit_of_work() as work:
        session = work.daily.session
        owner = session.info.get("buy_suspension_repository")
        result = freeze_position(session, SYMBOL, request, clock=lambda: chain.now)
        assert session.info.get("buy_suspension_repository") is owner
        assert not session.new and not session.dirty and not session.deleted
        return result


@pytest.mark.parametrize(
    "changes",
    [
        {"inventoryRevision": None},
        {"positionSource": "MANUAL", "inventoryRevision": 0},
        {"coreQty": None},
        {"coreQty": 1000},
        {"currentQty": 901},
        {"currentQty": 1900},
        {"coreQty": -100},
        {"tacticalQty": 100},
        {"maxQty": 0, "currentQty": 0, "coreQty": 0},
        {"maxQty": 1850},
        {"currentQty": "900"},
        {"currentQty": True},
        {"costFen": 12.3},
        {"asOfTradeDate": "2026-09-31"},
        {"templateVersion": "other"},
        {"sellableCore": 700},
        {"activationRevision": 1},
        {"current_qty": 900},
    ],
)
def test_plan_input_rejects_invalid_lots_and_forged_server_fields(changes):
    with pytest.raises(ValidationError):
        command(**changes)


def test_share_cap_must_fit_the_nine_digit_proposal_contract_before_freezing():
    assert command(maxQty=999_999_900).max_qty == 999_999_900
    with pytest.raises(ValidationError, match="maxQty"):
        command(maxQty=1_000_000_000)


@pytest.mark.parametrize(
    ("current", "cap", "expected"),
    [(0, 1800, 0), (100, 200, 100), (300, 1800, 300), (900, 1700, 500), (900, 1800, 600)],
)
def test_unregistered_core_target_is_capped_and_rounded_in_whole_lots(current, cap, expected):
    assert manual(currentQty=current, maxQty=cap).resolved_core == expected


def test_manual_holdings_never_initialize_a_ledger_and_registration_invalidates_them(tmp_path):
    with activated_chain(tmp_path) as chain:
        before = inventory(chain)["snapshot"]
        assert not before["known"] and before["revision"] == 0
        position = frozen(chain, manual(costFen=1234))
        assert position["inventoryRevision"] is None
        assert position["sellableCore"] is position["sellableTactical"] is None
        assert (position["coreQty"], position["tacticalQty"], position["costFen"]) == (
            600,
            300,
            1234,
        )
        override = command(positionSource="MANUAL", inventoryRevision=None, coreQty=0)
        assert frozen(chain, override)["coreQty"] == 0
        assert inventory(chain)["snapshot"] == before
        with pytest.raises(ConfirmationRequired):
            frozen(chain, command())
        chain.position(core=0, tactical=0)
        with pytest.raises(ConfirmationRequired):
            frozen(chain, manual(currentQty=0))
        row = inventory(chain)["snapshot"]
        assert row["known"] and row["totalQty"] == 0
        zero = frozen(chain, command(currentQty=0, coreQty=0))
        assert zero["inventoryRevision"] == row["revision"] == 1
        assert zero["currentQty"] == zero["coreQty"] == zero["tacticalQty"] == 0


def test_registered_split_and_both_revisions_match_server_authority(tmp_path):
    with activated_chain(tmp_path) as chain:
        chain.position(core=700, tactical=200)
        row = inventory(chain)["snapshot"]
        active = chain.client.get(f"/api/v1/plan-activation-states/{SYMBOL}").json()
        request = command(tacticalQty=200)
        assert (
            PlanInputCommand.model_validate(request.model_dump(mode="json", by_alias=True))
            == request
        )
        position = frozen(chain, request)
        assert position["coreQty"] == row["coreQty"] == 700
        assert position["tacticalQty"] == row["tacticalQty"] == 200
        assert position["inventoryRevision"] == row["revision"]
        assert position["sellableCore"] == row["sellableCore"] == 700
        assert position["sellableTactical"] == row["sellableTactical"] == 200
        assert position["activationRevision"] == active["revision"] == 1
        assert position["activePlanVersionId"] == active["planVersionId"] == chain.version["id"]
        for stale in [command(inventoryRevision=0), command(coreQty=600), command(currentQty=800)]:
            with pytest.raises(ConfirmationRequired):
                frozen(chain, stale)
        chain.post("plan-deactivations", {"symbol": SYMBOL, "expectedRevision": 1})
        after = frozen(chain, request)
        assert after == {**position, "activePlanVersionId": None, "activationRevision": 2}


def test_earlier_date_does_not_restore_old_quantities_or_guess_sellability(tmp_path):
    with activated_chain(tmp_path) as chain:
        chain.position(core=700, tactical=200)
        closed = FRIDAY + timedelta(days=1)
        with chain.plans._unit_of_work() as work:
            work.daily.session.add(TradingCalendar(exchange="SSE", cal_date=closed, is_open=False))
            work.commit()
        for day, reason in [
            (FRIDAY - timedelta(days=1), "CALENDAR_UNKNOWN"),
            (closed, "SESSION_CLOSED"),
        ]:
            actual = inventory(chain, day)
            position = frozen(chain, command(asOfTradeDate=day.isoformat()))
            assert actual["status"] == "CURRENT"
            assert actual["reason"] == position["inventoryReason"] == reason
            assert position["currentQty"] == actual["snapshot"]["totalQty"] == 900
            assert position["sellableCore"] is position["sellableTactical"] is None


def test_legacy_simulation_blocks_manual_and_registered_inputs(tmp_path):
    chain = Chain(tmp_path)
    with chain.client:
        assert frozen(chain, manual())["activationRevision"] == 0
        with chain.plans._unit_of_work() as work:
            work.daily.session.add(
                DailyRecord(
                    id="prior-ledger",
                    kind="REPORT",
                    symbol=SYMBOL,
                    lineage=SYMBOL,
                    revision=1,
                    payload_json="{}",
                    created_at=chain.now.isoformat(),
                    updated_at=chain.now.isoformat(),
                )
            )
            work.commit()
        actual = inventory(chain)
        assert actual["status"] == "UNSUPPORTED" and actual["snapshot"] is None
        for request in [command(), manual()]:
            with pytest.raises(ConfirmationRequired, match="UNSUPPORTED"):
                frozen(chain, request)
