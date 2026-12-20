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
export function readinessExplanation({ axes, rules }: DeepReadonly<ReadinessAssessment>, closed = false): string {
  const runtime = axes.find(item => item.axis === "RUNTIME_OWNERSHIP");
  const data = axes.find(item => item.axis === "DATA_EVALUATION");
  const delivery = axes.find(item => item.axis === "NOTIFICATION_DELIVERY");
  const checked = rules.filter(compared).length;
  const messages: string[] = [];
  if (runtime?.state !== "PASS" || runtime.observation?.availability !== "CURRENT") {
    messages.push("本次读取未能确认当前监控进程。");
  } else if (data?.state === "PASS" && data.observation?.availability === "CURRENT" && checked === rules.length) {
    messages.push(`本次读取时，监控进程和数据检查通过，${checked} 条规则已完成判断。`);
  } else if (rules.some(rule => rule.state === "MISSING_INPUT")) {
    messages.push("部分规则缺少判断依据，请查看下方所需输入。");
  } else if (rules.some(rule => rule.state === "AWAITING_FIRST_EVALUATION" || rule.state === "WAITING_OFFICIAL_CONFIRMATION")) {
    messages.push("有规则正在等待首次评估或正式确认，请核对下方预期目标。");
  } else if (data?.observation?.availability === "CACHED") {
    messages.push(closed ? "上次判断仅供核对，不授予当前提醒资格。" : "当前只能读取缓存，尚无法确认本轮判断结果。");
  } else if (data?.state !== "PASS") {
    messages.push("本轮数据或评估依据尚未核实，请核对下方逐规则结果。");
  }
  if (delivery?.state === "UNKNOWN" && delivery.reason === "DELIVERY_UNVERIFIED") {
    messages.push("通知送达尚未验证，不能据此认定发送失败。");
  } else if (delivery?.state === "BLOCKED") {
    messages.push("通知服务受阻，请核对通知配置和发送记录。");
  } else if (delivery?.state === "WAIT") {
    messages.push("通知服务仍在等待，请稍后重新读取。");
  }
  return messages.join("");
}
