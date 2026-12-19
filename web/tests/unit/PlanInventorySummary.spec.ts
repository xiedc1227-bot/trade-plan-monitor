import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { DailyInventoryApiView, DailyInventoryResource } from "../../src/api/generated";
import PlanInventorySummary from "../../src/components/plans/PlanInventorySummary.vue";

const position: DailyInventoryApiView = {
  symbol: "001234.SZ", known: true, revision: 2, totalQty: 900,
  coreQty: 600, tacticalQty: 300, sellableCore: null, sellableTactical: null,
};
const previous: { date: string; inventory: DailyInventoryApiView } = {
  date: "2026-11-20", inventory: { ...position, sellableCore: 400, sellableTactical: 100 },
};

function summary(reason: string | null, patch: Partial<DailyInventoryApiView> = {}, history = previous) {
  const inventory: DailyInventoryResource = {
    status: "CURRENT", symbol: position.symbol, evaluatedAt: "2026-11-21T09:00:00+08:00",
    reason, snapshot: { ...position, ...patch },
  };
  return mount(PlanInventorySummary, { props: { inventory, previous: history } }).text();
}

describe("daily sellability", () => {
  it("labels matched previous quantities without substituting the total holding", () => {
    const text = summary("SESSION_CLOSED");
    expect(text).toContain("900股");
    expect(text).toContain("休市中");
    expect(text).toContain("上一交易日可卖 500 股");
    expect(text).toContain("2026-11-20");
    expect(text).not.toMatch(/初始化|未登记|可卖 900 股/);
  });

  it.each([{ revision: 1 }, { symbol: "001235.SZ" }, { known: false }, { coreQty: 750 },
    { sellableTactical: null }, { sellableCore: 900 }, { sellableCore: -1 }])(
    "discards a mismatched history %o", patch => {
      const text = summary("SESSION_CLOSED", {}, { ...previous, inventory: { ...previous.inventory, ...patch } });
      expect(text).toContain("休市中");
      expect(text).not.toMatch(/上一交易日可卖|待初始化/);
    });

  it("shows actual zero and distinguishes unregistered, unknown calendar and unknown settlement", () => {
    expect(summary(null, { sellableCore: 0, sellableTactical: 0 })).toContain("0 / 0股");
    expect(summary(null, { known: false, totalQty: null, coreQty: null, tacticalQty: null })).toContain("未登记");
    expect(summary("CALENDAR_UNKNOWN")).toContain("交易日历待核验");
    expect(summary(null)).toContain("可卖数量待核验");
    expect(summary("CALENDAR_UNKNOWN")).not.toMatch(/休市中|上一交易日可卖|初始化/);
  });
});
