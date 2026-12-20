import { createHash } from "node:crypto";
import type { DailyMapping, DailyReviewPreview, PlanExtractionView, ResearchProposal } from "../../src/api/generated";
import type { ResearchTransfer } from "../../src/api/research";
import { semanticValues } from "../../src/composables/compareResearchRules";
import sample from "../fixtures/researchReport.json" with { type: "json" };

export const uid = (n: number) => "00000000-0000-4000-8000-" + String(n).padStart(12, "0");
export const hash = (text: string) => createHash("sha256").update(text).digest("hex");
const { symbol, tradeDate, asOf, model, reportHash, reportId, seriesHash } = sample.report;
const position = { currentQty: 900, coreQty: 700, tacticalQty: 200, maxQty: 1800 };
export const sectionA = [
  "A：精简提取正文", "", "标的：示例股份 001234.SZ 深市主板", "计划生效日：2026-11-02",
  "持仓上限：1800股；当前持仓：900股（核心仓700股、机动仓200股）",
  "规则1（严重风险）：收盘价＜11.25元；正式收盘确认；下一交易日卖出全部持仓；仅执行日有效，不顺延。",
  "规则2（提醒）：收盘价＞15.88元且成交量≥前5日均量×1.5，两项同时满足；正式收盘确认；仅提醒。",
].join("\n");

export function transferFixture(providerId = sample.report.providerId): ResearchTransfer {
  const rules = [1125, 1588].map((priceFen, i) => ({
    number: i + 1, priceFen, purpose: i ? "REMINDER" : "SEVERE_EXIT", quantity: i ? 0 : 900,
    direction: i ? "GT" : "LT", volumeMultiple: i ? "1.5" : null, rawPriceFen: String(priceFen), roundingDeltaFen: "0",
    evidenceRefs: ["structure" + i, "ma" + i], levelId: "level" + i, candidateId: "c" + i,
    support: { name: "MA20", valueYuan: i ? "15.87" : "11.27" }, rationale: "均线接近已确认的结构价",
  }));
  const proposal: ResearchProposal = {
    asOf, choices: {}, createdAt: asOf, importable: true, inputHash: hash("confirmed"), inputId: uid(4), issues: [],
    model, modelBindingHash: sample.capabilities.operations[1]!.modelBindingHash, previewHash: hash("preview"),
    proposalHash: hash("proposal"), proposalId: uid(5), providerId, reasonCodes: [], reportHash, reportId,
    requiredInputChars: 5000, rules, sectionA, sectionB: "仅供人工阅读的背景", seriesHash, symbol,
    templateHash: hash("template"), templateVersion: "cn-daily-plan-v1", tradeDate, warnings: [],
  };
  return { proposal, source: { sourceText: sectionA, sourceHash: hash(sectionA), importId: uid(6) },
    providerId, modelBindingHash: sample.capabilities.operations[2]!.modelBindingHash, position };
}

export function planFixture() {
  function price(value: string, comparator: string) {
    return { type: "DAILY_PRICE_COMPARE", field: "close", offset: 0, comparator,
      reference: { mode: "FIXED", unit: "FEN", value, as_of: tradeDate } };
  }
  const volume = { type: "DAILY_VOLUME_RATIO", offset: 0, window: 5, baseline: "MEAN", comparator: "GTE", ratio: "1.5" };
  return { schema_version: 5, execution_mode: "CONDITION_PLAN", execution_version: "condition-plan-v1",
    symbol, name: "示例股份", version: 1, plan_id: "close-test", activation: { mode: "FROM_TRADING_DAY", trading_day: tradeDate },
    position: { max_qty: 1800, core_target_qty: 700, tactical_target_qty: 200 },
    risk_branches: [{ kind: "SEVERE_TECHNICAL", rule_id: "rule-1-severe-risk", target_core_qty: 0, target_tactical_qty: 0,
      involves_core: true, evidence_mode: "STRUCTURE_AND_DETERIORATION",
      condition: price("1125", "LT"), execution_window: "NEXT_EXCHANGE_SESSION_ONLY" }],
    ordinary_rules: [], alert_rules: [{ kind: "RISK_ALERT", rule_id: "rule-2-alert",
      confirmation: { kind: "OFFICIAL_DAILY_CLOSE" }, condition: { type: "ALL", conditions: [price("1588", "GT"), volume] } }],
  };
}

export function ordinaryFixture() {
  const transfer = transferFixture(), base = planFixture();
  transfer.position = { currentQty: 600, coreQty: 600, tacticalQty: 0, maxQty: 1800 };
  const buy = transfer.proposal.rules[0]!;
  transfer.proposal.rules = ["A1", "A2"].map((purpose, index) => ({
    ...buy, purpose, candidateId: "entry" + index, number: index + 1, quantity: 600, direction: "GTE",
    priceFen: 950, openingMaxFen: 950, rawPriceFen: "950", requiresFirstFill: index > 0, priorFillConfirmed: false,
  }));
  const price = (field: string, comparator: string) => ({
    type: "DAILY_PRICE_COMPARE", field, offset: 0, comparator,
    reference: { mode: "FIXED", value: "950", unit: "FEN", as_of: null, source: "计划原文" },
  });
  const plan = {
    schema_version: 5, execution_mode: "CONDITION_PLAN", execution_version: "condition-plan-v1",
    plan_id: "cn-pending", version: 1, symbol, name: base.name, market: "SZSE", metadata: {}, activation: base.activation,
    position: { max_qty: 1800, core_target_qty: 600, tactical_target_qty: 0, allocation_provenance: "EXISTING_CONFIRMED",
      allocation_evidence: "正式收盘持仓 示例股份 核心仓600股 机动仓0股" },
    trading_rules: { settlement: "NEXT_EXCHANGE_SESSION", tick_size_fen: 1, special_state_restrictions: "BLOCK_UNVERIFIED" },
    monitoring: { indicator_formula_version: "daily-ta-v2", price_basis: "QFQ", source_requirement: "ONE_VERIFIED_PROVIDER",
      comparability_requirement: "CURRENT_QUOTE_BASIS", macd_min_observations: 500 },
    ordinary_rules: ["A1", "A2"].map(rule_id => ({
      status: "ENABLED", side: "BUY", rule_id, quantity: 600, bucket: "TACTICAL",
      condition: { type: "ALL", conditions: [price("low", "LTE"), price("close", "GTE"), price("close", "LTE")] },
      confirmation: { kind: "OFFICIAL_DAILY_CLOSE" }, execution_window: "NEXT_EXCHANGE_SESSION_ONLY",
      validity: { mode: "PLAN_ACTIVE" }, invalidation: "RISK_OR_REVIEWED_INVALIDATION",
      independent_signal: rule_id === "A1" ? { mode: "ONCE_PER_RULE" } : { mode: "AFTER_RULE_COMPLETED", prior_rule_id: "A1" },
      execution_open_max_fen: 950,
    })),
    risk_branches: [],
    execution_policy: { same_signal: "ONE_PLANNED_QUANTITY", risk_priority: "SEVERE_THEN_ORDINARY", ordinary_conflict: "BLOCK_BOTH" },
    alert_rules: [],
  };
  const text = Object.entries(semanticValues(plan)).map(([path, value]) => path + " = " + JSON.stringify(value)).join("\n");
  plan.plan_id = "cn-" + hash(text).slice(0, 32);
  transfer.proposal.sectionA = text;
  transfer.source = { ...transfer.source, sourceText: text, sourceHash: hash(text) };
  return { plan, transfer };
}

export function extractionFixture(providerId = sample.report.providerId, source = sectionA, plan: object = planFixture()) {
  const draftPlanJson = JSON.stringify(plan);
  const dailyMapping: DailyMapping = { mapping_version: "daily-mapping-v1", candidate_content_hash: hash(draftPlanJson),
    clauses: [], bindings: [], supplements: [] };
  const extraction: PlanExtractionView = { id: uid(8), providerId, status: "SUCCEEDED", model,
    submittedAt: asOf, startedAt: asOf, completedAt: asOf, promptVersion: "plan-extract-v14",
    sourceTextSha256: hash(source), draftPlanJson, dailyMapping, evidence: [] };
  const preview: DailyReviewPreview = { candidateJson: draftPlanJson, supplementRevision: 0,
    review: { content_hash: hash(draftPlanJson), source_hash: hash(source), evidence_hash: hash("review"),
      mapping: dailyMapping, issues: [] } };
  return { extraction, preview };
}
