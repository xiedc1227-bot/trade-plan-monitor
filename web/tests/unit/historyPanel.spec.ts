import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import { apiFetchKey } from "../../src/api/context";
import CloseAuditPanel from "../../src/runtime-status/CloseAuditPanel.vue";

const row = { symbol: "001234.SZ", dueCount: 1, missing: ["2030-01-07"], incomplete: [], late: [], unknownCalendar: [] };
const response = (rows: unknown[]) => Response.json({ observedAt: "2030-01-10T18:30:00+08:00", rows });

describe("system close history", () => {
  it("refreshes across the cutoff, date and plan changes without polling each heartbeat", async () => {
    const api = vi.fn().mockImplementation(() => Promise.resolve(response([row])));
    const wrapper = mount(CloseAuditPanel, { global: { provide: { [apiFetchKey]: api } } });
    await flushPromises();
    const observe = async (time: string, count: number, binding = "first") => {
      await wrapper.setProps({ observedAt: time + "+08:00", binding });
      await flushPromises();
      expect(api).toHaveBeenCalledTimes(count);
    };
    await observe("2030-01-10T17:04:40", 1);
    await observe("2030-01-10T17:04:59", 1);
    await observe("2030-01-10T17:05:00", 2);
    await observe("2030-01-10T17:06:00", 2);
    await observe("2030-01-11T00:00:00", 3);
    await observe("2030-01-11T00:00:02", 4, "replaced");
    wrapper.unmount();
  });
  it("reads once, fails closed on refresh and drops stale evidence", async () => {
    const api = vi.fn().mockResolvedValueOnce(response([row])).mockRejectedValueOnce(new Error());
    const wrapper = mount(CloseAuditPanel, { global: { provide: { [apiFetchKey]: api } } });
    await flushPromises();
    expect(api).toHaveBeenCalledTimes(1);
    expect(api).toHaveBeenCalledWith("/api/v1/system/close-history", expect.objectContaining({ method: "GET" }));
    expect(wrapper.text()).toContain("2030-01-07");
    expect(wrapper.text()).toContain("请人工复核");
    await wrapper.get("button").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("待核验");
    expect(wrapper.text()).not.toContain("2030-01-07");
    wrapper.unmount();
  });
  it.each([[{ ...row, missing: ["2030-02-30"] }], [{ ...row, late: row.missing }], [{ ...row, dueCount: 0 }]])(
    "keeps inconsistent evidence unverified", async bad => {
      const api = vi.fn().mockResolvedValue(response([bad]));
      const wrapper = mount(CloseAuditPanel, { global: { provide: { [apiFetchKey]: api } } });
      await flushPromises();
      expect(wrapper.text()).toContain("待核验");
      expect(wrapper.text()).not.toContain("未发现缺漏");
      wrapper.unmount();
    },
  );
});
