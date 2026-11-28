"""Keep the X06 source economics and the current P2 review gap visible."""

import json
from datetime import date
from hashlib import sha256
from pathlib import Path

import pytest

from trade_plan_monitor.ai.daily_review import DailyMapping
from trade_plan_monitor.ai.p2_review import p2_review_issues
from trade_plan_monitor.ai.review import server_source_clauses
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.decision.p2_economics import calculate_economics
from trade_plan_monitor.domain.daily_plan_validation import (
    daily_draft_content_sha256,
    daily_draft_json,
    load_daily_draft_json,
)

FIXTURES = Path(__file__).parents[1] / "fixtures/plan_assurance"
SOURCE_SHA256 = "d6b7558bdaf1aab0345d9a130d0126a1d3c3ed26d68e9a64ed8c10cb6cd554e7"
WITNESS_CONTENT_SHA256 = "bc27f1b8fe9b704b7305b9a775ffe74a5520c6ae924b63468cca5b71c730f1e4"
SESSION = date(2026, 11, 2)


@pytest.fixture(scope="module")
def x06():
    source = (FIXTURES / "pma-x06-source.txt").read_bytes()
    assert len(source) == 3559 and sha256(source).hexdigest() == SOURCE_SHA256
    source_text = source.decode("utf-8")
    assert len(source_text) == 1743
    truth = json.loads((FIXTURES / "pma-x06-economics-truth.json").read_bytes())
    assert truth["case_id"] == "PMA-X06"
    assert truth["expected_case"] == "PASS_FOR_HUMAN_REVIEW"
    assert truth["manifest_frozen"] is False

    draft = load_daily_draft_json((FIXTURES / "pma-x06-witness.json").read_text(encoding="utf-8"))
    assert daily_draft_content_sha256(draft) == WITNESS_CONTENT_SHA256
    assert (draft.schema_version, draft.execution_version) == (8, "condition-plan-v4")
    plan = draft.to_executable()
    assert plan is not None
    rule, = plan.ordinary_rules
    return source_text, truth, draft, rule


def test_x06_required_economics_and_independent_evidence_match_retained_source(x06):
    source, truth, _, rule = x06
    relation = truth["relation"]
    evidence = truth["level_evidence"]
    assert relation["relation_id"] == "X06-REL-ECONOMICS-GATES"
    assert relation["operator"] == "ALL"
    assert relation["authority_granted"] is relation["evidence_verified_now"] is False
    assert relation["gross_substitution"] is relation["MA20_and_BOLL_middle_independent"] is False
    assert len(relation["evidence_spans"]) == 7
    assert len(evidence) == 4
    for span in (*relation["evidence_spans"], truth["confirmation"], *evidence):
        assert span["source_sha256"] == SOURCE_SHA256
        assert source[span["start"]:span["end"]] == span["quote"]

    economics = rule.pretrade_policy.economics
    assert economics.mode == "REQUIRED"
    assert economics.entry_price_mode == relation["entry_mode"]
    assert (economics.target_price_fen, economics.risk_price_fen) == (1200, 800)
    assert (relation["target_fen"], relation["risk_fen"]) == (1200, 800)
    assert relation["net_reward"] == {"comparator": "GTE", "value_fen": 500}
    assert relation["net_reward_risk_ratio"] == {"comparator": "GTE", "value": "2"}
    assert economics.gates.model_dump(mode="json") == {
        "min_net_reward_fen": 500,
        "min_reward_risk_ratio": "2",
    }
    expected_records = []
    for atom in evidence:
        assertion = atom["semantic_assertion"]
        assert assertion["verified_now"] is False
        assert assertion["future_independent_review_required"] is True
        expected_records.append({
            "level": assertion["role"],
            **{
                field: assertion[field]
                for field in ("dimension", "source", "excerpt", "as_of", "indicator")
            },
        })
    assert [row.model_dump(mode="json") for row in rule.pretrade_policy.level_evidence] == (
        expected_records
    )


def test_x06_fixed_candidate_preserves_the_missing_reviewed_level_references(x06):
    _, _, draft, _ = x06
    assert draft.levels.pressure is None
    assert draft.levels.risk_line_fen is None
    assert [(issue["code"], issue["path"]) for issue in p2_review_issues(draft)] == [
        ("P2_LEVEL_REFERENCE_MISMATCH", "ordinary_rules[0].pretrade_policy.economics"),
    ]


def test_x06_economics_prices_do_not_bind_pressure_zone_or_global_risk_line(x06):
    source, _, draft, rule = x06
    economics = rule.pretrade_policy.economics
    pressure = {
        "low_fen": economics.target_price_fen,
        "high_fen": economics.target_price_fen,
        "include_low": True,
        "include_high": True,
    }
    fields = {f"levels.pressure.{name}": value for name, value in pressure.items()}
    fields["levels.risk_line_fen"] = economics.risk_price_fen
    raw = json.loads(daily_draft_json(draft))
    raw["levels"].update(pressure=pressure, risk_line_fen=economics.risk_price_fen)
    trial = load_daily_draft_json(json.dumps(raw, ensure_ascii=False))
    trial_hash = daily_draft_content_sha256(trial)
    assert trial_hash != WITNESS_CONTENT_SHA256
    assert p2_review_issues(trial) == ()

    clauses = server_source_clauses(source)
    span = (1040, 1057)
    price_clause, = (clause for clause in clauses if (clause.start, clause.end) == span)
    assert price_clause.excerpt == "目标12.00元、风险8.00元，"
    mapping = DailyMapping.model_validate({
        "mapping_version": "daily-mapping-v1",
        "candidate_content_hash": trial_hash,
        "clauses": [
            {
                **clause.model_dump(),
                "disposition": "POLICY" if clause == price_clause else "UNRESOLVED",
                "paths": list(fields) if clause == price_clause else [],
                "reason": "X06 price binding probe",
            }
            for clause in clauses
        ],
        "bindings": [
            {
                "path": path, "value": value, "origin": "SOURCE_SEMANTIC",
                "unit": "FEN_FROM_YUAN" if path.endswith("_fen") else "JSON",
                "clause_ids": [price_clause.clause_id], "supplement_id": None,
            }
            for path, value in fields.items()
        ],
        "supplements": [],
    })
    assessment = assess_source_coverage(trial, mapping, source)
    assert {(issue.path, issue.code) for issue in assessment.issues if issue.path in fields} == {
        (path, "SOURCE_RELATION_MISMATCH") for path in fields
    }
    obligation, = (row for row in assessment.obligations if (row.start, row.end) == span)
    assert (obligation.state, obligation.paths) == ("UNRESOLVED", ())
    assert assessment.status == "BLOCKED"
    assert daily_draft_content_sha256(draft) == WITNESS_CONTENT_SHA256


@pytest.mark.parametrize(("price", "outcome", "reward", "loss", "blockers"), [
    (929, "PASS", 267378, 132418, ()),
    (930, "FAIL", 266378, 133418, ("ECONOMICS_GATE_UNMET",)),
])
def test_x06_exact_ratio_boundary_in_pure_economics(x06, price, outcome, reward, loss, blockers):
    _, _, draft, rule = x06
    result = calculate_economics(
        rule.pretrade_policy.economics, quantity=1000, entry_fen=price,
        symbol=draft.symbol, session=SESSION,
    )
    assert (result.outcome, result.net_reward_fen, result.planned_loss_fen, result.blockers) == (
        outcome, reward, loss, blockers,
    )
    assert reward >= 500
    assert (reward >= 2 * loss) is (outcome == "PASS")


@pytest.mark.parametrize("quantity", [500, 1000])
def test_x06_required_economics_block_entire_original_confirmation_range(x06, quantity):
    _, truth, draft, rule = x06
    confirmation = truth["confirmation"]["semantic_assertion"]
    close_range, close_ma20 = rule.condition.conditions
    assert rule.condition.type == confirmation["operator"] == "ALL"
    assert close_range.type == "DAILY_PRICE_IN_RANGE" and close_range.field == "close"
    assert close_range.offset == confirmation["offset"] == 0
    assert close_ma20.comparator == confirmation["close_ma20_comparator"] == "GTE"
    assert close_ma20.reference.indicator == "MA20"
    low, high = confirmation["low_fen"], confirmation["high_fen"]
    assert (low, high) == (980, 1020)
    assert close_range.range.model_dump(mode="json") == {
        "low_fen": low, "high_fen": high,
        "include_low": confirmation["include_low"], "include_high": confirmation["include_high"],
    }
    assert close_range.range.include_low and close_range.range.include_high

    results = [
        calculate_economics(
            rule.pretrade_policy.economics, quantity=quantity, entry_fen=price,
            symbol=draft.symbol, session=SESSION,
        )
        for price in range(low, high + 1)
    ]
    assert len(results) == 41
    assert all(result.quantity == quantity and result.outcome == "FAIL"
               and result.blockers == ("ECONOMICS_GATE_UNMET",) for result in results)
