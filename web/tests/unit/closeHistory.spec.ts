import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import CloseHistory from "../../src/runtime-status/CloseHistory.vue";

const observedAt = "2030-02-01 16:30:00";
const clean = { symbol: "TEST.CLEAN", dueCount: 1, missing: [], incomplete: [], late: [], unknownCalendar: [] };
const mixed = {
  symbol: "TEST.MIXED",
  dueCount: 4,
  missing: ["2030-01-07", "2030-01-08"],
  incomplete: ["2030-01-09"],
  late: ["2030-01-10"],
  unknownCalendar: ["2030-01-11"],
};
const render = (rows: InstanceType<typeof CloseHistory>["$props"]["rows"]) =>
  mount(CloseHistory, { props: { rows, observedAt } });

describe("CloseHistory", () => {
  it("labels the section and explains its scope", () => {
    const wrapper = render([clean]);
    const section = wrapper.get("section.runtime-panel");
    const heading = wrapper.get("h2");
    expect(heading.text()).toBe("历史收盘核对");
    expect(section.attributes("aria-labelledby")).toBe(heading.attributes("id"));
    expect(wrapper.text()).toContain("已启用、只在收盘后判断的计划");
    expect(wrapper.text()).toContain("最多回看 32 个自然日");
    expect(wrapper.text()).toContain("不代表当前监控状态");
    expect(wrapper.text()).toContain(observedAt);
  });

  it("keeps every date under its own category and symbol", () => {
    const other = { ...clean, symbol: "TEST.LATE", late: ["2030-01-14"] };
    const rows = render([mixed, other]).findAll('[data-testid="close-history-row"]');
    expect(rows.map(row => row.get("h3").text())).toEqual(["TEST.MIXED", "TEST.LATE"]);
    const groups = rows.map(row => row.findAll("[data-category]").map(group => ({
      label: group.get("dt").text(),
      dates: group.findAll("time").map(time => [time.text(), time.attributes("datetime")]),
    })));
    expect(groups).toEqual([
      [
        { label: "收盘漏判（2 天）", dates: [["2030-01-07", "2030-01-07"], ["2030-01-08", "2030-01-08"]] },
        { label: "判断依据不完整（1 天）", dates: [["2030-01-09", "2030-01-09"]] },
        { label: "判断完成过晚（1 天）", dates: [["2030-01-10", "2030-01-10"]] },
        { label: "无法确认是否为交易日（1 天）", dates: [["2030-01-11", "2030-01-11"]] },
      ],
      [{ label: "判断完成过晚（1 天）", dates: [["2030-01-14", "2030-01-14"]] }],
    ]);
  });

  it.each(["missing", "incomplete", "late", "unknownCalendar"] as const)(
    "asks for manual review when only %s has dates", key => {
      const wrapper = render([{ ...clean, [key]: ["2030-01-15"] }]);
      const prompt = wrapper.get('[data-testid="close-history-review"]').text();
      for (const text of ["人工复核", "官方日线价格", "成交量", "计划规则", "实际持仓", "请勿据此补下过去的订单", "不会自动调整持仓"]) {
        expect(prompt).toContain(text);
      }
      expect(wrapper.find('[data-testid="close-history-clean"]').exists()).toBe(false);
    },
  );

  it("reports no gaps only for the clean row", () => {
    const wrapper = render([mixed, clean]);
    const rows = wrapper.findAll('[data-testid="close-history-row"]');
    expect(rows).toHaveLength(2);
    expect(rows[0]!.text()).not.toContain("未发现缺漏");
    expect(rows[1]!.text()).toContain("已核对的日期中未发现缺漏");
    expect(wrapper.find('[data-testid="close-history-review"]').exists()).toBe(true);
  });

  it("omits the review prompt when all checked rows are clean", () => {
    const wrapper = render([clean]);
    expect(wrapper.find('[data-testid="close-history-clean"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="close-history-review"]').exists()).toBe(false);
  });

  it("distinguishes an empty due window from verified records", () => {
    const wrapper = render([{ ...clean, dueCount: 0 }]);
    expect(wrapper.text()).toContain("暂无到期的收盘判断");
    expect(wrapper.text()).not.toContain("未发现缺漏");
  });

  it("states that no plans apply without claiming a clean result", () => {
    const wrapper = render([]);
    expect(wrapper.get('[data-testid="close-history-empty"]').text()).toContain("当前没有适用的计划");
    expect(wrapper.findAll('[data-testid="close-history-row"]')).toHaveLength(0);
    expect(wrapper.find('[data-testid="close-history-review"]').exists()).toBe(false);
    expect(wrapper.text()).not.toMatch(/未发现缺漏|全部正常|一切正常|健康|就绪/);
  });
});
