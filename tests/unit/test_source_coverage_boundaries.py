"""A/B partitions and exact deadline adjustments never grant blanket source waivers."""

import json

import pytest
from tests.integration.test_market_linkage_review import source_mapping
from tests.unit.test_persistent_rule_validity import persistent_draft
from tests.unit.test_source_coverage_baseline import _baseline
from tests.unit.test_unified_plan_domain import _schema11_x09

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
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_content_sha256

_SECTIONS = [
    ("A. 执行计划", "B. 背景说明", "历史记录：2026-10-01买入100股。", "账户记录：当前持仓0股。"),
    ("A. Executable plan", "B. Background",
     "Historical record: bought 100 shares on 2026-10-01.",
     "Account record: current holdings are 0 shares."),
]
_MODE_PATH = "ordinary_rules[0].validity.mode"
_DEADLINE = "本规则有效至2026-09-30。"


_HISTORY = "Historical record: bought 270 shares on 2025-10-05."
_EXCLUSION = "历史270股不计入本次初始持仓，不新增买入规则。"


def _assess_partition_text(source):
    draft, _, _ = _baseline()
    mapping = DailyMapping(
        mapping_version="daily-mapping-v1",
        candidate_content_hash=daily_draft_content_sha256(draft),
        clauses=daily_source_clauses(source),
        bindings=(),
        supplements=(),
    )
    return assess_source_coverage(draft, mapping, source)


def _history_assessment(history, tail):
    source = f"A. 执行计划\nB. 背景说明\n{history}\n{tail}"
    return _assess_partition_text(source), source


def _obligations_inside(assessment, start, end):
    return [row for row in assessment.obligations if row.start < end and start < row.end]


@pytest.mark.parametrize("history", [_HISTORY, "历史记录：2025-12-31买入270股。"])
def test_explicit_historical_buy_exclusion_is_nonexecutable_context(history):
    assessment, source = _history_assessment(history, _EXCLUSION)
    start = source.index(_EXCLUSION)
    rows = _obligations_inside(assessment, start, len(source))
    assert "".join(row.excerpt for row in rows) == _EXCLUSION
    assert all(row.kind == "CONTEXT" and row.state == "CONTEXT_VERIFIED"
               and not row.paths for row in rows)
    assert len({row.group_id for row in rows}) == 1
    assert not any(issue.start is not None and issue.start >= start for issue in assessment.issues
                   if issue.code == "SOURCE_CONTEXT_UNVERIFIED")
    assert not assessment.authority_granted


@pytest.mark.parametrize(("history", "tail"), [
    (_HISTORY, "本次必须再买入270股。"),
    (_HISTORY, _EXCLUSION.replace("270", "271")),
    (_HISTORY.replace("bought", "sold"), _EXCLUSION),
    (_HISTORY.replace("10-05", "02-30"), _EXCLUSION),
    (_HISTORY + "\n" + _HISTORY.replace("10-05", "10-06"), _EXCLUSION),
    (_HISTORY + " Keep the previous policy.", _EXCLUSION),
    (_HISTORY + "\nA. 执行计划", _EXCLUSION),
])
def test_historical_buy_exclusion_requires_one_matching_complete_background_purchase(history, tail):
    assessment, source = _history_assessment(history, tail)
    start = source.index(tail)
    rows = _obligations_inside(assessment, start, len(source))
    assert rows and all(row.state == "UNRESOLVED" and not row.paths for row in rows)
    assert {issue.code for issue in assessment.issues if issue.start is not None
            and issue.start >= start} == {"SOURCE_CONTEXT_UNVERIFIED"}
    assert assessment.status == "BLOCKED" and not assessment.authority_granted


def test_historical_buy_exclusion_does_not_cover_a_later_forward_instruction():
    directive = "必须再买入270股。"
    assessment, source = _history_assessment(_HISTORY, _EXCLUSION + directive)
    start = source.index(_EXCLUSION)
    end = start + len(_EXCLUSION)
    rows = _obligations_inside(assessment, start, end)
    assert rows and all(row.state == "CONTEXT_VERIFIED" and not row.paths for row in rows)
    row, = _obligations_inside(assessment, end, len(source))
    assert (row.start, row.excerpt, row.state, row.paths) == (end, directive, "UNRESOLVED", ())
    assert assessment.status == "BLOCKED" and not assessment.authority_granted


@pytest.mark.parametrize(("background", "state"), [
    ("A段收盘价>=17.30元仅作复述，不新增条件。", "CONTEXT_VERIFIED"),
    ("A段收盘价>17.30元仅作复述，不新增条件。", "UNRESOLVED"),
    ("A段收盘价>=17.31元仅作复述，不新增条件。", "UNRESOLVED"),
    ("须满足正式日线收盘价>=18.20元。", "CONFLICT"),
])
def test_background_close_restatement_requires_an_exact_a_predicate(background, state):
    condition = "正式日线收盘价>=17.30元"
    source = f"A. 执行计划\n须满足{condition}。\nB. 背景说明\n{background}"
    assessment = _assess_partition_text(source)
    start = source.index(background)
    rows = _obligations_inside(assessment, start, len(source))
    assert rows and all(row.state == state and not row.paths for row in rows)
    assert not assessment.authority_granted
    if state == "CONTEXT_VERIFIED":
        owner = source.index(condition)
        assert all(json.loads(row.semantics_json)["executable_span"] ==
                   [owner, owner + len(condition)] for row in rows)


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


@pytest.mark.parametrize(("background", "expected"), [
    pytest.param("  须满足正式日线收盘价>=18.20元。 ", "CONFLICT", id="close-whitespace"),
    pytest.param("须满足正式日线收盘价>=18.20元.", "CONFLICT", id="close-ascii-period"),
    pytest.param("须满足正式日线收盘价>=18.20元", "CONFLICT", id="close-no-period"),
    pytest.param("说明仅供参考。须满足正式日线收盘价>=18.20元。", "CONFLICT", id="second-sentence"),
    pytest.param("须满足正式日线收盘价>=18.20元，或者日内最高价>=20元。",
                 "UNRESOLVED", id="unsupported-alternative"),
    pytest.param("A段收盘价>=18.20元仅作复述，不新增条件。", "UNRESOLVED", id="unowned-repeat"),
    pytest.param("A段收盘价>=18.20元仅作说明，不新增其他条件。",
                 "UNRESOLVED", id="unverified-repeat"),
    pytest.param("此处仅回顾收盘价>=18.20元的例子。", "CONTEXT_VERIFIED", id="ordinary-commentary"),
])
def test_ai_commentary_cannot_waive_background_close_proof(background, expected):
    draft, _, _ = _baseline()
    marker_a, marker_b, *_ = _SECTIONS[0]
    source, mapping, _ = _rebuild_mapping(draft, [
        (None, marker_a), *_field_rows(draft), (None, marker_b), (None, background),
    ])

    assessment = assess_source_coverage(draft, mapping, source,
                                        rules_version="source-coverage-rules-v2")

    rows = _obligations_inside(assessment, source.index(background), len(source))
    assert any(row.state == expected and not row.paths for row in rows)
    assert assessment.coverage_complete is (expected == "CONTEXT_VERIFIED")
    assert not assessment.authority_granted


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


def test_schema11_cannot_enter_active_source_review_or_coverage():
    from trade_plan_monitor.domain.daily_plan_validation import load_schema11_draft_json
    from trade_plan_monitor.domain.plan_hash import schema11_plan_content_sha256

    draft = load_schema11_draft_json(json.dumps(_schema11_x09()))
    source = "Historical record: bought 270 shares on 2025-10-05."
    mapping = DailyMapping(
        mapping_version="daily-mapping-v1",
        candidate_content_hash=schema11_plan_content_sha256(draft),
        clauses=daily_source_clauses(source),
        bindings=(),
        supplements=(),
    )
    with pytest.raises(TypeError, match="Schema11"):
        assess_source_coverage(draft, mapping, source)
    with pytest.raises(AttributeError, match="executable_payload"):
        build_daily_review(draft, mapping, source)


def test_schema11_codec_rejects_current_bar_in_volume_denominator():
    from trade_plan_monitor.domain.daily_plan_validation import load_schema11_draft_json
    from trade_plan_monitor.domain.plan_codec import PlanDocumentError

    raw = _schema11_x09()
    volume = raw["ordinary_rules"][0]["condition"]["conditions"][2]["conditions"][0]
    volume["include_current"] = True
    with pytest.raises(PlanDocumentError) as error:
        load_schema11_draft_json(json.dumps(raw))
    assert error.value.code == "INVALID_PLAN"
