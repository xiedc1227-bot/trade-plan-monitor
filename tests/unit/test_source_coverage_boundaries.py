"""A/B partitions and exact deadline adjustments never grant blanket source waivers."""

import json
from hashlib import sha256

import pytest
from tests.integration.test_market_linkage_review import source_mapping
from tests.unit.test_persistent_rule_validity import persistent_draft
from tests.unit.test_source_coverage_baseline import _baseline
from tests.unit.test_unified_plan_domain import _assert_x09_truth_source, _x09_truth

from trade_plan_monitor.ai.daily_review import (
    DailyClause,
    DailyMapping,
    DailySupplement,
    build_daily_review,
    daily_source_clauses,
    semantic_values,
)
from trade_plan_monitor.ai.review import server_source_clauses
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.domain.daily_hash import daily_hash
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_content_sha256

_SECTIONS = [
    ("A. 执行计划", "B. 背景说明", "历史记录：2026-10-01买入100股。", "账户记录：当前持仓0股。"),
    ("A. Executable plan", "B. Background",
     "Historical record: bought 100 shares on 2026-10-01.",
     "Account record: current holdings are 0 shares."),
]
_MODE_PATH = "ordinary_rules[0].validity.mode"
_DEADLINE = "本规则有效至2026-09-30。"


@pytest.fixture
def retained_x09_tail():
    truth, original = _x09_truth()
    _assert_x09_truth_source(truth, original)
    obligations = {row["id"]: row for row in truth["obligations"]}
    return original.decode("utf-8"), obligations["B-HISTORY"], obligations["B-NO-NEW-BUY"]


def _assess_x09_tail(source):
    draft, _, _ = _baseline()
    mapping = DailyMapping(
        mapping_version="daily-mapping-v1",
        candidate_content_hash=daily_draft_content_sha256(draft),
        clauses=daily_source_clauses(source),
        bindings=(),
        supplements=(),
    )
    return assess_source_coverage(draft, mapping, source)


def _obligations_inside(assessment, start, end):
    return [row for row in assessment.obligations if row.start < end and start < row.end]


def test_x09_tail_confirms_only_the_exact_historical_buy_exclusion(retained_x09_tail):
    source, history, tail = retained_x09_tail
    start, end = tail["span"]
    assessment = _assess_x09_tail(source)
    rows = _obligations_inside(assessment, start, end)
    assert [(row.start, row.end) for row in rows] == [(771, 784), (784, 794)]
    assert "".join(row.excerpt for row in rows) == tail["quote"]
    assert tail["polarity"] == "NEGATIVE" and tail["candidate_fields"] == {}
    assert all(row.kind == "CONTEXT" and row.state == "CONTEXT_VERIFIED"
               and not row.paths for row in rows)
    group = daily_hash("source-literal-sentence-v1", {
        "source_hash": sha256(source.encode("utf-8")).hexdigest(),
        "start": start, "end": end, "historical_span": history["span"],
        "expected": (), "context": "X09_HISTORICAL_BUY_EXCLUSION", "collection_sizes": [],
    })
    assert {row.group_id for row in rows} == {group}
    assert not any(issue.start is not None and issue.start < end and start < issue.end
                   for issue in assessment.issues)
    assert not assessment.authority_granted


@pytest.mark.parametrize(("old", "new"), [
    pytest.param("历史100股不是本次库存，也不产生第二条买入。",
                 "本次必须再买入100股，另生成第二条买入规则。", id="forward-buy"),
    pytest.param("历史100股不是本次库存", "历史101股不是本次库存", id="tail-quantity"),
    pytest.param("bought 100 shares", "bought 101 shares", id="history-quantity"),
    pytest.param("on 2026-08-01.", "on 2026-08-02.", id="different-date"),
    pytest.param("bought 100 shares", "sold 100 shares", id="different-side"),
    pytest.param("B. 背景说明\nHistorical record: bought 100 shares on 2026-08-01.\n",
                 "Historical record: bought 100 shares on 2026-08-01.\nB. 背景说明\n",
                 id="history-moved-to-a"),
    pytest.param("Historical record: bought 100 shares on 2026-08-01.\n",
                 "Historical record: bought 100 shares on 2026-08-01.\n"
                 "Historical record: bought 100 shares on 2026-08-02.\n",
                 id="ambiguous-history"),
])
def test_x09_tail_blocks_forward_policy_or_a_different_history(retained_x09_tail, old, new):
    source, _, _ = retained_x09_tail
    assert source.count(old) == 1
    changed = source.replace(old, new, 1)
    before_tail = "此处只是完全相同条件的说明，不新增条件。"
    start = changed.index(before_tail) + len(before_tail)
    end = changed.index("\n", start)
    assessment = _assess_x09_tail(changed)
    rows = _obligations_inside(assessment, start, end)
    assert rows and all(row.state == "UNRESOLVED" and not row.paths for row in rows)
    assert {issue.code for issue in assessment.issues
            if issue.start is not None and issue.start < end and start < issue.end} == {
        "SOURCE_CONTEXT_UNVERIFIED",
    }
    assert assessment.status == "BLOCKED" and not assessment.authority_granted


def test_x09_tail_context_ends_before_an_added_forward_instruction(retained_x09_tail):
    source, _, tail = retained_x09_tail
    start, end = tail["span"]
    directive = "必须再买入100股。"
    assessment = _assess_x09_tail(source[:end] + directive + source[end:])
    tail_rows = _obligations_inside(assessment, start, end)
    assert tail_rows and all(row.state == "CONTEXT_VERIFIED" and not row.paths for row in tail_rows)
    row, = _obligations_inside(assessment, end, end + len(directive))
    assert (row.start, row.excerpt, row.state, row.paths) == (end, directive, "UNRESOLVED", ())
    assert assessment.status == "BLOCKED" and not assessment.authority_granted


def _field_rows(draft):
    return [(path, f"{path} = {json.dumps(value, ensure_ascii=False)}")
            for path, value in semantic_values(draft).items()]


def _rebuild_mapping(draft, rows):
    """Regenerate every source identity; declaration values stay bound to the candidate."""
    _, original = source_mapping(draft)
    source = "\n".join(text for _, text in rows)
    canonical = server_source_clauses(source)
    by_path, ranges, clauses, cursor = {}, {}, [], 0
    for path, text in rows:
        selected = tuple(clause for clause in canonical
                         if cursor <= clause.start < cursor + len(text))
        assert selected
        ranges.setdefault(path, []).append((cursor, cursor + len(text)))
        if path is not None:
            by_path.setdefault(path, []).extend(selected)
        for clause in selected:
            clauses.append(DailyClause.model_validate({
                **clause.model_dump(), "disposition": "POLICY" if path else "CONTEXT",
                "paths": (path,) if path else (), "semantic_role": "DIRECTIVE" if path
                else "COMMENTARY", "reason": "Exact complete test source; labels grant no waiver.",
            }))
        cursor += len(text) + 1
    mapping = DailyMapping.model_validate({
        **original.model_dump(mode="python"), "clauses": tuple(clauses),
        "bindings": tuple(binding.model_copy(update={
            "clause_ids": tuple(clause.clause_id for clause in by_path[binding.path]),
        }) for binding in original.bindings),
    })
    assert [(clause.clause_id, clause.start, clause.end, clause.excerpt)
            for clause in mapping.clauses] == [
        (clause.clause_id, clause.start, clause.end, clause.excerpt) for clause in canonical
    ]
    assert mapping.candidate_content_hash == daily_draft_content_sha256(draft)
    assert [(binding.path, binding.value) for binding in mapping.bindings] == [
        (binding.path, binding.value) for binding in original.bindings
    ]
    return source, mapping, ranges


def _partitioned(section, *, moved_path=None):
    draft, _, _ = _baseline()
    marker_a, marker_b, history, account = section
    rows = _field_rows(draft)
    moved = [row for row in rows if row[0] == moved_path]
    if moved_path:
        assert len(moved) == 1
    arranged = [(None, marker_a), *(row for row in rows if row[0] != moved_path),
                (None, marker_b), (None, history), (None, account), *moved]
    source, mapping, ranges = _rebuild_mapping(draft, arranged)
    # The old review permits these exact values. New failures must be partition failures.
    assert build_daily_review(draft, mapping, source).issues == ()
    return draft, source, mapping, ranges


@pytest.mark.parametrize("section", _SECTIONS, ids=["chinese", "english"])
def test_complete_executable_a_with_only_positive_history_and_account_b_is_covered(section):
    draft, source, mapping, _ = _partitioned(section)

    assessment = assess_source_coverage(draft, mapping, source)

    assert assessment.coverage_complete is True
    assert assessment.status == "COMPLETE"
    assert assessment.issues == ()
    assert assessment.authority_granted is False
    for marker in section[:2]:
        assert any(obligation.excerpt == marker and obligation.state == "CONTEXT_VERIFIED"
                   for obligation in assessment.obligations)


@pytest.mark.parametrize("section", _SECTIONS, ids=["chinese", "english"])
@pytest.mark.parametrize("moved_path", [
    "ordinary_rules[0].pretrade_policy.sizing.base_qty",
    "ordinary_rules[0].validity.end_date",
])
def test_mandatory_field_moved_to_b_conflicts_even_with_same_candidate_and_valid_bindings(
    section, moved_path,
):
    draft, source, mapping, ranges = _partitioned(section, moved_path=moved_path)
    (start, end), = ranges[moved_path]
    assert source.index(section[1]) < start
    candidate_before, mapping_before = draft.model_dump_json(), mapping.model_dump_json()

    assessment = assess_source_coverage(draft, mapping, source)

    assert assessment.coverage_complete is False
    assert assessment.status == "BLOCKED"
    assert assessment.authority_granted is False
    assert any(issue.code == "SOURCE_RELATION_MISMATCH" and issue.path == moved_path
               and issue.start == start and issue.end == end for issue in assessment.issues)
    obligation, = (obligation for obligation in assessment.obligations
                   if obligation.start == start and obligation.end == end)
    assert obligation.state == "CONFLICT"
    assert obligation.paths == (moved_path,)
    assert draft.model_dump_json() == candidate_before
    assert mapping.model_dump_json() == mapping_before


def _deadline_mapping(*, deadline=_DEADLINE, reason=None, mutation=None):
    draft = persistent_draft()
    assert len(draft.ordinary_rules) == 1
    assert draft.ordinary_rules[0].validity.mode == "PLAN_ACTIVE"
    source, mapping, _ = _rebuild_mapping(draft, [*_field_rows(draft), (None, deadline)])
    digest = daily_draft_content_sha256(draft)
    supplement = DailySupplement(
        supplement_id="registered-deadline-conversion", candidate_content_hash=digest,
        path=_MODE_PATH, value="PLAN_ACTIVE",
        reason=reason or f"引用原句：{deadline} 改为持续有效；重新审核并明确启用。",
    )
    if mutation:
        supplement = supplement.model_copy(update=mutation)
    mapping = mapping.model_copy(update={
        "bindings": tuple(binding.model_copy(update={
            "origin": "HUMAN_SUPPLEMENT", "unit": "TEXT", "clause_ids": (),
            "supplement_id": "registered-deadline-conversion",
        }) if binding.path == _MODE_PATH else binding for binding in mapping.bindings),
        "supplements": (supplement,),
    })
    start, end = len(source) - len(deadline), len(source)
    assert all(binding.origin.startswith("SOURCE") for binding in mapping.bindings
               if binding.path != _MODE_PATH)
    return draft, source, mapping, (start, end)


def test_exact_registered_deadline_override_is_visible_as_a_human_adjustment():
    draft, source, mapping, (start, end) = _deadline_mapping()
    supplement, = mapping.supplements
    binding, = (binding for binding in mapping.bindings if binding.path == _MODE_PATH)
    assert supplement.supplement_id == binding.supplement_id
    assert supplement.path == binding.path == _MODE_PATH
    assert supplement.value == binding.value == "PLAN_ACTIVE"
    assert supplement.candidate_content_hash == mapping.candidate_content_hash
    assert _DEADLINE in supplement.reason and "改为持续有效" in supplement.reason
    assert build_daily_review(draft, mapping, source).issues == ()

    assessment = assess_source_coverage(draft, mapping, source)

    assert assessment.coverage_complete is True
    assert assessment.status == "COMPLETE"
    assert assessment.issues == ()
    obligation, = (obligation for obligation in assessment.obligations
                   if obligation.start == start and obligation.end == end)
    assert obligation.state == "MAPPED_WITH_REGISTERED_SUPPLEMENT"
    assert obligation.paths == (_MODE_PATH,)
    assert assessment.automatic_fidelity_verified is False
    assert assessment.authority_granted is False


@pytest.mark.parametrize("mutation", [
    {"candidate_content_hash": "f" * 64},
    {"path": "ordinary_rules[1].validity.mode"},
    {"value": "DATE_RANGE"},
    {"supplement_id": "a-different-human-adjustment"},
])
def test_deadline_override_requires_the_same_rule_path_value_id_and_content(mutation):
    draft, source, mapping, (start, end) = _deadline_mapping(mutation=mutation)

    assessment = assess_source_coverage(draft, mapping, source)

    assert assessment.coverage_complete is False
    assert assessment.status == "BLOCKED"
    assert assessment.authority_granted is False
    assert assessment.issues
    assert not any(obligation.start == start and obligation.end == end
                   and obligation.state == "MAPPED_WITH_REGISTERED_SUPPLEMENT"
                   for obligation in assessment.obligations)


@pytest.mark.parametrize("reason", [
    "引用原句：本规则有效至2026-10-01。 改为持续有效；重新审核并明确启用。",
    "引用原句：本规则有效至2026-09-30。 维持原文期限；重新审核并明确启用。",
])
def test_deadline_override_requires_the_exact_date_quote_and_explicit_conversion(reason):
    draft, source, mapping, (start, end) = _deadline_mapping(reason=reason)
    legacy = build_daily_review(draft, mapping, source)
    assert any(issue.code == "PLAN_SOURCE_TIME_LIMIT_REQUIRED" for issue in legacy.issues)

    assessment = assess_source_coverage(draft, mapping, source)

    assert assessment.coverage_complete is False
    assert assessment.status == "BLOCKED"
    assert assessment.authority_granted is False
    assert not any(obligation.start == start and obligation.end == end
                   and obligation.state == "MAPPED_WITH_REGISTERED_SUPPLEMENT"
                   for obligation in assessment.obligations)


@pytest.mark.parametrize("tail", ["且等蓝灯亮起后再行动。", "且仅当换手率超过3%才允许买入。"])
def test_deadline_override_quoting_a_mixed_clause_does_not_waive_its_unknown_tail(tail):
    deadline = _DEADLINE.removesuffix("。") + tail
    draft, source, mapping, (_, end) = _deadline_mapping(deadline=deadline)
    # The old guard accepted this complete quote. Current coverage must still inspect the tail.
    assert build_daily_review(draft, mapping, source).issues == ()
    start = end - len(tail)

    assessment = assess_source_coverage(draft, mapping, source)

    assert assessment.coverage_complete is False
    assert assessment.status == "BLOCKED"
    assert assessment.authority_granted is False
    assert any(obligation.start < end and obligation.end > start
               and obligation.state in {"UNRESOLVED", "UNSUPPORTED", "CONFLICT"}
               for obligation in assessment.obligations)
    assert any(isinstance(issue.start, int) and issue.start < end and issue.end > start
               for issue in assessment.issues)


@pytest.fixture(scope="module")
def x09_schema11_source_witness():
    from tests.unit.test_unified_plan_domain import _schema11_x09, _x09_truth

    truth, source_bytes = _x09_truth()
    assert sha256(source_bytes).hexdigest() == truth["source"]["sha256"]
    assert len(source_bytes) == truth["source"]["utf8_bytes"]
    assert len(source_bytes.decode("utf-8")) == truth["source"]["codepoints"]
    return _schema11_x09(), source_bytes


def _analyze_x09_schema11(raw, source_bytes, **claims):
    from trade_plan_monitor.ai import source_coverage
    from trade_plan_monitor.domain.daily_plan_validation import load_schema11_draft_json

    return source_coverage.analyze_schema11_source_offline(
        load_schema11_draft_json(json.dumps(raw)), source_bytes,
        **{
            "source_sha256": "cfe5cc3acdc640f4f3e11c82caa329fb54bffaf6c84b92616fc36b66b23cfcb5",
            "relationship_span": (433, 588),
            "rsi_span": (528, 536),
            **claims,
        },
    )


@pytest.fixture(scope="module")
def x09_partition_diagnostic_sources():
    truth, original = _x09_truth()
    _assert_x09_truth_source(truth, original)
    text = original.decode("utf-8")
    condition_line = text[433:489]
    moved = (text[:433] + text[489:737] + condition_line + text[737:]).encode("utf-8")
    assert len(moved) == len(original)
    assert moved.decode("utf-8")[681:737] == condition_line
    return truth, original, moved


def test_x09_partition_diagnostic_preserves_the_original_floor_owner(
    x09_partition_diagnostic_sources,
):
    from trade_plan_monitor.ai.source_coverage import diagnose_x09_partition_offline

    truth, original, _ = x09_partition_diagnostic_sources
    floor = next(row for row in truth["obligations"] if row["id"] == "A-FLOOR")
    result = diagnose_x09_partition_offline(original, original)
    assert result.partition == floor["partition"] == "A"
    assert result.span == tuple(floor["span"]) == (439, 453)
    assert (result.state, result.issue, result.paths, result.authority_granted) == (
        None, None, (), False,
    )
    assert result.source_sha256 == truth["source"]["sha256"]


def test_x09_partition_diagnostic_blocks_the_exact_move_without_a_binding(
    x09_partition_diagnostic_sources, x09_schema11_source_witness,
):
    from trade_plan_monitor.ai.source_coverage import diagnose_x09_partition_offline

    truth, original, moved = x09_partition_diagnostic_sources
    result = diagnose_x09_partition_offline(original, moved)
    assert result.partition == "B" and result.span == (687, 701)
    assert (result.state, result.paths, result.authority_granted) == ("CONFLICT", (), False)
    assert result.issue is not None
    assert result.issue.code == truth["partition_mutations"]["move_a_hard_condition_to_b"]
    assert (result.issue.start, result.issue.end) == result.span
    assert result.source_sha256 == sha256(moved).hexdigest()
    raw, retained = x09_schema11_source_witness
    assert retained == original
    with pytest.raises(ValueError, match="retained X09 UTF-8 source and SHA-256"):
        _analyze_x09_schema11(raw, moved, source_sha256=result.source_sha256)


@pytest.mark.parametrize("ending", (b"", b"\n"), ids=("eof", "trailing-lf"))
def test_x09_partition_diagnostic_blocks_the_exact_added_hard_condition(
    x09_partition_diagnostic_sources, x09_schema11_source_witness, ending,
):
    from trade_plan_monitor.ai.source_coverage import diagnose_x09_partition_offline

    truth, original, _ = x09_partition_diagnostic_sources
    directive = "仅当换手率超过3%才允许买入。"
    appended = original + directive.encode("utf-8") + ending
    assert appended.decode("utf-8")[795:810] == directive

    result = diagnose_x09_partition_offline(original, appended)
    assert (result.partition, result.span, result.state) == ("B", (795, 810), "CONFLICT")
    assert (result.paths, result.authority_granted) == ((), False)
    assert result.issue is not None
    assert result.issue.code == truth["partition_mutations"]["add_b_hard_condition"]
    assert (result.issue.start, result.issue.end) == result.span
    assert result.source_sha256 == sha256(appended).hexdigest()

    raw, retained = x09_schema11_source_witness
    assert retained == original
    with pytest.raises(ValueError, match="retained X09 UTF-8 source and SHA-256"):
        _analyze_x09_schema11(raw, appended, source_sha256=result.source_sha256)
    with pytest.raises(ValueError, match="exact X09 floor relocation"):
        diagnose_x09_partition_offline(original, appended.replace(b"3%", b"4%"))
    with pytest.raises(ValueError, match="exact X09 floor relocation"):
        diagnose_x09_partition_offline(original, appended.removesuffix(b"\n") + b"\r\n")


def test_x09_partition_diagnostic_rejects_untrusted_sources(x09_partition_diagnostic_sources):
    from trade_plan_monitor.ai.source_coverage import diagnose_x09_partition_offline

    _, original, moved = x09_partition_diagnostic_sources
    changed = moved.replace(b"10.00", b"10.01", 1)
    assert changed != moved and len(changed) == len(moved)
    with pytest.raises(ValueError, match="retained X09 source bytes"):
        diagnose_x09_partition_offline(moved, moved)
    with pytest.raises(ValueError, match="exact X09 floor relocation"):
        diagnose_x09_partition_offline(original, changed)


def test_schema11_offline_source_x09_proves_only_retained_relationship(x09_schema11_source_witness):
    raw, source_bytes = x09_schema11_source_witness
    result = _analyze_x09_schema11(raw, source_bytes)
    assert (result.schema_version, result.execution_version) == (11, "condition-plan-v7")
    assert result.source_sha256 == sha256(source_bytes).hexdigest()
    assert result.candidate_content_hash == (
        "226c133fbe45b1328461dad7025bedc6d5aeb1ed4271299e4996b32a6a5a35c7"
    )
    assert result.relationship_span == (433, 588)
    assert source_bytes.decode()[528:536] == result.rsi_excerpt == "RSI14>60"
    assert result.rsi_span == (528, 536) and result.rsi_as_of is None
    assert result.condition_path == "ordinary_rules[0].condition"
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False
    assert not hasattr(result, "coverage_complete")


@pytest.mark.parametrize("claims", [
    {"source_sha256": "0" * 64},
    {"relationship_span": (433, 587)},
    {"rsi_span": (529, 537)},
    {"rsi_span": (528.0, 536)},
    {"mapping": {"disposition": "MAPPED", "semantic_role": "EXECUTABLE"}},
])
def test_schema11_offline_source_x09_rejects_unverified_claims(
    x09_schema11_source_witness, claims,
):
    raw, source_bytes = x09_schema11_source_witness
    with pytest.raises((TypeError, ValueError)):
        _analyze_x09_schema11(raw, source_bytes, **claims)


def test_schema11_offline_source_x09_rejects_different_source_at_same_spans(
    x09_schema11_source_witness,
):
    raw, original = x09_schema11_source_witness
    foreign = original.replace(b"600000.SH", b"600001.SH")
    assert foreign.decode()[433:588] == original.decode()[433:588]
    with pytest.raises(ValueError, match="retained X09"):
        _analyze_x09_schema11(raw, foreign, source_sha256=sha256(foreign).hexdigest())


@pytest.mark.parametrize("mutation", [
    "outer_any", "order", "exception_all", "exception_any", "global_rsi", "floor",
    "high_operator", "rsi_operator", "rsi_value", "rsi_source", "volume_operator",
    "volume_window", "volume_ratio", "volume_offset", "exception_floor",
    "confirmation",
])
def test_schema11_offline_source_x09_rejects_candidate_relationship_mutations(
    x09_schema11_source_witness, mutation,
):
    from copy import deepcopy

    raw, source_bytes = x09_schema11_source_witness
    candidate = deepcopy(raw)
    buy = candidate["ordinary_rules"][0]
    root = buy["condition"]
    low, high, quantity_group = root["conditions"]
    volume, exception = quantity_group["conditions"]
    exception_price, rsi = exception["conditions"]
    if mutation == "outer_any":
        root["type"] = "ANY"
    elif mutation == "order":
        root["conditions"] = [high, low, quantity_group]
    elif mutation == "exception_all":
        quantity_group["type"] = "ALL"
    elif mutation == "exception_any":
        exception["type"] = "ANY"
    elif mutation == "global_rsi":
        root["conditions"].append(rsi)
        exception["conditions"] = [exception_price, low]
    elif mutation == "floor":
        low["reference"]["value"] = "999"
    elif mutation == "high_operator":
        high["comparator"] = "LT"
    elif mutation == "rsi_operator":
        rsi["comparator"] = "GTE"
    elif mutation == "rsi_value":
        rsi["reference"]["value"] = "61"
    elif mutation == "rsi_source":
        rsi["reference"]["source"] = "同值但无原文跨度"
    elif mutation == "volume_operator":
        volume["comparator"] = "LT"
    elif mutation == "volume_window":
        volume["window"] = 21
    elif mutation == "volume_ratio":
        volume["ratio"] = "1.01"
    elif mutation == "volume_offset":
        volume["offset"] = 1
    elif mutation == "exception_floor":
        exception_price["reference"]["value"] = "1099"
    else:
        buy["confirmation"] = None
    with pytest.raises(ValueError, match="X09 daily relationship"):
        _analyze_x09_schema11(candidate, source_bytes)



def test_schema11_offline_source_x09_unverified_terms_only_change_candidate_identity(
    x09_schema11_source_witness,
):
    from copy import deepcopy

    from trade_plan_monitor.domain.daily_plan_validation import load_schema11_draft_json
    from trade_plan_monitor.domain.plan_hash import schema11_plan_content_sha256

    raw, source_bytes = x09_schema11_source_witness
    candidate = deepcopy(raw)
    candidate["alert_rules"][0]["condition"]["reference"]["value"] = "901"
    changed = _analyze_x09_schema11(candidate, source_bytes)
    baseline = _analyze_x09_schema11(raw, source_bytes)
    assert changed.candidate_content_hash == schema11_plan_content_sha256(
        load_schema11_draft_json(json.dumps(candidate))
    )
    assert changed.candidate_content_hash != baseline.candidate_content_hash
    assert changed.relationship_span == baseline.relationship_span
    assert changed.unverified_source_spans == ((0, 433), (588, 795))
    assert changed.status == "PARTIAL_OFFLINE" and not changed.authority_granted


@pytest.mark.parametrize("alert_span", [None, (588, 629)])
@pytest.mark.parametrize("buy_policy_spans", [None, ((318, 330), (339, 432))])
@pytest.mark.parametrize("preamble_spans", [None, ((31, 55), (85, 167))])
def test_schema11_offline_source_x09_cannot_enter_legacy_coverage_or_review(
    x09_schema11_source_witness, alert_span, buy_policy_spans, preamble_spans,
):
    from dataclasses import asdict

    from pydantic import ValidationError

    from trade_plan_monitor.ai.daily_review import DailyReviewSnapshot
    from trade_plan_monitor.ai.source_coverage_models import CoverageAssessment
    from trade_plan_monitor.state.source_coverage_values import (
        CoverageReviewReceipt,
        StoredCoverage,
    )

    raw, source_bytes = x09_schema11_source_witness
    result = _analyze_x09_schema11(
        raw, source_bytes, alert_span=alert_span, buy_policy_spans=buy_policy_spans,
        preamble_spans=preamble_spans,
    )
    for model in (CoverageAssessment, DailyReviewSnapshot, CoverageReviewReceipt):
        with pytest.raises(ValidationError):
            model.model_validate(result)
        with pytest.raises(ValidationError):
            model.model_validate(asdict(result))

    for assessment in (result, asdict(result)):
        with pytest.raises(ValidationError) as error:
            StoredCoverage.model_validate({
                "plan_version_id": "pma-x09", "revision": 1, "before_hash": None,
                "command_id": "request", "request_hash": "0" * 64,
                "assessment": assessment, "created_at": "2026-11-25T10:00:00+08:00",
                "evidence_hash": "0" * 64,
            })
        assert {row["loc"][0] for row in error.value.errors()} == {"assessment"}


def test_schema11_offline_source_x09_codec_rejects_current_bar_in_volume_denominator(
    x09_schema11_source_witness,
):
    from copy import deepcopy

    from trade_plan_monitor.domain.plan_codec import PlanDocumentError

    raw, source_bytes = x09_schema11_source_witness
    candidate = deepcopy(raw)
    volume = candidate["ordinary_rules"][0]["condition"]["conditions"][2]["conditions"][0]
    volume["include_current"] = True
    with pytest.raises(PlanDocumentError) as error:
        _analyze_x09_schema11(candidate, source_bytes)
    assert error.value.code == "INVALID_PLAN"


def test_schema11_offline_source_x09_stays_out_of_default_source_entry_points(
    x09_schema11_source_witness,
):
    from trade_plan_monitor.domain.daily_plan_validation import load_schema11_draft_json

    raw, source_bytes = x09_schema11_source_witness
    result = _analyze_x09_schema11(raw, source_bytes)
    draft = load_schema11_draft_json(json.dumps(raw))
    source = source_bytes.decode("utf-8")
    mapping = DailyMapping(
        mapping_version="daily-mapping-v1",
        candidate_content_hash=result.candidate_content_hash,
        clauses=tuple(DailyClause.model_validate({
            **clause.model_dump(), "disposition": "UNRESOLVED", "paths": (),
            "reason": "Source text only",
        }) for clause in server_source_clauses(source)),
        bindings=(), supplements=(),
    )
    with pytest.raises(TypeError, match="Schema11"):
        assess_source_coverage(draft, mapping, source)
    with pytest.raises(AttributeError, match="executable_payload"):
        build_daily_review(draft, mapping, source)


@pytest.mark.parametrize("alert_span", [None, (588, 629)])
@pytest.mark.parametrize("identity", [
    {"symbol": "600001.SH"},
    {"market": "SZSE"},
    {"symbol": "000001.SZ", "market": "SZSE"},
])
def test_schema11_offline_source_x09_rejects_a_different_security_or_market(
    x09_schema11_source_witness, identity, alert_span,
):
    raw, source_bytes = x09_schema11_source_witness
    with pytest.raises(ValueError, match="X09 source security and market"):
        _analyze_x09_schema11({**raw, **identity}, source_bytes, alert_span=alert_span)


def test_schema11_offline_source_x09_l10_preserves_exact_reminder_and_its_purpose(
    x09_schema11_source_witness,
):
    raw, source_bytes = x09_schema11_source_witness
    source = source_bytes.decode("utf-8")
    baseline = _analyze_x09_schema11(raw, source_bytes)
    result = _analyze_x09_schema11(raw, source_bytes, alert_span=(588, 629))
    alert = result.alert
    assert type(result) is not type(baseline)
    assert result.status == baseline.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is baseline.authority_granted is False
    assert result.source_sha256 == baseline.source_sha256 == sha256(source_bytes).hexdigest()
    assert result.candidate_content_hash == baseline.candidate_content_hash
    assert result.relationship_span == baseline.relationship_span == (433, 588)
    assert result.rsi_span == baseline.rsi_span == (528, 536)
    assert alert.alert_path == "alert_rules[0]"

    assert alert.span == (588, 629)
    assert source[slice(*alert.span)] == (
        "若官方收盘<9.00元，只发取消买入计划的RISK_ALERT，不是清仓SELL。"
    )
    assert alert.trigger_span == (588, 599)
    assert source[slice(*alert.trigger_span)] == "若官方收盘<9.00元"
    assert alert.reminder_span == (600, 619)
    assert source[slice(*alert.reminder_span)] == "只发取消买入计划的RISK_ALERT"
    assert alert.purpose_span == (602, 608)
    assert alert.purpose_excerpt == source[slice(*alert.purpose_span)] == "取消买入计划"
    assert alert.non_liquidation_span == (620, 628)
    assert source[slice(*alert.non_liquidation_span)] == "不是清仓SELL"
    assert result.unverified_source_spans == ((0, 433), (602, 608), (629, 795))
    assert not hasattr(result, "coverage_complete")
    assert not hasattr(baseline, "alert")
    assert baseline.unverified_source_spans == ((0, 433), (588, 795))


@pytest.mark.parametrize("span", [(588, 630), (587, 628), (588.0, 629)])
def test_schema11_offline_source_x09_l10_rejects_wrong_span(
    x09_schema11_source_witness, span,
):
    raw, source_bytes = x09_schema11_source_witness
    with pytest.raises(ValueError, match="retained X09 alert span"):
        _analyze_x09_schema11(raw, source_bytes, alert_span=span)


def test_schema11_offline_source_x09_l10_rejects_an_identical_quote_from_another_source(
    x09_schema11_source_witness,
):
    raw, source_bytes = x09_schema11_source_witness
    foreign = source_bytes.replace(b"2026-08-01", b"2026-08-02")
    assert foreign != source_bytes
    assert foreign.decode()[588:629] == source_bytes.decode()[588:629]
    with pytest.raises(ValueError, match="retained X09"):
        _analyze_x09_schema11(raw, foreign, source_sha256=sha256(foreign).hexdigest(),
                              alert_span=(588, 629))


@pytest.mark.parametrize(("section", "key", "value"), [
    ("condition", "field", "high"),
    ("condition", "offset", 1),
    ("condition", "comparator", "LTE"),
    ("reference", "value", "901"),
    ("reference", "unit", "INDICATOR"),
    ("reference", "as_of", "2026-11-02"),
    ("alert", "confirmation", {"kind": "COMPLETED_BAR_CLOSE", "timeframe_minutes": 5}),
])
def test_schema11_offline_source_x09_l10_rejects_wrong_native_alert_fields(
    x09_schema11_source_witness, section, key, value,
):
    from copy import deepcopy

    from trade_plan_monitor.domain.plan_codec import load_schema11_plan_json

    raw, source_bytes = x09_schema11_source_witness
    candidate = deepcopy(raw)
    alert = candidate["alert_rules"][0]
    condition = alert["condition"]
    {"alert": alert, "condition": condition, "reference": condition["reference"]}[section][key] = (
        value
    )
    load_schema11_plan_json(json.dumps(candidate))
    without_alert_selection = _analyze_x09_schema11(candidate, source_bytes)
    assert without_alert_selection.unverified_source_spans == ((0, 433), (588, 795))
    with pytest.raises(ValueError, match="retained X09 daily alert"):
        _analyze_x09_schema11(candidate, source_bytes, alert_span=(588, 629))


@pytest.mark.parametrize("mutation", ["missing_alert", "second_alert", "sell", "risk_liquidation"])
def test_schema11_offline_source_x09_l10_rejects_extra_authority(
    x09_schema11_source_witness, mutation,
):
    from copy import deepcopy

    from tests.unit.test_unified_plan_domain import unified_payload

    from trade_plan_monitor.domain.plan_codec import load_schema11_plan_json

    raw, source_bytes = x09_schema11_source_witness
    candidate = deepcopy(raw)
    if mutation == "missing_alert":
        candidate["alert_rules"].clear()
    elif mutation == "second_alert":
        candidate["alert_rules"].append({**candidate["alert_rules"][0], "rule_id": "added"})
    elif mutation == "sell":
        candidate["ordinary_rules"].append({
            **candidate["ordinary_rules"][0], "side": "SELL", "rule_id": "added",
            "condition": candidate["alert_rules"][0]["condition"],
        })
    else:
        liquidation = unified_payload()["risk_branches"][0]
        candidate["risk_branches"].append({
            **liquidation, "risk_line_fen": 900, "risk_comparison": "LT",
        })
    load_schema11_plan_json(json.dumps(candidate))
    with pytest.raises(ValueError, match="retained X09 daily alert"):
        _analyze_x09_schema11(candidate, source_bytes, alert_span=(588, 629))


_X09_BUY_POLICY_SPANS = ((318, 330), (339, 432))


@pytest.mark.parametrize("alert_span", [None, (588, 629)])
def test_schema11_offline_source_x09_buy_policy_proves_exact_native_declarations(
    x09_schema11_source_witness, alert_span,
):
    raw, source_bytes = x09_schema11_source_witness
    source = source_bytes.decode("utf-8")
    baseline = _analyze_x09_schema11(raw, source_bytes, alert_span=alert_span)
    result = _analyze_x09_schema11(raw, source_bytes, alert_span=alert_span,
                                  buy_policy_spans=_X09_BUY_POLICY_SPANS)
    policy = result.buy_policy
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False
    assert result.source_sha256 == baseline.source_sha256 == sha256(source_bytes).hexdigest()
    assert result.candidate_content_hash == baseline.candidate_content_hash
    assert result.relationship_span == baseline.relationship_span
    assert (policy.position_span, policy.rule_span) == _X09_BUY_POLICY_SPANS
    assert source[slice(*policy.position_span)] == "最大计划持仓1000股。"
    assert source[slice(*policy.rule_span)] == (
        "只有一条TACTICAL买入100股，无普通SELL、无风险清仓；本来源ONCE_PER_RULE。"
        "日线确认后仅下一交易所交易日整笔执行；有效期到2026-12-31当日，次日起不延长。"
    )
    assert policy.position_path == "position.max_qty"
    assert policy.rule_path == "ordinary_rules[0]"
    assert policy.whole_quantity_path == "execution_policy.same_signal"
    assert policy.expiry_date.isoformat() == "2026-12-31"
    assert not hasattr(baseline, "buy_policy")
    common_gaps = ((0, 318), (330, 339), (432, 433))
    if alert_span is None:
        assert result.alert is None
        assert result.unverified_source_spans == (*common_gaps, (588, 795))
    else:
        assert result.alert == baseline.alert
        assert result.unverified_source_spans == (*common_gaps, (602, 608), (629, 795))


@pytest.mark.parametrize("spans", [
    ((318, 331), (339, 432)),
    ((318, 330), (339, 433)),
    ((339, 432), (318, 330)),
    ((318, 330), (339.0, 432)),
])
def test_schema11_offline_source_x09_buy_policy_rejects_unverified_spans(
    x09_schema11_source_witness, spans,
):
    raw, source_bytes = x09_schema11_source_witness
    with pytest.raises(ValueError, match="retained X09 buy policy spans"):
        _analyze_x09_schema11(raw, source_bytes, buy_policy_spans=spans)


def test_schema11_offline_source_x09_buy_policy_rejects_identical_lines_from_another_source(
    x09_schema11_source_witness,
):
    raw, original = x09_schema11_source_witness
    foreign = original.replace(b"2026-08-01", b"2026-08-02")
    assert foreign != original
    for span in _X09_BUY_POLICY_SPANS:
        assert foreign.decode()[slice(*span)] == original.decode()[slice(*span)]
    with pytest.raises(ValueError, match="retained X09"):
        _analyze_x09_schema11(raw, foreign, source_sha256=sha256(foreign).hexdigest(),
                              buy_policy_spans=_X09_BUY_POLICY_SPANS)


@pytest.mark.parametrize("mutation", [
    "quantity", "max_position", "mode", "activation_mode", "rule_validity_mode",
    "rule_ends_early", "rule_ends_late", "plan_ends_early", "plan_ends_late",
    "confirmation_and_window", "duplicate_buy", "extra_sell", "liquidation",
])
def test_schema11_offline_source_x09_buy_policy_rejects_native_mutations(
    x09_schema11_source_witness, mutation,
):
    from copy import deepcopy

    from tests.unit.test_unified_plan_domain import unified_payload

    from trade_plan_monitor.domain.plan_codec import load_schema11_plan_json

    raw, source_bytes = x09_schema11_source_witness
    candidate = deepcopy(raw)
    buy = candidate["ordinary_rules"][0]
    if mutation == "quantity":
        buy["quantity"] = 200
    elif mutation == "max_position":
        candidate["position"]["max_qty"] = 1100
    elif mutation == "mode":
        buy["independent_signal"] = {"mode": "REVIEWED_INDEPENDENT_EVENT",
                                     "evidence_requirement": "Reviewed event confirms signal"}
    elif mutation == "activation_mode":
        candidate["activation"] = {"mode": "MANUAL"}
    elif mutation == "rule_validity_mode":
        buy["validity"] = {"mode": "PLAN_ACTIVE"}
    elif mutation.startswith(("rule_ends_", "plan_ends_")):
        dates = buy["validity"] if mutation.startswith("rule") else candidate["activation"]
        dates["end_date"] = "2026-12-30" if mutation.endswith("early") else "2027-01-01"
    elif mutation == "confirmation_and_window":
        buy["confirmation"] = {"kind": "COMPLETED_BAR_CLOSE", "timeframe_minutes": 5}
        buy["execution_window"] = "CURRENT_SESSION"
    elif mutation == "duplicate_buy":
        candidate["ordinary_rules"].append({
            **buy, "rule_id": "added-buy",
            "independent_signal": {"mode": "AFTER_RULE_COMPLETED", "prior_rule_id": buy["rule_id"]},
        })
    elif mutation == "extra_sell":
        candidate["ordinary_rules"].append({
            **buy, "side": "SELL", "rule_id": "added-sell",
            "condition": candidate["alert_rules"][0]["condition"],
        })
    else:
        liquidation = unified_payload()["risk_branches"][0]
        candidate["risk_branches"].append({
            **liquidation, "risk_line_fen": 900, "risk_comparison": "LT",
        })
    load_schema11_plan_json(json.dumps(candidate))
    with pytest.raises(ValueError, match="X09 (daily relationship|buy policy)"):
        _analyze_x09_schema11(candidate, source_bytes, buy_policy_spans=_X09_BUY_POLICY_SPANS)


_X09_PREAMBLE_SPANS = ((31, 55), (85, 167))


@pytest.mark.parametrize("other_options", [
    {},
    {"alert_span": (588, 629), "buy_policy_spans": _X09_BUY_POLICY_SPANS},
], ids=["preamble-only", "all-fragments"])
def test_schema11_offline_source_x09_preamble_matches_dates_and_daily_policy(
    x09_schema11_source_witness, other_options,
):
    raw, source_bytes = x09_schema11_source_witness
    source = source_bytes.decode("utf-8")
    baseline = _analyze_x09_schema11(raw, source_bytes, **other_options)
    result = _analyze_x09_schema11(
        raw, source_bytes, preamble_spans=_X09_PREAMBLE_SPANS, **other_options,
    )
    preamble = result.preamble
    assert result.status == baseline.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is False
    assert result.source_sha256 == baseline.source_sha256 == sha256(source_bytes).hexdigest()
    assert result.candidate_content_hash == baseline.candidate_content_hash
    assert (preamble.activation_span, preamble.monitoring_span) == _X09_PREAMBLE_SPANS
    assert source[slice(*preamble.activation_span)] == "有效期2026-11-02至2026-12-31"
    assert source[slice(*preamble.monitoring_span)] == (
        "日线指完整官方前复权日K，同一已核实提供方并与当前报价可比；"
        "daily-ta-v2，MA20周期20、MA60周期60、RSI14周期14，MACD至少500观察。"
    )
    assert tuple(day.isoformat() for day in preamble.date_range) == (
        "2026-11-02", "2026-12-31",
    )
    assert preamble.indicator_periods == (("MA20", 20), ("MA60", 60), ("RSI14", 14))
    assert preamble.activation_path == "activation"
    assert preamble.monitoring_path == "monitoring"
    assert not hasattr(baseline, "preamble")

    common_gaps = ((0, 31), (55, 85))
    if other_options:
        assert result.alert == baseline.alert
        assert result.buy_policy == baseline.buy_policy
        assert result.unverified_source_spans == (
            *common_gaps, (167, 318), (330, 339), (432, 433), (602, 608), (629, 795),
        )
    else:
        assert result.alert is None and result.buy_policy is None
        assert result.unverified_source_spans == (*common_gaps, (167, 433), (588, 795))


@pytest.mark.parametrize("spans", [
    ((31, 56), (85, 167)),
    ((31, 55), (85, 166)),
    ((31, 55), (85, 179)),
    ((85, 167), (31, 55)),
    ((31.0, 55), (85, 167)),
])
def test_schema11_offline_source_x09_preamble_rejects_wrong_spans(
    x09_schema11_source_witness, spans,
):
    raw, source_bytes = x09_schema11_source_witness
    with pytest.raises(ValueError, match="retained X09 preamble spans"):
        _analyze_x09_schema11(raw, source_bytes, preamble_spans=spans)


def test_schema11_offline_source_x09_preamble_rejects_equal_quotes_from_another_source(
    x09_schema11_source_witness,
):
    raw, source_bytes = x09_schema11_source_witness
    foreign = source_bytes.replace(b"2026-08-01", b"2026-08-02")
    assert foreign != source_bytes
    for span in _X09_PREAMBLE_SPANS:
        assert foreign.decode()[slice(*span)] == source_bytes.decode()[slice(*span)]
    with pytest.raises(ValueError, match="retained X09"):
        _analyze_x09_schema11(raw, foreign, preamble_spans=_X09_PREAMBLE_SPANS,
                              source_sha256=sha256(foreign).hexdigest())


@pytest.mark.parametrize("activation", [
    {"mode": "DATE_RANGE", "start_date": "2026-11-01", "end_date": "2026-12-31"},
    {"mode": "DATE_RANGE", "start_date": "2026-11-03", "end_date": "2026-12-31"},
    {"mode": "DATE_RANGE", "start_date": "2026-11-02", "end_date": "2026-12-30"},
    {"mode": "DATE_RANGE", "start_date": "2026-11-02", "end_date": "2027-01-01"},
    {"mode": "MANUAL"},
    {"mode": "TRADING_DAY", "trading_day": "2026-11-02"},
])
def test_schema11_offline_source_x09_preamble_rejects_wrong_native_activation(
    x09_schema11_source_witness, activation,
):
    from trade_plan_monitor.domain.plan_codec import load_schema11_plan_json

    raw, source_bytes = x09_schema11_source_witness
    changed = {**raw, "activation": activation}
    load_schema11_plan_json(json.dumps(changed))
    with pytest.raises(ValueError, match="retained X09 preamble activation"):
        _analyze_x09_schema11(changed, source_bytes, preamble_spans=_X09_PREAMBLE_SPANS)


def test_schema11_offline_source_x09_preamble_leaves_rule_start_date_outside_scope(
    x09_schema11_source_witness,
):
    from copy import deepcopy

    raw, source_bytes = x09_schema11_source_witness
    changed = deepcopy(raw)
    changed["ordinary_rules"][0]["validity"]["start_date"] = "2026-11-03"
    options = {
        "preamble_spans": _X09_PREAMBLE_SPANS, "buy_policy_spans": _X09_BUY_POLICY_SPANS,
    }
    baseline = _analyze_x09_schema11(raw, source_bytes, **options)
    result = _analyze_x09_schema11(changed, source_bytes, **options)
    assert result.preamble == baseline.preamble
    assert result.candidate_content_hash != baseline.candidate_content_hash


@pytest.mark.parametrize(("field", "value"), [
    ("price_basis", "RAW"),
    ("source_requirement", "MIXED_PROVIDERS"),
    ("comparability_requirement", "RAW_QUOTE_BASIS"),
    ("indicator_formula_version", "daily-ta-v1"),
])
def test_schema11_offline_source_x09_preamble_codec_rejects_unregistered_monitoring(
    x09_schema11_source_witness, field, value,
):
    from trade_plan_monitor.domain.plan_codec import PlanDocumentError

    raw, source_bytes = x09_schema11_source_witness
    changed = {**raw, "monitoring": {**raw["monitoring"], field: value}}
    with pytest.raises(PlanDocumentError) as error:
        _analyze_x09_schema11(changed, source_bytes, preamble_spans=_X09_PREAMBLE_SPANS)
    assert error.value.code == "INVALID_PLAN"


@pytest.mark.parametrize("monitoring", [None, {"macd_min_observations": 499}])
def test_schema11_offline_source_x09_preamble_rejects_missing_or_wrong_observation_policy(
    x09_schema11_source_witness, monitoring,
):
    raw, source_bytes = x09_schema11_source_witness
    override = None if monitoring is None else {**raw["monitoring"], **monitoring}
    expected = "complete offline Schema11 candidate" if override is None else "preamble monitoring"
    with pytest.raises(ValueError, match=expected):
        _analyze_x09_schema11(
            {**raw, "monitoring": override}, source_bytes, preamble_spans=_X09_PREAMBLE_SPANS,
        )


@pytest.mark.parametrize("name", ["MA20", "MA60"])
def test_schema11_offline_source_x09_preamble_checks_registered_formula_periods(
    x09_schema11_source_witness, monkeypatch, name,
):
    from trade_plan_monitor.market_data.daily_indicators import PARAMETERS

    raw, source_bytes = x09_schema11_source_witness
    monkeypatch.setitem(PARAMETERS, name, {"period": PARAMETERS[name]["period"] - 1})
    with pytest.raises(ValueError, match="retained X09 preamble indicator periods"):
        _analyze_x09_schema11(raw, source_bytes, preamble_spans=_X09_PREAMBLE_SPANS)


_X09_TRADING_RULE_SPANS = ((219, 226), (232, 240), (241, 252))


@pytest.mark.parametrize("other_options", [
    {},
    {"alert_span": (588, 629), "buy_policy_spans": _X09_BUY_POLICY_SPANS,
     "preamble_spans": _X09_PREAMBLE_SPANS},
], ids=["trading-rules-only", "all-fragments"])
def test_schema11_offline_source_x09_trading_rules_match_only_selected_declarations(
    x09_schema11_source_witness, other_options,
):
    raw, source_bytes = x09_schema11_source_witness
    source = source_bytes.decode("utf-8")
    assert source[226:231] == "和可卖库存"
    prior = _analyze_x09_schema11(raw, source_bytes, **other_options)
    result = _analyze_x09_schema11(
        raw, source_bytes, trading_rule_spans=_X09_TRADING_RULE_SPANS, **other_options,
    )
    rules = result.trading_rules
    assert not hasattr(prior, "trading_rules")
    assert result.source_sha256 == prior.source_sha256 == sha256(source_bytes).hexdigest()
    assert result.candidate_content_hash == prior.candidate_content_hash
    assert result.status == prior.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is False
    assert rules.spans == _X09_TRADING_RULE_SPANS
    assert tuple(source[start:end] for start, end in rules.spans) == (
        "卖出遵守T+1", "最小价格单位1分", "特殊状态未核实则阻断。",
    )
    assert rules.settlement == "NEXT_EXCHANGE_SESSION"
    assert rules.tick_size_fen == 1
    assert rules.special_state_restrictions == "BLOCK_UNVERIFIED"
    if other_options:
        assert result.preamble == prior.preamble
        assert result.buy_policy == prior.buy_policy
        assert result.alert == prior.alert
        assert result.unverified_source_spans == (
            (0, 31), (55, 85), (167, 219), (226, 232), (240, 241), (252, 318),
            (330, 339), (432, 433), (602, 608), (629, 795),
        )
    else:
        assert result.unverified_source_spans == (
            (0, 219), (226, 232), (240, 241), (252, 433), (588, 795),
        )


@pytest.mark.parametrize("spans", [
    ((219, 231), (232, 240), (241, 252)),
    ((219, 226), (233, 241), (241, 252)),
    ((219, 226), (232, 240), (241, 253)),
    ((232, 240), (219, 226), (241, 252)),
    ((219.0, 226), (232, 240), (241, 252)),
])
def test_schema11_offline_source_x09_trading_rules_reject_shifted_or_expanded_spans(
    x09_schema11_source_witness, spans,
):
    raw, source_bytes = x09_schema11_source_witness
    with pytest.raises(ValueError, match="retained X09 trading rule spans"):
        _analyze_x09_schema11(raw, source_bytes, trading_rule_spans=spans)


def test_schema11_offline_source_x09_trading_rules_reject_foreign_or_forged_source(
    x09_schema11_source_witness,
):
    raw, source_bytes = x09_schema11_source_witness
    foreign = source_bytes.replace(b"2026-08-01", b"2026-08-02")
    assert foreign != source_bytes
    assert all(foreign.decode()[start:end] == source_bytes.decode()[start:end]
               for start, end in _X09_TRADING_RULE_SPANS)
    for original, claimed_hash in ((foreign, sha256(foreign).hexdigest()),
                                   (foreign, sha256(source_bytes).hexdigest()),
                                   (source_bytes, sha256(foreign).hexdigest())):
        with pytest.raises(ValueError, match="retained X09 UTF-8 source"):
            _analyze_x09_schema11(raw, original, trading_rule_spans=_X09_TRADING_RULE_SPANS,
                                  source_sha256=claimed_hash)


def test_schema11_offline_source_x09_trading_rules_read_tick_from_the_exact_clause(
    x09_schema11_source_witness,
):
    from trade_plan_monitor.ai.source_literal_sentences import x09_trading_rules

    raw, source_bytes = x09_schema11_source_witness
    source = source_bytes.decode()
    start, end = _X09_TRADING_RULE_SPANS[1]
    changed = source[:start] + source[start:end].replace("1分", "2分") + source[end:]
    assert changed != source and len(changed) == len(source)
    assert x09_trading_rules(changed, _X09_TRADING_RULE_SPANS)["tick_size_fen"] == 2
    encoded = changed.encode("utf-8")
    with pytest.raises(ValueError, match="retained X09 UTF-8 source"):
        _analyze_x09_schema11(raw, encoded, trading_rule_spans=_X09_TRADING_RULE_SPANS,
                              source_sha256=sha256(encoded).hexdigest())


@pytest.mark.parametrize(("field", "value"), [
    ("settlement", "SAME_SESSION"),
    ("tick_size_fen", 2),
    ("special_state_restrictions", "ALLOW_UNVERIFIED"),
])
def test_schema11_offline_source_x09_trading_rules_keep_native_codec_rejections(
    x09_schema11_source_witness, field, value,
):
    from trade_plan_monitor.domain.plan_codec import PlanDocumentError

    raw, source_bytes = x09_schema11_source_witness
    changed = {**raw, "trading_rules": {**raw["trading_rules"], field: value}}
    with pytest.raises(PlanDocumentError) as error:
        _analyze_x09_schema11(changed, source_bytes, trading_rule_spans=_X09_TRADING_RULE_SPANS)
    assert error.value.code == "INVALID_PLAN"


@pytest.mark.parametrize("wire_rules", [None, {"tick_size_fen": True}, {"tick_size_fen": 1.0}])
def test_schema11_offline_source_x09_trading_rules_compare_the_normalized_candidate(
    x09_schema11_source_witness, wire_rules,
):
    raw, source_bytes = x09_schema11_source_witness
    changed = raw.copy()
    if wire_rules is None:
        del changed["trading_rules"]
    else:
        changed["trading_rules"] = wire_rules
    expected = _analyze_x09_schema11(raw, source_bytes, trading_rule_spans=_X09_TRADING_RULE_SPANS)
    result = _analyze_x09_schema11(changed, source_bytes,
                                  trading_rule_spans=_X09_TRADING_RULE_SPANS)
    assert result == expected


def test_schema11_offline_source_x09_trading_rules_result_has_no_review_or_storage_shape(
    x09_schema11_source_witness,
):
    from dataclasses import asdict

    from pydantic import ValidationError

    from trade_plan_monitor.ai.daily_review import DailyReviewSnapshot
    from trade_plan_monitor.ai.source_coverage_models import CoverageAssessment
    from trade_plan_monitor.state.source_coverage_values import (
        CoverageReviewReceipt,
        StoredCoverage,
    )

    raw, source_bytes = x09_schema11_source_witness
    result = _analyze_x09_schema11(raw, source_bytes, trading_rule_spans=_X09_TRADING_RULE_SPANS)
    for model in (CoverageAssessment, DailyReviewSnapshot, CoverageReviewReceipt):
        with pytest.raises(ValidationError):
            model.model_validate(result)
        with pytest.raises(ValidationError):
            model.model_validate(asdict(result))
    with pytest.raises(ValidationError) as error:
        StoredCoverage.model_validate({
            "plan_version_id": "pma-x09", "revision": 1, "before_hash": None,
            "command_id": "request", "request_hash": "0" * 64,
            "assessment": asdict(result), "created_at": "2026-11-26T10:00:00+08:00",
            "evidence_hash": "0" * 64,
        })
    assert {row["loc"][0] for row in error.value.errors()} == {"assessment"}


_X09_SIGNAL_POLICY_SPANS = ((277, 290), (291, 301), (302, 317))


def test_schema11_offline_source_x09_signal_policy_binds_exact_paths(x09_schema11_source_witness):
    raw, source_bytes = x09_schema11_source_witness
    options = dict(alert_span=(588, 629), buy_policy_spans=_X09_BUY_POLICY_SPANS,
                   preamble_spans=_X09_PREAMBLE_SPANS, trading_rule_spans=_X09_TRADING_RULE_SPANS)
    baseline = _analyze_x09_schema11(raw, source_bytes, **options)
    result = _analyze_x09_schema11(raw, source_bytes, signal_policy_spans=_X09_SIGNAL_POLICY_SPANS, **options)
    assert not hasattr(baseline, "signal_policy")
    assert result.signal_policy.spans == _X09_SIGNAL_POLICY_SPANS
    assert result.signal_policy.fields == (
        ("execution_policy.ordinary_conflict", "BLOCK_BOTH"),
        ("execution_policy.risk_priority", "SEVERE_THEN_ORDINARY"),
        ("ordinary_rules[0].invalidation", "RISK_OR_REVIEWED_INVALIDATION"),
    )
    assert (result.source_sha256, result.candidate_content_hash) == (
        baseline.source_sha256, baseline.candidate_content_hash,
    )
    before = {offset for start, end in baseline.unverified_source_spans for offset in range(start, end)}
    after = {offset for start, end in result.unverified_source_spans for offset in range(start, end)}
    assert after == before - {offset for start, end in _X09_SIGNAL_POLICY_SPANS for offset in range(start, end)}
    assert set(range(602, 608)) <= after
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False


@pytest.mark.parametrize("spans", [
    ((277, 289), (291, 301), (302, 317)),
    ((291, 301), (277, 290), (302, 317)),
    ((277, 290), (291, 301), (602, 608)),
])
def test_schema11_offline_source_x09_signal_policy_rejects_wrong_spans(x09_schema11_source_witness, spans):
    raw, source_bytes = x09_schema11_source_witness
    with pytest.raises(ValueError, match="exact retained X09 signal policy spans"):
        _analyze_x09_schema11(raw, source_bytes, signal_policy_spans=spans)


def test_schema11_offline_source_x09_signal_policy_rejects_changed_order(x09_schema11_source_witness):
    from hashlib import sha256

    raw, source_bytes = x09_schema11_source_witness
    altered = source_bytes.decode("utf-8").replace("严重风险先于普通风险", "普通风险先于严重风险").encode("utf-8")
    assert altered != source_bytes and len(altered) == len(source_bytes)
    with pytest.raises(ValueError, match="retained X09 UTF-8 source"):
        _analyze_x09_schema11(raw, altered, signal_policy_spans=_X09_SIGNAL_POLICY_SPANS,
                              source_sha256=sha256(altered).hexdigest())


@pytest.mark.parametrize("field", ["ordinary_conflict", "risk_priority", "invalidation"])
def test_schema11_offline_source_x09_signal_policy_rejects_changed_candidate(
    x09_schema11_source_witness, field,
):
    from copy import deepcopy

    from trade_plan_monitor.domain.plan_codec import PlanDocumentError

    raw, source_bytes = x09_schema11_source_witness
    changed = deepcopy(raw)
    owner = changed["ordinary_rules"][0] if field == "invalidation" else changed["execution_policy"]
    owner[field] = "NONE"
    with pytest.raises(PlanDocumentError) as error:
        _analyze_x09_schema11(changed, source_bytes, signal_policy_spans=_X09_SIGNAL_POLICY_SPANS)
    assert error.value.code == "INVALID_PLAN"


_X09_HISTORICAL_BUY_EXCLUSION_SPANS = ((638, 689), (771, 794))


@pytest.mark.parametrize("combine", [False, True], ids=["tail-only", "with-existing-options"])
def test_schema11_offline_source_x09_verifies_only_the_historical_buy_exclusion(
    x09_schema11_source_witness, combine,
):
    from dataclasses import asdict

    from pydantic import ValidationError

    from trade_plan_monitor.ai.source_coverage_models import CoverageAssessment

    truth, original = _x09_truth()
    _assert_x09_truth_source(truth, original)
    raw, source_bytes = x09_schema11_source_witness
    assert source_bytes == original
    obligations = {row["id"]: row for row in truth["obligations"]}
    history, tail = obligations["B-HISTORY"], obligations["B-NO-NEW-BUY"]
    assert (tuple(history["span"]), tuple(tail["span"])) == _X09_HISTORICAL_BUY_EXCLUSION_SPANS
    assert history["candidate_fields"] == tail["candidate_fields"] == {}

    options = {}
    if combine:
        options = dict(
            alert_span=(588, 629), buy_policy_spans=_X09_BUY_POLICY_SPANS,
            preamble_spans=_X09_PREAMBLE_SPANS, trading_rule_spans=_X09_TRADING_RULE_SPANS,
            signal_policy_spans=_X09_SIGNAL_POLICY_SPANS,
        )
    baseline = _analyze_x09_schema11(raw, source_bytes, **options)
    result = _analyze_x09_schema11(
        raw, source_bytes, historical_buy_exclusion_spans=_X09_HISTORICAL_BUY_EXCLUSION_SPANS,
        **options,
    )
    assert not hasattr(baseline, "historical_buy_exclusion")
    start, end = tail["span"]
    proof = result.historical_buy_exclusion
    assert (proof.history_span, proof.span, proof.state, proof.paths) == (
        tuple(history["span"]), (start, end), "CONTEXT_VERIFIED", (),
    )
    assert proof.group_id == daily_hash("source-literal-sentence-v1", {
        "source_hash": truth["source"]["sha256"], "start": start, "end": end,
        "historical_span": history["span"], "expected": (),
        "context": "X09_HISTORICAL_BUY_EXCLUSION", "collection_sizes": [],
    })
    before = asdict(baseline)
    after = asdict(result)
    unverified_before = {offset for low, high in before.pop("unverified_source_spans")
                         for offset in range(low, high)}
    unverified_after = {offset for low, high in after.pop("unverified_source_spans")
                        for offset in range(low, high)}
    assert unverified_after == unverified_before - set(range(start, end))
    assert (set(range(630, 771)) | {794}) <= unverified_after
    assert {name: after[name] for name in before} == before
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False
    with pytest.raises(ValidationError):
        CoverageAssessment.model_validate(asdict(result))


@pytest.mark.parametrize("spans", [
    ((690, 736), (771, 794)),
    ((638, 689), (771, 795)),
    ((638.0, 689), (771, 794)),
])
def test_schema11_offline_source_x09_rejects_wrong_historical_buy_exclusion_spans(
    x09_schema11_source_witness, spans,
):
    raw, source_bytes = x09_schema11_source_witness
    with pytest.raises(ValueError, match="exact retained X09 historical buy exclusion spans"):
        _analyze_x09_schema11(raw, source_bytes, historical_buy_exclusion_spans=spans)


@pytest.mark.parametrize(("old", "new"), [
    ("bought 100 shares", "bought 101 shares"),
    ("历史100股", "历史101股"),
    ("历史100股不是本次库存，也不产生第二条买入。", "历史100股计为本次库存，且应产生第二条买入。"),
])
def test_schema11_offline_source_x09_rejects_changed_historical_buy_exclusion_source(
    x09_schema11_source_witness, old, new,
):
    raw, source_bytes = x09_schema11_source_witness
    changed = source_bytes.replace(old.encode("utf-8"), new.encode("utf-8"), 1)
    assert changed != source_bytes and len(changed) == len(source_bytes)
    with pytest.raises(ValueError, match="retained X09 UTF-8 source and SHA-256"):
        _analyze_x09_schema11(raw, changed, source_sha256=sha256(changed).hexdigest(),
                              historical_buy_exclusion_spans=_X09_HISTORICAL_BUY_EXCLUSION_SPANS)


@pytest.mark.parametrize("select_tail", [False, True], ids=["history-only", "with-tail"])
def test_schema11_offline_source_x09_verifies_only_the_selected_historical_buy(
    x09_schema11_source_witness, select_tail,
):
    truth, original = _x09_truth()
    _assert_x09_truth_source(truth, original)
    raw, source_bytes = x09_schema11_source_witness
    assert source_bytes == original
    history, = (row for row in truth["obligations"] if row["id"] == "B-HISTORY")
    start, end = history["span"]
    assert (start, end) == (638, 689) and history["candidate_fields"] == {}

    options = {"historical_buy_exclusion_spans": _X09_HISTORICAL_BUY_EXCLUSION_SPANS} if select_tail else {}
    baseline = _analyze_x09_schema11(raw, source_bytes, **options)
    result = _analyze_x09_schema11(raw, source_bytes, historical_buy_span=(start, end), **options)
    assert not hasattr(baseline, "historical_buy")
    proof = result.historical_buy
    assert (proof.span, proof.context, proof.state, proof.paths) == (
        (start, end), "HISTORICAL_TRADE_EN", "CONTEXT_VERIFIED", (),
    )
    assert result.historical_buy_exclusion == getattr(baseline, "historical_buy_exclusion", None)
    assert (result.source_sha256, result.candidate_content_hash) == (
        baseline.source_sha256, baseline.candidate_content_hash,
    )
    before = {offset for low, high in baseline.unverified_source_spans for offset in range(low, high)}
    after = {offset for low, high in result.unverified_source_spans for offset in range(low, high)}
    assert after == before - set(range(start, end))
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False


def test_schema11_offline_source_x09_historical_buy_rejects_adjacent_holdings(
    x09_schema11_source_witness,
):
    raw, source_bytes = x09_schema11_source_witness
    with pytest.raises(ValueError, match="exact retained X09 historical buy span"):
        _analyze_x09_schema11(raw, source_bytes, historical_buy_span=(690, 736))


@pytest.mark.parametrize(("old", "new"), [
    (b"2026-08-01", b"2026-08-02"),
    (b"bought 100 shares", b"bought 101 shares"),
], ids=["changed-date", "changed-quantity"])
def test_schema11_offline_source_x09_historical_buy_rejects_changed_original(
    x09_schema11_source_witness, old, new,
):
    raw, source_bytes = x09_schema11_source_witness
    changed = source_bytes.replace(old, new, 1)
    assert changed != source_bytes and len(changed) == len(source_bytes)
    with pytest.raises(ValueError, match="retained X09 UTF-8 source and SHA-256"):
        _analyze_x09_schema11(raw, changed, source_sha256=sha256(changed).hexdigest(),
                              historical_buy_span=(638, 689))


@pytest.mark.parametrize("combine", [False, True], ids=["report-only", "with-history-and-tail"])
def test_schema11_offline_source_x09_verifies_only_the_selected_zero_holdings_report(
    x09_schema11_source_witness, combine,
):
    from dataclasses import asdict

    truth, original = _x09_truth()
    _assert_x09_truth_source(truth, original)
    raw, source_bytes = x09_schema11_source_witness
    assert source_bytes == original
    report, = (row for row in truth["obligations"] if row["id"] == "B-HOLDINGS")
    start, end = report["span"]
    assert (start, end) == (690, 736) and report["candidate_fields"] == {}
    assert report["obligation"] == "REPORTED_ZERO_IS_NOT_ACCOUNT_TRUTH"

    options = {}
    if combine:
        options = dict(
            historical_buy_span=(638, 689),
            historical_buy_exclusion_spans=_X09_HISTORICAL_BUY_EXCLUSION_SPANS,
        )
    baseline = _analyze_x09_schema11(raw, source_bytes, **options)
    result = _analyze_x09_schema11(
        raw, source_bytes, reported_zero_holdings_span=(start, end), **options,
    )
    assert not hasattr(baseline, "reported_zero_holdings")
    assert asdict(result.reported_zero_holdings) == {
        "span": (start, end), "context": "ACCOUNT_ZERO_EN", "state": "CONTEXT_VERIFIED", "paths": (),
    }
    assert result.historical_buy == getattr(baseline, "historical_buy", None)
    assert result.historical_buy_exclusion == getattr(baseline, "historical_buy_exclusion", None)
    assert (result.source_sha256, result.candidate_content_hash) == (
        baseline.source_sha256, baseline.candidate_content_hash,
    )
    before = {offset for low, high in baseline.unverified_source_spans for offset in range(low, high)}
    after = {offset for low, high in result.unverified_source_spans for offset in range(low, high)}
    assert after == before - set(range(start, end))
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False


def test_schema11_offline_source_x09_zero_holdings_report_rejects_adjacent_history(
    x09_schema11_source_witness,
):
    raw, source_bytes = x09_schema11_source_witness
    with pytest.raises(ValueError, match="exact retained X09 reported zero holdings span"):
        _analyze_x09_schema11(raw, source_bytes, reported_zero_holdings_span=(638, 689))


def test_schema11_offline_source_x09_zero_holdings_report_rejects_same_length_change(
    x09_schema11_source_witness,
):
    raw, source_bytes = x09_schema11_source_witness
    changed = source_bytes.replace(b"current holdings are 0 shares", b"current holdings are 1 shares", 1)
    assert changed != source_bytes and len(changed) == len(source_bytes)
    with pytest.raises(ValueError, match="retained X09 UTF-8 source and SHA-256"):
        _analyze_x09_schema11(raw, changed, source_sha256=sha256(changed).hexdigest(),
                              reported_zero_holdings_span=(690, 736))


_X09_CLOSE_FLOOR_RESTATEMENT_SPANS = ((439, 453), (737, 771))


@pytest.mark.parametrize("combine", [False, True], ids=["restatement-only", "with-other-background"])
def test_schema11_offline_source_x09_verifies_only_the_close_floor_restatement(
    x09_schema11_source_witness, combine,
):
    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    raw, source_bytes = x09_schema11_source_witness
    assert source_bytes == source
    obligations = {row["id"]: row for row in truth["obligations"]}
    floor, repeat = obligations["A-FLOOR"], obligations["B-REPEAT"]
    assert (floor["partition"], repeat["partition"]) == ("A", "B")
    assert repeat["candidate_fields"] == {}
    floor_span, repeat_span = tuple(floor["span"]), tuple(repeat["span"])
    assert (floor_span, repeat_span) == _X09_CLOSE_FLOOR_RESTATEMENT_SPANS
    (threshold_fen,) = floor["candidate_fields"].values()

    options = {}
    if combine:
        options = dict(
            historical_buy_span=(638, 689), reported_zero_holdings_span=(690, 736),
            historical_buy_exclusion_spans=_X09_HISTORICAL_BUY_EXCLUSION_SPANS,
        )
    baseline = _analyze_x09_schema11(raw, source_bytes, **options)
    result = _analyze_x09_schema11(
        raw, source_bytes, close_floor_restatement_spans=(floor_span, repeat_span), **options,
    )
    assert not hasattr(baseline, "close_floor_restatement")
    proof = result.close_floor_restatement
    assert (proof.original_floor_span, proof.span) == (floor_span, repeat_span)
    assert (proof.comparator, proof.floor_fen) == ("GTE", int(threshold_fen)) == ("GTE", 1000)
    assert (proof.state, proof.paths, result.authority_granted) == ("CONTEXT_VERIFIED", (), False)
    assert result.status == "PARTIAL_OFFLINE"
    for name in ("historical_buy", "reported_zero_holdings", "historical_buy_exclusion"):
        assert getattr(result, name) == getattr(baseline, name, None)
    assert (result.source_sha256, result.candidate_content_hash) == (
        baseline.source_sha256, baseline.candidate_content_hash,
    )
    before = {offset for low, high in baseline.unverified_source_spans for offset in range(low, high)}
    after = {offset for low, high in result.unverified_source_spans for offset in range(low, high)}
    assert after == before - set(range(*repeat_span))

    if combine:
        background_proofs = {
            "B-HISTORY": result.historical_buy,
            "B-HOLDINGS": result.reported_zero_holdings,
            "B-REPEAT": result.close_floor_restatement,
            "B-NO-NEW-BUY": result.historical_buy_exclusion,
        }
        for obligation_id, background_proof in background_proofs.items():
            assert background_proof.span == tuple(obligations[obligation_id]["span"])
            assert (background_proof.state, background_proof.paths) == ("CONTEXT_VERIFIED", ())

        b_start, b_end = truth["source"]["partitions"]["B"]
        remaining = tuple(
            (max(low, b_start), min(high, b_end))
            for low, high in result.unverified_source_spans
            if low < b_end and b_start < high
        )
        assert remaining == ((630, 638), (689, 690), (736, 737), (794, 795))
        text = source.decode("utf-8")
        assert tuple(text[low:high] for low, high in remaining) == ("B. 背景说明\n", "\n", "\n", "\n")


def test_schema11_offline_source_x09_close_floor_restatement_rejects_exception_anchor(
    x09_schema11_source_witness,
):
    raw, source_bytes = x09_schema11_source_witness
    with pytest.raises(ValueError, match="exact retained X09 close floor restatement spans"):
        _analyze_x09_schema11(raw, source_bytes, close_floor_restatement_spans=((517, 527), (737, 771)))


@pytest.mark.parametrize(("old", "new"), [
    ("A规定收盘>=", "A规定收盘<="),
    ("A规定收盘>=10.00", "A规定收盘>=11.00"),
], ids=["changed-comparator", "changed-threshold"])
def test_schema11_offline_source_x09_close_floor_restatement_rejects_same_length_change(
    x09_schema11_source_witness, old, new,
):
    raw, source_bytes = x09_schema11_source_witness
    changed = source_bytes.replace(old.encode("utf-8"), new.encode("utf-8"), 1)
    assert changed != source_bytes and len(changed) == len(source_bytes)
    with pytest.raises(ValueError, match="retained X09 UTF-8 source and SHA-256"):
        _analyze_x09_schema11(raw, changed, source_sha256=sha256(changed).hexdigest(),
                              close_floor_restatement_spans=_X09_CLOSE_FLOOR_RESTATEMENT_SPANS)


def test_schema11_offline_source_x09_close_floor_restatement_rejects_candidate_using_exception_floor(
    x09_schema11_source_witness,
):
    from copy import deepcopy

    raw, source_bytes = x09_schema11_source_witness
    changed = deepcopy(raw)
    outer_floor, _, volume = changed["ordinary_rules"][0]["condition"]["conditions"]
    exception_floor = volume["conditions"][1]["conditions"][0]
    outer_floor["reference"]["value"] = exception_floor["reference"]["value"]
    with pytest.raises(ValueError, match="candidate does not match the retained X09 daily relationship"):
        _analyze_x09_schema11(changed, source_bytes, close_floor_restatement_spans=_X09_CLOSE_FLOOR_RESTATEMENT_SPANS)


def test_schema11_offline_source_x09_verifies_only_the_selected_instrument(
    x09_schema11_source_witness,
):
    truth, original = _x09_truth()
    _assert_x09_truth_source(truth, original)
    raw, source_bytes = x09_schema11_source_witness
    assert source_bytes == original
    obligation, = (row for row in truth["obligations"] if row["id"] == "P-INSTRUMENT")
    span = tuple(obligation["span"])
    assert span == (13, 30)

    options = dict(preamble_spans=_X09_PREAMBLE_SPANS,
                   close_floor_restatement_spans=_X09_CLOSE_FLOOR_RESTATEMENT_SPANS)
    baseline = _analyze_x09_schema11(raw, source_bytes, **options)
    result = _analyze_x09_schema11(raw, source_bytes, instrument_span=span, **options)
    assert not hasattr(baseline, "instrument")
    proof = result.instrument
    assert proof.span == span
    assert (proof.symbol, proof.market) == (
        obligation["candidate_fields"]["/symbol"], obligation["candidate_fields"]["/market"],
    ) == ("600000.SH", "SSE")
    assert result.preamble == baseline.preamble
    assert result.close_floor_restatement == baseline.close_floor_restatement
    assert (result.source_sha256, result.candidate_content_hash) == (
        baseline.source_sha256, baseline.candidate_content_hash,
    )
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False
    before = {offset for low, high in baseline.unverified_source_spans for offset in range(low, high)}
    after = {offset for low, high in result.unverified_source_spans for offset in range(low, high)}
    assert after == before - set(range(*span))


@pytest.mark.parametrize("identity", [{"symbol": "600001.SH"}, {"market": "SZSE"}])
def test_schema11_offline_source_x09_instrument_rejects_identity_mismatch(
    x09_schema11_source_witness, identity,
):
    raw, source_bytes = x09_schema11_source_witness
    with pytest.raises(ValueError, match="X09 source security and market"):
        _analyze_x09_schema11({**raw, **identity}, source_bytes, instrument_span=(13, 30))


def test_schema11_offline_source_x09_instrument_rejects_adjacent_span(x09_schema11_source_witness):
    raw, source_bytes = x09_schema11_source_witness
    with pytest.raises(ValueError, match="exact retained X09 instrument span"):
        _analyze_x09_schema11(raw, source_bytes, instrument_span=(31, 55))


@pytest.mark.parametrize("instrument_span", [None, (13, 30)], ids=["denomination-only", "with-instrument"])
def test_schema11_offline_source_x09_verifies_only_the_selected_price_denomination(
    x09_schema11_source_witness, instrument_span,
):
    truth, original = _x09_truth()
    _assert_x09_truth_source(truth, original)
    raw, source_bytes = x09_schema11_source_witness
    assert source_bytes == original
    obligation, = (row for row in truth["obligations"] if row["id"] == "P-DENOMINATION")
    span = tuple(obligation["span"])
    assert span == (71, 84) and obligation["obligation"] == "CNY_EXACT_FEN"
    assert obligation["candidate_fields"] == {}

    baseline = _analyze_x09_schema11(raw, source_bytes, instrument_span=instrument_span)
    result = _analyze_x09_schema11(raw, source_bytes, instrument_span=instrument_span,
                                  price_denomination_span=span)
    proof = result.price_denomination
    assert proof.span == span
    assert (proof.currency, proof.source_unit, proof.normalized_unit) == ("CNY", "YUAN", "FEN")
    assert (proof.state, proof.paths) == ("CONTEXT_VERIFIED", ())
    assert result.instrument == getattr(baseline, "instrument", None)
    assert (result.source_sha256, result.candidate_content_hash) == (
        baseline.source_sha256, baseline.candidate_content_hash,
    )
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False
    before = {offset for low, high in baseline.unverified_source_spans for offset in range(low, high)}
    after = {offset for low, high in result.unverified_source_spans for offset in range(low, high)}
    assert after == before - set(range(*span))


def test_schema11_offline_source_x09_price_denomination_rejects_tick_span(x09_schema11_source_witness):
    raw, source_bytes = x09_schema11_source_witness
    with pytest.raises(ValueError, match="exact retained X09 price denomination span"):
        _analyze_x09_schema11(raw, source_bytes, price_denomination_span=(232, 240))


def test_schema11_offline_source_x09_price_denomination_rejects_same_length_change(
    x09_schema11_source_witness,
):
    raw, source_bytes = x09_schema11_source_witness
    changed = source_bytes.replace("精确到分".encode("utf-8"), "精确到厘".encode("utf-8"), 1)
    assert changed != source_bytes and len(changed) == len(source_bytes)
    with pytest.raises(ValueError, match="retained X09 UTF-8 source and SHA-256"):
        _analyze_x09_schema11(raw, changed, source_sha256=sha256(changed).hexdigest(),
                              price_denomination_span=(71, 84))


def test_schema11_offline_source_x09_verifies_only_the_selected_no_order_declaration(
    x09_schema11_source_witness,
):
    truth, original = _x09_truth()
    _assert_x09_truth_source(truth, original)
    raw, source_bytes = x09_schema11_source_witness
    assert source_bytes == original
    obligation, = (row for row in truth["obligations"] if row["id"] == "P-NO-ORDER")
    span = tuple(obligation["span"])
    assert span == (64, 70) and obligation["candidate_fields"] == {}

    options = dict(instrument_span=(13, 30), price_denomination_span=(71, 84))
    baseline = _analyze_x09_schema11(raw, source_bytes, **options)
    result = _analyze_x09_schema11(raw, source_bytes, no_order_span=span, **options)
    assert not hasattr(baseline, "no_order")
    proof = result.no_order
    assert (proof.span, proof.context, proof.state, proof.paths) == (
        span, obligation["obligation"], "CONTEXT_VERIFIED", (),
    )
    assert result.instrument == baseline.instrument
    assert result.price_denomination == baseline.price_denomination
    assert (result.source_sha256, result.candidate_content_hash) == (
        baseline.source_sha256, baseline.candidate_content_hash,
    )
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False
    before = {offset for low, high in baseline.unverified_source_spans for offset in range(low, high)}
    after = {offset for low, high in result.unverified_source_spans for offset in range(low, high)}
    assert after == before - set(range(*span))


def test_schema11_offline_source_x09_no_order_declaration_rejects_adjacent_span(
    x09_schema11_source_witness,
):
    raw, source_bytes = x09_schema11_source_witness
    with pytest.raises(ValueError, match="exact retained X09 no-order declaration span"):
        _analyze_x09_schema11(raw, source_bytes, no_order_span=(56, 63))


def test_schema11_offline_source_x09_no_order_declaration_rejects_same_length_change(
    x09_schema11_source_witness,
):
    raw, source_bytes = x09_schema11_source_witness
    changed = source_bytes.replace("不是下单指令".encode("utf-8"), "这是下单指令".encode("utf-8"), 1)
    assert changed != source_bytes and len(changed) == len(source_bytes)
    with pytest.raises(ValueError, match="retained X09 UTF-8 source and SHA-256"):
        _analyze_x09_schema11(raw, changed, source_sha256=sha256(changed).hexdigest(), no_order_span=(64, 70))


@pytest.mark.parametrize("no_order_span", [None, (64, 70)], ids=["simulation-only", "with-no-order"])
def test_schema11_offline_source_x09_verifies_only_the_selected_simulation_declaration(
    x09_schema11_source_witness, no_order_span,
):
    truth, original = _x09_truth()
    _assert_x09_truth_source(truth, original)
    raw, source_bytes = x09_schema11_source_witness
    assert source_bytes == original
    obligation, = (row for row in truth["obligations"] if row["id"] == "P-SIM")
    span = tuple(obligation["span"])
    assert span == (4, 12) and obligation["candidate_fields"] == {}

    options = dict(instrument_span=(13, 30), price_denomination_span=(71, 84), no_order_span=no_order_span)
    baseline = _analyze_x09_schema11(raw, source_bytes, **options)
    result = _analyze_x09_schema11(raw, source_bytes, simulation_declaration_span=span, **options)
    assert getattr(baseline, "simulation_declaration", None) is None
    proof = result.simulation_declaration
    assert (proof.span, proof.context, proof.state, proof.paths) == (
        span, obligation["obligation"], "CONTEXT_VERIFIED", (),
    )
    assert result.no_order == getattr(baseline, "no_order", None)
    assert result.instrument == baseline.instrument
    assert result.price_denomination == baseline.price_denomination
    assert (result.source_sha256, result.candidate_content_hash) == (
        baseline.source_sha256, baseline.candidate_content_hash,
    )
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False
    before = {offset for low, high in baseline.unverified_source_spans for offset in range(low, high)}
    after = {offset for low, high in result.unverified_source_spans for offset in range(low, high)}
    assert after == before - set(range(*span))


def test_schema11_offline_source_x09_simulation_declaration_rejects_instrument_span(
    x09_schema11_source_witness,
):
    raw, source_bytes = x09_schema11_source_witness
    with pytest.raises(ValueError, match="exact retained X09 simulation declaration span"):
        _analyze_x09_schema11(raw, source_bytes, simulation_declaration_span=(13, 30))


def test_schema11_offline_source_x09_simulation_declaration_rejects_same_length_change(
    x09_schema11_source_witness,
):
    raw, source_bytes = x09_schema11_source_witness
    changed = source_bytes.replace("独立模拟监控计划".encode("utf-8"), "独立实盘监控计划".encode("utf-8"), 1)
    assert changed != source_bytes and len(changed) == len(source_bytes)
    with pytest.raises(ValueError, match="retained X09 UTF-8 source and SHA-256"):
        _analyze_x09_schema11(raw, changed, source_sha256=sha256(changed).hexdigest(),
                              simulation_declaration_span=(4, 12))


def test_schema11_offline_source_x09_verifies_only_the_account_initialization_exclusion(
    x09_schema11_source_witness,
):
    truth, original = _x09_truth()
    _assert_x09_truth_source(truth, original)
    raw, source_bytes = x09_schema11_source_witness
    assert source_bytes == original
    obligation, = (row for row in truth["obligations"] if row["id"] == "P-NO-ACCOUNT")
    span = tuple(obligation["span"])
    assert span == (253, 277) and obligation["candidate_fields"] == {}

    options = dict(no_order_span=(64, 70), simulation_declaration_span=(4, 12),
                   reported_zero_holdings_span=(690, 736))
    baseline = _analyze_x09_schema11(raw, source_bytes, **options)
    result = _analyze_x09_schema11(
        raw, source_bytes, account_initialization_exclusion_span=span, **options,
    )
    assert not hasattr(baseline, "account_initialization_exclusion")
    proof = result.account_initialization_exclusion
    assert (proof.span, proof.context, proof.state, proof.paths) == (
        span, obligation["obligation"], "CONTEXT_VERIFIED", (),
    )
    assert result.no_order == baseline.no_order
    assert result.simulation_declaration == baseline.simulation_declaration
    assert result.reported_zero_holdings == baseline.reported_zero_holdings
    assert (result.source_sha256, result.candidate_content_hash) == (
        baseline.source_sha256, baseline.candidate_content_hash,
    )
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False
    before = {offset for low, high in baseline.unverified_source_spans for offset in range(low, high)}
    after = {offset for low, high in result.unverified_source_spans for offset in range(low, high)}
    assert after == before - set(range(*span))


def test_schema11_offline_source_x09_account_initialization_exclusion_rejects_holdings_span(
    x09_schema11_source_witness,
):
    raw, source_bytes = x09_schema11_source_witness
    with pytest.raises(ValueError, match="exact retained X09 account initialization exclusion span"):
        _analyze_x09_schema11(raw, source_bytes, account_initialization_exclusion_span=(690, 736))


@pytest.mark.parametrize(("old", "new"), [
    ("本源不确认", "本源已确认"),
    ("不能初始化库存", "可以初始化库存"),
], ids=["claimed-account-facts", "granted-initialization"])
def test_schema11_offline_source_x09_account_initialization_exclusion_rejects_same_length_change(
    x09_schema11_source_witness, old, new,
):
    raw, source_bytes = x09_schema11_source_witness
    changed = source_bytes.replace(old.encode("utf-8"), new.encode("utf-8"), 1)
    assert changed != source_bytes and len(changed) == len(source_bytes)
    with pytest.raises(ValueError, match="retained X09 UTF-8 source and SHA-256"):
        _analyze_x09_schema11(raw, changed, source_sha256=sha256(changed).hexdigest(),
                              account_initialization_exclusion_span=(253, 277))


@pytest.mark.parametrize(("options", "legacy_result"), [
    ({}, "Schema11OfflineSourceAnalysis"),
    ({"no_order_span": (64, 70)}, "Schema11OfflineSourceWithPlanDeclarations"),
    ({"simulation_declaration_span": (4, 12)}, "Schema11OfflineSourceWithPlanDeclarations"),
    ({"account_initialization_exclusion_span": (253, 277)},
     "Schema11OfflineSourceWithAccountInitializationExclusion"),
    ({"no_order_span": (64, 70), "simulation_declaration_span": (4, 12),
      "account_initialization_exclusion_span": (253, 277)},
     "Schema11OfflineSourceWithAccountInitializationExclusion"),
], ids=["only-enablement", "with-no-order", "with-simulation", "with-account-exclusion",
        "with-all-plan-declarations"])
def test_schema11_offline_source_x09_verifies_only_selected_human_enablement(
    x09_schema11_source_witness, options, legacy_result,
):
    from dataclasses import fields

    truth, original = _x09_truth()
    _assert_x09_truth_source(truth, original)
    raw, source_bytes = x09_schema11_source_witness
    assert source_bytes == original
    obligation, = (row for row in truth["obligations"] if row["id"] == "P-ENABLE")
    span = tuple(obligation["span"])
    assert span == (56, 63) and obligation["candidate_fields"] == {}

    baseline = _analyze_x09_schema11(raw, source_bytes, **options)
    assert type(baseline).__name__ == legacy_result
    assert not hasattr(baseline, "human_enablement")
    result = _analyze_x09_schema11(raw, source_bytes, human_enablement_span=span, **options)
    unselected = _analyze_x09_schema11(raw, source_bytes, human_enablement_span=None, **options)
    assert type(unselected) is type(baseline) and unselected == baseline
    proof = result.human_enablement
    assert (proof.span, proof.context, proof.state, proof.paths) == (
        span, obligation["obligation"], "CONTEXT_VERIFIED", (),
    )
    for item in fields(baseline):
        if item.name != "unverified_source_spans":
            assert getattr(result, item.name) == getattr(baseline, item.name)
    assert (result.schema_version, result.execution_version) == (11, "condition-plan-v7")
    assert result.source_sha256 == truth["source"]["sha256"]
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False
    before = {offset for low, high in baseline.unverified_source_spans for offset in range(low, high)}
    after = {offset for low, high in result.unverified_source_spans for offset in range(low, high)}
    assert after == before - set(range(*span))
    assert set(range(31, 55)) <= after


@pytest.mark.parametrize("span", [(31, 55), (64, 70), (56.0, 63), (56, 63.0)],
                         ids=["plan-date", "no-order", "float-start", "float-end"])
def test_schema11_offline_source_x09_human_enablement_rejects_wrong_span(
    x09_schema11_source_witness, span,
):
    raw, source_bytes = x09_schema11_source_witness
    with pytest.raises(ValueError, match="exact retained X09 human enablement declaration span"):
        _analyze_x09_schema11(raw, source_bytes, human_enablement_span=span)


def test_schema11_offline_source_x09_human_enablement_rejects_same_length_change(
    x09_schema11_source_witness,
):
    raw, source_bytes = x09_schema11_source_witness
    changed = source_bytes.replace("须人工显式启用".encode(), "可人工显式启用".encode(), 1)
    assert changed != source_bytes and len(changed) == len(source_bytes)
    with pytest.raises(ValueError, match="retained X09 UTF-8 source and SHA-256"):
        _analyze_x09_schema11(
            raw, changed, source_sha256=sha256(changed).hexdigest(), human_enablement_span=(56, 63),
        )


@pytest.mark.parametrize(("options", "legacy_result"), [
    ({}, "Schema11OfflineSourceAnalysis"),
    ({"preamble_spans": ((31, 55), (85, 167))}, "Schema11OfflineSourceWithPreamble"),
    ({"preamble_spans": ((31, 55), (85, 167)), "human_enablement_span": (56, 63)},
     "Schema11OfflineSourceWithHumanEnablement"),
    ({"preamble_spans": ((31, 55), (85, 167)), "human_enablement_span": (56, 63),
      "no_order_span": (64, 70), "simulation_declaration_span": (4, 12),
      "account_initialization_exclusion_span": (253, 277)},
     "Schema11OfflineSourceWithHumanEnablement"),
], ids=["only-session-offsets", "with-preamble", "with-preamble-and-enablement", "with-all-declarations"])
def test_schema11_offline_source_x09_verifies_only_selected_session_offsets(
    x09_schema11_source_witness, options, legacy_result,
):
    from dataclasses import fields

    truth, original = _x09_truth()
    _assert_x09_truth_source(truth, original)
    raw, source_bytes = x09_schema11_source_witness
    assert source_bytes == original
    obligation, = (row for row in truth["obligations"] if row["id"] == "P-SESSION")
    span = tuple(obligation["span"])
    assert span == (167, 179) and obligation["candidate_fields"] == {}
    assert obligation["quote"] == source_bytes.decode("utf-8")[slice(*span)] == "D是本日，D-1是前日。"

    baseline = _analyze_x09_schema11(raw, source_bytes, **options)
    assert type(baseline).__name__ == legacy_result
    assert not hasattr(baseline, "session_offsets")
    result = _analyze_x09_schema11(raw, source_bytes, session_offsets_span=span, **options)
    unselected = _analyze_x09_schema11(raw, source_bytes, session_offsets_span=None, **options)
    assert type(unselected) is type(baseline) and unselected == baseline
    proof = result.session_offsets
    assert (proof.span, proof.context, proof.state, proof.paths) == (
        span, obligation["obligation"], "CONTEXT_VERIFIED", (),
    )
    assert {item.name for item in fields(proof)} == {"span", "context", "state", "paths"}
    for item in fields(baseline):
        if item.name != "unverified_source_spans":
            assert getattr(result, item.name) == getattr(baseline, item.name)
    assert (result.schema_version, result.execution_version) == (11, "condition-plan-v7")
    assert result.source_sha256 == truth["source"]["sha256"]
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False
    before = {offset for low, high in baseline.unverified_source_spans for offset in range(low, high)}
    after = {offset for low, high in result.unverified_source_spans for offset in range(low, high)}
    assert after == before - set(range(*span))
    assert set(range(180, 219)) <= after


@pytest.mark.parametrize("span", [(31, 55), (85, 167), (180, 219), (167.0, 179), (167, 179.0)],
                         ids=["plan-date", "daily-monitoring", "buy-grid", "float-start", "float-end"])
def test_schema11_offline_source_x09_session_offsets_rejects_wrong_span(
    x09_schema11_source_witness, span,
):
    raw, source_bytes = x09_schema11_source_witness
    with pytest.raises(ValueError, match="exact retained X09 session offsets declaration span"):
        _analyze_x09_schema11(raw, source_bytes, session_offsets_span=span)


def test_schema11_offline_source_x09_session_offsets_rejects_same_length_change(
    x09_schema11_source_witness,
):
    raw, source_bytes = x09_schema11_source_witness
    changed = source_bytes.replace("D-1是前日".encode(), "D-1是次日".encode(), 1)
    assert changed != source_bytes and len(changed) == len(source_bytes)
    with pytest.raises(ValueError, match="retained X09 UTF-8 source and SHA-256"):
        _analyze_x09_schema11(
            raw, changed, source_sha256=sha256(changed).hexdigest(), session_offsets_span=(167, 179),
        )
