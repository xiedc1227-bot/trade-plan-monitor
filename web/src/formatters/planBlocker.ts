const dailyInputBlockerLabels = new Map([
  ["DAILY_QFQ_PROVIDER_UNAVAILABLE", "前复权日线暂不可用，正式判断所需数据不完整"],
  ["DAILY_CALENDAR_GAP", "交易日历缺失或不连续，无法确认所需交易日"],
  ["DAILY_TARGET_BAR_MISSING", "行情返回中缺少目标交易日的正式日线"],
  ["DAILY_HISTORY_BAR_MISSING", "行情返回中缺少计算所需的历史交易日日线"],
  ["DAILY_BAR_RESPONSE_INVALID", "日线格式或交易日序列未通过校验"],
  ["DAILY_QFQ_FACTOR_MISSING", "缺少交易日或基准日的前复权因子"],
  ["DAILY_QFQ_FACTOR_INVALID", "前复权因子未通过校验"],
  ["DAILY_QFQ_FACTOR_UNAVAILABLE", "前复权因子请求失败"],
  ["DAILY_QFQ_FACTOR_CONTINUITY_UNVERIFIED", "前复权因子连续性尚未核验"],
  ["DAILY_QFQ_FACTOR_FEN_MISMATCH", "不同前复权因子算出的价格精确到分后仍不一致"],
  ["DAILY_SESSION_OR_BASIS_UNVERIFIED", "日线交易日或价格基准未通过核验，具体原因尚未确定"],
  ["DAILY_WARMUP_SESSION_COVERAGE_INSUFFICIENT", "历史日线不足，尚无法完成指标计算"],
  ["OFFICIAL_DAILY_SESSION_UNVERIFIED", "正式日线所属交易日尚未核验"],
  ["PRICE_BASIS_UNVERIFIED", "价格基准尚未核验"],
  ["CURRENT_QUOTE_BASIS_UNVERIFIED", "当前报价的价格基准尚未核验"],
]);

const planBlockerLabels = new Map([
  ["TRADING_CALENDAR_MISSING", "缺少交易日历，暂时无法确定执行日期"],
  ["PERSISTED_RISK_BASIS_EQUIVALENCE_REQUIRED", "需核验当前价格基准与已记录的风险基准是否一致"],
  ["SEVERE_RISK_WINDOW_EXPIRED", "严重风险已触发，执行期已过，未成交，不顺延"],
  ["ORDINARY_RISK_WINDOW_EXPIRED", "普通风险已触发，执行期已过，未成交，不顺延"],
  ["CONFIRMATION_INDEX_UNVERIFIED", "确认日指数或五日涨幅依据未核验，未确认买入"],
  ["CONFIRMATION_INDEX_WEAK", "确认日指数偏弱，未确认买入"],
  ["CONFIRMATION_INDEX_BROKEN", "确认日指数破位，未确认买入"],
  ["CONFIRMATION_INDEX_RELATIVE_LAG", "个股五日涨幅落后超过计划上限，未确认买入"],
  ["CONFIRMATION_INDEX_PROOF_INVALID", "确认日指数凭证未通过核验，暂停同步买入"],
  ["BUY_LOCKED_AFTER_RISK_EXIT", "风控退出已完成，本计划版本停止买入"],
  ["DAILY_NOMINAL_PRICE_REVIEW_REQUIRED", "计划价格基准日后发生除权，请按除权后价格重新审核计划"],
]);

export function isDailyInputBlocker(code: string): boolean {
  return dailyInputBlockerLabels.has(code);
}

export function isRiskWindowExpired(code: string): boolean {
  return code === "SEVERE_RISK_WINDOW_EXPIRED" || code === "ORDINARY_RISK_WINDOW_EXPIRED";
}

export function planBlockerLabel(code: string): string {
  return dailyInputBlockerLabels.get(code) ?? planBlockerLabels.get(code) ?? code;
}
