import { flushPromises, mount } from "@vue/test-utils";
import { nextTick, ref, shallowReactive } from "vue";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { apiFetchKey } from "../../src/api/context";
import { ApiClientError, type ApiClientErrorCode } from "../../src/api/transport";
import ChartPanel from "../../src/components/symbol/ChartPanel.vue";
import EpisodeTimeline from "../../src/components/symbol/EpisodeTimeline.vue";
import { runtimeContextKey } from "../../src/runtime-status/context";
import SymbolView from "../../src/runtime-status/SymbolView.vue";
import { dailyCloseDashboard } from "../fixtures/runtimeStatus";

const enabled = ref(true);
vi.mock("../../src/composables/useChartHistory", async importOriginal => ({
  ...await importOriginal<typeof import("../../src/composables/useChartHistory")>(),
  useChartCapabilities: () => ({ enhancedEnabled: enabled, canPrepare: ref(true), ready: ref(true) }),
}));

type Dashboard = ReturnType<typeof dailyCloseDashboard>;
interface TestStore { snapshot: Dashboard | null; observedAt: string | null; transport: string; error: string | null }
const LOCAL = "600000.SH";
const MONITORED = String(dailyCloseDashboard().symbols[0]?.symbol);
const NOTICE = "该股票没有监控投影";
const ERROR = "当前投影暂不可用";
const LATER = "2026-09-14T15:01:00.000000+08:00";
let cleanup: (() => void) | null = null;
beforeEach(() => { enabled.value = true; });
afterEach(() => { cleanup?.(); cleanup = null; });

function failure(status = 404, code: ApiClientErrorCode = "NOT_FOUND") {
  return new ApiClientError({ code, status, message: "missing" });
}

function inactive(symbol: string) {
  const { monitorContractVersion, sequence, runtimeGeneration, observedAt, runtimeStatus } = dailyCloseDashboard();
  return { monitorContractVersion, sequence, runtimeGeneration, observedAt, runtimeStatus,
    symbol, reasonCode: "NO_ACTIVE_PLAN", availability: "UNAVAILABLE" };
}

async function setup(symbol = LOCAL, read: () => Promise<unknown> = () => Promise.reject(failure()), hasSnapshot = true) {
  const dashboard = dailyCloseDashboard();
  const store = shallowReactive<TestStore>({
    snapshot: hasSnapshot ? dashboard : null, observedAt: dashboard.observedAt, transport: "LIVE", error: null,
  });
  const getSymbol = vi.fn(read);
  const fetch = vi.fn(async () => new Response("{}", { status: 500 }));
  const wrapper = mount(SymbolView, {
    props: { symbol },
    global: {
      provide: { [apiFetchKey as symbol]: fetch, [runtimeContextKey as symbol]: { api: { getSymbol }, store } },
      stubs: { ChartPanel: true, PriceChart: true, EpisodeTimeline: true, PageIntro: true,
        PlanRow: true, StatusBoard: true, ReferenceMarketPanel: true, RouterLink: true },
    },
  });
  cleanup = () => wrapper.unmount();
  await flushPromises();
  return { wrapper, dashboard, store, getSymbol, fetch, chart: () => wrapper.findComponent(ChartPanel) };
}

test("a 404 before capabilities becomes a read-only local chart with a working range", async () => {
  enabled.value = false;
  const { wrapper, chart, fetch } = await setup();
  expect(wrapper.text()).toContain(ERROR);
  expect(chart().exists()).toBe(false);
  enabled.value = true;
  await flushPromises();
  expect(wrapper.text()).toContain(NOTICE);
  expect(wrapper.text()).not.toContain(ERROR);
  expect(chart().props("canPrepare")).toBe(false);
  expect(wrapper.findComponent(EpisodeTimeline).exists()).toBe(false);

  const range = { startAt: "2026-09-01T00:00:00.000000+08:00", endAt: "2026-09-02T00:00:00.000000+08:00" };
  const inputs = wrapper.findAll("input");
  await inputs[0]!.setValue(range.startAt);
  await inputs[1]!.setValue(range.endAt);
  await wrapper.get("form").trigger("submit");
  await flushPromises();
  expect(chart().props("historyRange")).toEqual(range);
  expect(fetch).not.toHaveBeenCalled();
});

test("the cutoff follows the store and falls back to the snapshot", async () => {
  const { chart, dashboard, store } = await setup();
  store.observedAt = LATER;
  await flushPromises();
  expect(chart().props("observedAt")).toBe(LATER);
  store.observedAt = null;
  await flushPromises();
  expect(chart().props("observedAt")).toBe(dashboard.observedAt);
});

test.each([
  ["Beijing", "430047.BJ"], ["malformed", "60000.SH"], ["monitored", MONITORED],
  ["disabled", LOCAL], ["no snapshot", LOCAL],
])("ineligible 404 keeps the error: %s", async (scenario, symbol) => {
  enabled.value = scenario !== "disabled";
  const { wrapper, chart, fetch } = await setup(symbol, undefined, scenario !== "no snapshot");
  expect(wrapper.text()).toContain(ERROR);
  expect(wrapper.text()).not.toContain(NOTICE);
  expect(chart().exists()).toBe(false);
  expect(fetch).not.toHaveBeenCalled();
});

test.each([
  ["403", failure(403, "FORBIDDEN")], ["503", failure(503)],
  ["404 with an invalid response", failure(404, "INVALID_RESPONSE")], ["unknown error", new Error("invalid")],
])("%s is not masked", async (_name, cause) => {
  const { wrapper, chart } = await setup(LOCAL, () => Promise.reject(cause));
  expect(wrapper.text()).toContain(ERROR);
  expect(chart().exists()).toBe(false);
});

test.each([
  ["403", LOCAL, failure(403, "FORBIDDEN")], ["503", LOCAL, failure(503)], ["ineligible 404", MONITORED, failure()],
])("a 200 followed by %s leaves no chart or prepare action", async (_name, symbol, cause) => {
  const { wrapper, chart, store, getSymbol } = await setup(symbol, () => Promise.resolve(inactive(symbol)));
  expect(chart().props("canPrepare")).toBe(true);
  getSymbol.mockImplementation(() => Promise.reject(cause));
  store.observedAt = LATER;
  await flushPromises();
  expect(wrapper.text()).toContain(ERROR);
  expect(chart().exists()).toBe(false);
});

test("heartbeat refresh retains the chart until another error", async () => {
  const { chart, store, getSymbol } = await setup();
  let reject!: (cause: unknown) => void;
  getSymbol.mockImplementation(() => new Promise((_resolve, fail) => { reject = fail; }));
  store.observedAt = LATER;
  await nextTick();
  expect(chart().props("observedAt")).toBe(LATER);
  reject(failure(503));
  await flushPromises();
  expect(chart().exists()).toBe(false);
  store.observedAt = "2026-09-14T15:02:00.000000+08:00";
  await nextTick();
  expect(chart().exists()).toBe(false);
});

test.each(["symbol", "generation", "monitored row"])("a changed %s drops the chart and ignores the late 404", async change => {
  const { wrapper, chart, dashboard, store, getSymbol } = await setup();
  const rejects: ((cause: unknown) => void)[] = [];
  getSymbol.mockImplementation(() => new Promise((_resolve, fail) => { rejects.push(fail); }));
  store.observedAt = LATER;
  await nextTick();
  expect(chart().exists()).toBe(true);
  if (change === "symbol") await wrapper.setProps({ symbol: "000001.SZ" });
  else if (change === "generation") store.snapshot = { ...dashboard, runtimeGeneration: "next-generation" };
  else store.snapshot = { ...dashboard, symbols: [{ ...dashboard.symbols[0], symbol: LOCAL }] };
  await nextTick();
  expect(chart().exists()).toBe(false);
  expect(rejects).toHaveLength(2);
  rejects[0]!(failure());
  await flushPromises();
  expect(chart().exists()).toBe(false);
  expect(wrapper.text()).not.toContain(NOTICE);
});

test("a 200 NO_ACTIVE_PLAN keeps the normal event workflow", async () => {
  const { wrapper, chart, fetch } = await setup(LOCAL, () => Promise.resolve(inactive(LOCAL)));
  expect(wrapper.text()).toContain("该股票当前没有活动计划。");
  expect(wrapper.text()).not.toContain(NOTICE);
  expect(chart().props("canPrepare")).toBe(true);
  expect(wrapper.findComponent(EpisodeTimeline).exists()).toBe(true);
  expect(fetch).toHaveBeenCalled();
});
