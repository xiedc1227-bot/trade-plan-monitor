import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { createPinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { RuntimeHealthV2Response, RuntimeStatusView } from "../../src/api/generated-runtime-status";
import type { RuntimeApi } from "../../src/runtime-status/client";
import { runtimeContextKey } from "../../src/runtime-status/context";
import { useRuntimeMonitorStore } from "../../src/runtime-status/store";
import SystemView from "../../src/runtime-status/SystemView.vue";
import { isRuntimeDashboard, isRuntimeHealth } from "../../src/runtime-status/validators";
import { emptyDashboard, generation, runtimeHealth } from "../fixtures/runtimeStatus";

enableAutoUnmount(afterEach);
beforeEach(() => { vi.useFakeTimers(); });
afterEach(() => { vi.useRealTimers(); });

const later = "2026-09-14T10:10:25.000000+08:00";
const otherGeneration = "00000000-0000-4000-8000-000000000099";

function sample(at = runtimeHealth().observedAt, runtimeGeneration = generation): RuntimeHealthV2Response {
  const value = { ...runtimeHealth(), observedAt: at, runtimeGeneration };
  if (!isRuntimeHealth(value)) throw new Error("invalid health fixture");
  return value;
}

function deferredSample() {
  let resolve!: (response: RuntimeHealthV2Response) => void;
  const promise = new Promise<RuntimeHealthV2Response>(done => { resolve = done; });
  return { promise, resolve };
}

function setup(initial = true, first = Promise.resolve(sample())) {
  const pinia = createPinia();
  const store = useRuntimeMonitorStore(pinia);
  const getHealth = vi.fn<RuntimeApi["getHealth"]>().mockReturnValueOnce(first).mockResolvedValue(sample(later));
  function snapshot(runtimeGeneration = generation) {
    const dashboard = { ...emptyDashboard(), runtimeGeneration };
    if (!isRuntimeDashboard(dashboard)) throw new Error("invalid dashboard fixture");
    expect(store.applySnapshot(dashboard, 0, 1)).toBe(true);
  }
  function heartbeat(at: string, changes: Partial<RuntimeStatusView> = {}) {
    const { runtimeGeneration, sequence } = store.snapshot!;
    store.setTransport("LIVE");
    store.applyObservation({ monitorContractVersion: 2, type: "heartbeat", runtimeGeneration, sequence,
      observedAt: at, runtimeStatus: { ...store.runtimeStatus!, ...changes } });
  }
  if (initial) snapshot();
  store.setTransport(initial ? "LIVE" : "CONNECTING");
  const wrapper = mount(SystemView, { global: { plugins: [pinia],
    provide: { [runtimeContextKey as symbol]: { api: { getHealth }, store } } } });
  const resources = () => wrapper.get('[aria-label="资源状态"]').text();
  return { store, wrapper, getHealth, resources, snapshot, heartbeat };
}

describe("system resource observations", () => {
  it("shares the mount read with the first snapshot and heartbeat, and samples stable resources once a minute", async () => {
    const first = deferredSample();
    const { getHealth, snapshot, heartbeat, store, resources } = setup(false, first.promise);
    snapshot();
    store.setTransport("AWAITING_HEARTBEAT");
    await flushPromises();
    heartbeat(later);
    await flushPromises();
    expect(getHealth).toHaveBeenCalledTimes(1);
    expect(getHealth.mock.calls[0]![0]!.aborted).toBe(false);
    first.resolve(sample());
    await flushPromises();
    for (const seconds of ["35", "55"]) {
      await vi.advanceTimersByTimeAsync(20_000);
      heartbeat(`2026-09-14T10:10:${seconds}.000000+08:00`, { lastProgressAt: later });
      await flushPromises();
    }
    expect(getHealth).toHaveBeenCalledTimes(1);
    expect(resources()).toContain("资源核验时间：2026-09-14 10:10:15");
    await vi.advanceTimersByTimeAsync(20_000);
    expect(getHealth).toHaveBeenCalledTimes(2);
  });

  it("does not repeat a completed first read and refreshes on a real status change", async () => {
    const { getHealth, snapshot, heartbeat } = setup(false);
    await flushPromises();
    snapshot();
    await flushPromises();
    snapshot();
    heartbeat(later);
    await flushPromises();
    expect(getHealth).toHaveBeenCalledTimes(1);
    heartbeat(later, { mode: "DEGRADED", reasonCode: "PROVIDER_UNAVAILABLE" });
    await flushPromises();
    expect(getHealth).toHaveBeenCalledTimes(2);
  });

  it("keeps the last observation on failure, retries on the next heartbeat and never clears a dashboard error", async () => {
    const { store, getHealth, resources, heartbeat } = setup();
    await flushPromises();
    store.setError("监控快照暂不可用");
    getHealth.mockRejectedValueOnce(new Error("HTTP 503"));
    await vi.advanceTimersByTimeAsync(60_000);
    expect(resources()).toContain("系统资源暂不可用");
    expect(resources()).toContain("上次资源核验：2026-09-14 10:10:15");
    expect(resources()).toContain("仅供历史核对");
    expect(resources()).toContain("READY · READY");
    heartbeat(later);
    await flushPromises();
    expect(getHealth).toHaveBeenCalledTimes(3);
    expect(resources()).toContain("2026-09-14 10:10:25");
    expect(resources()).not.toContain("系统资源暂不可用");
    expect(store.error).toBe("监控快照暂不可用");
  });

  it("retains the prior resource sample while refreshing and ignores a late timeout result", async () => {
    const { getHealth, resources, heartbeat } = setup();
    await flushPromises();
    const delayed = deferredSample();
    getHealth.mockReturnValueOnce(delayed.promise);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(resources()).toContain("上次资源核验");
    expect(resources()).toContain("正在核验系统资源");
    await vi.advanceTimersByTimeAsync(20_000);
    expect(getHealth.mock.calls[1]![0]!.aborted).toBe(true);
    expect(resources()).toContain("系统资源读取超时");
    heartbeat(later);
    await flushPromises();
    delayed.resolve(sample("2026-09-14T10:10:26.000000+08:00"));
    await flushPromises();
    expect(resources()).toContain("资源核验时间：2026-09-14 10:10:25");
  });

  it("pauses on disconnect, samples once on reconnect and rejects mismatched and older responses", async () => {
    const { store, getHealth, snapshot, heartbeat, resources } = setup();
    await flushPromises();
    store.setTransport("RECONNECTING");
    await vi.advanceTimersByTimeAsync(60_000);
    expect(resources()).toContain("仅供历史核对");
    expect(getHealth).toHaveBeenCalledTimes(1);
    snapshot();
    store.setTransport("CONNECTING");
    await flushPromises();
    heartbeat(later);
    await flushPromises();
    expect(getHealth).toHaveBeenCalledTimes(2);
    for (const [index, invalid] of [sample(), sample(later, otherGeneration)].entries()) {
      getHealth.mockResolvedValueOnce(invalid);
      heartbeat(`2026-09-14T10:10:3${index}.000000+08:00`, { mode: "DEGRADED", reasonCode: "PROVIDER_UNAVAILABLE" });
      await flushPromises();
      expect(getHealth).toHaveBeenCalledTimes(3 + index);
      expect(resources()).toContain("上次资源核验：2026-09-14 10:10:25");
      expect(resources()).toContain("待核验");
    }
  });

  it("shows a separate health observation even when the initial dashboard fails", async () => {
    const pending = deferredSample();
    const { store, resources, getHealth } = setup(false, pending.promise);
    store.setError("监控快照暂不可用");
    store.setTransport("RECONNECTING");
    await flushPromises();
    pending.resolve(sample());
    await flushPromises();
    expect(resources()).toContain("上次资源核验：2026-09-14 10:10:15");
    expect(store.snapshot).toBeNull();
    expect(getHealth).toHaveBeenCalledTimes(1);
  });

  it("does not present an invented resource status or timestamp after a failed first check", async () => {
    const { resources, heartbeat, getHealth } = setup(true, Promise.reject(new Error("HTTP 503")));
    await flushPromises();
    expect(resources()).toContain("系统资源暂不可用");
    expect(resources()).not.toMatch(/READY|资源核验时间|上次资源核验/);
    heartbeat(later);
    await flushPromises();
    expect(getHealth).toHaveBeenCalledTimes(2);
    expect(resources()).toContain("资源核验时间：2026-09-14 10:10:25");
  });

  it("aborts a read from a replaced generation and stops all checks when a reload is required", async () => {
    const old = deferredSample();
    const { store, snapshot, resources, getHealth } = setup(true, old.promise);
    getHealth.mockResolvedValueOnce(sample(later, otherGeneration));
    snapshot(otherGeneration);
    await flushPromises();
    expect(getHealth.mock.calls[0]![0]!.aborted).toBe(true);
    old.resolve(sample());
    await flushPromises();
    expect(resources()).toContain("资源核验时间：2026-09-14 10:10:25");
    store.setTransport("RELOAD_REQUIRED");
    await vi.advanceTimersByTimeAsync(120_000);
    expect(resources()).toContain("仅供历史核对");
    expect(getHealth).toHaveBeenCalledTimes(2);
  });

  it("clears resources across generations and cancels pending work on unmount", async () => {
    const { getHealth, snapshot, resources, wrapper } = setup();
    await flushPromises();
    const pending = deferredSample();
    getHealth.mockReturnValueOnce(pending.promise);
    snapshot(otherGeneration);
    await flushPromises();
    expect(resources()).not.toContain("READY");
    expect(getHealth).toHaveBeenCalledTimes(2);
    wrapper.unmount();
    expect(getHealth.mock.calls[1]![0]!.aborted).toBe(true);
    pending.resolve(sample(later, otherGeneration));
    await vi.advanceTimersByTimeAsync(120_000);
    expect(getHealth).toHaveBeenCalledTimes(2);
  });
});
