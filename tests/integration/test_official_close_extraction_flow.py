"""Synthetic symbol, isolated SQLite, and the actual review and execution APIs."""

from datetime import datetime, time, timedelta

from tests.integration.test_current_plan_api import coverage_review_payload, review_payload
from tests.integration.test_daily_plan_chain import FRIDAY, SH, SYMBOL, TUESDAY, WEDNESDAY, Chain
from tests.unit.test_official_close_extraction import SOURCE, candidate, simulate

from trade_plan_monitor.domain.daily_plan_validation import daily_draft_json
from trade_plan_monitor.state.models import TradingCalendar


def test_close_answer_survives_review_until_whole_exit_and_separate_reminders(tmp_path):
    source = SOURCE.replace("001234.SZ 深市主板", SYMBOL + " 沪市主板").replace(
        "2026-11-02", str(FRIDAY)
    )
    output = candidate()
    output.update(symbol=SYMBOL, market="SSE", effective_date=str(FRIDAY))
    extraction = simulate(output, source)
    assert not extraction.validation_issues
    chain = Chain(tmp_path)
    chain.plan = extraction.draft.to_executable()
    chain.now = datetime.combine(FRIDAY, time(10), SH)
    with chain.client as client:
        client.portal.call(
            client.app.state.plan_operation_service.record_plan_extraction, extraction
        )
        saved = chain.post(
            "plan-drafts",
            {
                "planJson": daily_draft_json(extraction.draft),
                "sourceText": source,
                "dailyMapping": extraction.daily_mapping.model_dump(mode="json"),
                "extractionId": str(extraction.request_id),
                "expectedRevision": 0,
            },
        )
        chain.version = saved
        assert not saved["canActivate"]
        assert "activation" not in saved
        page = client.get("/api/v1/plan-versions").json()
        summary = next(row for row in page["items"] if row["id"] == saved["id"])
        assert summary["createdAt"] == saved["createdAt"]
        assert summary["activation"] == {"mode": "FROM_TRADING_DAY", "trading_day": str(FRIDAY)}
        assert "planJson" not in summary and "sourceText" not in summary
        reviewed = chain.post("plan-review-confirmations", coverage_review_payload(client, saved))
        assert reviewed["canActivate"]
        chain.post(
            "plan-activations",
            review_payload(
                saved,
                reviewId=reviewed["reviewId"],
                reviewRevision=reviewed["revision"],
            ),
        )
        with chain.plans._unit_of_work() as work:
            for previous, session in zip(
                (FRIDAY - timedelta(days=1), FRIDAY, TUESDAY),
                (FRIDAY, TUESDAY, WEDNESDAY),
                strict=True,
            ):
                work.daily.session.add(
                    TradingCalendar(
                        exchange="SSE",
                        cal_date=session,
                        is_open=True,
                        previous_trade_date=previous,
                    )
                )
            work.commit()
        chain.position(core=700, tactical=200)
        chain.now = datetime.combine(FRIDAY, time(16), SH)
        series = chain.series(close=1124)
        evaluated = chain.evaluate(series=series, official=FRIDAY)
        assert evaluated.snapshot["signals"] == []
        assert evaluated.snapshot["risks"][0]["status"] == "CONFIRMED"
        assert evaluated.snapshot["risks"][0]["earliest_execution_date"] == str(TUESDAY)
        assert evaluated.snapshot["alerts"][0]["outcome"] == "SATISFIED"
        assert evaluated.snapshot["risk_action"]["core_qty"] == 0
        chain.now = datetime.combine(TUESDAY, time(10), SH)
        ready = chain.evaluate(series=series, price=1124)
        action = ready.snapshot["risk_action"]
        assert (action["core_qty"], action["tactical_qty"]) == (700, 200)
        chain.simulate(action, 700, status=422)
        receipt = chain.simulate(action, 900)
        assert receipt["side"] == "SELL"
        assert receipt["inventory"]["totalQty"] == 0
