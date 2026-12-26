import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { defineComponent, shallowRef } from "vue";
import { requestJson } from "../../src/api/transport";
import { apiFetchKey } from "../../src/api/context";
import { createChartApi, type ChartQuery } from "../../src/api/symbols";
import { useChartCapabilities, useChartHistory } from "../../src/composables/useChartHistory";

const query: ChartQuery = {
  symbol: "001234.SZ", interval: "DAILY",
  startAt: "2026-09-01T09:30:00+08:00", endAt: "2026-11-02T16:30:00+08:00",
};
const candle = {
  time: "2026-11-02T15:00:00+08:00", openYuan: "10.55", closeYuan: "10.22003",
  lowYuan: "9.89111", highYuan: "12.2", volumeShares: 3010, indicators: { MA20: "10.23", RSI14: null },
};
const data = {
  symbol: query.symbol, interval: "DAILY", asOf: query.endAt, basisId: "qfq-1",
  formulaVersion: "daily-ta-v2", seriesHash: "a".repeat(64), items: [candle], gaps: [],
};
const id = "615807c8-5584-4276-a274-a7d70a9f8320";
function start(fetcher: typeof fetch, enabled = false) {
  const current = shallowRef(query);
  const wrapper = mount(defineComponent({
    setup: () => useChartHistory(() => current.value, () => enabled),
    template: "<div></div>",
  }), { global: { provide: { [apiFetchKey]: fetcher } } });
  return { wrapper, current };
}

afterEach(() => vi.restoreAllMocks());

describe("enhanced history", () => {
  it("binds daily evidence and leaves decimals and share counts intact", async () => {
    const fetcher = vi.fn(async () => Response.json(data));
    const api = createChartApi(fetcher);
    const result = await api.read({ ...query, snapshotId: id }, new AbortController().signal);
    expect(result.items[0]).toEqual(candle);
    expect(Object.isFrozen(result.items[0])).toBe(true);
    expect(fetcher).toHaveBeenCalledWith(
      expect.stringContaining("snapshotId=" + id), expect.objectContaining({ method: "GET" }),
    );
    await expect(api.read({ ...query, interval: "ONE_MINUTE", snapshotId: id },
      new AbortController().signal)).rejects.toThrow();
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it.each([
    { symbol: "600000.SH" }, { formulaVersion: "ta-v1" },
    { items: [candle, candle] }, { items: [{ ...candle, time: "2026-12-01T15:00:00+08:00" }] },
    { items: [{ ...candle, closeYuan: 1022 }] }, { items: [{ ...candle, volumeShares: 1.4 }] },
    { items: [{ ...candle, indicators: { MA20: "NaN" } }] },
  ])("rejects mixed, unordered or invalid data %o", async (bad) => {
    const api = createChartApi(async () => Response.json({ ...data, ...bad }));
    await expect(api.read(query, new AbortController().signal)).rejects.toMatchObject({
      code: "INVALID_RESPONSE",
    });
  });

  it("accepts 10,000 candles without changing transport limits on other paths", async () => {
    const indicators = Object.fromEntries(["MA20", "MA50", "MA200", "BOLL_UPPER", "BOLL_LOWER",
      "BOLL_MIDDLE", "MACD_DIF", "MACD_DEA", "MACD_HIST", "RSI14", "ATR14"]
      .map(name => [name, "10.1111222233334444"]));
    const items = Array.from({ length: 10000 }, (_, index) => ({
      ...candle, indicators, time: new Date(Date.UTC(2026, 8, 1, 10, index * 5))
        .toISOString().replace("Z", "+08:00"),
    }));
    const api = createChartApi(async () => Response.json({
      ...data, items, interval: "FIVE_MINUTES", formulaVersion: "ta-v1", basisId: "RAW",
    }));
    const result = await api.read({ ...query, interval: "FIVE_MINUTES" }, new AbortController().signal);
    expect(result.items).toHaveLength(10000);
    await expect(requestJson(async () => Response.json({ items }), "/api/v1/symbols"))
      .rejects.toMatchObject({ code: "INVALID_RESPONSE" });
  });

  it("cancels obsolete reads and discards an ignored abort after stock change and unmount", async () => {
    const replies: ((response: Response) => void)[] = [];
    const signals: AbortSignal[] = [];
    const { current, wrapper } = start((_input, options) => {
      signals.push(options!.signal!);
      return new Promise(resolve => replies.push(resolve));
    });
    current.value = { ...query, symbol: "600000.SH" };
    await flushPromises();
    expect(signals[0]!.aborted).toBe(true);
    replies[1]!(Response.json({ ...data, symbol: current.value.symbol }));
    await flushPromises();
    replies[0]!(Response.json(data));
    await flushPromises();
    expect(wrapper.vm.history?.symbol).toBe("600000.SH");
    current.value = { ...current.value, interval: "ONE_MINUTE" };
    await flushPromises();
    expect(wrapper.vm.history).toBeNull();
    wrapper.unmount();
    expect(signals[2]!.aborted).toBe(true);
  });

  it("defaults to the legacy chart when the capabilities read fails", async () => {
    const wrapper = mount(defineComponent({ setup: useChartCapabilities, template: "<div></div>" }), {
      global: { provide: { [apiFetchKey]: async () => Response.json({}, { status: 404 }) } },
    });
    await flushPromises();
    expect(wrapper.vm.ready).toBe(true);
    expect(wrapper.vm.enhancedEnabled || wrapper.vm.canPrepare).toBe(false);
    wrapper.unmount();
  });

  it("falls back to the legacy chart on a stalled capabilities request", async () => {
    vi.useFakeTimers();
    try {
      const wrapper = mount(defineComponent({ setup: useChartCapabilities, template: "<div></div>" }), {
        global: { provide: { [apiFetchKey]: () => new Promise(() => {}) } },
      });
      await vi.advanceTimersByTimeAsync(3_000);
      expect(wrapper.vm.ready).toBe(true);
      expect(wrapper.vm.enhancedEnabled).toBe(false);
      wrapper.unmount();
    } finally {
      vi.useRealTimers();
    }
  });

  it("does not prepare for disabled research, intraday charts or pinned snapshots", async () => {
    const fetcher = vi.fn<typeof fetch>(async () => Response.json(data));
    const { wrapper } = start(fetcher);
    await wrapper.vm.prepare();
    wrapper.unmount();
    const active = start(fetcher, true);
    for (const special of [{ snapshotId: id }, { interval: "FIVE_MINUTES" as const }]) {
      active.current.value = { ...query, ...special };
      await flushPromises();
      await active.wrapper.vm.prepare();
    }
    expect(fetcher.mock.calls.every(call => call[1]?.method === "GET")).toBe(true);
    active.wrapper.unmount();
  });

  it("uses one explicit preparation, reads its job, then reloads only local data", async () => {
    const fetcher = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") {
        expect(JSON.parse(String(init.body))).toEqual({ symbol: query.symbol, allowFetch: true });
        expect(new Headers(init.headers).get("Idempotency-Key")).toBeTruthy();
        return Response.json({ jobId: id, status: "QUEUED" }, { status: 202 });
      }
      if (String(input).endsWith("/jobs/" + id)) return Response.json({
        jobId: id, status: "SUCCEEDED", stage: "COMPLETE", errorCode: null, warnings: [], resultId: id,
      });
      return Response.json(data);
    });
    const { wrapper } = start(fetcher, true);
    await flushPromises();
    await Promise.all([wrapper.vm.prepare(), wrapper.vm.prepare()]);
    await flushPromises();
    expect(fetcher.mock.calls.map(call => call[1]?.method)).toEqual(["GET", "POST", "GET", "GET"]);
    expect(wrapper.vm.history?.seriesHash).toBe(data.seriesHash);
    wrapper.unmount();
  });
});
