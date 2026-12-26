import type { DailyEvaluationApiView, RuntimeStatusView } from "../api/generated-runtime-status";
import type { RuntimeContext } from "./context";
import { presentationKey, type PlanEntry, type TransportState } from "./store";
import { equalJson, notLater, sameTime } from "./values";

type Scope = RuntimeStatusView["scopes"][number];

function completed(scope: Scope): boolean {
  const { completedCount, requiredCount } = scope.progress;
  return scope.status === "READY" && requiredCount !== null && requiredCount > 0 && completedCount === requiredCount;
}

export function closeJudgment(scope: Scope, verified = true): string | null {
  if (scope.kind !== "PLAN" || scope.planFamily !== "CONDITION_PLAN" || scope.requiredTarget?.kind !== "OFFICIAL_CLOSE") return null;
  return `${scope.requiredTarget.tradeDate} 收盘判断${verified && completed(scope) ? "已完成" : "待核验"}`;
}

export function closeEvidenceKey(scope: Scope): string {
  if (scope.kind !== "PLAN" || scope.requiredTarget?.kind !== "OFFICIAL_CLOSE") return "";
  return JSON.stringify([scope.symbol, scope.planVersionId, scope.planHash, scope.activationRevision, scope.requiredTarget.tradeDate]);
}

export function monitorWait(store: RuntimeContext["store"]): string {
  if (store.transport === "RELOAD_REQUIRED") return "应用版本已变化，请重新加载页面。";
  if (store.error) return "监控快照暂不可用，当前结果待核验。";
  switch (store.transport) {
    case "LIVE": return "";
    case "CONNECTING": return "正在连接监控服务，连接后将自动核验。";
    case "AWAITING_HEARTBEAT": return "等待首次心跳，收到后将自动核验。";
    default: return "监控连接中断，正在重新连接。";
  }
}

function sameEvaluation(detail: DailyEvaluationApiView, previous: DailyEvaluationApiView): boolean {
  return detail.symbol === previous.symbol && detail.planVersionId === previous.planVersionId &&
    detail.planHash === previous.planHash && detail.activationRevision === previous.activationRevision &&
    detail.officialTradeDate === previous.officialTradeDate && sameTime(detail.evaluatedAt, previous.evaluatedAt);
}

export type ClosedSession = {
  date: string; evaluatedAt: string; label: string; next: string | null;
  planVersionId: string; activationRevision: number; runtimeGeneration: string;
};

// SESSION_CLOSED on the plan scope proves the previous close. The runtime mode alone does not.
export function closedSession(store: RuntimeContext["store"], row: PlanEntry, detail?: DailyEvaluationApiView): ClosedSession | null {
  const status = store.runtimeStatus, observed = store.observedAt, scope = row.scope;
  if (monitorWait(store) || !store.snapshot?.runtimeGeneration || !observed ||
    store.invalidations.has(presentationKey(row)) || row.planFamily !== "CONDITION_PLAN" ||
    row.availability !== "CACHED" || row.currentActionable || row.observedAt.slice(0, 10) !== observed.slice(0, 10) ||
    status?.lifecycle !== "RUNNING" ||
    !((status.mode === "STANDBY" && status.reasonCode === "SESSION_CLOSED") ||
      (status.mode === "DEGRADED" && status.reasonCode === "SCOPED_DEPENDENCY_FAILURE")) ||
    !["SCHEDULED", "WORKING"].includes(status.coordinator.state) ||
    scope.kind !== "PLAN" || !scope.readOnly || scope.status !== "WAITING" || scope.reasonCode !== "SESSION_CLOSED" ||
    scope.requiredTarget?.kind !== "OFFICIAL_CLOSE" || scope.progress.completedCount !== 0 || scope.progress.requiredCount !== 1 ||
    !equalJson(scope, status.scopes.find(item => item.scopeKey === scope.scopeKey))) return null;
  const date = scope.requiredTarget.tradeDate, result = row.planRuntime;
  const bar = result.dailyEvidence?.bars.at(-1);
  if (date >= observed.slice(0, 10) || date !== row.closeOverview?.lastSession ||
    date !== result.officialTradeDate || !bar?.official || bar.trade_date !== date || result.dataBlockers.length ||
    (detail && (!sameEvaluation(detail, result) || detail.dataBlockers.length))) return null;
  const attempt = row.closeOverview.nextJudgment?.attemptAt;
  const next = attempt && notLater(observed, attempt) ? displayTime(attempt).slice(0, 16) : null;
  return { date, evaluatedAt: result.evaluatedAt, label: "休市待机 · 上一交易日收盘判断已完成", next,
    planVersionId: row.planVersionId, activationRevision: row.activationRevision, runtimeGeneration: store.snapshot.runtimeGeneration };
}

// The runtime can restore an earlier process's result. Compare the evaluation itself, not process IDs.
function matchesEvaluation(store: RuntimeContext["store"], row: PlanEntry, detail?: DailyEvaluationApiView): boolean {
  if (store.error || store.invalidations.has(presentationKey(row)) ||
    row.availability !== "CURRENT" || row.planFamily !== "CONDITION_PLAN") return false;
  const target = row.scope.requiredTarget;
  if (target?.kind === "OFFICIAL_CLOSE" && (!completed(row.scope) || row.planRuntime.officialTradeDate !== target.tradeDate)) return false;
  return !detail || sameEvaluation(detail, row.planRuntime);
}

export function currentEvaluation(store: RuntimeContext["store"], row: PlanEntry, detail?: DailyEvaluationApiView): boolean {
  return store.transport === "LIVE" && matchesEvaluation(store, row, detail);
}

export function evaluationWait(store: RuntimeContext["store"], row: PlanEntry, detail?: DailyEvaluationApiView): string {
  const wait = monitorWait(store);
  if (store.transport === "AWAITING_HEARTBEAT" && row.scope.requiredTarget?.kind === "OFFICIAL_CLOSE" &&
    matchesEvaluation(store, row, detail)) return "已有收盘记录，" + wait;
  return wait;
}

export function evaluationTime(verified: boolean, at: string): string {
  return `${verified ? "评估时间" : "历史评估时间"}：${displayTime(at)}`;
}

export type HistoryChartState = "CURRENT" | "WAITING" | "STALE";

export function historyChartState(row: PlanEntry, transport: TransportState): HistoryChartState {
  if (transport !== "LIVE") return "STALE";
  if (row.availability === "CURRENT") return "CURRENT";
  if (row.availability === "UNAVAILABLE" && row.projectionState === "WAITING" &&
    row.reasonCode === "AWAITING_FIRST_EVALUATION") return "WAITING";
  return "STALE";
}

export function displayTime(value: string | null): string {
  return value === null ? "—" : value.slice(0, 19).replace("T", " ");
}

export const permissionWarning = "行情授权失效或权限不足，请检查数据服务授权。历史数据仅供核对。";
export const interruptionWarning = "中断超过 120 小时，监控已暂停。计划和持仓已保留，请在系统健康页完成人工复核。";

const reasons: Readonly<Record<string, string>> = {
  PERMISSION_DENIED: permissionWarning,
  INTERRUPTION_REVIEW_REQUIRED: interruptionWarning,
  NO_ACTIVE_PLANS: "没有活动计划", AWAITING_FIRST_EVALUATION: "等待首次求值", COVERAGE_INCOMPLETE: "所需数据覆盖未完整",
  NEEDS_RESTART: "配置已变化，需要安全停止后重新启动", LEGACY_PLANS_REQUIRE_REVIEW: "旧计划需要人工核对",
  COORDINATOR_STALLED: "协调器进展已逾期", CREDENTIAL_MISSING: "提供方凭证尚未配置",
  STATE_UNAVAILABLE: "缺少当前判断依据", CALENDAR_UNKNOWN: "交易日历尚未核实",
  CLOSE_PENDING: "等待正式收盘", PUBLICATION_PENDING: "等待正式数据更新", SESSION_CLOSED: "交易时段已结束",
  PROVIDER_UNAVAILABLE: "数据服务暂不可用", HISTORY_UNAVAILABLE: "所需历史数据暂不可用",
};
export function reasonLabel(reason: string | null): string {
  return reason === null ? "—" : reasons[reason] ?? reason;
}
export const modeLabels: Record<RuntimeStatusView["mode"], string> = {
  MONITORING: "监控中", STANDBY: "待机", RECOVERING: "正在恢复所需数据", DEGRADED: "部分范围受影响", BLOCKED: "监控受阻",
};
