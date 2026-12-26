import { flushPromises, mount } from "@vue/test-utils";
import { reactive } from "vue";
import { describe, expect, it, vi } from "vitest";
import { apiFetchKey } from "../../src/api/context";
import { runtimeContextKey } from "../../src/runtime-status/context";
import InterruptionReviewPanel from "../../src/runtime-status/InterruptionReviewPanel.vue";
import SystemView from "../../src/runtime-status/SystemView.vue";
import { emptyDashboard, observedAt, planVersionId, runtimeHealth, runtimeStatus } from "../fixtures/runtimeStatus";

const endpoint = "/api/v1/system/interruption-review";
const plan = { symbol: "001234.SZ", revision: 2, planVersionId };
const preview = {
  lastAliveAt: "2026-09-07T16:45:01.123456+08:00",
  fingerprint: "b".repeat(64), confirmed: false, plans: [plan],
};
const mountPanel = (api: typeof fetch, live = true) => mount(InterruptionReviewPanel, {
  props: { live }, global: { provide: { [apiFetchKey]: api } },
});

describe("review after a monitoring interruption", () => {
  it("requires a deliberate check and submits only the reviewed fingerprint once", async () => {
    let complete!: (response: Response) => void;
    const api = vi.fn().mockResolvedValueOnce(Response.json(preview))
      .mockReturnValueOnce(new Promise<Response>(resolve => { complete = resolve; }));
    const wrapper = mountPanel(api);
    await flushPromises();
    expect(api).toHaveBeenCalledWith(endpoint, expect.objectContaining({ method: "GET", cache: "no-store" }));
    expect(wrapper.text()).toContain("2026-09-07 16:45:01");
    for (const text of [plan.symbol, planVersionId, "真实持仓", "漏判日期", "过期", "不会自动启动监控或自动成交", "跨日"]) {
      expect(wrapper.text()).toContain(text);
    }
    expect(wrapper.text()).not.toContain(preview.fingerprint);
    const button = wrapper.get("button");
    expect(button.attributes("disabled")).toBeDefined();
    await button.trigger("click");
    expect(api).toHaveBeenCalledTimes(1);
    await wrapper.get("input").setValue(true);
    await Promise.all([button.trigger("click"), button.trigger("click")]);
    expect(button.attributes("disabled")).toBeDefined();
    expect(api).toHaveBeenCalledTimes(2);
    expect(api).toHaveBeenLastCalledWith(endpoint, expect.objectContaining({
      method: "POST", body: JSON.stringify({
        fingerprint: preview.fingerprint, confirmation: "CONFIRM_INTERRUPTION_REVIEW",
      }),
    }));
    complete(Response.json({ restartRequired: true }));
    await flushPromises();
    expect(wrapper.text()).toContain("监控仍暂停");
    expect(wrapper.text()).toContain("当天安全重启");
    expect(wrapper.find("button").exists()).toBe(false);
    wrapper.unmount();
  });

  it("discards the old snapshot and check after a conflict and requires a new deliberate review", async () => {
    const updated = { ...preview, fingerprint: "c".repeat(64), plans: [{ ...plan, revision: 3 }] };
    const api = vi.fn().mockResolvedValueOnce(Response.json(preview))
      .mockResolvedValueOnce(Response.json({}, { status: 409 })).mockResolvedValueOnce(Response.json(updated))
      .mockResolvedValueOnce(Response.json({ restartRequired: true }));
    const wrapper = mountPanel(api);
    await flushPromises();
    await wrapper.get("input").setValue(true);
    await wrapper.get("button").trigger("click");
    await flushPromises();
    expect(api.mock.calls.map(([, init]) => init.method)).toEqual(["GET", "POST", "GET"]);
    expect(wrapper.text()).toContain("修订 3");
    expect(wrapper.get('[role="alert"]').text()).toContain("重新读取");
    expect(wrapper.get("input").element.checked).toBe(false);
    expect(wrapper.get("button").attributes("disabled")).toBeDefined();
    await wrapper.get("input").setValue(true);
    await wrapper.get("button").trigger("click");
    await flushPromises();
    expect(api).toHaveBeenLastCalledWith(endpoint, expect.objectContaining({ body: expect.stringContaining(updated.fingerprint) }));
    wrapper.unmount();
  });

  it("checks the server after an ambiguous reply without replaying a committed confirmation", async () => {
    const api = vi.fn().mockResolvedValueOnce(Response.json(preview))
      .mockResolvedValueOnce(Response.json({ restartRequired: false }))
      .mockResolvedValueOnce(Response.json({ ...preview, confirmed: true }));
    const wrapper = mountPanel(api);
    await flushPromises();
    await wrapper.get("input").setValue(true);
    await wrapper.get("button").trigger("click");
    await flushPromises();
    expect(api.mock.calls.map(([, init]) => init.method)).toEqual(["GET", "POST", "GET"]);
    expect(wrapper.text()).toContain("已记录人工复核");
    expect(wrapper.find("input").exists()).toBe(false);
    wrapper.unmount();
  });

  it.each([
    { fingerprint: "A".repeat(64) }, { lastAliveAt: "2026-02-30T15:00:00+08:00" }, { confirmed: 1 },
    { plans: [] }, { plans: [plan, plan] }, { plans: [{ ...plan, revision: -1 }] },
    { plans: [{ ...plan, planVersionId: "" }] }, { plans: [{ ...plan, symbol: "bad" }] }, { unexpected: true },
  ])("never offers a confirmation for malformed preview %#", async (bad) => {
    const api = vi.fn().mockResolvedValueOnce(Response.json({ ...preview, ...bad }));
    const wrapper = mountPanel(api);
    await flushPromises();
    expect(wrapper.text()).toContain("待核验");
    expect(wrapper.find("input").exists()).toBe(false);
    expect(wrapper.text()).not.toContain("确认已复核");
    wrapper.unmount();
  });

  it("discards a pending submission on navigation without fetching into a stale panel", async () => {
    let reject!: (error: Error) => void;
    const api = vi.fn().mockResolvedValueOnce(Response.json(preview))
      .mockReturnValueOnce(new Promise<Response>((_, fail) => { reject = fail; }));
    const wrapper = mountPanel(api);
    await flushPromises();
    await wrapper.get("input").setValue(true);
    await wrapper.get("button").trigger("click");
    wrapper.unmount();
    expect(api.mock.calls[1]![1].signal.aborted).toBe(true);
    reject(new Error("cancelled"));
    await flushPromises();
    expect(api).toHaveBeenCalledTimes(2);
  });

  it("does not let a delayed acknowledgement overwrite a new review after a timeout", async () => {
    let complete!: (response: Response) => void;
    const updated = { ...preview, fingerprint: "c".repeat(64), plans: [{ ...plan, revision: 4 }] };
    const api = vi.fn().mockResolvedValueOnce(Response.json(preview))
      .mockReturnValueOnce(new Promise<Response>(resolve => { complete = resolve; }))
      .mockResolvedValueOnce(Response.json(updated));
    const wrapper = mountPanel(api);
    await flushPromises();
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    try {
      await wrapper.get("input").setValue(true);
      await wrapper.get("button").trigger("click");
      await vi.advanceTimersByTimeAsync(20_000);
      expect(api.mock.calls[1]![1].signal.aborted).toBe(true);
      expect(api.mock.calls.map(([, init]) => init.method)).toEqual(["GET", "POST", "GET"]);
      complete(Response.json({ restartRequired: true }));
      await flushPromises();
      expect(wrapper.text()).toContain("修订 4");
      expect(wrapper.text()).not.toContain("已记录人工复核");
      expect(wrapper.get("input").element.checked).toBe(false);
    } finally {
      wrapper.unmount();
      vi.useRealTimers();
    }
  });

  it("mounts only for this pause, preserves read-only guidance offline and rechecks on a new Shanghai date", async () => {
    const api = vi.fn(async () => Response.json(preview));
    const store = reactive({ transport: "LIVE", runtimeStatus: runtimeStatus(), snapshot: emptyDashboard(), observedAt });
    const wrapper = mount(SystemView, { global: {
      provide: { [apiFetchKey]: api, [runtimeContextKey]: { store, api: { getHealth: async () => runtimeHealth() } } },
      stubs: { CloseAuditPanel: true },
    } });
    await flushPromises();
    expect(api).not.toHaveBeenCalled();
    store.runtimeStatus = { ...runtimeStatus(), mode: "BLOCKED", reasonCode: "INTERRUPTION_REVIEW_REQUIRED" };
    await flushPromises();
    await wrapper.get("input").setValue(true);
    store.transport = "DISCONNECTED";
    await flushPromises();
    expect(wrapper.text()).toContain("真实持仓");
    expect(wrapper.get("button").attributes("disabled")).toBeDefined();
    store.transport = "LIVE";
    await flushPromises();
    expect(wrapper.get("input").element.checked).toBe(false);
    await wrapper.get("input").setValue(true);
    store.observedAt = "2026-09-14T23:59:59+08:00";
    await flushPromises();
    expect(api).toHaveBeenCalledTimes(1);
    store.observedAt = "2026-09-15T00:00:00+08:00";
    await flushPromises();
    expect(api).toHaveBeenCalledTimes(2);
    expect(wrapper.get("input").element.checked).toBe(false);
    await wrapper.get("input").setValue(true);
    store.snapshot.sequence += 1;
    await flushPromises();
    expect(api).toHaveBeenCalledTimes(3);
    expect(wrapper.get("input").element.checked).toBe(false);
    await wrapper.get("input").setValue(true);
    store.snapshot.runtimeGeneration = "00000000-0000-4000-8000-000000000007";
    await flushPromises();
    expect(api).toHaveBeenCalledTimes(4);
    expect(wrapper.get("input").element.checked).toBe(false);
    store.runtimeStatus = { ...runtimeStatus(), mode: "BLOCKED", reasonCode: "PERMISSION_DENIED" };
    await flushPromises();
    expect(wrapper.findComponent(InterruptionReviewPanel).exists()).toBe(false);
    wrapper.unmount();
  });
});
