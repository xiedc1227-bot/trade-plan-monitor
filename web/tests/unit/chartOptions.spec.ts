import { mount } from "@vue/test-utils";
import { BarChart, LineChart } from "echarts/charts";
import { init, use } from "echarts/core";
import { describe, expect, it, vi } from "vitest";

import type { ChartSeriesView } from "../../src/api/symbols";
import PriceChart from "../../src/components/symbol/PriceChart.vue";
import {
  buildHistoryOption,
  formatChartValue,
  formatChartVolume,
  indicesToRange,
  rangeToIndices,
  studyColumns,
} from "../../src/components/symbol/chartOptions";
import type { ChartStudy } from "../../src/components/symbol/chartOptions";
import { mapChartHistory } from "../../src/composables/useChartSeries";
import type { ChartSeries } from "../../src/composables/useChartSeries";

const chart = vi.hoisted(() => {
  const handlers = new Map<string, (event: unknown) => void>();
  return {
    handlers,
    on: vi.fn((name, handler) => handlers.set(name, handler)),
    off: vi.fn((name) => handlers.delete(name)),
    dispose: vi.fn(), resize: vi.fn(), setOption: vi.fn(), dispatchAction: vi.fn(),
  };
});
vi.mock("echarts/core", () => ({ init: vi.fn(() => chart), use: vi.fn() }));

const first = "2026-09-03T10:00:00+08:00";
const gap = "2026-09-03T10:05:00+08:00";
const last = "2026-09-03T10:10:00+08:00";
const studies: ChartStudy[] = ["MA", "BOLL", "VOLUME", "MACD", "RSI14", "ATR14"];
const bar = {
  time: first, openYuan: "13.50123", highYuan: "13.6", lowYuan: "13", closeYuan: "13.5",
  volumeShares: 1700,
  indicators: { MA20: "13.4321", MA50: null, MACD_HIST: "-0.023", RSI14: "48.7", ATR14: "0" },
};
const five: ChartSeriesView = {
  symbol: "001234.SZ", interval: "FIVE_MINUTES", basisId: "RAW", formulaVersion: "ta-v1",
  asOf: last, seriesHash: "b".repeat(64),
  items: [bar, { ...bar, time: last }], gaps: [{ time: gap, code: "MISSING_BAR" }],
};
const overlays: ChartSeries = {
  symbol: five.symbol, episodeLow: null, evidenceRows: [], candles: [],
  indicators: [{
    id: "ma", time: first, plotTime: last, value: 13.36, valueText: "13.36",
    factKey: "boll_lower_yuan", evidenceCode: "COND", label: "布林下轨",
  }],
  priceLevels: [{
    id: "price", valueYuan: 12, factKey: "risk_line_fen", label: "风险线", evidenceCode: "COND",
  }],
  alertMarkers: [first.replace("+", ".000000+"), gap].map((time) => ({
    time, plotTime: last, eventId: time, messageText: null,
    signalType: null, valueYuan: 113, label: "提醒",
  })),
};

describe("enhanced chart options", () => {
  it("preserves yuan, shares and server histogram values and synchronizes all five axes", () => {
    const option = buildHistoryOption(mapChartHistory(five), studies, null);
    expect(option.grid).toHaveLength(5);
    expect(option.xAxis.map((axis) => axis.data)).toEqual(Array(5).fill([first, gap, last]));
    expect(option.axisPointer.link).toEqual([{ xAxisIndex: "all" }]);
    for (const zoom of option.dataZoom) expect(zoom.xAxisIndex).toEqual([0, 1, 2, 3, 4]);
    const find = (name: string) => option.series.find((s) => s.name === name);
    expect(find("K 线")?.data[0]).toEqual([13.50123, 13.5, 13, 13.6]);
    expect(find("成交量")).toMatchObject({ yAxisIndex: 1, data: [1700, null, 1700] });
    expect(find("MACD 柱")).toMatchObject({ yAxisIndex: 2, data: [-0.023, null, -0.023] });
    expect(find("RSI14")).toMatchObject({ yAxisIndex: 3 });
    expect(find("ATR14")).toMatchObject({ yAxisIndex: 4, data: [0, null, 0] });
    expect(find("MA20")).toMatchObject({ connectNulls: false, data: [13.4321, null, 13.4321] });
    expect(find("MA50")?.data).toEqual([null, null, null]);
    expect(find("MA200")).toBeDefined();
    expect(find("MA60")).toBeUndefined();
    expect(find("布林上轨")).toBeDefined();
    const readout = option.tooltip.formatter([{ dataIndex: 0 }]);
    expect(readout).toContain("13.50123");
    expect(readout).toContain("1,700 股");
    expect(readout).toContain("MA50  —");
    expect(readout).toContain("ATR14  0.00");
    expect(option.tooltip.formatter([{ dataIndex: 1 }])).toContain("缺失");
  });

  it("enforces interval-specific studies, breaks suspended sessions and keeps daily MACD as-is", () => {
    expect(studyColumns("ONE_MINUTE", studies)).toEqual([]);
    expect(studyColumns("DAILY", ["MA"])).toEqual(["MA20", "MA60"]);
    const daily = {
      ...five, interval: "DAILY", basisId: "QFQ-example", formulaVersion: "daily-ta-v2",
      gaps: [{ time: gap, code: "SUSPENDED" }],
    } satisfies ChartSeriesView;
    const option = buildHistoryOption(mapChartHistory(daily, overlays), studies, null);
    expect(option.series.find((s) => s.name === "MACD 柱")?.data).toEqual([-0.023, null, -0.023]);
    expect(option.series.find((s) => s.name === "MA20")?.data).toEqual([13.4321, null, 13.4321]);
    expect(option.series[0]).toMatchObject({ markLine: { data: [{ xAxis: gap }] } });
    const minute = mapChartHistory({ ...five, interval: "ONE_MINUTE", formulaVersion: null });
    expect(buildHistoryOption(minute, studies, null).grid).toHaveLength(2);
  });

  it("re-anchors exact event times and never places raw levels on another basis or symbol", () => {
    const raw = buildHistoryOption(mapChartHistory(five, overlays), studies, null);
    expect(raw.series[0]).toMatchObject({ markLine: { data: [{ yAxis: 12 }, { xAxis: gap }] } });
    expect(raw.series.find((s) => s.name === "提醒")?.data).toEqual([
      { name: "提醒", value: [first, 13.5] },
    ]);
    expect(raw.series.find((s) => s.name === "指标证据")?.data).toEqual([
      { name: "布林下轨", value: [first, 13.36] },
    ]);
    for (const history of [{ ...five, basisId: null }, { ...five, symbol: "600000.SH" }]) {
      const option = buildHistoryOption(mapChartHistory(history, overlays), studies, null);
      expect(option.series[0]).toMatchObject({ markLine: { data: [{ xAxis: gap }] } });
      expect(option.series.find((s) => s.name === "提醒")?.data ?? []).toEqual([]);
    }
  });

  it("round trips actual bar indexes through a zoom range and retains decimal precision", () => {
    expect(rangeToIndices(null, 0)).toEqual([0, -1]);
    expect(rangeToIndices(null, 500)).toEqual([380, 499]);
    expect(rangeToIndices(indicesToRange(21, 109, 10000), 10000)).toEqual([21, 109]);
    expect(formatChartValue("13.501230000000000100")).toBe("13.5012300000000001");
    expect(formatChartValue("0")).toBe("0.00");
    expect(formatChartValue(null)).toBe("—");
    expect(formatChartVolume(12400)).toBe("12,400");
  });
});

it("keeps exact zoom through a study switch, emits real bar times, and releases listeners", async () => {
  const history = { ...five, items: [...five.items, { ...bar, time: "2026-09-03T10:15:00+08:00" }] };
  const wrapper = mount(PriceChart, { props: { history, stale: false, studies } });
  const register = vi.mocked(use).mock.calls.findIndex(([modules]) =>
    Array.isArray(modules) && modules.includes(BarChart) && modules.includes(LineChart),
  );
  expect(vi.mocked(use).mock.invocationCallOrder[register]).toBeLessThan(
    vi.mocked(init).mock.invocationCallOrder[0]!,
  );
  const pointAt = (value: number) => chart.handlers.get("updateAxisPointer")?.({
    axesInfo: [{ axisDim: "x", value }],
  });
  pointAt(1);
  expect(wrapper.emitted("focusTime")).toBeUndefined();
  pointAt(2);
  expect(wrapper.emitted("focusTime")).toEqual([[last]]);
  chart.handlers.get("datazoom")?.({ batch: [{ start: 67, end: 100 }] });
  expect(wrapper.emitted("rangeChange")?.at(-1)).toEqual([{ startPercent: 50, endPercent: 100 }]);
  await wrapper.setProps({ studies: ["VOLUME"] });
  expect(chart.setOption.mock.calls.at(-1)?.[0].dataZoom[0].start).toBeCloseTo(200 / 3);
  await wrapper.setProps({ range: { startPercent: 0, endPercent: 100 } });
  expect(chart.dispatchAction).toHaveBeenCalledWith(
    { type: "dataZoom", start: 0, end: 100 }, { silent: true },
  );
  chart.handlers.get("datazoom")?.({ start: 32, end: 34 });
  expect(wrapper.emitted("rangeChange")?.at(-1)).toEqual([{ startPercent: 50, endPercent: 50 }]);
  // Zooming into just an empty category must also snap the graph to the selected bar.
  expect(chart.dispatchAction.mock.calls.at(-1)?.[0].start).toBeCloseTo(200 / 3);
  wrapper.unmount();
  expect(chart.handlers.size).toBe(0);
  expect(chart.dispose).toHaveBeenCalledOnce();
});

// Keep after the listener test above: it asserts a single init/dispose of the shared mock.
it("F12: breaks every pane across a missing trading day and a trailing gap", () => {
  const closeDay2 = "2026-11-02T15:00:00+08:00";
  const day3 = "2026-11-03T09:35:00+08:00";
  const openDay4 = "2026-11-04T09:35:00+08:00";
  const tail = "2026-11-04T09:40:00+08:00";
  const flat = { ...bar, indicators: { MACD_DIF: "0", MACD_DEA: "0", MACD_HIST: "0" } };
  const history: ChartSeriesView = {
    ...five, asOf: openDay4,
    items: [{ ...flat, time: closeDay2 }, { ...flat, time: openDay4 }],
    // Shape returned once the server checks the verified calendar and completed buckets.
    gaps: [{ time: tail, code: "MISSING_BAR" }, { time: day3, code: "MISSING_BAR" }],
  };
  const source = mapChartHistory(history);
  expect(source.slots.map((slot) => [slot.time, slot.gap, slot.index])).toEqual([
    [closeDay2, null, 0], [day3, "MISSING_BAR", 1], [openDay4, null, 1], [tail, "MISSING_BAR", 2],
  ]);
  expect(source.positions).toEqual([0, 2]);
  const option = buildHistoryOption(source, studies, null);
  expect(option.xAxis[0]?.data).toEqual([closeDay2, day3, openDay4, tail]);
  const find = (name: string) => option.series.find((s) => s.name === name);
  expect(find("DIF")).toMatchObject({ connectNulls: false, data: [0, null, 0, null] });
  expect(find("DEA")?.data).toEqual([0, null, 0, null]);
  expect(find("MACD 柱")?.data).toEqual([0, null, 0, null]);
  expect(find("成交量")?.data).toEqual([1700, null, 1700, null]);
  expect(find("K 线")?.data[3]).toEqual([null, null, null, null]);
  expect(option.dataZoom[0]).toMatchObject({ start: 0, end: 100 });
  expect(option.tooltip.formatter([{ dataIndex: 3 }])).toContain("缺失");
  expect(option.tooltip.formatter([{ dataIndex: 2 }])).toContain("13.50123");

  const wrapper = mount(PriceChart, { props: { history, stale: false, studies } });
  const rendered = chart.setOption.mock.calls.at(-1)?.[0];
  expect(rendered.xAxis[0].data).toEqual([closeDay2, day3, openDay4, tail]);
  expect(rendered.series.find((s: { name: string }) => s.name === "DIF").data)
    .toEqual([0, null, 0, null]);
  wrapper.unmount();
});
