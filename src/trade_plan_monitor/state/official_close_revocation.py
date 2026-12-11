"""Exact rule-owner withdrawal and independently reread recovery authority."""

import json
from datetime import datetime

from sqlalchemy import or_, select

from trade_plan_monitor.decision.official_close_revocation import (
    CLOSE_REQUIRED,
    RULE_REVOKED,
    official_close_is_usable,
    official_close_triggers,
    revocation_close_at,
)
from trade_plan_monitor.domain.daily_hash import canonical, daily_hash
from trade_plan_monitor.domain.plan_codec import load_plan_json
from trade_plan_monitor.domain.plan_hash import plan_sha256
from trade_plan_monitor.market_data.models import DailyBar
from trade_plan_monitor.state.models import (
    ActivePlan,
    FrozenRuleRecovery,
    OfficialCloseRuleWithdrawal,
    PlanVersion,
)
from trade_plan_monitor.state.repositories import (
    MarketHistoryRepository,
    MarketReferenceRepository,
    PlanActivationBlockedError,
)
from trade_plan_monitor.state.source_coverage_authority import (
    SourceCoverageAuthorityError,
    require_repository_review,
)

RECOVERY_REQUIRED = "OFFICIAL_CLOSE_REVOCATION_RECOVERY_REQUIRED"


def revocation_record_id(plan_version_id, rule_id):
    return "rule-revocation-" + daily_hash(
        "official-close-rule-owner-v1", [plan_version_id, rule_id]
    )


def _restricted_rules(plan):
    return tuple(rule for rule in getattr(plan, "ordinary_rules", ())
                 if getattr(rule, "official_close_revocation", None) is not None)


def _withdrawal_payload(plan, version_id, rule, bar, cutoff):
    return {
        "plan_version_id": version_id,
        "plan_hash": plan_sha256(plan),
        "symbol": plan.symbol,
        "rule_id": rule.rule_id,
        "definition": rule.official_close_revocation.model_dump(mode="json"),
        "official_close": bar.model_dump(mode="json"),
        "recorded_at": cutoff.isoformat(),
    }


def _verified_withdrawal(row, plan, version_id, rule):
    try:
        payload = json.loads(row.evidence_json)
        bar = DailyBar.model_validate_json(json.dumps(payload["official_close"]))
        recorded_at = datetime.fromisoformat(payload["recorded_at"])
        good = (
            row.id == revocation_record_id(version_id, rule.rule_id)
            and (row.owner_plan_version_id, row.symbol, row.rule_id)
                == (version_id, plan.symbol, rule.rule_id)
            and payload == _withdrawal_payload(plan, version_id, rule, bar, recorded_at)
            and row.evidence_hash == daily_hash("official-close-rule-withdrawal-v1", payload)
            and recorded_at.utcoffset() is not None
            and official_close_triggers(
                rule.official_close_revocation, plan.symbol, bar, recorded_at
            )
        )
    except (KeyError, ValueError, TypeError):
        good = False
    if not good:
        raise PlanActivationBlockedError(RECOVERY_REQUIRED)
    return row.evidence_hash


def _open_exchange_session(session, plan, day):
    calendar = MarketReferenceRepository(session).list_trading_days(plan.market, day, day)
    return len(calendar) == 1 and calendar[0].is_open


def _observe(session, plan, rule, cutoff, suspended_dates):
    definition = rule.official_close_revocation
    if cutoff < revocation_close_at(definition):
        return None, None
    day = definition.trade_date
    if day in suspended_dates or not _open_exchange_session(session, plan, day):
        return CLOSE_REQUIRED, None
    bars = MarketHistoryRepository(session).list_daily_bars(plan.symbol, start=day, end=day)
    official = [bar for bar in bars
                if official_close_is_usable(definition, plan.symbol, bar, cutoff)]
    if len(official) != 1:
        return CLOSE_REQUIRED, None
    bar = official[0]
    return (RULE_REVOKED if official_close_triggers(definition, plan.symbol, bar, cutoff)
            else None), bar


def rule_revocation_blockers(session, plan, version_id, cutoff, *, record=False,
                             acquired_closes=(), suspended_dates=()):
    """Run under the active writer fence to latch a close; readers independently fail closed."""
    blockers = {}
    rules = _restricted_rules(plan)
    if rules and record:
        active = session.get(ActivePlan, plan.symbol, populate_existing=True)
        owner = session.get(PlanVersion, version_id, populate_existing=True)
        if active is None or active.plan_version_id != version_id or (
            owner is None or owner.plan_hash != plan_sha256(plan)
        ):
            raise PlanActivationBlockedError(RECOVERY_REQUIRED)
        verified = tuple(bar for bar in acquired_closes if bar.trade_date not in suspended_dates
            and _open_exchange_session(session, plan, bar.trade_date) and any(
                official_close_is_usable(rule.official_close_revocation, plan.symbol, bar, cutoff)
                for rule in rules))
        if verified:
            MarketHistoryRepository(session).upsert_daily_bars(verified)
    for rule in rules:
        identity = revocation_record_id(version_id, rule.rule_id)
        row = session.get(OfficialCloseRuleWithdrawal, identity, populate_existing=True)
        if row is not None:
            _verified_withdrawal(row, plan, version_id, rule)
            blockers[rule.rule_id] = RULE_REVOKED
            continue
        reason, bar = _observe(session, plan, rule, cutoff, suspended_dates)
        if reason is not None:
            blockers[rule.rule_id] = reason
        if record and reason == RULE_REVOKED:
            payload = _withdrawal_payload(plan, version_id, rule, bar, cutoff)
            session.add(OfficialCloseRuleWithdrawal(
                id=identity, owner_plan_version_id=version_id, symbol=plan.symbol,
                rule_id=rule.rule_id, evidence_json=canonical(payload),
                evidence_hash=daily_hash("official-close-rule-withdrawal-v1", payload),
            ))
    return blockers


def _recovery_binding(repo, details, plan):
    links = [(rule, rule.revocation_recovery) for rule in getattr(plan, "ordinary_rules", ())
             if getattr(rule, "revocation_recovery", None) is not None]
    if not links:
        return None
    approved = []
    coverage = require_repository_review(repo, details.id)
    for rule, link in links:
        prior = repo.get_version_details(link.predecessor_plan_version_id)
        row = repo._session.get(OfficialCloseRuleWithdrawal, link.revocation_record_id,
                                populate_existing=True)
        if (prior is None or row is None or prior.id == details.id or prior.symbol != plan.symbol
                or row.owner_plan_version_id != prior.id or row.rule_id == rule.rule_id
                or prior.plan_id == details.plan_id and prior.version >= details.version):
            raise PlanActivationBlockedError(RECOVERY_REQUIRED)
        predecessor = load_plan_json(prior.payload_json)
        old_rule = next((old for old in _restricted_rules(predecessor)
                         if old.rule_id == row.rule_id), None)
        if old_rule is None or prior.plan_hash != plan_sha256(predecessor):
            raise PlanActivationBlockedError(RECOVERY_REQUIRED)
        predecessor_coverage = require_repository_review(repo, prior.id)
        approved.append([rule.rule_id, link.model_dump(mode="json"), prior.plan_hash,
                         predecessor_coverage.evidence_hash,
                         _verified_withdrawal(row, predecessor, prior.id, old_rule)])
    return daily_hash("official-close-rule-recovery-v1", {
        "plan_version_id": details.id, "plan_hash": details.plan_hash,
        "content_hash": details.content_hash, "source_hash": details.source_hash,
        "review_id": details.review_id, "review_revision": details.review_revision,
        "coverage_bundle": coverage.evidence_hash, "recoveries": approved,
    })


def freeze_rule_recovery(repo, details, plan):
    try:
        binding = _recovery_binding(repo, details, plan)
    except PlanActivationBlockedError as error:
        raise SourceCoverageAuthorityError(RECOVERY_REQUIRED) from error
    if binding is not None:
        repo._session.add(FrozenRuleRecovery(plan_version_id=details.id, binding_hash=binding))


def require_rule_recovery_for_activation(repo, target, plan, cutoff):
    rules = tuple(rule for rule in getattr(plan, "ordinary_rules", ()) if rule.side == "BUY")
    if not rules:
        return
    new_rule_ids = {rule.rule_id for rule in rules}
    active = repo.get_active(plan.symbol)
    if active is not None and active.plan_version_id != target.id:
        current = repo.get_version_details(active.plan_version_id)
        predecessor_plan = load_plan_json(current.payload_json)
        previous_ids = {rule.rule_id for rule in getattr(predecessor_plan, "ordinary_rules", ())}
        same_lineage_replacement = (
            current.plan_id == target.plan_id and not new_rule_ids <= previous_ids
        )
        affected = {rule.rule_id for rule in _restricted_rules(predecessor_plan)
                    if same_lineage_replacement or rule.rule_id in new_rule_ids}
        if affected:
            try:
                require_repository_review(repo, current.id)
            except SourceCoverageAuthorityError as error:
                raise PlanActivationBlockedError(RECOVERY_REQUIRED) from error
            blockers = rule_revocation_blockers(repo._session, predecessor_plan, current.id,
                                                cutoff, record=True)
            if any(blockers.get(key) == CLOSE_REQUIRED for key in affected):
                raise PlanActivationBlockedError(CLOSE_REQUIRED)
            repo._session.flush()
    try:
        binding = _recovery_binding(repo, target, plan)
    except SourceCoverageAuthorityError as error:
        raise PlanActivationBlockedError(RECOVERY_REQUIRED) from error
    if binding is not None:
        frozen = repo._session.get(FrozenRuleRecovery, target.id, populate_existing=True)
        if frozen is None or frozen.binding_hash != binding:
            raise PlanActivationBlockedError(RECOVERY_REQUIRED)
    withdrawn = repo._session.execute(
        select(OfficialCloseRuleWithdrawal, PlanVersion)
        .join(PlanVersion, PlanVersion.id == OfficialCloseRuleWithdrawal.owner_plan_version_id)
        .where(OfficialCloseRuleWithdrawal.symbol == plan.symbol, or_(
            OfficialCloseRuleWithdrawal.rule_id.in_(new_rule_ids),
            PlanVersion.plan_id == target.plan_id,
        ))
    )
    for row, prior in withdrawn:
        if row.rule_id in new_rule_ids:
            raise PlanActivationBlockedError(RULE_REVOKED)
        old_plan = load_plan_json(prior.payload_json)
        unaffected = {old.rule_id for old in old_plan.ordinary_rules if old.rule_id != row.rule_id}
        if any(rule.rule_id not in unaffected and (
            getattr(rule, "revocation_recovery", None) is None
            or rule.revocation_recovery.revocation_record_id != row.id
        ) for rule in rules):
            raise PlanActivationBlockedError(RECOVERY_REQUIRED)
