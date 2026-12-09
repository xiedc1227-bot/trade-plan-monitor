"""Keep X05 preview estimates separate from strategy levels and approval gates."""

import json

import pytest
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256, WITNESS_CONTENT_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.daily_review import DailyMapping
from trade_plan_monitor.ai.p2_review import p2_review_issues
from trade_plan_monitor.ai.review import server_source_clauses
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.domain.daily_plan_validation import (
    daily_draft_content_sha256,
    load_daily_draft_json,
)
from trade_plan_monitor.domain.plan_codec import load_schema12_plan_json
from trade_plan_monitor.domain.plan_hash import schema12_plan_content_sha256


def test_x05_offline_source_binds_preview_estimates(schema12_plan):
    from trade_plan_monitor.ai.source_x05_offline import analyze_x05_preview_source_offline

    source = (FIXTURES / "pma-x05-source.txt").read_bytes()
    oracle = json.loads((FIXTURES / "pma-x05-preview-truth.json").read_bytes())
    rule, = schema12_plan.ordinary_rules
    preview = rule.pretrade_policy.economics
    assert preview.mode == "PREVIEW_ONLY" and rule.pretrade_policy.level_evidence == ()
    assert (preview.entry_price_mode, preview.target_price_fen, preview.risk_price_fen) == (
        oracle["entry_mode"], oracle["target_fen"], oracle["risk_fen"],
    )
    result = analyze_x05_preview_source_offline(schema12_plan, source)
    assert result.relation_id == oracle["relation_id"]
    assert result.spans == tuple((row["start"], row["end"]) for row in oracle["evidence_spans"])
    for row in oracle["evidence_spans"]:
        assert row["source_sha256"] == SOURCE_SHA256
        assert source.decode()[row["start"]:row["end"]] == row["quote"]
    assert result.source_sha256 == SOURCE_SHA256
    assert result.candidate_content_hash == schema12_plan_content_sha256(schema12_plan)
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False


@pytest.mark.parametrize("change", ["target", "risk", "pressure", "risk_line"])
def test_x05_offline_preview_rejects_reinterpreted_prices(schema12_payload, change):
    from trade_plan_monitor.ai.source_x05_offline import analyze_x05_preview_source_offline

    source = (FIXTURES / "pma-x05-source.txt").read_bytes()
    preview = schema12_payload["ordinary_rules"][0]["pretrade_policy"]["economics"]
    if change == "target":
        preview["target_price_fen"] = 1199
    elif change == "risk":
        preview["risk_price_fen"] = 801
    elif change == "pressure":
        schema12_payload["levels"]["pressure"] = {
            "low_fen": 1200, "high_fen": 1200, "include_low": True, "include_high": True,
        }
    else:
        schema12_payload["levels"]["risk_line_fen"] = 800
    plan = load_schema12_plan_json(json.dumps(schema12_payload))
    with pytest.raises(ValueError, match="retained X05 preview"):
        analyze_x05_preview_source_offline(plan, source)


@pytest.mark.parametrize("wrong", ["global-levels", "required-gate"])
def test_x05_formal_source_rejects_promoting_preview_evidence(wrong):
    source = (FIXTURES / "pma-x05-source.txt").read_bytes().decode()
    witness = (FIXTURES / "pma-x05-witness.json").read_bytes()
    original = load_daily_draft_json(witness)
    raw = json.loads(witness)
    if wrong == "global-levels":
        pressure = {"low_fen": 1200, "high_fen": 1200, "include_low": True, "include_high": True}
        raw["levels"].update(pressure=pressure, risk_line_fen=800)
        values = {f"levels.pressure.{key}": value for key, value in pressure.items()}
        values["levels.risk_line_fen"] = 800
        by_span = {(1181, 1198): values}
    else:
        policy = raw["ordinary_rules"][0]["pretrade_policy"]
        gates = {"min_net_reward_fen": 500, "min_reward_risk_ratio": "2"}
        policy["economics"].update(mode="REQUIRED", gates=gates)
        prefix = "ordinary_rules[0].pretrade_policy.economics"
        by_span = {
            (1139, 1156): {f"{prefix}.mode": "REQUIRED"},
            (1212, 1230): {f"{prefix}.gates.{key}": value for key, value in gates.items()},
        }
    trial = load_daily_draft_json(json.dumps(raw))
    trial_hash = daily_draft_content_sha256(trial)
    assert trial_hash != WITNESS_CONTENT_SHA256

    clauses = server_source_clauses(source)
    paths_by_clause = {
        clause.clause_id: by_span.get((clause.start, clause.end), {}) for clause in clauses
    }
    mapping = DailyMapping.model_validate({
        "mapping_version": "daily-mapping-v1",
        "candidate_content_hash": trial_hash,
        "clauses": [
            {
                **clause.model_dump(),
                "disposition": "POLICY" if paths_by_clause[clause.clause_id] else "UNRESOLVED",
                "paths": tuple(paths_by_clause[clause.clause_id]),
                "reason": "X05 preview binding probe",
            }
            for clause in clauses
        ],
        "bindings": [
            {
                "path": path, "value": value, "origin": "SOURCE_SEMANTIC",
                "unit": "FEN_FROM_YUAN" if path.startswith("levels.") and path.endswith("_fen")
                else "JSON",
                "clause_ids": [clause_id], "supplement_id": None,
            }
            for clause_id, values in paths_by_clause.items() for path, value in values.items()
        ],
        "supplements": [],
    })
    expected = {path for paths in by_span.values() for path in paths}
    assert len(mapping.bindings) == len(expected) == (5 if wrong == "global-levels" else 3)
    assessment = assess_source_coverage(trial, mapping, source)
    rejected = {issue.path for issue in assessment.issues
                if issue.code == "SOURCE_RELATION_MISMATCH"}
    assert expected <= rejected
    assert {
        (item.start, item.end, item.state, item.paths) for item in assessment.obligations
        if (item.start, item.end) in by_span
    } == {(start, end, "UNRESOLVED", ()) for start, end in by_span}
    assert assessment.status == "BLOCKED" and assessment.authority_granted is False
    assert [issue["code"] for issue in p2_review_issues(original)] == [
        "P2_LEVEL_EVIDENCE_REQUIRED", "P2_LEVEL_EVIDENCE_REQUIRED", "P2_LEVEL_REFERENCE_MISMATCH",
    ]
    assert daily_draft_content_sha256(original) == WITNESS_CONTENT_SHA256
