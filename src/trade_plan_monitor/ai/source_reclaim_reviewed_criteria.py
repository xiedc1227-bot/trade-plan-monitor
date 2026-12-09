"""Bind human-reviewed fact criteria to a dated source and its owning BUY rule."""

import re

from trade_plan_monitor.ai.source_boundaries import partition_at, source_partitions
from trade_plan_monitor.ai.source_coverage_models import SourceObligation
from trade_plan_monitor.ai.source_literal_sentences import literal_sentences
from trade_plan_monitor.ai.source_obligations import bounded_clauses, value_at
from trade_plan_monitor.domain.daily_hash import canonical
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_content_sha256
from trade_plan_monitor.domain.daily_scope import scope_hash

_FACT_PATH = re.compile(
    r"ordinary_rules\[(?:0|[1-9][0-9]*)\]\.condition"
    r"(?:\.conditions\[(?:0|[1-9][0-9]*)\]){1,2}\.evidence_requirement"
)
_CRITERIA = frozenset(("明显下影", "止跌阳线", "量能不能异常放大"))


def is_reclaim_fact_path(path: str) -> bool:
    return _FACT_PATH.fullmatch(path) is not None


def reclaim_fact_source_anchors(source, draft=None):
    """Compute exact predicate IDs and labels from complete independently parsed spans."""
    digest = scope_hash(source)
    clauses = bounded_clauses(source)
    partitions = source_partitions(source)
    result = {}
    for sentence in literal_sentences(source, draft=draft):
        for path, label in sentence.expected:
            if (not is_reclaim_fact_path(path) or not isinstance(label, str)
                    or label not in _CRITERIA
                    or path not in sentence.paths_at(sentence.start, sentence.end)):
                continue
            spans = [row for row in clauses if sentence.start <= row.start
                     and row.end <= sentence.end and path in sentence.paths_at(row.start, row.end)]
            if len(spans) != 1 or path in result:
                return {}
            (clause,) = spans
            if partition_at(partitions, clause.start) == "B":
                return {}
            obligation = SourceObligation.build(
                source_hash=digest, clause_id=clause.clause_id, start=clause.start, end=clause.end,
                excerpt=clause.excerpt, kind="PREDICATE", scope="BUY", state="MAPPED",
                group_id=sentence.group_id, relation_ids=(sentence.group_id,),
                semantics_json=canonical(dict(treatment="COMPLETE_LITERAL_SENTENCE",
                    expected=sentence.expected, group_id=sentence.group_id,
                    collection_sizes=sentence.collection_sizes)),
            )
            result[path] = (obligation, label)
    return result


def verified_reclaim_fact_criteria(draft, source, supplements):
    scoped = tuple(s for s in supplements if is_reclaim_fact_path(s.path)
                   and s.source_hash is not None)
    if not scoped or draft.schema_version != 10:
        return {}
    candidate_hash = daily_draft_content_sha256(draft)
    anchors = reclaim_fact_source_anchors(source, draft)
    payload = draft.executable_payload()
    verified = {}
    for row in scoped:
        if row.path not in anchors:
            continue
        anchor, label = anchors[row.path]
        leaf = value_at(payload, row.path.removesuffix(".evidence_requirement"))
        # Approval supplies the criterion; the author supplies its precise owner and scope.
        # No numerical criterion is inferred from a qualitative description.
        if (row.obligation_id == anchor.obligation_id and row.source_hash == anchor.source_hash
                and row.candidate_content_hash == candidate_hash and isinstance(row.value, str)
                and row.value.startswith(label + "。") and row.value[len(label) + 1:].strip()
                and leaf == dict(type="REVIEWED_FACT", fact_kind="VOLUME_OR_CANDLE",
                                 evidence_requirement=row.value, validity_scope="TRADE_DATE")):
            verified[row.path] = row
    return verified
