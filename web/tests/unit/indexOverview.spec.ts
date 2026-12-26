import { flushPromises, mount } from "@vue/test-utils";
import { defineComponent, shallowRef } from "vue";
import { describe, expect, it, vi } from "vitest";
import { useMarketIndexOverview } from "../../src/composables/useMarketIndexOverview";
import { overviewFixture } from "../fixtures/indexOverview";
import { isMarketIndexOverview } from "../../src/api/marketIndexOverview";
import MarketIndexDataStrip from "../../src/components/market-index/MarketIndexDataStrip.vue";
import MarketIndexSparkline from "../../src/components/market-index/MarketIndexSparkline.vue";
import { emptyDashboardMarketIndexTrends } from "../../src/composables/useDashboardMarketIndexTrends";
import { buildMarketIndexChartPoints } from "../../src/components/market-index/marketIndexChartOptions";

function storedClose() {
  const overview = overviewFixture();
  overview.observedAt = "2026-10-12T10:11:00+08:00";
  overview.marketSession = {
    phase: "OPEN", calendarStatus: "KNOWN", sessionDate: "2026-10-12",
    displayTradeDate: "2026-10-09", expectedBucketAt: "2026-10-12T10:10:00+08:00",
  };
  for (const item of overview.indexes) item.dataStatus = "CACHED";
  overview.marketTurnover = {
    currentAmount: "1200000000000", previousAmount: "1000000000000", changeAmount: "200000000000",
    estimatedFullDayAmount: "9900000000000", completedBucketAt: "2026-10-09T15:00:00+08:00",
    benchmarkCodes: ["000001.SH", "399107.SZ"], estimateMethod: "LINEAR_COMPLETED_FIVE_MINUTE_BUCKETS",
  };
  return overview;
}

function mountStrip(overview: ReturnType<typeof overviewFixture> | null) {
  return mount(MarketIndexDataStrip, { props: {
    overview, connectionStatus: "CONNECTED", indexes: [], trends: emptyDashboardMarketIndexTrends,
  } });
}

describe("atomic index overview", () => {
  it("labels the cached close by its actual date without a separate missing-data notice", async () => {
    const overview = storedClose();
    overview.indexes[1]!.dataStatus = "UNVERIFIED";
    expect(isMarketIndexOverview(overview)).toBe(true);
    const wrapper = mountStrip(overview);
    expect(wrapper.get("#market-index-strip-title").text()).toContain("2026-10-09");
    expect(wrapper.find(".index-strip__header [role='status']").exists()).toBe(false);
    expect(wrapper.text()).not.toMatch(/数据尚未到齐|显示上次已存/);
    expect(wrapper.text()).not.toMatch(/今日|当前|实时|预测|9\.90万亿/);
    expect(wrapper.get('[data-testid="market-index-health"]').text()).toContain("已缓存");
    expect(wrapper.get(".market-index-trend-card__primary-fact dt").text()).toBe("收盘");
    expect(wrapper.get('[role="img"]').attributes("aria-label")).toMatch(/2026-10-09.*收盘点位 3813.791.*已缓存/);
    const turnover = wrapper.get('[data-testid="market-turnover-card"]').text();
    expect(turnover).toContain("2026-10-09");
    expect(turnover).toContain("1.20万亿");
    await wrapper.findAll('[data-testid="market-index-selector"]')[1]!.trigger("click");
    expect(wrapper.get('[data-testid="market-index-health"]').text()).toContain("数据待核验");
    expect(wrapper.text()).not.toMatch(/实时|预测/);
    const current = overviewFixture();
    current.marketTurnover = overview.marketTurnover;
    await wrapper.setProps({ overview: current });
    expect(wrapper.text()).not.toContain("尚未到齐");
    expect(wrapper.text()).toContain("今日累计成交额");
    expect(wrapper.findComponent(MarketIndexSparkline).props("displayName")).toBe("深证成指");
    wrapper.unmount();
  });

  it.each(["PREOPEN", "CLOSED"] as const)("uses the normal previous close in %s without claiming a missing target", phase => {
    const overview = storedClose();
    overview.marketSession.phase = phase;
    overview.marketSession.expectedBucketAt = "2026-10-09T15:00:00+08:00";
    for (const item of overview.indexes) item.dataStatus = "CURRENT";
    const wrapper = mountStrip(overview);
    expect(wrapper.get("#market-index-strip-title").text()).toContain("2026-10-09");
    expect(wrapper.get('[data-testid="market-index-health"]').text()).toContain(phase === "PREOPEN" ? "未开市" : "已收市");
    expect(wrapper.text()).not.toMatch(/尚未到齐|今日|当前|实时|预测/);
    expect(wrapper.find('[data-health="LIVE"]').exists()).toBe(false);
    wrapper.unmount();
  });

  it("stops calling an old envelope today's data as soon as the server day changes", async () => {
    const first = overviewFixture();
    first.marketTurnover = storedClose().marketTurnover;
    const observedAt = shallowRef(first.observedAt);
    let resolve!: (response: typeof first) => void;
    const api = { getOverview: vi.fn().mockResolvedValueOnce(first)
      .mockImplementationOnce(() => new Promise(done => { resolve = done; })) };
    let result!: ReturnType<typeof useMarketIndexOverview>;
    const owner = mount(defineComponent({ setup() {
      result = useMarketIndexOverview({ api, connectionStatus: "CONNECTED", runtimeGeneration: null, sequence: 3, observedAt });
      return () => null;
    } }));
    await flushPromises();
    const wrapper = mountStrip(result.overview.value);
    expect(wrapper.text()).toContain("今日累计成交额");
    observedAt.value = "2026-10-12T10:10:00+08:00";
    await flushPromises();
    await wrapper.setProps({ overviewCached: result.cached.value });
    expect(wrapper.get("#market-index-strip-title").text()).toContain("2026-10-09");
    expect(wrapper.text()).not.toMatch(/今日|当前|实时|预测|尚未到齐/);
    resolve(storedClose());
    await flushPromises();
    expect(result.cached.value).toBe(false);
    await wrapper.setProps({ overview: result.overview.value, overviewCached: result.cached.value });
    expect(wrapper.get("#market-index-strip-title").text()).toContain("2026-10-09");
    expect(wrapper.get('[data-testid="market-index-health"]').text()).toContain("已缓存");
    expect(wrapper.text()).not.toMatch(/数据尚未到齐|显示上次已存/);
    wrapper.unmount();
    owner.unmount();
  });

  it("does not treat unknown dates, empty items, or another day's turnover as stored closing data", async () => {
    const overview = storedClose();
    overview.marketSession.calendarStatus = "UNKNOWN";
    overview.marketSession.phase = "UNKNOWN";
    overview.marketSession.expectedBucketAt = null;
    overview.marketTurnover!.completedBucketAt = "2026-10-12T10:10:00+08:00";
    for (const item of overview.indexes) item.dataStatus = "UNVERIFIED";
    const wrapper = mountStrip(overview);
    expect(wrapper.text()).toContain("交易日历待确认");
    expect(wrapper.text()).toContain("数据待核验");
    expect(wrapper.text()).toContain("暂无成交额数据");
    expect(wrapper.text()).not.toMatch(/尚未到齐|1\.20万亿|今日|预测/);
    const empty = storedClose();
    for (const item of empty.indexes) {
      item.data = null;
      item.dataStatus = "EMPTY";
    }
    empty.marketTurnover = null;
    await wrapper.setProps({ overview: empty });
    expect(wrapper.text()).toContain("暂无行情");
    expect(wrapper.text()).not.toMatch(/显示上次已存收盘|今日|当前|预测/);
    await wrapper.setProps({ overview: null });
    expect(wrapper.get("#market-index-strip-title").text()).toContain("日期待确认");
    expect(wrapper.text()).not.toMatch(/2026-10-09|今日|当前|实时|预测/);
    wrapper.unmount();
  });

  it("shows the SSE close and a coherent 48-bar endpoint after a later failed refresh", () => {
    const overview = overviewFixture();
    expect(isMarketIndexOverview(overview)).toBe(true);
    const wrapper = mount(MarketIndexDataStrip, { props: { overview, connectionStatus: "CONNECTED", indexes: [], trends: emptyDashboardMarketIndexTrends } });
    expect(wrapper.get('[data-testid="market-index-health"]').text()).toContain("已收市");
    expect(wrapper.text()).not.toContain("阻断");
    expect(wrapper.text()).toContain("3813.79");
    expect(wrapper.text()).toContain("最近更新失败，保留已取得行情");
    const chart = wrapper.findComponent(MarketIndexSparkline);
    expect(chart.props("displayName")).toBe("上证指数");
    expect(chart.props("bars")).toHaveLength(48);
    expect(chart.props("bars").at(-1)?.closePoints).toBe(overview.indexes[0]?.data?.closePoints);
    wrapper.unmount();
  });

  it("breaks missing intraday bars and preserves the normal lunch interval", () => {
    const bars = overviewFixture().indexes[0]!.data!.bars;
    const gap = buildMarketIndexChartPoints(bars.filter((_, i) => i !== 5));
    expect(gap.find(point => point.at.includes("T10:00:"))?.value).toBeNull();
    const complete = buildMarketIndexChartPoints(bars);
    expect(complete.filter(point => point.value === null)).toHaveLength(0);
  });

  it("rejects mixed quote and chart revisions", () => {
    const overview = overviewFixture();
    overview.indexes[0]!.data!.closePoints = "4000";
    expect(isMarketIndexOverview(overview)).toBe(false);
  });
  it("retains the whole envelope after refresh failure", async () => {
    const api = { getOverview: vi.fn().mockResolvedValueOnce(overviewFixture()).mockRejectedValueOnce(new Error("offline")) };
    let result!: ReturnType<typeof useMarketIndexOverview>;
    const wrapper = mount(defineComponent({ setup() {
      result = useMarketIndexOverview({ api, connectionStatus: "CONNECTED", runtimeGeneration: null, sequence: 1, observedAt: "2026-10-09T16:00:00+08:00" });
      return () => null;
    } }));
    await flushPromises();
    const saved = result.overview.value;
    result.refresh(); await flushPromises();
    expect(result.overview.value).toBe(saved);
    expect(result.cached.value).toBe(true);
    expect(result.error.value).toContain("保留");
    wrapper.unmount();
  });

  it.each(["generation", "sequence"])("retains coherent data when a response has an obsolete %s", async fence => {
    const generation = "00000000-0000-4000-8000-000000000001";
    const valid = overviewFixture();
    valid.runtimeGeneration = generation;
    const obsolete = structuredClone(valid);
    if (fence === "generation") obsolete.runtimeGeneration = "00000000-0000-4000-8000-000000000002";
    else obsolete.sequence = 2;
    const api = { getOverview: vi.fn().mockResolvedValueOnce(valid).mockResolvedValueOnce(obsolete) };
    let result!: ReturnType<typeof useMarketIndexOverview>;
    const wrapper = mount(defineComponent({ setup() {
      result = useMarketIndexOverview({ api, connectionStatus: "CONNECTED", runtimeGeneration: generation, sequence: 3, observedAt: valid.observedAt });
      return () => null;
    } }));
    await flushPromises();
    const saved = result.overview.value;
    expect(saved).not.toBeNull();
    result.refresh(); await flushPromises();
    expect(result.overview.value).toBe(saved);
    expect(result.cached.value).toBe(true);
    wrapper.unmount();
  });

  it("uses one overview for a heartbeat and a dashboard observation covered by the same read", async () => {
    const observedAt = shallowRef("2026-10-09T15:59:59+08:00");
    const current = overviewFixture();
    current.observedAt = "2026-10-09T16:00:00.000010+08:00";
    let finish!: (value: typeof current) => void;
    const api = { getOverview: vi.fn().mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }))
      .mockResolvedValue(current) };
    let result!: ReturnType<typeof useMarketIndexOverview>;
    const owner = mount(defineComponent({ setup() {
      result = useMarketIndexOverview({ api, connectionStatus: "CONNECTED", runtimeGeneration: null, sequence: 3, observedAt });
      return () => null;
    } }));
    observedAt.value = "2026-10-09T16:00:00+08:00";
    await flushPromises();
    finish(current);
    await flushPromises();
    expect(result.overview.value?.observedAt).toBe(current.observedAt);
    expect(api.getOverview).toHaveBeenCalledTimes(1);
    observedAt.value = current.observedAt;
    await flushPromises();
    expect(api.getOverview).toHaveBeenCalledTimes(1);
    observedAt.value = "2026-10-09T16:00:00.000011+08:00";
    await flushPromises();
    expect(api.getOverview).toHaveBeenCalledTimes(2);
    owner.unmount();
  });

  it("rechecks a later heartbeat after a slow read and retries failed reads even within a covered interval", async () => {
    const observedAt = shallowRef("2026-10-09T15:59:58+08:00");
    const current = overviewFixture();
    let finish!: (value: typeof current) => void;
    const api = { getOverview: vi.fn().mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }))
      .mockResolvedValueOnce(current).mockRejectedValueOnce(new Error("offline")).mockResolvedValue(current) };
    let result!: ReturnType<typeof useMarketIndexOverview>;
    const owner = mount(defineComponent({ setup() {
      result = useMarketIndexOverview({ api, connectionStatus: "CONNECTED", runtimeGeneration: null, sequence: 3, observedAt });
      return () => null;
    } }));
    observedAt.value = "2026-10-09T15:59:59+08:00";
    await flushPromises();
    finish({ ...current, observedAt: "2026-10-09T15:59:58+08:00" });
    await flushPromises();
    expect(api.getOverview).toHaveBeenCalledTimes(2);
    expect(result.overview.value?.observedAt).toBe(current.observedAt);
    result.refresh();
    await flushPromises();
    expect(result.cached.value).toBe(true);
    observedAt.value = current.observedAt;
    await flushPromises();
    expect(api.getOverview).toHaveBeenCalledTimes(4);
    expect(result.cached.value).toBe(false);
    owner.unmount();
  });

  it("keeps session, sequence, generation and reconnect refreshes independent of timestamp coverage", async () => {
    const observedAt = shallowRef("2026-10-09T14:59:59+08:00");
    const sequence = shallowRef(2), runtimeGeneration = shallowRef<string | null>(null);
    const connectionStatus = shallowRef<"CONNECTED" | "DISCONNECTED">("CONNECTED");
    const api = { getOverview: vi.fn(async () => ({
      ...overviewFixture(), sequence: sequence.value, runtimeGeneration: runtimeGeneration.value,
    })) };
    const owner = mount(defineComponent({ setup() {
      useMarketIndexOverview({ api, connectionStatus, runtimeGeneration, sequence, observedAt });
      return () => null;
    } }));
    await flushPromises();
    observedAt.value = "2026-10-09T15:00:00+08:00";
    await flushPromises();
    expect(api.getOverview).toHaveBeenCalledTimes(2);
    sequence.value = 3;
    await flushPromises();
    runtimeGeneration.value = "00000000-0000-4000-8000-000000000001";
    await flushPromises();
    expect(api.getOverview).toHaveBeenCalledTimes(4);
    connectionStatus.value = "DISCONNECTED";
    await flushPromises();
    connectionStatus.value = "CONNECTED";
    await flushPromises();
    expect(api.getOverview).toHaveBeenCalledTimes(5);
    owner.unmount();
  });

  it("coalesces invalidations and discards an old in-flight response", async () => {
    const sequence = shallowRef(1);
    let complete!: (value: ReturnType<typeof overviewFixture>) => void;
    const api = { getOverview: vi.fn().mockImplementationOnce(() => new Promise(resolve => { complete = resolve; })).mockResolvedValue(overviewFixture()) };
    let result!: ReturnType<typeof useMarketIndexOverview>;
    const wrapper = mount(defineComponent({ setup() {
      result = useMarketIndexOverview({ api, connectionStatus: "CONNECTED", runtimeGeneration: null, sequence, observedAt: "2026-10-09T16:00:00+08:00" });
      return () => null;
    } }));
    await flushPromises(); sequence.value = 2; await flushPromises(); sequence.value = 3; await flushPromises();
    expect(api.getOverview).toHaveBeenCalledTimes(1);
    complete(overviewFixture()); await flushPromises();
    expect(api.getOverview).toHaveBeenCalledTimes(2);
    expect(result.overview.value?.indexes[0]?.data?.closePoints).toBe("3813.791");
    wrapper.unmount();
  });
});
