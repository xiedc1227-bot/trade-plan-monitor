import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { computed, nextTick, shallowRef } from "vue";

import type { ChartQuery, ChartSeriesView } from "../../src/api/symbols";
import ChartPanel from "../../src/components/symbol/ChartPanel.vue";
import PriceChart from "../../src/components/symbol/PriceChart.vue";
import HistoryPanel from "../../src/runtime-status/HistoryPanel.vue";
import SymbolDetailRouteView from "../../src/views/SymbolDetailRouteView.vue";

const chart = vi.hoisted(() => {
  const handlers = new Map<string, (value: unknown) => void>();
  return {
    handlers,
    on: vi.fn((name, fn) => handlers.set(name, fn)),
    off: vi.fn((name) => handlers.delete(name)),
    dispose: vi.fn(), resize: vi.fn(), setOption: vi.fn(), dispatchAction: vi.fn(),
  };
});
vi.mock("echarts/core", () => ({ init: () => chart, use: vi.fn() }));

const observedAt = "2026-09-09T16:05:00.000000+08:00";
const props = { symbol: "001234.SZ", observedAt, canPrepare: false };
const bars = Array.from({ length: 151 }, (_, index) => ({
  time: new Date(Date.UTC(2026, 3, 12 + index)).toISOString().slice(0, 10) + "T15:00:00+08:00",
  openYuan: "12.3000", closeYuan: "12.4000", highYuan: "12.421", lowYuan: "12.100",
  volumeShares: 13456,
  indicators: {
    MA20: "12.33901", MA60: null, MA50: "12.243", MA200: null,
    MACD_DIF: "0.093", MACD_DEA: "0.11", MACD_HIST: "-0.034",
  },
}));
const series: ChartSeriesView = {
  symbol: props.symbol, interval: "DAILY", asOf: observedAt, basisId: "QFQ",
  formulaVersion: "daily-ta-v2", seriesHash: "a".repeat(64), gaps: [], items: bars,
};
const response = shallowRef<ChartSeriesView | null>(series);
const enhanced = shallowRef(true);
const prepare = vi.fn();
const reload = vi.fn();
const error = shallowRef<string | null>(null);
const loading = shallowRef(false);
let query: () => ChartQuery;
vi.mock("../../src/composables/useChartHistory", () => ({
  useChartCapabilities: () => ({
    ready: shallowRef(true), enhancedEnabled: enhanced, canPrepare: shallowRef(false),
  }),
  useChartHistory: (source: () => ChartQuery) => {
    query = source;
    return {
      history: computed(() => response.value ? {
        ...response.value, symbol: source().symbol, interval: source().interval,
      } : null),
      prepare, reload, error, loading, preparing: shallowRef(false),
    };
  },
}));

enableAutoUnmount(afterEach);
beforeEach(() => {
  vi.clearAllMocks();
  enhanced.value = true;
  error.value = null;
  loading.value = false;
  response.value = series;
});

function panel(options: Partial<InstanceType<typeof ChartPanel>["$props"]> = {}) {
  const view = mount(ChartPanel, { props: { ...props, ...options } });
  const button = (label: string) => view.findAll("button").find(
    entry => (entry.attributes("aria-label") ?? entry.text()) === label,
  )!;
  return { view, button };
}

describe("enhanced chart workspace", () => {
  it("preserves dates, the focused candle and exact values through indicator switches", async () => {
    const { view, button } = panel();
    const table = view.get("table");
    expect(table.text()).toContain("MA60");
    expect(view.text()).toContain("预热");
    expect(view.get("summary").text()).toContain("120 根");
    expect(view.findAll("tbody tr").length).toBeLessThanOrEqual(50);
    chart.handlers.get("datazoom")?.({ start: 10, end: 20 });
    chart.handlers.get("updateAxisPointer")?.({ axesInfo: [{ axisDim: "x", value: 19 }] });
    await nextTick();
    const current = () => view.get("tr[aria-current='true']");
    expect(current().get("time").attributes("datetime")).toBe(bars[19]!.time);
    expect(view.get("[data-testid='chart-readout'] time").attributes("datetime")).toBe(bars[19]!.time);
    expect(view.findAll("tbody tr")).toHaveLength(16);
    expect(current().findAll("td").map(cell => cell.text())).toEqual([
      "12.30", "12.421", "12.10", "12.40", "13,456", "12.33901", "—",
    ]);
    await button("MACD").trigger("click");
    expect(button("MACD").attributes("aria-pressed")).toBe("true");
    expect(current().text()).toContain("-0.034");
    expect(current().get("time").attributes("datetime")).toBe(bars[19]!.time);
    expect(view.getComponent(PriceChart).props("range")).toEqual({ startPercent: 10, endPercent: 20 });
    await button("均线").trigger("click");
    expect(table.text()).not.toContain("MA60");
    expect(view.text()).not.toContain("预热");
    expect(prepare).not.toHaveBeenCalled();
  });

  it("exposes keyboard buttons for panning, zooming and resetting synchronized views", async () => {
    const { view, button } = panel();
    await button("放大视窗").trigger("click");
    expect(view.get("summary").text()).toContain("60 根");
    expect(chart.dispatchAction).toHaveBeenLastCalledWith(
      expect.objectContaining({ type: "dataZoom", end: 100 }), { silent: true },
    );
    await button("向前查看").trigger("click");
    expect(view.get("[data-testid='chart-readout'] time").attributes("datetime")).toBe(bars[120]!.time);
    await button("缩小视窗").trigger("click");
    await button("重置视窗").trigger("click");
    expect(view.get("summary").text()).toContain("120 根");
    expect(view.get("[data-testid='chart-readout'] time").attributes("datetime")).toBe(bars.at(-1)!.time);
    expect(view.get("div[role='region']").attributes("tabindex")).toBe("0");
    await button("上一页").trigger("click");
    expect(view.text()).toContain("第 2 / 3 页");
    view.unmount();
    expect(chart.handlers.size).toBe(0);
    expect(chart.dispose).toHaveBeenCalledOnce();
  });

  it("clears the previous range on period or symbol changes and disables minute studies", async () => {
    const { view, button } = panel();
    expect(query().interval).toBe("DAILY");
    expect(query().startAt).toMatch(/^2024-/);
    await button("放大视窗").trigger("click");
    await button("5 分钟").trigger("click");
    expect(view.get("summary").text()).toContain("120 根");
    expect(view.get("table").text()).toContain("MA200");
    expect(query().interval).toBe("FIVE_MINUTES");
    await button("1 分钟").trigger("click");
    expect(query().startAt).toBe("2026-09-09T00:00:00.000000+08:00");
    expect(button("MACD").attributes("disabled")).toBeDefined();
    expect(button("均线").attributes("aria-pressed")).toBe("false");
    expect(button("成交量").attributes("disabled")).toBeUndefined();
    expect(view.get("table").text()).not.toContain("MA20");
    expect(view.text()).toContain("未计算技术指标");
    await button("放大视窗").trigger("click");
    await view.setProps({ symbol: "600000.SH" });
    expect(query()).toMatchObject({ symbol: "600000.SH", interval: "DAILY" });
    expect(view.get("summary").text()).toContain("120 根");
    const historyRange = { startAt: bars[4]!.time, endAt: bars[10]!.time };
    await view.setProps({ historyRange });
    expect(query()).toMatchObject(historyRange);
  });

  it("keeps an inspected time window during refresh and drops it on dirty evidence or failure", async () => {
    const { view } = panel();
    chart.handlers.get("datazoom")?.({ start: 10, end: 20 });
    await nextTick();
    const firstDate = () => view.get("tbody time").attributes("datetime");
    expect(firstDate()).toBe(bars[15]!.time);
    loading.value = true;
    response.value = null;
    await nextTick();
    expect(firstDate()).toBe(bars[15]!.time);
    expect(view.getComponent(PriceChart).props("stale")).toBe(true);
    response.value = { ...series, items: bars.slice(10) };
    loading.value = false;
    await nextTick();
    expect(firstDate()).toBe(bars[15]!.time);
    expect(view.findAll("tbody tr")).toHaveLength(16);

    response.value = { ...series, items: [], gaps: [{ code: "SERIES_REFRESH_PENDING", time: null }] };
    await nextTick();
    expect(view.find("table").exists()).toBe(false);
    expect(view.text()).toContain("等待重新核验");
    response.value = series;
    await nextTick();
    response.value = null;
    error.value = "读取失败";
    await nextTick();
    expect(view.findComponent(PriceChart).exists()).toBe(false);
  });

  it("uses the latest observation on demand, at market close and at midnight without heartbeat reloads", async () => {
    const { view, button } = panel({ observedAt: "2026-09-09T14:56:00+08:00" });
    await button("放大视窗").trigger("click");
    await view.setProps({ observedAt: "2026-09-09T14:58:00+08:00" });
    expect(reload).not.toHaveBeenCalled();
    await view.setProps({ observedAt });
    expect(reload).toHaveBeenCalledOnce();
    expect(query().endAt).toBe(observedAt);
    await view.setProps({ observedAt: "2026-09-09T17:30:00+08:00" });
    await button("重新读取").trigger("click");
    expect(query().endAt).toBe("2026-09-09T17:30:00+08:00");
    await view.setProps({ observedAt: "2026-09-10T00:05:00+08:00" });
    expect(reload).toHaveBeenCalledTimes(3);
    expect(view.get("summary").text()).toContain("60 根");
    const historyRange = { startAt: bars[4]!.time, endAt: bars[10]!.time };
    await view.setProps({ historyRange });
    await view.setProps({ observedAt: "2026-09-10T15:05:00+08:00" });
    expect(reload).toHaveBeenCalledTimes(3);
    expect(query().endAt).toBe(historyRange.endAt);
  });

  it("renders distinct stale, suspension and missing-bar notices", () => {
    response.value = {
      ...series,
      gaps: [
        { code: "SUSPENDED", time: "2026-04-10T15:00:00+08:00" },
        { code: "MISSING_BAR", time: "2026-04-11T15:00:00+08:00" },
        { code: "STALE", time: null },
      ],
    };
    const { view } = panel();
    expect(view.text()).toContain("2026-04-10 停牌");
    expect(view.text()).toContain("2026-04-11 行情断档");
    expect(view.text()).toContain("陈旧");
    expect(view.text()).not.toContain("准备日线资料");
  });

  it("prepares only on a second explicit action when allowed, with no authorization carried across symbols", async () => {
    response.value = { ...series, items: [], gaps: [{ time: null, code: "NO_VERIFIED_DAILY" }] };
    const { view, button } = panel();
    expect(view.text()).toContain("暂无已核验");
    expect(view.text()).not.toContain("准备日线资料");
    await view.setProps({ canPrepare: true });
    await button("准备日线资料").trigger("click");
    await button("取消").trigger("click");
    await button("准备日线资料").trigger("click");
    await view.setProps({ symbol: "600000.SH" });
    expect(view.text()).not.toContain("确认准备");
    expect(prepare).not.toHaveBeenCalled();
    await button("准备日线资料").trigger("click");
    expect(view.text()).toContain("600000.SH");
    await button("确认准备").trigger("click");
    expect(prepare).toHaveBeenCalledOnce();
    expect(view.text()).not.toContain("确认准备");
  });

  it("restricts a historical snapshot to its daily window and excludes current overlays", async () => {
    response.value = { ...series, gaps: [{ time: null, code: "STALE" }] };
    const { view, button } = panel({ canPrepare: true, snapshotId: "frozen" });
    expect(query().snapshotId).toBe("frozen");
    expect(button("5 分钟").attributes("disabled")).toBeDefined();
    expect(view.text()).not.toContain("准备日线资料");
    expect(view.getComponent(PriceChart).props("overlays")).toBeUndefined();
  });

  it("offers read-only retry without implicitly preparing after an error", async () => {
    response.value = null;
    error.value = "请调整结束时间。";
    const { view, button } = panel({ canPrepare: true });
    expect(view.get("[role='alert']").text()).toContain("请调整结束时间");
    await button("重新读取").trigger("click");
    expect(reload).toHaveBeenCalledOnce();
    expect(prepare).not.toHaveBeenCalled();
  });
});

describe("stock page integration", () => {
  it("allows local chart queries without a compatibility plan and keeps unmatched alerts off the candles", async () => {
    const getBars = vi.fn().mockRejectedValue(new Error("unavailable legacy bars"));
    const getEvents = vi.fn().mockResolvedValue({
      limit: 100, offset: 0, total: 1, startAt: observedAt, endAt: observedAt,
      items: [{
        eventId: "alert", eventType: "ALERT", symbol: props.symbol, sequence: 4, occurredAt: observedAt,
        messageText: "交易时段外提醒", resultHash: null, signalType: null,
      }],
    });
    const api = {
      getBars, getEvents, getSymbol: vi.fn().mockResolvedValue({
        availability: "UNAVAILABLE", observedAt, reason: "NO_ACTIVE_PLAN", sequence: 1, symbol: props.symbol,
      }),
    };
    const view = mount(SymbolDetailRouteView, { props: { api, symbol: props.symbol } });
    await flushPromises();
    await vi.dynamicImportSettled();
    expect(view.findComponent(ChartPanel).exists()).toBe(true);
    expect(view.text()).toContain("前复权");
    expect(view.text()).toContain("交易时段外提醒");
    expect(view.getComponent(PriceChart).props("overlays")?.alertMarkers).toHaveLength(1);
    expect(getBars).not.toHaveBeenCalled();
    expect(view.get("fieldset").attributes("disabled")).toBeUndefined();
    const startAt = "2026-09-03T11:00:00+08:00";
    await view.get("#symbol-history-start-at").setValue(startAt);
    await view.get("form").trigger("submit");
    await flushPromises();
    expect(query().startAt).toBe(startAt);
    expect(getEvents).toHaveBeenLastCalledWith(
      props.symbol, expect.objectContaining({ startAt }), expect.anything(),
    );
    expect(getBars).not.toHaveBeenCalled();
    enhanced.value = false;
    await nextTick();
    expect(view.findComponent(ChartPanel).exists()).toBe(false);
  });

  it("keeps the runtime history range and the original chart fallback", async () => {
    const view = mount(HistoryPanel, { props: { ...props, chartState: "WAITING", decision: null, enhanced: true } });
    await flushPromises();
    expect(view.text()).toContain("等待首次评估");
    expect(view.findComponent(ChartPanel).exists()).toBe(true);
    await view.get("input").setValue("2026-09-08T10:00:00+08:00");
    await view.get("form").trigger("submit");
    expect(query().startAt).toBe("2026-09-08T10:00:00+08:00");
    await view.setProps({ enhanced: false });
    expect(view.findComponent(ChartPanel).exists()).toBe(false);
    expect(view.get("select").element.value).toBe("FIVE_MINUTES");
    expect(view.get("summary").text()).toContain("图表数据表格替代");
  });
});
