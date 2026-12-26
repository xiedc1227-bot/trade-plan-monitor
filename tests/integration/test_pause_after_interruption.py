"""Offline proof of the long interruption gate on the installed v2 application."""

from datetime import timedelta

from sqlalchemy import text
from tests.integration import test_completed_close_restart as closes
from tests.integration.test_completed_close_restart import (
    CLOSE,
    SYMBOL,
    activate,
)

chain = closes.chain
REVIEW = "/api/v1/system/interruption-review"
PAUSE = "INTERRUPTION_REVIEW_REQUIRED"


def _liveness(chain):
    with chain.plans._unit_of_work() as work:
        return work.daily.session.execute(text(
            "SELECT last_alive_at, revision FROM runtime_liveness"
        )).one()


def _interrupt(chain):
    with chain.client:
        activate(chain)
        chain.evaluate_close()
        assert chain.client.get(REVIEW).status_code == 409
        before = chain.ledger()
        # Move only the synthetic heartbeat just beyond the strict threshold.
        with chain.plans._unit_of_work() as work:
            work.daily.session.execute(text("UPDATE runtime_liveness SET last_alive_at=:at"),
                                       {"at": (CLOSE - timedelta(hours=120)).isoformat()})
            work.commit()
    return before


def _post(chain, fingerprint):
    return chain.client.post(REVIEW, json={
        "fingerprint": fingerprint, "confirmation": "CONFIRM_INTERRUPTION_REVIEW",
    })


def _paused(chain, before):
    for path in ("health", "dashboard"):
        status = chain.get(path)["runtimeStatus"]
        assert (status["mode"], status["reasonCode"]) == ("BLOCKED", PAUSE)
        scope, = [s for s in status["scopes"] if s["kind"] == "PLAN"]
        assert (scope["status"], scope["reasonCode"], scope["readOnly"]) == ("BLOCKED", PAUSE, True)
    row, = chain.get("dashboard")["symbols"]
    assert not row["currentActionable"] and row["availability"] == "CACHED"
    assert row["closeOverview"]["nextJudgment"] is None
    assert chain.get(f"plan-activation-states/{SYMBOL}")["active"]
    assert chain.get(f"plan-versions/{chain.version['id']}")["id"] == chain.version["id"]
    inventory = chain.get(f"simulation-position-inventory?symbol={SYMBOL}&asOfTradeDate=2026-12-18")
    assert inventory["snapshot"]["totalQty"] == 600
    assert chain.get("system/close-history")["rows"][0]["missing"] == []
    assert chain.ledger() == before
    assert not chain.sdk.calls
    assert chain.composition._runtime._heartbeat_task is None


def test_long_outage_preserves_business_state_through_confirmation_and_restart(chain):  # noqa: F811
    before = _interrupt(chain)
    when = CLOSE + timedelta(microseconds=1)
    with chain.restart(when=when):
        _paused(chain, before)
        heartbeat = _liveness(chain)
        preview = chain.get("system/interruption-review")
        assert not preview["confirmed"]
        assert preview["plans"][0]["planVersionId"] == chain.version["id"]
        assert _post(chain, "0" * 64).status_code == 409
        missing = chain.client.post(REVIEW, json={"fingerprint": preview["fingerprint"]})
        assert missing.status_code in (400, 422)
        for route in (
            "system/legacy-plan-invalidation", "plan-deactivations", "simulated-trades",
            "simulation-position-confirmations", "trade-reconciliations",
        ):
            assert chain.client.post("/api/v1/" + route, json={}).status_code == 409
        assert _liveness(chain) == heartbeat

    with chain.restart(when=CLOSE.replace(hour=18)):
        _paused(chain, before)
        assert _liveness(chain) == heartbeat
        response = _post(chain, preview["fingerprint"])
        assert response.status_code == 200 and response.json() == {"restartRequired": True}
        assert _post(chain, preview["fingerprint"]).status_code == 409
        assert chain.get("system/interruption-review")["confirmed"]
        _paused(chain, before)
        assert _liveness(chain) == heartbeat

    with chain.restart(when=CLOSE.replace(hour=19)):
        assert chain.get("health")["runtimeStatus"]["reasonCode"] != PAUSE
        assert _liveness(chain).revision > heartbeat.revision
        assert chain.get(f"plan-activation-states/{SYMBOL}")["active"]
        assert chain.ledger() == before
        assert _post(chain, preview["fingerprint"]).status_code == 409
