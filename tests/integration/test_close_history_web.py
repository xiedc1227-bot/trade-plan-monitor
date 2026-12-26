"""Read-only history against an isolated local production composition."""

from tests.integration.test_completed_close_restart import (
    CLOSE,
    SYMBOL,
    activate,
    chain,  # noqa: F401
)

from trade_plan_monitor.runtime import close_coverage


def test_close_history_stays_local_and_observes_cutoff(chain, monkeypatch):  # noqa: F811
    with chain.client:
        assert chain.get("system/close-history")["rows"] == []
        activate(chain)
        ledger, calls = chain.ledger(), list(chain.sdk.calls)
        chain.now = CLOSE.replace(minute=4, second=59)
        row = chain.get("system/close-history")["rows"][0]
        assert row["dueCount"] == 0 and not row["missing"]
        chain.now = CLOSE.replace(minute=5)
        assert chain.get("system/close-history")["rows"] == [{
            "symbol": SYMBOL, "dueCount": 1, "missing": [CLOSE.date().isoformat()],
            "incomplete": [], "late": [], "unknownCalendar": [],
        }]

        def unavailable(*args):
            raise ValueError("sensitive local detail")

        monkeypatch.setattr(close_coverage, "audit_closes", unavailable)
        response = chain.client.get("/api/v1/system/close-history")
        assert response.status_code == 503
        assert "sensitive local detail" not in response.text
        assert chain.ledger() == ledger
        assert list(chain.sdk.calls) == calls
