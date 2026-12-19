import { flushPromises, mount } from "@vue/test-utils";
import { expect, it, vi } from "vitest";
import { apiFetchKey } from "../../src/api/context";
import type { PlanVersionSummary } from "../../src/api/generated";
import PlanVersionList from "../../src/components/plans/PlanVersionList.vue";
import PlanWorkbench from "../../src/components/plans/PlanWorkbench.vue";

const draft: PlanVersionSummary = {
  id: "00000000-0000-4000-8000-000000000001",
  planId: "sample-1",
  symbol: "003043.SZ",
  version: 1,
  revision: 0,
  status: "DRAFT",
  canActivate: false,
  planHash: "a".repeat(64),
  createdAt: "2026-12-14T00:03:04.123456+08:00",
};

async function loadVersions(items: PlanVersionSummary[]) {
  const fetcher = vi.fn<typeof fetch>(async input => {
    const { pathname } = new URL(String(input), "http://localhost");
    if (pathname.endsWith("/plan-editor-schema")) return Response.json({ candidateSchema: {}, operationSchemas: {} });
    if (pathname.endsWith("/ai-runtime")) return Response.json({
      providerId: draft.id, configured: true, enabled: true, displayName: "离线",
    });
    if (pathname.endsWith("/plan-versions")) return Response.json({ items, total: items.length, limit: 100, offset: 0 });
    const opened = items.find(item => pathname.endsWith("/plan-versions/" + item.id));
    if (opened) return Response.json({
      ...opened, planJson: '{"schema_version":1}', sourceText: "历史草稿",
      reviewIssues: [{ kind: "WARNING", material: true, path: "symbol" }],
    });
    if (pathname.endsWith("/plan-activation-states/" + draft.symbol)) return Response.json({
      active: false, changedAt: draft.createdAt, planVersionId: null, revision: 0, symbol: draft.symbol,
    });
    throw new Error("Unexpected request " + pathname);
  });
  const wrapper = mount(PlanWorkbench, { global: {
    provide: { [apiFetchKey as symbol]: fetcher },
    stubs: { PlanSourceExtraction: true, PlanReadiness: true, SourceCoverageReview: true },
  } });
  await flushPromises();
  expect(wrapper.find('[role="alert"]').exists()).toBe(false);
  const versionReads = () => fetcher.mock.calls.map(([url]) => new URL(String(url), "http://localhost").pathname)
    .filter(path => path.startsWith("/api/v1/plan-versions"));
  expect(versionReads()).toEqual(["/api/v1/plan-versions"]);
  return { wrapper, versionReads, list: wrapper.get('nav[aria-label="计划版本"]') };
}

it("keeps Shanghai creation time and distinguishes simultaneous v1 drafts without fetching details", async () => {
  const second = { ...draft, id: "00000000-0000-4000-8000-000000000002", planId: "sample-2" };
  const { wrapper, list, versionReads } = await loadVersions([draft, second]);
  const buttons = list.findAll("button");
  expect(buttons).toHaveLength(2);
  for (const button of buttons) {
    expect(button.text()).toContain("v1 · 003043.SZ · DRAFT · 待审核或不兼容");
    expect(button.text()).toContain("创建时间");
    expect(button.get("time").text()).toBe("2026-12-14 00:03:04");
    expect(button.get("time").attributes("datetime")).toBe(draft.createdAt);
    expect(button.text()).toContain("生效日期");
    expect(button.text()).toContain("未提供");
  }
  expect(buttons[0]!.text()).not.toBe(buttons[1]!.text());
  await buttons[1]!.trigger("click");
  await flushPromises();
  expect(versionReads().filter(path => path.startsWith("/api/v1/plan-versions/")))
    .toEqual(["/api/v1/plan-versions/" + second.id]);
  expect(list.get('[aria-current="page"]').text()).toBe(buttons[1]!.text());
  wrapper.unmount();
});

it("shows an empty list after loading without inventing a plan date", async () => {
  const { wrapper, list } = await loadVersions([]);
  expect(list.text()).toContain("暂无已保存的计划版本");
  expect(list.find("button").exists()).toBe(false);
  wrapper.unmount();
});

it("keeps actions disabled while loading, even when the short version identifiers collide", async () => {
  const other = { ...draft, id: "12345678-1234-4000-8000-000000000001", planId: "sample-2" };
  const wrapper = mount(PlanVersionList, { props: {
    versions: [draft, other], busy: true, currentId: null, loadError: false,
  } });
  const buttons = wrapper.findAll("button");
  expect(buttons[0]!.text()).not.toBe(buttons[1]!.text());
  for (const button of buttons) {
    expect(button.element.disabled).toBe(true);
    await button.trigger("click");
  }
  expect(wrapper.emitted("open")).toBeUndefined();
  await wrapper.setProps({ versions: [] });
  expect(wrapper.text()).not.toContain("暂无");
  await wrapper.setProps({ busy: false, loadError: true });
  expect(wrapper.text()).not.toContain("暂无");
  wrapper.unmount();
});

it("shows the configured period for each draft independently of the creation date", async () => {
  const items: PlanVersionSummary[] = [
    { mode: "FROM_TRADING_DAY", trading_day: "2026-12-11" } as const,
    { mode: "TRADING_DAY", trading_day: "2026-12-15" } as const,
    { mode: "DATE_RANGE", start_date: "2026-12-16", end_date: "2027-01-05" } as const,
    { mode: "MANUAL" } as const,
    null,
  ].map((activation, i) => ({ ...draft, id: draft.id.slice(0, -1) + i, version: i + 1, activation }));
  const { wrapper, list } = await loadVersions(items);
  const labels = list.findAll("button").map(button => button.text());
  expect(list.text()).not.toContain("#");
  expect(labels).toEqual([
    expect.stringContaining("自 2026-12-11 起持续有效"),
    expect.stringContaining("仅 2026-12-15 当日有效"),
    expect.stringContaining("2026-12-16 至 2027-01-05"),
    expect.stringContaining("人工启用或停用"),
    expect.stringContaining("未提供"),
  ]);
  expect(list.text()).toContain("草稿尚未启用");
  wrapper.unmount();
});
