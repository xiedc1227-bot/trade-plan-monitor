const names: Record<string, string> = {
  BUY: "偏多", SELL: "减持或审视风险", HOLD: "持有观察",
  "quote.price": "收盘价", "ohlcv.latest_bar": "最近日线",
  "indicator.moving_averages.trend": "均线趋势", "indicator.atr.value": "ATR14",
  "indicator.rsi.value": "RSI14", "identity.name": "公司名称", "identity.board": "板块",
  "company.name": "公司名称", market_cap: "总市值", profit_margin: "利润率", revenue_growth: "营收增长",
  "structure.prior_20": "前 20 日价格区间", "structure.prior_60": "前 60 日价格区间",
  news_collection_failed: "新闻采集失败", no_matches: "未检索到相关报道",
  stale_data: "证据时效不足", insufficient_coverage: "资料覆盖不足", conflicting_evidence: "证据冲突",
  "confidence_capped:low": "结论强度较低，已限制置信度", "confidence_capped:medium": "已按中等结论强度限制置信度",
  "confidence_capped:none": "依据不足，已限制置信度", directional_decision_blocked: "方向性结论受限",
  missing_supported_thesis: "核心观点缺少有效引用", MODEL_UNAVAILABLE: "模型不可用",
  unverified_report_value: "报告正文含无法核验的数值",
  invalid_evidence: "存在无效证据", no_required_metrics: "缺少必需指标",
  news_content_limited: "新闻内容有限", news_not_collected: "未采集新闻",
  price: "元", shares: "股", ratio: "比值", upward: "上行", downward: "下行", sideways: "横盘",
};

export function researchLabel(value: string): string {
  if (Object.hasOwn(names, value)) return names[value]!;
  if (value.startsWith("indicator.")) return value.slice(10).toUpperCase();
  return value.replace(/^structure\.prior_volume\./, "成交量 · ")
    .replace(/^structure\.prior_high\./, "前高 · ").replace(/^structure\.prior_low\./, "前低 · ");
}

export function describeReasons(values: string[]): string {
  return [...new Set(values.map(researchLabel))].join("、");
}
