import { describe, expect, it, vi } from "vitest";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { apiFetchKey } from "../../src/api/context";
import type { ExternalDeliveryView } from "../../src/api/generated";
import { createNotificationApi } from "../../src/api/notificationTargets";
import TargetSettings from "../../src/components/notifications/TargetSettings.vue";
import DeliveryHistory from "../../src/components/notifications/DeliveryHistory.vue";

const id = (n: number) => "00000000-0000-4000-8000-" + String(n).padStart(12, "0");
const primary = { channel: "FEISHU", alias: "desk", destinationId: "a".repeat(64), destinationRevision: 3 };
const backup = { channel: "EMAIL", alias: "night", destinationId: "b".repeat(64), destinationRevision: 1 };
const subscription = { ...primary, enabled: true, categories: ["TRADE"], symbols: ["600000.SH"] };
const target = { ...subscription, targetId: id(1), revision: 8, available: true };
const targets = { externalEnabled: true, destinations: [primary, backup], items: [target] };
const failed = { ...primary, deliveryId: id(3), eventId: id(4), targetId: id(1), targetRevision: 8, revision: 5,
  canRetry: true, retryBlockReason: null, status: "UNKNOWN", reasonCode: "TIMEOUT", attempts: [
    { status: "UNKNOWN", number: 1, startedAt: "2026-09-14T10:12:00+08:00", reasonCode: "TIMEOUT" },
  ] };
const success = { status: "SENT", reasonCode: "ACCEPTED" };
const confirmation = { confirmed: true, destinationId: primary.destinationId, destinationRevision: 3 };
const history = { externalEnabled: true, items: [failed] };
const base = "/api/v1/notification-";

function requests(...responses: unknown[]) {
  const records: Array<{ path: string; method: string; key: string | null; body: unknown }> = [];
  const fetcher: typeof fetch = async (input, init) => {
    records.push({ path: String(input), method: init?.method ?? "GET", key: new Headers(init?.headers).get("Idempotency-Key"),
      body: init?.body ? JSON.parse(String(init.body)) : null });
    const next = responses.shift();
    if (next instanceof Error) throw next;
    return next instanceof Response ? next : Response.json(next);
  };
  return { global: { provide: { [apiFetchKey]: fetcher } }, records };
}

async function click(view: VueWrapper, text: string) {
  const button = view.findAll("button").find(b => b.text() === text);
  expect(button?.exists(), text).toBe(true);
  await button!.trigger("click");
  await flushPromises();
}

async function open(...responses: unknown[]) {
  const { global, records } = requests(...responses);
  const view = mount(TargetSettings, { global });
  expect(records).toHaveLength(0);
  await click(view, "管理外发目标");
  return { view, records };
}

describe("notification target management", () => {
  it("uses preconfigured aliases, scopes, stock symbols and a separate enable switch", async () => {
    const command = { ...backup, enabled: true, categories: ["RISK"], symbols: ["600000.SH", "000001.SZ", "920001.BJ"] };
    const next = { ...target, ...command, targetId: id(2) };
    const { view, records } = await open(targets, next, { ...targets, items: [target, next] });
    await click(view, "新增目标");
    expect(view.get("button[type=submit]").attributes("disabled")).toBeDefined();
    await view.get("select").setValue("night");
    await view.get('input[value="RISK"]').setValue(true);
    await view.get("label > input[type=checkbox]:not([value])").setValue(true);
    await view.get("input[placeholder]").setValue("600000");
    expect(view.get("[role=alert]").text()).toContain("六位代码");
    await view.get("input[placeholder]").setValue("600000.sh，000001.SZ 920001.bj,600000.SH");
    await view.get("form").trigger("submit");
    await flushPromises();
    expect(records[1]).toMatchObject({ path: base + "targets", method: "POST", body: command });
    expect(records[1]?.key).toMatch(/^[\da-f-]{36}$/);
    expect(records.map(r => r.method)).toEqual(["GET", "POST", "GET"]);
    expect(view.findAll("li")).toHaveLength(2);
    expect(view.text()).not.toContain(primary.destinationId);
  });

  it("edits and disables a target with its current expected revision, without testing", async () => {
    const change = { ...subscription, symbols: [], categories: ["TRADE", "REMINDER"] };
    const updated = { ...target, ...change, revision: 9 };
    const stopped = { ...updated, revision: 10, enabled: false };
    const { view, records } = await open(targets, updated, { ...targets, items: [updated] },
      stopped, { ...targets, items: [stopped] });
    await click(view, "编辑");
    await view.get('input[value="REMINDER"]').setValue(true);
    await view.get("input[placeholder]").setValue("");
    await view.get("form").trigger("submit");
    await flushPromises();
    expect(view.text()).toContain("全部标的");
    await click(view, "停用");
    expect(records[1]).toMatchObject({ path: base + "targets/" + id(1), method: "PUT", body: { ...change, expectedRevision: 8 } });
    expect(records[3]).toMatchObject({ path: base + "targets/" + id(1), method: "PUT", body: { ...change, expectedRevision: 9, enabled: false } });
    expect(records[1]?.key).not.toBe(records[3]?.key);
    expect(records.map(r => r.method)).toEqual(["GET", "PUT", "GET", "PUT", "GET"]);
    expect(view.text()).toContain("已停用");
  });

  it("requires a new confirmation after cancel and binds just one eligible recipient", async () => {
    const { view, records } = await open(targets, success);
    await click(view, "发送测试");
    await click(view, "取消测试");
    expect(records).toHaveLength(1);
    await click(view, "发送测试");
    expect(view.text()).toContain("仅向 desk");
    await click(view, "确认发送一次");
    expect(records[1]).toMatchObject({ method: "POST", path: base + "targets/" + id(1) + "/test",
      body: { ...confirmation, expectedRevision: 8 } });
    expect(records).toHaveLength(2);
    expect(view.text()).toContain("已发送");
  });

  it.each([
    { ...targets, externalEnabled: false },
    { ...targets, items: [{ ...target, enabled: false }] },
    { ...targets, items: [{ ...target, available: false }] },
    { ...targets, destinations: [{ ...backup, alias: primary.alias, channel: primary.channel }] },
  ])("does not offer test delivery if disabled or rebound ($externalEnabled)", async page => {
    const { view, records } = await open(page);
    const test = view.findAll("button").find(b => b.text() === "发送测试")!;
    expect(test.element.disabled).toBe(true);
    await test.trigger("click");
    expect(records).toHaveLength(1);
    expect(view.text()).not.toContain("确认发送一次");
  });

  it.each([
    { ...targets, items: [{ ...target, alias: "someone@example.invalid" }] },
    { ...targets, destinations: [{ ...primary, webhook: "https://example.invalid/path" }] },
    { ...targets, destinations: [primary, primary] },
    { ...targets, items: [{ ...target, credentialRef: "private" }] },
    { ...targets, items: [{ ...target, channel: "__proto__" }] },
  ])("rejects unexpected destination fields, duplicates and unsafe aliases", async page => {
    const { view } = await open(page);
    expect(view.get("[role=alert]").text()).toContain("无法读取");
    expect(view.text()).not.toMatch(/example.invalid|private/);
  });

  it("clears consent on refresh and masks errors from a stale test", async () => {
    const rejected = Response.json({ error: { code: "CONFLICT", message: "sensitive", requestId: "a".repeat(32) } }, { status: 409 });
    const { view, records } = await open(targets, targets, rejected);
    await click(view, "发送测试");
    await click(view, "刷新目标");
    expect(view.text()).not.toContain("确认发送一次");
    await click(view, "发送测试");
    await click(view, "确认发送一次");
    expect(records).toHaveLength(3);
    expect(view.get("[role=alert]").text()).toContain("重新核对");
    expect(view.text()).not.toContain("sensitive");
  });

  it.each(["TELEGRAM", "DISCORD"])("keeps other recipients active after removing %s credentials", async channel => {
    const removed = { ...target, channel, available: false };
    const other = { ...target, ...backup, targetId: id(8) };
    const { view, records } = await open({ ...targets, destinations: [backup], items: [removed, other] }, success);
    expect(view.text()).toContain(channel === "TELEGRAM" ? "Telegram" : "Discord");
    expect(view.text()).toContain("收件配置不可用");
    const tests = view.findAll("button").filter(b => b.text() === "发送测试");
    expect(tests[0]?.element.disabled).toBe(true);
    await tests[1]!.trigger("click");
    await click(view, "确认发送一次");
    expect(records).toHaveLength(2);
    expect(records[1]?.path).toBe(base + "targets/" + other.targetId + "/test");
    expect(view.text()).toContain("night 测试已发送");
    expect(view.text()).toContain("收件端送达状态未验证");
  });

  it("shows a suppressed test receipt without retrying or attributing success", async () => {
    const { view, records } = await open(targets, { status: "SUPPRESSED", reasonCode: "DESTINATION_CHANGED" });
    await click(view, "发送测试");
    await click(view, "确认发送一次");
    expect(view.text()).toContain("已抑制 · 收件范围已变更");
    expect(view.text()).not.toContain("测试已发送");
    expect(records).toHaveLength(2);
  });
});

describe("delivery history", () => {
  const props = { eventId: failed.eventId, acknowledged: false };
  it("shows attempts, requires explicit duplicate-risk confirmation and binds the delivery revision", async () => {
    const { global, records } = requests(history, { ...failed, ...success, revision: 6, canRetry: false });
    const view = mount(DeliveryHistory, { global, props });
    await flushPromises();
    expect(records[0]?.path).toBe(base + "deliveries?eventId=" + id(4));
    expect(view.text()).toContain("结果未知");
    expect(view.text()).toContain("10:12:00");
    await click(view, "人工重试");
    expect(view.text()).toContain("可能重复送达");
    await click(view, "取消重试");
    expect(records).toHaveLength(1);
    await click(view, "人工重试");
    await click(view, "已核对，确认重试");
    expect(records[1]).toMatchObject({ path: base + "deliveries/" + id(3) + "/retry", method: "POST",
      body: { ...confirmation, expectedRevision: 5 } });
    expect(records[1]?.key).toBeTruthy();
    expect(view.text()).toContain("desk 重试结果 · 已发送");
    expect(view.text()).not.toContain("人工重试");
  });
  it("blocks retry when the event is acknowledged, the original target changes, or external delivery stops", async () => {
    const { global, records } = requests(history, history, { ...history, externalEnabled: false });
    const view = mount(DeliveryHistory, { global, props });
    await flushPromises();
    await click(view, "人工重试");
    await view.setProps({ acknowledged: true });
    await flushPromises();
    expect(view.text()).not.toContain("确认重试");
    await click(view, "人工重试");
    await view.setProps({ acknowledged: false });
    await flushPromises();
    expect(view.text()).toContain("外发已关闭");
    await click(view, "人工重试");
    expect(records.map(r => r.method)).toEqual(["GET", "GET", "GET"]);
  });
  it("rejects an unrelated event and mismatched retry response", async () => {
    const client = createNotificationApi(vi.fn(async () => Response.json(history)));
    const signal = new AbortController().signal;
    await expect(client.history(id(6), signal)).rejects.toMatchObject({ code: "INVALID_RESPONSE" });
    const { global, records } = requests(history, { ...failed, ...backup, ...success });
    const view = mount(DeliveryHistory, { global, props });
    await flushPromises();
    await click(view, "人工重试");
    await click(view, "已核对，确认重试");
    expect(records).toHaveLength(2);
    expect(view.get("[role=alert]").text()).toContain("避免重复发送");
    expect(view.text()).not.toContain("已发送");
  });
  it.each([
    ["EXPIRED", "提醒已过期"], ["ACKNOWLEDGED", "提醒已确认"], ["REVOKED", "提醒已撤销"],
    ["ADMISSION_DENIED", "未获得明确投递许可"], ["ADMISSION_UNAVAILABLE", "暂时无法核验投递条件"],
    ["GENERATION_UNAVAILABLE", "监控进程尚未就绪"], ["GENERATION_CHANGED", "监控进程已切换"],
    ["STOPPING", "服务正在停止"],
  ])("keeps the receipt but offers no retry once the event is %s", async (code, label) => {
    const blocked = { ...failed, canRetry: false, retryBlockReason: code };
    const { global, records } = requests({ ...history, items: [blocked] }, { ...history, items: [blocked] });
    const view = mount(DeliveryHistory, { global, props });
    await flushPromises();
    expect(view.text()).toContain("结果未知 · 等待回执超时");
    expect(view.text()).toContain("暂不可人工重试 · " + label);
    expect(view.findAll("button").some(b => b.text() === "人工重试")).toBe(false);
    await click(view, "刷新投递明细");
    expect(view.text()).toContain("暂不可人工重试 · " + label);
    expect(view.findAll("button").some(b => b.text() === "人工重试")).toBe(false);
    expect(records.map(r => r.method)).toEqual(["GET", "GET"]);
  });
  it("offers the retry again only after a refresh reports the native permission restored", async () => {
    const denied = { ...failed, canRetry: false, retryBlockReason: "ADMISSION_DENIED" };
    const { global, records } = requests({ ...history, items: [denied] }, history);
    const view = mount(DeliveryHistory, { global, props });
    await flushPromises();
    expect(view.text()).toContain("结果未知 · 等待回执超时");
    expect(view.text()).toContain("暂不可人工重试 · 未获得明确投递许可");
    expect(view.findAll("button").some(b => b.text() === "人工重试")).toBe(false);
    await click(view, "刷新投递明细");
    expect(view.text()).not.toContain("暂不可人工重试");
    await click(view, "人工重试");
    expect(view.findAll("button").some(b => b.text() === "已核对，确认重试")).toBe(true);
    expect(records.map(r => r.method)).toEqual(["GET", "GET"]);
  });
  it("rejects a delivery that claims to be both retryable and blocked, or omits the block reason", async () => {
    const signal = new AbortController().signal;
    const contradictory = { ...history, items: [{ ...failed, retryBlockReason: "EXPIRED" }] };
    const legacy = Object.fromEntries(Object.entries(failed).filter(([key]) => key !== "retryBlockReason"));
    for (const page of [contradictory, { ...history, items: [legacy] },
      { ...history, items: [{ ...failed, canRetry: false, retryBlockReason: "expired" }] }]) {
      const client = createNotificationApi(vi.fn(async () => Response.json(page)));
      await expect(client.history(failed.eventId, signal)).rejects.toMatchObject({ code: "INVALID_RESPONSE" });
    }
    const fetcher = vi.fn(async () => Response.json(failed));
    const stale = { ...failed, canRetry: true, retryBlockReason: "EXPIRED" } as unknown as ExternalDeliveryView;
    await expect(createNotificationApi(fetcher).retry(stale, signal))
      .rejects.toMatchObject({ code: "INVALID_RESPONSE" });
    expect(fetcher).not.toHaveBeenCalled();
  });
  it("discards late responses when the selected event changes", async () => {
    let release!: (response: Response) => void;
    const pending = new Promise<Response>(resolve => { release = resolve; });
    const fetcher: typeof fetch = async path => String(path).endsWith(id(4)) ? pending : Response.json({ externalEnabled: true, items: [] });
    const view = mount(DeliveryHistory, { global: { provide: { [apiFetchKey]: fetcher } }, props });
    await view.setProps({ eventId: id(9) });
    await flushPromises();
    release(Response.json(history));
    await flushPromises();
    expect(view.text()).toContain("暂无外发记录");
    expect(view.text()).not.toContain("desk");
  });
});
