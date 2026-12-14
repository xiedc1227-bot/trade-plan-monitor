import type { DailyMapping } from "../../api/generated";
import { choiceLabels, type Json } from "./planSchema";

export interface ReviewRule {
  path: string;
  ruleId: string | null;
  planValidity: string | null;
  side: string;
  shares: string;
  condition: string;
  confirmation: string;
  window: string;
  sources: string[];
}

type Fields = Record<string, Json>;
function fields(value: Json | undefined): Fields {
  return value && typeof value === "object" && !Array.isArray(value) ? value : {};
}

function fen(value: Json | undefined) {
  // Decimal fixed references arrive as strings. Never round a missing threshold into a price.
  const amount = typeof value === "string" && /^\d+(?:\.0+)?$/.test(value) ? Number(value) : value;
  return typeof amount === "number" && Number.isSafeInteger(amount) && amount > 0
    ? `${(amount / 100).toFixed(2)} 元` : "价格待明确";
}

function range(zone: Fields) {
  if (typeof zone.include_low !== "boolean" || typeof zone.include_high !== "boolean") return "区间边界待明确";
  return `${zone.include_low ? "≥" : ">"} ${fen(zone.low_fen)} 且 ${zone.include_high ? "≤" : "<"} ${fen(zone.high_fen)}`;
}

const comparisons = new Map(Object.entries({ LT: "<", LTE: "≤", EQ: "=", GTE: "≥", GT: ">" }));
const prices = new Map(Object.entries({ close: "收盘价", low: "最低价", high: "最高价", open: "开盘价" }));
function offset(value: Json | undefined) {
  return typeof value === "number" && value > 0 ? `前 ${value} 个交易日的` : "";
}

function conditionText(value: Json | undefined): string {
  const c = fields(value);
  const comparison = comparisons.get(String(c.comparator)) ?? "比较方式待明确";
  const price = offset(c.offset) + (prices.get(String(c.field)) ?? "价格");
  const ref = fields(c.reference);
  const threshold = ref.mode === "DYNAMIC" ? offset(ref.offset) + (ref.indicator ?? "指标待明确")
    : ref.unit === "FEN" ? fen(ref.value) : ref.unit === "INDICATOR" ? ref.value : "价格待明确";
  switch (c.type) {
    case "ALL": case "ANY":
      return Array.isArray(c.conditions) && c.conditions.length
        ? `${c.type === "ALL" ? "全部满足" : "任一满足"}（${c.conditions.map(conditionText).join("；")}）` : "条件待明确";
    case "MINUTE_CLOSE_BELOW": return `5 分钟收盘价 < ${fen(c.price_fen)}`;
    case "MINUTE_CLOSE_IN_RANGE": return `5 分钟收盘价 ${range(c)}`;
    case "MINUTE_PRICE_THRESHOLD":
      return `1 分钟${prices.get(String(c.field).toLowerCase()) ?? "价格"} ${comparisons.get(String(c.operator)) ?? "比较方式待明确"} ${fen(c.price_fen)}`;
    case "DAILY_PRICE_COMPARE": return `${price} ${comparison} ${threshold}`;
    case "DAILY_PRICE_IN_RANGE": return `${price} ${range(fields(c.range))}`;
    case "DAILY_INDICATOR_COMPARE": return `${offset(c.offset)}${c.indicator} ${comparison} ${threshold}`;
    case "DAILY_PRIOR_CLOSE": return `自 ${c.since_date} 起已有日线收盘价 ${comparison} ${fen(c.price_fen)}`;
    case "DAILY_CLOSE_SEQUENCE": return `${offset(c.offset)}连续 ${c.sessions} 日收盘价 ${c.mode === "PAIRWISE_NONDECREASING" ? "不下降" : comparison + " " + threshold}`;
    case "DAILY_PULLBACK_ROUTE": return `缩量回踩，最低价 ≤ ${fen(c.entry_low_max_fen)}，收盘底线 ${fen(c.close_floor_fen)}，另核对量能和下影线`;
    case "DAILY_BREAKOUT_RETEST_ROUTE": return `放量突破收盘价 > ${fen(c.breakout_close_fen)}，回踩最低价 ≤ ${fen(c.retest_low_max_fen)}，收盘底线 ${fen(c.retest_close_floor_fen)}，再确认收盘价 ≥ ${fen(c.confirmation_close_floor_fen)}`;
    case "MINUTE_VOLUME_TO_MEAN_GTE": return `5 分钟成交量 ≥ 前 ${c.window_bars} 根均量的 ${c.minimum_ratio} 倍`;
    case "DAILY_VOLUME_RATIO": return `${offset(c.offset)}日成交量与${c.baseline === "PREVIOUS" ? "前一日" : "前 " + c.window + " 日均量"}之比 ${comparison} ${c.ratio}`;
    case "DAILY_CANDLE_RATIO": return `${offset(c.offset)}日 K 线${c.component === "BODY" ? "实体" : c.component === "UPPER_WICK" ? "上影线" : "下影线"}占比 ${comparison} ${c.ratio}`;
    case "REVIEWED_FACT": return `需人工核验：${c.evidence_requirement}`;
    default: return "条件待明确，请核对原文与参数";
  }
}

function ruleCondition(rule: Fields, levels: Fields, risk: boolean) {
  const parts = [];
  if (!risk || rule.condition) parts.push(conditionText(rule.condition));
  if (rule.zone === "LOW_BUY" || rule.zone === "PRESSURE") {
    parts.push("确认收盘价与执行报价均须 " + range(fields(rule.zone === "LOW_BUY" ? levels.low_buy : levels.pressure)));
  }
  if (rule.execution_open_max_fen != null) parts.push("执行日开盘价 ≤ " + fen(rule.execution_open_max_fen));
  if (rule.confirmation_index_gate) parts.push("同时核验确认日指数");
  const dependency = fields(rule.independent_signal);
  if (dependency.mode === "AFTER_RULE_COMPLETED") parts.push(`须先整笔同步 ${dependency.prior_rule_id}`);
  const lines = fields(rule.route_stop).lines_fen;
  if (Array.isArray(lines)) parts.push("按成交路径核对收盘止损线 " + lines.map(fen).join(" / "));
  else if (risk && rule.kind === "ORDINARY_TECHNICAL") {
    const line = rule.risk_line_fen == null ? levels : rule;
    parts.push(`收盘价 ${comparisons.get(String(line.risk_comparison)) ?? "比较方式待明确"} ${fen(line.risk_line_fen)}`);
  }
  return parts.join("，") || "请核对风险条件及人工证据";
}

function shares(rule: Fields) {
  const base = fields(rule.quantity_policy).base_quantity ?? fields(fields(rule.pretrade_policy).sizing).base_qty;
  if (typeof base === "number") return `基础 ${base} 股，按联动规则确认数量`;
  return typeof rule.quantity === "number" ? `${rule.quantity} 股` : "股数待明确";
}

const riskConfirmations = new Map(Object.entries({
  ONE_OFFICIAL_CLOSE: "一次正式日线收盘确认", TWO_OFFICIAL_CLOSES: "两次正式日线收盘确认",
  STRUCTURE_AND_DETERIORATION: "结构及恶化证据确认",
}));

function validity(activation: Fields): string | null {
  const { mode, trading_day, start_date, end_date } = activation;
  if (mode === "FROM_TRADING_DAY" && typeof trading_day === "string") return `自 ${trading_day} 起持续有效，直至人工停用或换版`;
  if (mode === "TRADING_DAY" && typeof trading_day === "string") return `仅 ${trading_day} 当日有效`;
  if (mode === "DATE_RANGE" && typeof start_date === "string" && typeof end_date === "string") return `${start_date} 至 ${end_date}`;
  return mode === "MANUAL" ? "人工启用或停用" : null;
}

function riskTerms(rule: Fields) {
  const severe = rule.kind === "SEVERE_TECHNICAL";
  const c = fields(rule.condition);
  const close = severe && rule.evidence_mode === "STRUCTURE_AND_DETERIORATION"
    && c.type === "DAILY_PRICE_COMPARE" && c.field === "close" && c.offset === 0;
  const { target_core_qty: core, target_tactical_qty: tactical } = rule;
  const allHoldings = severe && rule.involves_core === true && rule.holding_scope == null;
  const exit = allHoldings && core === 0 && tactical === 0;
  return {
    side: exit ? "卖出全部持仓" : "风险减仓",
    shares: exit ? "目标持仓 0 股，按执行时持仓核算"
      : allHoldings && typeof core === "number" && typeof tactical === "number"
        ? `目标保留核心仓 ${core} 股、机动仓 ${tactical} 股` : "按适用持仓核算",
    confirmation: close ? "一次正式日线收盘确认" : riskConfirmations.get(String(rule.evidence_mode)),
    window: severe && rule.execution_window === "NEXT_EXCHANGE_SESSION_ONLY"
      ? "确认后仅下一交易日有效，过期不顺延" : "按风险确认结果与可卖数量核验",
  };
}

/** Supply excerpts only for a verified source. Version comparisons use the stored rule fields alone. */
export function reviewRules(candidate: Json, mapping?: DailyMapping, source = ""): ReviewRule[] {
  const plan = fields(candidate);
  const planValidity = validity(fields(plan.activation));
  const points = Array.from(source);
  const clauses = (mapping?.clauses ?? []).filter(c => c.start >= 0 && c.end > c.start && c.end <= points.length &&
    points.slice(c.start, c.end).join("") === c.excerpt);
  const rows: ReviewRule[] = [];
  for (const key of ["ordinary_rules", "alert_rules", "risk_branches"]) {
    const rules = plan[key];
    if (!Array.isArray(rules)) continue;
    const reminder = key === "alert_rules", risk = key === "risk_branches";
    rules.forEach((value, index) => {
      const rule = fields(value);
      const confirmation = fields(rule.confirmation);
      const terms = risk ? riskTerms(rule) : null;
      const path = `${key}[${index}]`;
      const owns = (field: string) => field === path || field.startsWith(path + ".");
      const ids = new Set((mapping?.bindings ?? []).filter(b => owns(b.path)).flatMap(b => b.clause_ids));
      rows.push({
        path, planValidity, ruleId: typeof rule.rule_id === "string" ? rule.rule_id : null,
        sources: clauses.filter(c => ids.has(c.clause_id) || c.paths.some(owns)).map(c => c.excerpt),
        side: reminder ? "仅观察提醒" : terms?.side ?? choiceLabels[String(rule.side)] ?? "方向待明确",
        shares: reminder ? "不涉及股数" : terms?.shares ?? shares(rule),
        condition: ruleCondition(rule, fields(plan.levels), risk),
        confirmation: (terms ? terms.confirmation
          : reminder && confirmation.kind === "COMPLETED_BAR_CLOSE" && confirmation.timeframe_minutes === 1
            ? "完整 1 分钟 K 线结束后确认，每个交易日仅首次满足时提醒。独立于日线和 5 分钟评估，数据时间与延迟以提醒事件为准。"
            : choiceLabels[String(confirmation.kind)]) ?? "确认周期待明确",
        window: reminder ? "不产生买卖信号" : terms?.window ?? choiceLabels[String(rule.execution_window)] ?? "执行窗口待明确",
      });
    });
  }
  return rows;
}
