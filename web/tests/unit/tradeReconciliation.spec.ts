import { flushPromises, mount } from "@vue/test-utils";
import { expect, it, vi } from "vitest";
import { createConditionPlanApi } from "../../src/api/conditionPlans";
import type { DailyInventoryResource, PlanVersionView, TradeReconciliationOption } from "../../src/api/generated";
import TradeReconciliationPanel from "../../src/components/plans/TradeReconciliationPanel.vue";

const version = { id: "version-1", status: "ACTIVE", symbol: "601021.SH", version: 1,
  contentHash: "d".repeat(64) } as PlanVersionView;
const executionDate = "2026-09-22";
const executedAt = executionDate + "T14:59:00+08:00";
const recordedAt = executionDate + "T15:01:00+08:00";
const before = { symbol: version.symbol, known: true, coreQty: 100, tacticalQty: 100, totalQty: 200,
  sellableCore: 100, sellableTactical: 0, revision: 2 };
const inventory: DailyInventoryResource = { snapshot: before, status: "CURRENT", symbol: version.symbol, evaluatedAt: recordedAt };
const registration: TradeReconciliationOption = { action: "REGISTER", causeId: "signal-1", causeRevision: 3,
  inventoryRevision: 2, quantity: 100, side: "BUY", executionDate, ruleId: "first", blocker: null,
  simulationId: null, priceFen: null };
const reversal: TradeReconciliationOption = { ...registration, action: "REVERSE", simulationId: "fill-1", priceFen: 3965 };
const endpoint = "/api/v1/trade-reconciliations";
function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}
function setup(entry: TradeReconciliationOption = registration, onPost?: (response: Response) => Response) {
  const posts: { key: string | null; body: unknown }[] = [];
  const fetcher = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
    if (url === endpoint + "/version-1" && init?.method === "GET") return json([entry]);
    if (url === "/api/v1/inventory-reviews/version-1" && init?.method === "GET")
      return json({ paused: false, revision: 0, inventoryRevision: 2, reason: null });
    if (url !== endpoint || init?.method !== "POST") throw new Error("Unexpected request");
    posts.push({ key: new Headers(init.headers).get("Idempotency-Key"), body: JSON.parse(String(init.body)) });
    const tacticalQty = (entry.action === "REGISTER") === (entry.side === "BUY") ? 200 : 0;
    const response = json({ action: entry.action, side: entry.side, quantity: 100, priceFen: 3965,
      simulationId: "fill-1", executedAt, recordedAt,
      inventory: { ...before, revision: 3, tacticalQty, totalQty: 100 + tacticalQty } });
    return onPost ? onPost(response) : response;
  });
  const wrapper = mount(TradeReconciliationPanel, { props: {
    version, request: createConditionPlanApi(fetcher).request, busy: false, inventory,
  } });
  async function open() {
    wrapper.get("details").element.open = true;
    await wrapper.get("details").trigger("toggle");
    await flushPromises();
  }
  async function confirm(reason: string) {
    await wrapper.get('input[maxlength="300"]').setValue(reason);
    await wrapper.get('[type="checkbox"]').setValue(true);
    await wrapper.get("form").trigger("submit");
    await flushPromises();
  }
  return { wrapper, open, confirm, fetcher, posts };
}

it("展开后才加载，14:59 整笔成交可在收盘后按上海时间补记，不可输入数量", async () => {
  const { wrapper, open, confirm, fetcher, posts } = setup();
  expect(fetcher).not.toHaveBeenCalled();
  await open();
  expect(wrapper.text()).toContain("买入 100 股");
  expect(wrapper.text()).toContain("200 股 → 300 股");
  expect(wrapper.find('input[type="number"]').exists()).toBe(false);
  await confirm("漏记");
  expect(posts).toHaveLength(0);
  await wrapper.get('input[inputmode="decimal"]').setValue("39.65");
  const time = wrapper.get('[type="datetime-local"]');
  for (const invalid of ["2026-09-21T14:59", "2026-09-22T12:00", "2026-09-22T15:00"]) {
    await time.setValue(invalid);
    expect(wrapper.get("form button").attributes("disabled")).toBeDefined();
  }
  await time.setValue(executionDate + "T14:59");
  await confirm("未及时同步");
  expect(posts).toHaveLength(1);
  expect(posts[0]!.body).toStrictEqual({ action: "REGISTER", planVersionId: version.id, causeId: "signal-1",
    expectedCauseRevision: 3, expectedInventoryRevision: 2, quantity: 100, actualPriceFen: 3965, executedAt, reason: "未及时同步" });
  expect(wrapper.emitted("refresh")).toHaveLength(1);
  expect(wrapper.text()).toContain("已补记 100 股");
  expect(wrapper.text()).toContain("15:01:00");
  expect(wrapper.find("form").exists()).toBe(false);
});

it.each(["BUY", "SELL"] as const)("整笔冲正 %s 要求核对原凭证和原因，前后仓位与动作匹配", async side => {
  const { wrapper, open, confirm, posts } = setup({ ...reversal, side });
  await open();
  expect(wrapper.text()).toContain("原成交编号 fill-1 · 原价 39.65 元");
  expect(wrapper.text()).toContain(side === "BUY" ? "200 股 → 100 股" : "200 股 → 300 股");
  expect(wrapper.find('[type="datetime-local"]').exists()).toBe(false);
  expect(wrapper.find('[inputmode="decimal"]').exists()).toBe(false);
  await confirm("   ");
  expect(posts).toHaveLength(0);
  await confirm("误点，未成交");
  expect(posts[0]!.body).toStrictEqual({ action: "REVERSE", planVersionId: version.id, causeId: "signal-1",
    expectedCauseRevision: 3, expectedInventoryRevision: 2, quantity: 100, simulationId: "fill-1", reason: "误点，未成交" });
  expect(wrapper.text()).toContain("已整笔冲正");
  expect(wrapper.find("form").exists()).toBe(false);
  expect(wrapper.emitted("refresh")).toHaveLength(1);
});

it("后续卖出或原凭证缺失时显示受影响的信号，禁止冲正", async () => {
  const { wrapper, open, posts } = setup({ ...reversal, simulationId: null, priceFen: null,
    blocker: "RECONCILIATION_DEPENDENCY_CHANGED" });
  await open();
  expect(wrapper.text()).toContain("原信号 signal-1");
  expect(wrapper.text()).toContain("无法安全重算");
  expect(wrapper.find("form").exists()).toBe(false);
  expect(posts).toHaveLength(0);
});

it("持仓版本变化或切换计划后不再允许操作旧记录", async () => {
  const { wrapper, open, posts } = setup();
  await open();
  await wrapper.setProps({ inventory: { ...inventory, snapshot: { ...before, revision: 4 } } });
  await flushPromises();
  expect(wrapper.text()).toContain("持仓版本已变化");
  expect(wrapper.find("form").exists()).toBe(false);
  await wrapper.setProps({ version: { ...version, id: "version-2", status: "DRAFT" } });
  expect(wrapper.text()).not.toContain("signal-1");
  expect(posts).toHaveLength(0);
});

it("冲正冲突时不显示成功或继续提交，要求刷新核对原信号", async () => {
  const { wrapper, open, confirm, posts } = setup(reversal, () => json({ error: { code: "CONFLICT",
    message: "Conflict", requestId: "f".repeat(32), details: [{ code: "RECONCILIATION_DEPENDENCY_CHANGED",
      message: "Conflict", location: ["body", "causeId"] }] } }, 409));
  await open();
  await confirm("误点");
  expect(wrapper.text()).toContain("信号 signal-1 未写入");
  expect(wrapper.text()).toContain("无法安全重算");
  expect(wrapper.find("form").exists()).toBe(false);
  expect(wrapper.emitted("refresh")).toHaveLength(1);
  expect(posts).toHaveLength(1);
});

it("回执丢失只允许用完全相同的命令和幂等键重试", async () => {
  let first = true;
  const { wrapper, open, confirm, posts } = setup(reversal, response => {
    if (first) { first = false; throw new Error("offline"); }
    return response;
  });
  await open();
  await confirm("误点");
  expect(wrapper.text()).toContain("无法确认");
  expect(wrapper.find("form").exists()).toBe(false);
  await wrapper.get("button").trigger("click");
  await flushPromises();
  expect(posts).toHaveLength(2);
  expect(posts[0]!.key).toBeTruthy();
  expect(posts[1]).toEqual(posts[0]);
  expect(wrapper.emitted("refresh")).toHaveLength(1);
});

it("其他成交的冲正回执不能当作本次成功", async () => {
  const { wrapper, open, confirm } = setup(reversal, () => json({ action: "REVERSE", side: "BUY",
    simulationId: "another-fill", priceFen: 3965, quantity: 100, executedAt, recordedAt,
    inventory: { ...before, revision: 3, totalQty: 100, tacticalQty: 0 } }));
  await open();
  await confirm("误点");
  expect(wrapper.text()).toContain("无法确认");
  expect(wrapper.text()).not.toContain("已整笔冲正");
  expect(wrapper.emitted("refresh")).toBeUndefined();
});

it("冲正按键连击时仅发送一次请求", async () => {
  const { wrapper, open, posts } = setup(reversal);
  await open();
  await wrapper.get('input[maxlength="300"]').setValue("误点");
  await wrapper.get('[type="checkbox"]').setValue(true);
  const form = wrapper.get("form");
  await Promise.all([form.trigger("submit"), form.trigger("submit")]);
  await flushPromises();
  expect(posts).toHaveLength(1);
  expect(wrapper.emitted("refresh")).toHaveLength(1);
});

it.each([{ quantity: 150 }, { executionDate: "2026-02-30" }, { simulationId: null }])("拒绝不完整的原交易响应 %o", async invalid => {
  const api = createConditionPlanApi(async () => json([{ ...reversal, ...invalid }]));
  await expect(api.request(endpoint + "/version-1")).rejects.toMatchObject({ code: "INVALID_RESPONSE" });
});

async function reviewPanel(mode: "normal" | "lost" | "stale" | "conflict" | "otherReason" | "otherRevision") {
  const writes: { key: string | null; body: unknown }[] = [];
  const state = { paused: false, revision: 0, inventoryRevision: mode === "stale" ? 8 : 2, reason: null };
  const fetcher = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
    if (url === endpoint + "/version-1") return json([]);
    if (url === "/api/v1/inventory-reviews/version-1") return json(state);
    if (url !== "/api/v1/inventory-reviews" || init?.method !== "POST") throw new Error("unexpected write");
    const body = JSON.parse(String(init.body));
    writes.push({ key: new Headers(init.headers).get("Idempotency-Key"), body });
    if (mode === "lost" && writes.length === 1) throw new Error("network");
    if (mode === "conflict") return json({ error: { code: "CONFLICT", message: "Conflict", requestId: "a".repeat(32) } }, 409);
    return json({ paused: body.paused, revision: mode === "otherRevision" ? 3 : body.expectedRevision + 1,
      inventoryRevision: 2, reason: mode === "otherReason" ? "无关请求" : body.reason });
  });
  const wrapper = mount(TradeReconciliationPanel, { props: {
    version, request: createConditionPlanApi(fetcher).request, busy: false, inventory,
  } });
  expect(fetcher).not.toHaveBeenCalled();
  wrapper.get("details").element.open = true;
  await wrapper.get("details").trigger("toggle");
  await flushPromises();
  return { wrapper, panel: wrapper.get(".inventory-review"), writes };
}

it("可因仓位不一致暂停普通买卖，只有明确核对后才能恢复，全程不写入股数", async () => {
  const { wrapper, panel, writes } = await reviewPanel("normal");
  expect(panel.text()).toContain("风险与观察提醒保留");
  await panel.get("textarea").setValue("  ");
  expect(panel.get("button").attributes("disabled")).toBeDefined();
  await panel.get("textarea").setValue("实际持仓与记录不同");
  await panel.get("button").trigger("click");
  await flushPromises();
  expect(writes[0]!.body).toStrictEqual({ planVersionId: version.id, expectedRevision: 0,
    expectedInventoryRevision: 2, paused: true, reason: "实际持仓与记录不同" });
  expect(panel.text()).toContain("普通买卖提醒与确认已暂停");
  expect(panel.text()).toContain("上次操作原因：实际持仓与记录不同");
  await panel.get("textarea").setValue("已与交易软件核对");
  expect(panel.get("button").attributes("disabled")).toBeDefined();
  await panel.get('input[type="checkbox"]').setValue(true);
  await panel.get("button").trigger("click");
  await flushPromises();
  expect(writes[1]!.body).toStrictEqual({ planVersionId: version.id, expectedRevision: 1,
    expectedInventoryRevision: 2, paused: false, reason: "已与交易软件核对" });
  expect(writes[0]!.key).not.toBe(writes[1]!.key);
  expect(wrapper.emitted("refresh")).toHaveLength(2);
});

it("暂停回执不确定时仅使用原命令与原键重试", async () => {
  const { panel, writes } = await reviewPanel("lost");
  await panel.get("textarea").setValue("需核对");
  await panel.get("button").trigger("click");
  await flushPromises();
  expect(panel.text()).toContain("使用原请求重试暂停");
  expect(panel.find("textarea").exists()).toBe(false);
  await panel.get("button").trigger("click");
  await flushPromises();
  expect(writes).toHaveLength(2);
  expect(writes[0]!.key).toBeTruthy();
  expect(writes[0]).toStrictEqual(writes[1]);
  expect(panel.text()).toContain("普通买卖提醒与确认已暂停");
});

it("持仓版本不一致时不可提交暂停或恢复", async () => {
  const { panel, writes } = await reviewPanel("stale");
  expect(panel.text()).toContain("持仓已变化");
  expect(panel.find("textarea").exists()).toBe(false);
  expect(writes).toHaveLength(0);
});

it.each(["otherReason", "otherRevision"] as const)("拒绝与本次暂停不符的回执 %s", async mode => {
  const { wrapper, panel } = await reviewPanel(mode);
  await panel.get("textarea").setValue("需核对");
  await panel.get("button").trigger("click");
  await flushPromises();
  expect(panel.text()).toContain("使用原请求重试暂停");
  expect(panel.text()).not.toContain("普通买卖提醒与确认已暂停");
  expect(wrapper.emitted("refresh")).toBeUndefined();
});

it("并发变更导致暂停冲突时要求重新读取，不显示成功", async () => {
  const { panel, writes } = await reviewPanel("conflict");
  await panel.get("textarea").setValue("需核对");
  await panel.get("button").trigger("click");
  await flushPromises();
  expect(writes).toHaveLength(1);
  expect(panel.text()).toContain("请刷新后再核对");
  expect(panel.text()).not.toContain("普通买卖提醒与确认已暂停");
  expect(panel.find("textarea").exists()).toBe(false);
});
