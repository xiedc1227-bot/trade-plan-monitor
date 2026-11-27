"""Independent checks for the retained X02 extraction case."""

import json
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from tests.unit.test_explicit_conditions import SHANGHAI, _bar

from trade_plan_monitor.decision.unified_conditions import evaluate_unified_condition
from trade_plan_monitor.domain.plan_codec import dump_plan_json, load_plan_json
from trade_plan_monitor.domain.plan_hash import unified_plan_content_sha256

_FIXTURES = Path(__file__).parents[1] / "fixtures/plan_assurance"
_SOURCE_SHA256 = "de189ccc330601cdb9349f295497f388483dc847f6ee2ee9c18794b63ed11b28"
_SUPPLEMENT_PATHS = {
    "/ordinary_rules/0/rule_id", "/ordinary_rules/1/rule_id", "/risk_branches/0/rule_id",
    "/ordinary_rules/0/status", "/ordinary_rules/1/status", "/ordinary_rules/1/invalidation",
}


@pytest.fixture
def x02():
    truth = json.loads((_FIXTURES / "pma-x02-truth.json").read_bytes())
    return (
        truth,
        (_FIXTURES / truth["source"]["filename"]).read_bytes(),
        (_FIXTURES / truth["candidate"]["filename"]).read_bytes(),
    )


def _at(document, path):
    for key in path.removeprefix("/").split("/"):
        document = document[int(key)] if isinstance(document, list) else document[key]
    return document


def _condition_graph(node):
    kind = node["type"]
    if kind in {"ALL", "ANY"}:
        return [kind, *(_condition_graph(child) for child in node["conditions"])]
    return kind


def _assert_source(truth, raw):
    source = truth["source"]
    assert sha256(raw).hexdigest() == source["sha256"] == _SOURCE_SHA256, "X02 source hash"
    text = raw.decode(source["encoding"])
    assert len(raw) == source["utf8_bytes"]
    assert len(text) == source["codepoints"]
    assert source["partitions"] == {}
    ids = [obligation["id"] for obligation in truth["source_obligations"]]
    assert len(ids) == len(set(ids))
    spans = []
    for obligation in truth["source_obligations"]:
        assert obligation["anchors"], obligation["id"]
        for start, end, quote in obligation["anchors"]:
            assert 0 <= start < end <= len(text) and text[start:end] == quote, obligation["id"]
            spans.append((start, end))
    previous_end = 0
    for start, end in sorted(spans):
        assert start >= previous_end and not text[previous_end:start].strip(), "X02 span coverage"
        previous_end = end
    assert not text[previous_end:].strip(), "X02 span coverage"


def _assert_evidence_ownership(truth):
    assert _SUPPLEMENT_PATHS.isdisjoint(truth["product_defaults"])
    for obligation in truth["source_obligations"]:
        for path in obligation["candidate_fields"]:
            assert not any(path == field or field.startswith(path + "/")
                           for field in _SUPPLEMENT_PATHS), f"human evidence claimed by {path}"
    supplements = truth["human_supplements"]
    assert supplements["evidence"] == "HUMAN_SUPPLEMENT"
    assert set(supplements["candidate_fields"]) == _SUPPLEMENT_PATHS
    assert set(supplements) == {"evidence", "candidate_fields", "sell_invalidation"}
    assert supplements["sell_invalidation"] == {
        "cancel_pending_on_risk_or_reviewed_invalidation": True,
        "preserve_completed_fills": True,
    }
    confirmation = truth["human_confirmations"]["X02-R06"]
    assert confirmation == {
        "evidence": "USER_CONFIRMATION",
        "carry_remainder_after": ["SUSPENSION", "TRADING_RESTRICTION", "PARTIAL_FILL"],
        "later_tradable_quantity": "MIN(REMAINING, VERIFIED_SELLABLE)",
        "repeat_filled_quantity": False,
    }


def _assert_candidate(truth, candidate):
    for key, count in truth["cardinality"].items():
        assert len(candidate[key]) == count, key
    for path, expected in truth["product_defaults"].items():
        assert _at(candidate, path) == expected, path
    for obligation in truth["source_obligations"]:
        for path, expected in obligation["candidate_fields"].items():
            assert _at(candidate, path) == expected, (obligation["id"], path)
        graph = obligation.get("graph")
        if graph is not None:
            assert _condition_graph(_at(candidate, graph["path"])) == graph["expected"], (
                obligation["id"]
            )
    for path, expected in truth["human_supplements"]["candidate_fields"].items():
        assert _at(candidate, path) == expected, path


def test_x02_truth_matches_the_exact_source_and_canonical_witness(x02):
    truth, source, raw = x02
    assert truth["case_id"] == "PMA-X02"
    assert truth["source"]["origin"] == "CONSTRUCTED_NATURAL_LANGUAGE"
    assert truth["source"]["language"] == "en"
    assert truth["expected_case"] == "PASS_FOR_HUMAN_REVIEW"
    assert truth["evidence_status"] == "UNFROZEN_INDEPENDENT_OFFLINE_ORACLE"
    _assert_source(truth, source)
    _assert_evidence_ownership(truth)

    candidate = load_plan_json(raw.decode("utf-8"))
    assert dump_plan_json(candidate).encode("utf-8") == raw
    assert sha256(raw).hexdigest() == truth["candidate"]["sha256"]
    assert unified_plan_content_sha256(candidate) == truth["candidate"]["content_sha256"]
    _assert_candidate(truth, json.loads(raw))


def test_x02_truth_rejects_altered_source(x02):
    truth, source, _ = x02
    changed = source.replace(b"3000 shares", b"4000 shares", 1)
    assert changed != source and len(changed) == len(source)
    with pytest.raises(AssertionError, match="X02 source hash"):
        _assert_source(truth, changed)


def test_x02_truth_rejects_a_shifted_source_span(x02):
    truth, source, _ = x02
    truth["source_obligations"][0]["anchors"][0][0] += 1
    with pytest.raises(AssertionError, match="X02-P01"):
        _assert_source(truth, source)


def test_x02_truth_rejects_replacing_the_buy_alternatives_with_all(x02):
    truth, _, raw = x02
    candidate = json.loads(raw)
    inner = candidate["ordinary_rules"][0]["condition"]["conditions"][1]
    assert inner["type"] == "ANY"
    inner["type"] = "ALL"
    # The mutation remains a valid Schema5 candidate. The source truth rejects its graph.
    load_plan_json(json.dumps(candidate))
    with pytest.raises(AssertionError, match="X02-BS02"):
        _assert_candidate(truth, candidate)


@pytest.mark.parametrize("path", sorted(_SUPPLEMENT_PATHS))
def test_x02_truth_rejects_claiming_human_supplements_as_source(x02, path):
    truth, source, _ = x02
    tested_value = truth["human_supplements"]["candidate_fields"].pop(path)
    buy_invalidation = next(row for row in truth["source_obligations"] if row["id"] == "X02-BS06")
    buy_invalidation["candidate_fields"][path] = tested_value
    _assert_source(truth, source)
    with pytest.raises(AssertionError, match="human evidence claimed"):
        _assert_evidence_ownership(truth)


def test_x02_truth_requires_both_sell_predicates_on_one_completed_bar(x02):
    truth, _, raw = x02
    candidate = load_plan_json(raw.decode("utf-8"))
    sell = candidate.ordinary_rules[1].condition
    target = datetime(2026, 11, 5, 9, 50, tzinfo=SHANGHAI)
    history = tuple(_bar(target - timedelta(minutes=back), 100, 1000, candidate.symbol)
                    for back in (15, 10, 5))
    for vector in truth["sell_same_bar_vectors"]:
        bars = history
        for index, item in enumerate(vector["bars"]):
            end = target + timedelta(minutes=5 * index)
            bars = (*bars, _bar(end, item["volume_shares"], item["close_fen"], candidate.symbol))
            result = evaluate_unified_condition(sell, None, bars=bars, target=end)
            assert result.outcome == item["outcome"], vector["id"]
            assert [leaf.outcome for leaf in result.children] == item["leaf_outcomes"], vector["id"]
            assert all(leaf.bar_ids[-1] == end.isoformat() for leaf in result.children)
