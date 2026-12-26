import type { DeepReadonly } from "vue";
import type { ReadinessAssessment, RuleReadiness } from "../api/generated-runtime-status";
import { isRiskWindowExpired, planBlockerLabel } from "./planBlocker";

// Count only comparisons for the requested target. A successful maintenance
// check or a retained result for an earlier session is not a fresh comparison.
function compared({ state, facts }: DeepReadonly<RuleReadiness>): boolean {
  const { expectedTarget, evaluatedTarget, evaluatedAt, observation, rootOutcome } = facts;
  if (!expectedTarget || !evaluatedTarget || !evaluatedAt || observation?.availability !== "CURRENT") return false;
  if (facts.ownerKind === "RISK_BRANCH" && !facts.risk?.current) return false;
  const matches = expectedTarget.kind === "OFFICIAL_CLOSE"
    ? evaluatedTarget.kind === "OFFICIAL_CLOSE" && expectedTarget.trade_date === evaluatedTarget.trade_date
    : evaluatedTarget.kind === "INTRADAY" && Date.parse(expectedTarget.bucket_end) === Date.parse(evaluatedTarget.bucket_end);
  return matches && ((state === "CONDITION_TRUE" && rootOutcome === "SATISFIED") ||
    (state === "CONDITION_FALSE" && rootOutcome === "UNSATISFIED"));
}

export function riskObligationLabel(rule: DeepReadonly<RuleReadiness>, fallback: string): string {
  const obligation = rule.facts.risk?.obligation;
  if (obligation?.status !== "CLEAR") return fallback;
  const expired = obligation.blockers.find(isRiskWindowExpired);
  if (expired) return planBlockerLabel(expired);
  return !obligation.blockers.length && rule.state === "CONDITION_FALSE" && compared(rule)
    ? "本轮未触发" : "暂无待执行风险，本轮触发情况待核实";
}

// This text explains the server verdict at read time. It never grants readiness
// or infers an individual receipt from service health.
export function readinessExplanation({ axes, rules, summary }: DeepReadonly<ReadinessAssessment>, closed = false) {
  const runtime = axes.find(item => item.axis === "RUNTIME_OWNERSHIP");
  const data = axes.find(item => item.axis === "DATA_EVALUATION");
  const delivery = axes.find(item => item.axis === "NOTIFICATION_DELIVERY");
  const checked = rules.filter(compared).length;
  let monitoring = "";
  let notification = "";
  const comparisonsComplete = data?.state === "PASS" && data.observation?.availability === "CURRENT" &&
    checked > 0 && checked === rules.length;
  if (runtime?.state !== "PASS" || runtime.observation?.availability !== "CURRENT") {
    monitoring = "本次读取未能确认当前监控进程。";
  } else if (comparisonsComplete) {
    monitoring = `本次读取时，监控进程和数据检查通过，${checked} 条规则已完成判断。`;
  } else if (rules.some(rule => rule.state === "MISSING_INPUT")) {
    monitoring = "部分规则缺少判断依据，请查看下方所需输入。";
  } else if (rules.some(rule => rule.state === "AWAITING_FIRST_EVALUATION" || rule.state === "WAITING_OFFICIAL_CONFIRMATION")) {
    monitoring = "有规则正在等待首次评估或正式确认，请核对下方预期目标。";
  } else if (data?.observation?.availability === "CACHED") {
    monitoring = closed ? "上次判断仅供核对，不授予当前提醒资格。" : "当前只能读取缓存，尚无法确认本轮判断结果。";
  } else if (data?.state !== "PASS") {
    monitoring = "本轮数据或评估依据尚未核实，请核对下方逐规则结果。";
  }
  const unverified = delivery?.state === "UNKNOWN" && delivery.reason === "DELIVERY_UNVERIFIED";
  if (unverified) {
    notification = "通知送达尚未验证，不能据此认定发送失败。";
  } else if (delivery?.state === "BLOCKED") {
    notification = "通知服务受阻，请核对通知配置和发送记录。";
  } else if (delivery?.state === "WAIT") {
    notification = "通知服务仍在等待，请稍后重新读取。";
  }
  // A completed comparison can coexist with an outstanding or expired action.
  const risksClear = rules.every(({ facts }) => {
    if (facts.ownerKind !== "RISK_BRANCH") return true;
    const risk = facts.risk;
    return risk?.maintenance.state === "PASS" && risk.obligation?.status === "CLEAR" &&
      risk.obligation.blockers.length === 0;
  });
  const onlyDeliveryPending = summary === "UNKNOWN" && unverified && comparisonsComplete && risksClear &&
    runtime?.observation?.availability === "CURRENT" && axes.every(item =>
      item === delivery || item.state === "PASS" ||
      (item.axis === "INVENTORY_CAPITAL" && item.state === "NOT_APPLICABLE"));
  return { monitoring, notification, onlyDeliveryPending };
}
