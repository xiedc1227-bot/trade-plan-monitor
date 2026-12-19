import { describe, expect, it } from "vitest";
import { isDailyInputBlocker, planBlockerLabel } from "../../src/formatters/planBlocker";

describe("daily input diagnostics", () => {
  it.each([
    ["DAILY_CALENDAR_GAP", "交易日历"], ["DAILY_TARGET_BAR_MISSING", "目标交易日"],
    ["DAILY_HISTORY_BAR_MISSING", "历史交易日"], ["DAILY_BAR_RESPONSE_INVALID", "日线格式"],
    ["DAILY_QFQ_FACTOR_MISSING", "缺少"], ["DAILY_QFQ_FACTOR_INVALID", "因子未通过校验"],
    ["DAILY_QFQ_FACTOR_UNAVAILABLE", "因子请求失败"], ["DAILY_QFQ_PROVIDER_UNAVAILABLE", "前复权日线"],
    ["DAILY_SESSION_OR_BASIS_UNVERIFIED", "具体原因尚未确定"],
  ])("explains %s without guessing provider publication time", (code, expected) => {
    expect(isDailyInputBlocker(code)).toBe(true);
    expect(planBlockerLabel(code)).toContain(expected);
    expect(planBlockerLabel(code)).not.toMatch(/未发布|自动重试/);
  });

  it("retains unknown codes for investigation", () => {
    expect(planBlockerLabel("OTHER_REASON")).toBe("OTHER_REASON");
  });
});
