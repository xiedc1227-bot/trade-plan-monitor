import type { DeepReadonly } from "vue";
import type { PlanVersionView } from "../api/generated";
import type { DailyEvaluationApiView, DailyRiskApiView, ReadinessContext, RuleReadiness } from "../api/generated-runtime-status";
import type { RuntimeContext } from "./context";
import { closedSession, type ClosedSession } from "./presentation";
import type { PlanEntry } from "./store";
import { equalJson, integer, isRecord, sameTime, text } from "./values";

type HistoricalRisk = {
  ownerId: string; riskId: string; revision: number; kind: DailyRiskApiView["kind"]; contentHash: string;
};
export type ClosedPlanSession = ClosedSession & { riskHistory?: readonly HistoricalRisk[] };

// Only a verified SESSION_CLOSED scope proves the prior negative comparisons.
// The public runtime omits risk_evaluations and may retain obligations from older plans.
function matchedRisks(version: PlanVersionView, result: DailyEvaluationApiView, detail?: DailyEvaluationApiView): HistoricalRisk[] {
  if (!version.contentHash || !version.reviewId || version.contentHash !== result.contentHash ||
    version.reviewId !== result.reviewId || result.riskInputKnown !== true || result.riskAction.status !== "NONE" ||
    result.riskAction.blockers?.length !== 0 || !result.risks.length ||
    (detail && (detail.contentHash !== result.contentHash || detail.reviewId !== result.reviewId ||
      detail.riskInputKnown !== true || !equalJson(detail.risks, result.risks) || !equalJson(detail.riskAction, result.riskAction)))) return [];
  let plan: unknown;
  try { plan = JSON.parse(version.planJson); } catch { return []; }
  if (!isRecord(plan) || !Array.isArray(plan.risk_branches)) return [];
  const branches = plan.risk_branches.filter(isRecord);
  return result.risks.flatMap(risk => {
    const ownerId = risk.ruleId ?? risk.kind;
    if (risk.kind !== "SEVERE_TECHNICAL" || risk.status !== "CLEAR" || risk.blockers?.length !== 0 ||
      !text(risk.riskId) || !integer(risk.revision) || !risk.revision ||
      branches.filter(branch => branch.kind === risk.kind && (branch.rule_id ?? branch.kind) === ownerId).length !== 1 ||
      result.risks.filter(item => item.riskId === risk.riskId || (item.ruleId ?? item.kind) === ownerId).length !== 1) return [];
    return [{ ownerId, riskId: risk.riskId, revision: risk.revision, kind: risk.kind, contentHash: result.contentHash }];
  });
}

export function closedPlanSession(store: RuntimeContext["store"], row: PlanEntry, version: PlanVersionView,
  detail?: DailyEvaluationApiView): ClosedPlanSession | null {
  if (version.status !== "ACTIVE" || version.id !== row.planVersionId || version.planHash !== row.planHash ||
    version.symbol !== row.symbol || row.planFamily !== "CONDITION_PLAN" || row.availability !== "CACHED") return null;
  const session = closedSession(store, row, detail);
  return session && { ...session, riskHistory: matchedRisks(version, row.planRuntime, detail) };
}

export function previousRiskNotTriggered(session: ClosedPlanSession | null, rule: DeepReadonly<RuleReadiness>,
  context: DeepReadonly<ReadinessContext>): boolean {
  const { facts } = rule;
  const risk = facts.risk, obligation = risk?.obligation, maintenance = risk?.maintenance;
  const observation = facts.observation, receipt = maintenance?.observation;
  if (!session || rule.state !== "UNKNOWN" || rule.reason !== "AUTHORITY_UNAVAILABLE" ||
      facts.ownerKind !== "RISK_BRANCH" || facts.expectedTarget?.kind !== "OFFICIAL_CLOSE" ||
      facts.expectedTarget.trade_date !== session.date || facts.evaluatedTarget || facts.evaluatedAt || facts.rootOutcome ||
      facts.execution?.eligible || risk?.current || risk?.origin || obligation?.status !== "CLEAR" ||
      obligation.blockers.length || maintenance?.state !== "UNKNOWN" || maintenance.reason !== "DEPENDENCY_UNVERIFIED" ||
      observation?.availability !== "CACHED" || observation.asOf !== null || receipt?.availability !== "CACHED" ||
      !sameTime(receipt.asOf, session.evaluatedAt) || !equalJson(receipt.context, context) ||
      !equalJson(observation.context, context) || !Array.isArray(observation.evidenceRefs) || !Array.isArray(receipt.evidenceRefs) ||
      !observation.evidenceRefs.includes("risk:" + obligation.riskId) || !receipt.evidenceRefs.includes(obligation.riskId)) return false;
  return session.riskHistory?.some(item => item.ownerId === facts.ownerId && item.contentHash === context.contentHash &&
    item.riskId === obligation.riskId && item.kind === obligation.kind && item.revision === obligation.revision) ?? false;
}
