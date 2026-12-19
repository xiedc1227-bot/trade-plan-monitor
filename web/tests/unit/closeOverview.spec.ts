import { mount } from "@vue/test-utils";
import { expect, it } from "vitest";
import type { CloseOverviewView } from "../../src/api/generated-runtime-status";
import CloseOverview from "../../src/runtime-status/CloseOverview.vue";
import { needsCloseRefresh } from "../../src/runtime-status/closeOverview";
import { isRuntimeDashboard } from "../../src/runtime-status/validators";
import { dailyCloseDashboard, observedAt } from "../fixtures/runtimeStatus";

function sample() {
  const dashboard = dailyCloseDashboard();
  const overview = dashboard.symbols[0]!.closeOverview as CloseOverviewView;
  return { dashboard, overview };
}

it("keeps missing or older history and an unavailable calendar explicit", async () => {
  const { overview } = sample();
  const wrapper = mount(CloseOverview, { props: { observedAt, overview: {
    ...overview, latestClose: null, nextJudgment: null,
  } } });
  expect(wrapper.text()).toContain("暂无已确认收盘价");
  expect(wrapper.text()).toContain("暂无可确认的安排");
  expect(wrapper.text()).not.toContain("0.00 元");
  await wrapper.setProps({ overview: { ...overview, lastSession: "2026-09-14" },
    observedAt: "2026-09-14T15:20:01+08:00" });
  expect(wrapper.text()).toContain("2026-09-14 的正式收盘行情尚未取得");
  expect(wrapper.text()).toContain("2026-09-11");
  expect(wrapper.text()).toContain("等待更新判断安排");
  wrapper.unmount();
});

it("rejects malformed quotes and impossible schedule dates without relaxing the contract", () => {
  const { dashboard, overview } = sample();
  const row = dashboard.symbols[0]!;
  expect(isRuntimeDashboard(dashboard)).toBe(true);
  for (const change of [
    { latestClose: { ...overview.latestClose, closeFen: -1 } },
    { latestClose: { ...overview.latestClose, receivedAt: "2026-09-11T14:59:59+08:00" } },
    { latestClose: { ...overview.latestClose, tradeDate: "2026-09-15" } },
    { lastSession: "2026-09-14" }, { lastSession: null },
    { nextJudgment: { ...overview.nextJudgment, attemptAt: "2026-09-11T15:20:00+08:00" } },
    { nextJudgment: { ...overview.nextJudgment, retryTimes: ["2026-09-14T15:10:00+08:00"] } },
    { priceLevelsFen: [1150, 1000] }, { currentActionable: true },
  ]) {
    row.closeOverview = { ...overview, ...change };
    expect(isRuntimeDashboard(dashboard)).toBe(false);
  }
  delete row.closeOverview;
  expect(isRuntimeDashboard(dashboard)).toBe(true);
});

it("uses server observations to refresh on a missing price, close, judgment or day change", () => {
  const { overview } = sample();
  expect(needsCloseRefresh(overview, observedAt, "2026-09-14T10:12:00+08:00")).toBe(false);
  const missing = { ...overview, latestClose: null };
  expect(needsCloseRefresh(missing, observedAt, "2026-09-14T10:10:44+08:00")).toBe(false);
  expect(needsCloseRefresh(missing, observedAt, "2026-09-14T10:10:45+08:00")).toBe(true);
  expect(needsCloseRefresh(overview, observedAt, overview.nextJudgment!.closeAt)).toBe(true);
  expect(needsCloseRefresh(overview, "2026-09-14T15:19:59+08:00", "2026-09-14T15:20:01+08:00")).toBe(true);
  expect(needsCloseRefresh(overview, observedAt, "2026-09-15T09:00:01+08:00")).toBe(true);
});
