"""Stable identities for canonical executable plans and v3 review content."""

import json
from hashlib import sha256

from trade_plan_monitor.domain.daily_plan_models import DailyTradePlan
from trade_plan_monitor.domain.plan_codec import dump_plan_json
from trade_plan_monitor.domain.plan_models import ExecutableTradePlan, ExplicitTradePlan


def daily_plan_content_sha256(plan: DailyTradePlan) -> str:
    """Bind every Schema 4 semantic field under its own review domain."""
    if not isinstance(plan, DailyTradePlan):
        raise TypeError("plan must be a DailyTradePlan")
    content = plan.model_dump(mode="json", exclude={"plan_id", "version", "name", "metadata"})
    canonical = json.dumps(
        content, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    )
    domain = {
        4: b"daily-plan-review-content-v1\x00", 5: b"plan-review-content-v2\x00",
        6: b"plan-review-content-v3\x00", 7: b"plan-review-content-v4\x00",
        8: b"plan-review-content-v5\x00",
        9: b"plan-review-content-v6\x00",
        10: b"plan-review-content-v7\x00",
    }[plan.schema_version]
    return sha256(domain + canonical.encode("utf-8")).hexdigest()


def unified_plan_content_sha256(plan) -> str:
    if plan.schema_version not in {5, 6, 7, 8, 9, 10}:
        raise TypeError("plan must use the current condition contract")
    return daily_plan_content_sha256(plan)


def plan_sha256(plan: ExecutableTradePlan) -> str:
    """Hash the exact canonical UTF-8 JSON representation of a plan."""

    return sha256(dump_plan_json(plan).encode("utf-8")).hexdigest()


def explicit_plan_content_sha256(plan: ExplicitTradePlan) -> str:
    """Hash Schema v3 trading meaning under the review-content domain."""

    if not isinstance(plan, ExplicitTradePlan):
        raise TypeError("plan must be an ExplicitTradePlan")
    content = plan.model_dump(mode="json")
    for field in ("version", "name", "metadata", "plan_id"):
        content.pop(field)
    canonical = json.dumps(
        content,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return sha256(b"plan-review-content-v1\x00" + canonical).hexdigest()


def schema11_plan_content_sha256(value) -> str:
    """Hash an explicitly selected and revalidated offline Schema11 document."""
    from trade_plan_monitor.domain.daily_hash import daily_hash
    from trade_plan_monitor.domain.daily_plan_validation import (
        dump_schema11_draft_json,
        load_schema11_draft_json,
    )
    from trade_plan_monitor.domain.plan_codec import dump_schema11_plan_json
    from trade_plan_monitor.domain.unified_plan_models import Schema11TradePlan
    from trade_plan_monitor.domain.unified_plan_validation import Schema11PlanDraft

    if type(value) is Schema11PlanDraft:
        document = dump_schema11_draft_json(value)
        complete = load_schema11_draft_json(document).to_offline_plan()
        if complete is not None:
            document = dump_schema11_plan_json(complete)
    elif type(value) is Schema11TradePlan:
        document = dump_schema11_plan_json(value)
    else:
        raise TypeError("content hashing requires an exact offline Schema11 model")
    content = json.loads(document)
    for name in ("plan_id", "version", "name", "metadata"):
        content.pop(name)
    return daily_hash("plan-review-content-v8", content)


def schema12_plan_content_sha256(plan) -> str:
    """Hash single-floor semantics in the offline Schema12 domain."""
    from trade_plan_monitor.domain.daily_hash import daily_hash
    from trade_plan_monitor.domain.plan_codec import dump_schema12_plan_json

    content = json.loads(dump_schema12_plan_json(plan))
    for name in ("plan_id", "version", "name", "metadata"):
        content.pop(name)
    return daily_hash("plan-review-content-v9", content)


__all__ = [
    "explicit_plan_content_sha256", "plan_sha256",
    "schema11_plan_content_sha256", "schema12_plan_content_sha256",
]
