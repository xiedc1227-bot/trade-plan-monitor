const planBlockerLabels = new Map([
  ["CONFIRMATION_INDEX_UNVERIFIED", "确认日指数或五日涨幅依据未核验，未确认买入"],
  ["CONFIRMATION_INDEX_WEAK", "确认日指数偏弱，未确认买入"],
  ["CONFIRMATION_INDEX_BROKEN", "确认日指数破位，未确认买入"],
  ["CONFIRMATION_INDEX_RELATIVE_LAG", "个股五日涨幅落后超过计划上限，未确认买入"],
  ["CONFIRMATION_INDEX_PROOF_INVALID", "确认日指数凭证未通过核验，暂停同步买入"],
  ["BUY_LOCKED_AFTER_RISK_EXIT", "风控退出已完成，本计划版本停止买入"],
  ["DAILY_NOMINAL_PRICE_REVIEW_REQUIRED", "计划价格基准日后发生除权，请按除权后价格重新审核计划"],
]);

export function planBlockerLabel(code: string): string {
  return planBlockerLabels.get(code) ?? code;
}
