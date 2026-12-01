"""Bind the retained X09 reminder purpose as an offline source quote."""

import json
from hashlib import sha256

import pytest
from tests.unit.test_unified_plan_domain import _assert_x09_truth_source, _schema11_x09, _x09_truth

from trade_plan_monitor.ai import source_coverage
from trade_plan_monitor.domain.daily_plan_validation import load_schema11_draft_json

_PURPOSE = (602, 608)
_CANDIDATE_HASH = "226c133fbe45b1328461dad7025bedc6d5aeb1ed4271299e4996b32a6a5a35c7"


def _analyze(raw, source, *, purpose_span=_PURPOSE):
    return source_coverage.analyze_x09_alert_purpose_offline(
        load_schema11_draft_json(json.dumps(raw)), source,
        source_sha256=sha256(source).hexdigest(), purpose_span=purpose_span,
    )


def test_x09_alert_purpose_binds_only_the_retained_quote_and_reminder():
    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    obligation, = (row for row in truth["obligations"] if row["id"] == "A-ALERT")
    assert obligation["obligation"] == "ADVISORY_ONLY_NO_SELL_OR_DEACTIVATION"
    result = _analyze(_schema11_x09(), source)
    alert = result.alert

    assert result.source_sha256 == truth["source"]["sha256"]
    assert result.candidate_content_hash == _CANDIDATE_HASH
    assert alert.span == tuple(obligation["span"]) == (588, 629)
    assert alert.trigger_span == (588, 599) and alert.reminder_span == (600, 619)
    assert alert.purpose_span == _PURPOSE
    assert alert.purpose_excerpt == source.decode()[slice(*_PURPOSE)] == "取消买入计划"
    assert alert.alert_path == "alert_rules[0]"
    assert alert.non_liquidation_span == (620, 628)
    assert (result.state, result.paths) == ("CONTEXT_VERIFIED", ())
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False


@pytest.mark.parametrize("span", [
    (588, 599), (600, 619), (620, 628), (302, 317), (602.0, 608),
], ids=["trigger", "reminder", "non-liquidation", "signal-invalidation", "non-integer"])
def test_x09_alert_purpose_rejects_wrong_span(span):
    _, source = _x09_truth()
    with pytest.raises(ValueError, match="exact retained X09 alert purpose span"):
        _analyze(_schema11_x09(), source, purpose_span=span)


@pytest.mark.parametrize("rewrite", ["保留买入计划", "取消卖出计划"])
def test_x09_alert_purpose_rejects_same_length_source_with_recomputed_hash(rewrite):
    _, source = _x09_truth()
    changed = source.replace("取消买入计划".encode(), rewrite.encode(), 1)
    assert changed != source and len(changed) == len(source)
    with pytest.raises(ValueError, match="retained X09 UTF-8 source and SHA-256"):
        _analyze(_schema11_x09(), changed)


def test_x09_alert_purpose_rejects_a_different_native_reminder():
    _, source = _x09_truth()
    raw = _schema11_x09()
    raw["alert_rules"][0]["condition"]["reference"]["value"] = "901"
    with pytest.raises(ValueError, match="candidate does not match the retained X09 daily alert"):
        _analyze(raw, source)


def test_x09_alert_purpose_rejects_another_candidate_with_the_same_reminder():
    _, source = _x09_truth()
    raw = _schema11_x09()
    raw["position"]["max_qty"] = 1100
    with pytest.raises(ValueError, match="exact retained X09 candidate content hash"):
        _analyze(raw, source)


def test_x09_alert_purpose_stays_outside_the_combined_source_result():
    _, source = _x09_truth()
    raw = _schema11_x09()
    draft = load_schema11_draft_json(json.dumps(raw))
    options = dict(source_sha256=sha256(source).hexdigest(), alert_span=(588, 629),
                   relationship_span=(433, 588), rsi_span=(528, 536))
    before = source_coverage.analyze_schema11_source_offline(draft, source, **options)
    purpose = _analyze(raw, source)
    after = source_coverage.analyze_schema11_source_offline(draft, source, **options)

    assert before == after
    assert after.alert == purpose.alert
    assert _PURPOSE in after.unverified_source_spans
