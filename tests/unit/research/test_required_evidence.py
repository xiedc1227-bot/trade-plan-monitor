"""Any missing required metric blocks direction, including on frozen legacy snapshots."""

import json
from copy import deepcopy

import pytest
from test_candidates import _market
from test_report import _document, _reply

from trade_plan_monitor.research import candidates
from trade_plan_monitor.research.adapter import restore_research
from trade_plan_monitor.research.report import build_report_prompt, finalize_report


def _legacy(document):
    """Restore the verdict that the earlier thresholds saved for 7/8 coverage."""
    document["quality"].update(maxConclusionStrength="medium", directionalConclusionAllowed=True)
    return document


def _overstated(document):
    """Claim full coverage although the snapshot has no such observation."""
    quality = _legacy(document)["quality"]
    quality.update(
        coveredMetrics=sorted(quality["requiredMetrics"]),
        missingMetrics=[],
        coverageRatio=1.0,
        qualityFlags=[],
        warnings=[],
    )
    return document


@pytest.mark.parametrize("prepare", [lambda d: d, _legacy, _overstated], ids=["new", "old", "bad"])
@pytest.mark.parametrize("decision", ["BUY", "SELL", "HOLD"])
@pytest.mark.parametrize(("confidence", "expected"), [(90, 35), (20, 20)])
def test_one_missing_metric_blocks_direction(sample, prepare, decision, confidence, expected):
    document = _document(sample, omit=("company",))
    assert document["quality"]["coverageRatio"] == 7 / 8
    assert len(document["quality"]["missingMetrics"]) == 1
    assert document["quality"]["maxConclusionStrength"] == "none"
    assert not document["quality"]["directionalConclusionAllowed"]
    document = prepare(document)
    before = deepcopy(document)

    prompt = build_report_prompt(document, 100_000)
    quality = json.loads(prompt.evidence)["quality"]
    assert quality["max_conclusion_strength"] == "none"
    assert not quality["directional_conclusion_allowed"]
    assert quality["quality_score"] == before["quality"]["qualityScore"]

    reply = {**_reply(document, sample), "decision": decision, "confidence": confidence}
    result = finalize_report(document, reply, prompt.evidence_ids)
    assert (result["rawDecision"], result["rawConfidence"]) == (decision, confidence)
    assert (result["decision"], result["confidence"]) == ("HOLD", expected)
    assert not result["directionalAllowed"]
    assert "insufficient_coverage" in result["gateReasons"]
    assert document == before


def test_full_coverage_keeps_its_saved_quality_and_direction(sample):
    document = _document(sample)
    assert document["quality"]["missingMetrics"] == []
    quality = restore_research(document).quality
    assert quality.max_conclusion_strength == document["quality"]["maxConclusionStrength"]
    assert quality.quality_flags == document["quality"]["qualityFlags"]
    prompt = build_report_prompt(document, 100_000)
    result = finalize_report(document, _reply(document, sample), prompt.evidence_ids)
    assert (result["decision"], result["confidence"]) == ("BUY", 90)
    assert result["directionalAllowed"]


@pytest.mark.parametrize("decision", ["BUY", "SELL", "HOLD"])
@pytest.mark.parametrize("extra", [{}, {"ordinary": {"enabled": True}}], ids=["off", "ordinary"])
def test_legacy_snapshot_offers_only_reminders(monkeypatch, decision, extra):
    report, snapshot = _market()
    report.update(decision=decision, rawDecision=decision)
    evidence, quality = snapshot["evidence"], snapshot["quality"]
    evidence["observations"] = [
        item for item in evidence["observations"] if item["metric"] != "company.name"
    ]
    required = set(quality["requiredMetrics"])
    covered = required & {item["metric"] for item in evidence["observations"]}
    assert "company.name" in required - covered
    quality.update(
        coveredMetrics=sorted(covered),
        missingMetrics=sorted(required - covered),
        coverageRatio=len(covered) / len(required),
    )
    _legacy(snapshot)
    before = deepcopy(snapshot)
    monkeypatch.setattr(
        candidates, "ordinary_candidates", lambda *_: pytest.fail("ordinary rules were reached")
    )

    rules = candidates.build_candidates(report, snapshot, {"currentQty": 900, **extra})
    assert [(r["direction"], r["purpose"], r["quantity"]) for r in rules] == [
        ("LT", "REMINDER", 0),
        ("GT", "REMINDER", 0),
    ]
    assert snapshot == before
