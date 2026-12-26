import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import type { FrozenSnapshot } from "../../src/api/research";
import ReportText from "../../src/components/plans/ReportText.vue";
import {
  MASKED_INSTRUCTION, MASKED_VALUE, canonicalDecimal, reportFacts, segmentReportText,
} from "../../src/components/plans/reportValues";

const time = "2026-11-02T15:00:00+08:00";
const row = (evidenceId: string, metric: string, value: unknown) =>
  ({ evidenceId, metric, value, source: "fixture", asOf: time, retrievedAt: time });
const snapshot = {
  evidence: { observations: [
    row("ev_quote", "quote.price", 10.2),
    row("ev_low", "structure.prior_low.2026-10-20", "9.10"),
    row("ev_atr", "indicator.atr.value", "0.35"),
  ] },
  levels: [{ kind: "prior_low", levelId: "lv", windows: [20], tradeDate: "2026-10-20", priceYuan: "9.1000",
    evidenceRefs: ["ev_low"] }],
} as unknown as FrozenSnapshot;
const facts = reportFacts(snapshot);
const render = (text: string) => segmentReportText(text, facts);
const shown = (text: string) => render(text).map(part => part.text).join("");

describe("report prose values", () => {
  it("normalizes decimals and dates facts locally", () => {
    expect(canonicalDecimal("9.1000")).toBe("9.1");
    expect(canonicalDecimal(10.2)).toBe("10.2");
    expect(canonicalDecimal("-0.0")).toBe("0");
    expect(facts.find(f => f.evidenceId === "ev_low")).toMatchObject({ kind: "low", value: "9.1", date: "2026-10-20" });
  });

  it("renders verified values from local facts in either word order", () => {
    for (const text of ["收盘价 10.20 元。", "前低为 9.10 元。", "9.1 元附近的支撑。", "ATR14：0.350。"]) {
      const fact = render(text).find(part => part.fact);
      expect(fact, text).toBeTruthy();
      expect(fact!.text).toBe(fact!.fact!.value);
    }
    expect(shown("ATR14、ATR 14 和 ATR（14）均为指标名称，2026-11-02 15:00 收盘。")).not.toContain(MASKED_VALUE);
    expect(shown("近 20 日上涨 3%。")).toBe("近 20 日上涨 3%。");
  });

  it("masks instructions, short entries and cross-indicator quotes", () => {
    const masked = [
      "建议在 9.60 元止损，目标看至 12.80 元。", "止损 9.10 元。", "目标价 10.2。", "跌破 9.10 元考虑止损。",
      "收盘价 9.10 元。", "前低 10.2 元。", "10.2 元的压力。", "上方 11.00 元。",
    ];
    for (const text of masked) {
      expect(render(text).some(part => part.masked), text).toBe(true);
      expect(render(text).some(part => part.fact), text).toBe(false);
    }
    expect(shown("若失守前低，可考虑新建空单。")).toBe(MASKED_INSTRUCTION);
    expect(shown("建议在 9.60 元止损")).not.toContain("9.60");
  });

  it("reveals the cited evidence when a rendered value is activated", async () => {
    const wrapper = mount(ReportText, { props: { text: "收盘价 10.2 元。", facts, indices: new Map([["ev_quote", 0]]) } });
    const button = wrapper.get("[data-testid=report-fact]");
    expect(button.attributes("aria-label")).toBe("收盘价 10.2 · 2026-11-02 · 证据 1");
    await button.trigger("click");
    expect(wrapper.emitted("reveal")).toEqual([["ev_quote"]]);
  });

  it("dates structure by its bar and binds levels only by id, category and value", () => {
    const bound = reportFacts({
      evidence: { observations: [
        row("ev_hi", "structure.prior_high.2026-10-15", "11.5"),
        row("ev_lo_other", "structure.prior_low.2026-10-01", "8.8"),
        row("ev_undated", "structure.prior_low.window", "8.7"),
      ] },
      levels: [
        { kind: "prior_high", levelId: "a", windows: [20, 60], tradeDate: "2026-10-15", priceYuan: "11.50",
          evidenceRefs: ["ev_lo_other", "ev_hi"] },
        { kind: "prior_low", levelId: "b", windows: [20], tradeDate: "2026-10-09", priceYuan: "8.80",
          evidenceRefs: ["ev_lo_other"] },
        { kind: "prior_low", levelId: "c", windows: [60], tradeDate: "2026-10-01", priceYuan: "8.90",
          evidenceRefs: ["ev_lo_other"] },
      ],
    } as unknown as FrozenSnapshot);
    expect(bound).toHaveLength(2);
    expect(bound.find(f => f.evidenceId === "ev_hi"))
      .toMatchObject({ kind: "high", value: "11.5", date: "2026-10-15", label: "前 20 / 60 个交易日最高价" });
    // Mismatched date or value never relabels the observation or adopts the collection date.
    expect(bound.find(f => f.evidenceId === "ev_lo_other"))
      .toMatchObject({ kind: "low", value: "8.8", date: "2026-10-01", label: "前低" });
    expect(bound.some(f => f.date === time.slice(0, 10))).toBe(false);
    expect(segmentReportText("前 20 / 60 个交易日最高价 11.5 元。", bound).find(p => p.fact)?.fact?.evidenceId)
      .toBe("ev_hi");
    expect(segmentReportText("前低 8.7 元。", bound).map(p => p.text).join("")).toContain(MASKED_VALUE);
  });

  it("never lets a same value stand in for another field or indicator", () => {
    const bar = reportFacts({
      evidence: { observations: [
        row("ev_bar", "ohlcv.latest_bar", { open: "9.8", high: "10.5", low: "9.6", close: "10.0" }),
        row("ev_s", "structure.prior_low.2026-10-20", "9.6"),
      ] },
      levels: [],
    } as unknown as FrozenSnapshot);
    const cited = (text: string) => segmentReportText(text, bar);
    expect(cited("开盘价 9.8 元。").find(p => p.fact)?.fact).toMatchObject({ field: "open", value: "9.8" });
    expect(cited("最低价 9.6 元。").find(p => p.fact)?.fact).toMatchObject({ field: "low", evidenceId: "ev_bar" });
    expect(cited("前低 9.6 元。").find(p => p.fact)?.fact).toMatchObject({ kind: "low", evidenceId: "ev_s" });
    for (const text of [
      "收盘价 9.8 元。", "开盘价 10.0 元。", "9.8 元收盘。", "最高价 9.6 元。", "ATR14 为 9.6。",
      "9.6 元。", "收盘价 9.6 元附近的支撑。", "前低 10.5 元。", "10.0 元的压力。",
    ]) {
      expect(cited(text).some(p => p.fact), text).toBe(false);
      expect(cited(text).some(p => p.masked), text).toBe(true);
    }
  });

  it("masks number-first and synonym trade instructions", () => {
    for (const text of [
      "9.60 元止损，12.80 元止盈。", "12.80 元为目标。", "将止盈设在 10.2 元。", "上看 10.2 元。", "10.2 元加仓。",
      "Stop loss 9.10.", "Take profit 10.2.",
    ]) {
      expect(render(text).some(p => p.fact), text).toBe(false);
      expect(render(text).some(p => p.masked), text).toBe(true);
    }
    for (const text of ["跌破前低可做空。", "可考虑卖空。", "Go short below support.", "建立空头头寸。"])
      expect(shown(text), text).toBe(MASKED_INSTRUCTION);
  });
});
