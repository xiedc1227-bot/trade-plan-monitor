import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, provide, shallowRef } from "vue";
import { desktopAlertsKey, useDesktopAlerts } from "../../src/composables/useDesktopAlerts";
import AlertRail from "../../src/components/alerts/AlertRail.vue";

import type { AlertPage, AlertView, DailyAlertCenterView, DailySimulationCommand, PlanVersionView } from "../../src/api/generated";
import { createConditionPlanApi } from "../../src/api/conditionPlans";
import PlanSimulationPanel from "../../src/components/plans/PlanSimulationPanel.vue";
import { apiFetchKey } from "../../src/api/context";
import type { MonitorEventEnvelope } from "../../src/stores/monitor";
import AlertsView from "../../src/views/AlertsView.vue";
import type { AlertOperations } from "../../src/views/AlertsView.vue";

enableAutoUnmount(afterEach);

const firstId = "00000000-0000-4000-8000-000000000021";
const secondId = "00000000-0000-4000-8000-000000000022";
const thirdId = "00000000-0000-4000-8000-000000000023";
const marketTime = "2026-08-24T10:05:00+08:00";

describe("从提醒同步整笔成交", () => {
  afterEach(() => vi.unstubAllGlobals());

  function stubTradeChannel() {
    const channels = new Set<Channel>();
    class Channel {
      onmessage?: (event: MessageEvent) => void;
      constructor(readonly name: string) { channels.add(this); }
      close() { channels.delete(this); }
      postMessage(data: unknown) {
        for (const peer of channels) {
          if (peer !== this && peer.name === this.name)
            peer.onmessage?.(new MessageEvent("message", { origin: window.location.origin, data }));
        }
      }
    }
    vi.stubGlobal("BroadcastChannel", Channel);
    return (data: unknown, origin = window.location.origin) => {
      for (const peer of channels) peer.onmessage?.(new MessageEvent("message", { origin, data }));
    };
  }

  function setup(item: Partial<DailyAlertCenterView> = {}, signal: Record<string, unknown> = {}) {
    const trade: DailyAlertCenterView = {
      eventId: firstId, sequence: 1, symbol: "003043.SZ", name: "整笔同步测试", planId: "plan",
      planVersion: 1, planVersionId: "v1", reviewId: "review-1", activationRevision: 4, revision: 0,
      currentActionable: true, confirmedTradeDate: "2026-08-21", evaluatedAt: marketTime,
      createdAt: marketTime, tradingDate: "2026-08-24", executionDate: "2026-08-24",
      payloadSchemaVersion: "daily-simulation-alert-v1", nextStep: "CONFIRM_SIMULATED_TRADE",
      signalType: "BUY", severity: "ACTION", alertKind: null, causeId: "s1", quantity: 500,
      simulatedQty: 0, riskScope: null, evidence: [], messageText: "已满足条件",
      dedupKey: "b".repeat(64), planHash: "a".repeat(64), ...item,
    };
    const source = () => page([], { items: [{ ...trade }], total: 1 });
    const snapshot = {
      symbol: trade.symbol, planVersionId: "v1", reviewId: "review-1", activationRevision: 4,
      planHash: trade.planHash, inventory: { revision: 8 }, quote: { price_fen: 4000, symbol: trade.symbol,
        quote_at: marketTime, available_at: marketTime, tradable: true, special_state_verified: true, liquidity_available: true }, risks: [],
      riskAction: trade.signalType === "RISK_EXIT" ? { status: "RISK_EXIT", causeId: trade.causeId,
        causeRevision: 6, coreQty: 0, tacticalQty: 500 } : { status: "NONE" }, dataBlockers: [],
      signals: [{ signalId: "s1", ruleId: "r1", side: trade.signalType, revision: 6, state: "READY",
        planVersionId: "v1", reviewId: "review-1", simulatedQty: 0, plannedQty: 500,
        executionDate: trade.executionDate, executableQty: 500, blockers: [], ...signal }],
    };
    const stock = { symbol: trade.symbol, known: true, totalQty: trade.signalType === "BUY" ? 100 : 900, revision: 8 };
    const writes: { body: DailySimulationCommand; key: string | null }[] = [];
    let loseResponse = false;
    const request = vi.fn(async (url: string, init: RequestInit) => {
      if (url.endsWith("plan-editor-schema")) return Response.json({ candidateSchema: {}, operationSchemas: {} });
      if (url.includes("plan-runtime")) return Response.json({ symbol: trade.symbol, status: "CURRENT", snapshot });
      if (url.includes("position-inventory")) return Response.json({ symbol: trade.symbol, status: "CURRENT",
        evaluatedAt: marketTime, snapshot: stock });
      if (!url.endsWith("/simulated-trades")) throw new Error("Unexpected request " + url);
      const body = JSON.parse(String(init.body)) as DailySimulationCommand;
      writes.push({ body, key: new Headers(init.headers).get("Idempotency-Key") });
      if (trade.currentActionable) {
        trade.currentActionable = false;
        stock.totalQty += trade.signalType === "BUY" ? body.quantity : -body.quantity;
        stock.revision++;
      }
      if (loseResponse) { loseResponse = false; throw new Error("Lost response"); }
      const risk = trade.signalType === "RISK_EXIT";
      return Response.json({ simulationId: "trade-1", signalId: risk ? null : body.causeId, side: risk ? "SELL" : trade.signalType,
        priceFen: body.actualPriceFen ?? 4000, quantity: body.quantity, inventoryRevision: 9, inventory: stock });
    });
    const listAlerts = vi.fn(async () => source());
    const wrapper = mount(AlertsView, { props: { initialPage: source(), operations: operations({ listAlerts }) },
      global: { provide: { [apiFetchKey as symbol]: request } } });
    return { wrapper, request, listAlerts, writes, snapshot, lose: () => { loseResponse = true; } };
  }

  it.each(["BUY", "SELL"] as const)("核实 %s 对应的原因及持仓修订，只同步一次", async signalType => {
    const { wrapper, writes, listAlerts } = setup({ signalType });
    await flushPromises();
    const button = wrapper.get(".trade-confirmation button");
    expect(button.text()).toBe(signalType === "BUY" ? "已买入 500 股" : "已卖出 500 股");
    await wrapper.get(".trade-confirmation input").setValue("39.65");
    await Promise.all([button.trigger("click"), button.trigger("click")]);
    await flushPromises();
    expect(writes).toHaveLength(1);
    expect(writes[0]!.body).toStrictEqual({ planVersionId: "v1", causeId: "s1", expectedCauseRevision: 6,
      expectedInventoryRevision: 8, quantity: 500, actualPriceFen: 3965 });
    expect(listAlerts).toHaveBeenCalledOnce();
    expect(wrapper.text()).toContain(signalType === "BUY" ? "100 股 → 600 股" : "900 股 → 400 股");
    expect(wrapper.find(".trade-confirmation button").exists()).toBe(false);
    expect(wrapper.get("[data-daily-plan]").attributes("href")).toBe("/plans/v1#daily-operations");
  });

  it("提交前授权量变更时提示重新核对，不静默改量", async () => {
    const { wrapper, snapshot, writes } = setup();
    await flushPromises();
    snapshot.signals[0]!.executableQty = 300;
    await wrapper.get(".trade-confirmation button").trigger("click");
    await flushPromises();
    expect(writes).toHaveLength(0);
    expect(wrapper.text()).toContain("重新核对");
    expect(wrapper.find(".trade-confirmation button").exists()).toBe(false);
  });

  function openPlan(request: ReturnType<typeof setup>["request"]) {
    const api = createConditionPlanApi(request as unknown as typeof fetch);
    return mount(PlanSimulationPanel, { props: {
      version: { id: "v1", symbol: "003043.SZ", planJson: "{}" } as PlanVersionView,
      request: api.request,
    } });
  }

  it.each(["BUY", "SELL"] as const)("计划页登记 %s 后，其他提醒页自动移除过期按钮且不重复写入", async signalType => {
    stubTradeChannel();
    const { wrapper, request, writes, listAlerts } = setup({ signalType });
    const plan = openPlan(request);
    await flushPromises();
    expect(wrapper.find(".trade-confirmation button").exists()).toBe(true);
    await plan.get(".trade-confirmation button").trigger("click");
    await flushPromises();
    expect(listAlerts).toHaveBeenCalledOnce();
    expect(writes).toHaveLength(1);
    expect(wrapper.find(".trade-confirmation").exists()).toBe(false);
    expect(wrapper.text()).not.toContain("trade-1");
  });

  it("提醒页只在取得回执后通知计划页重新读取持仓和交易授权", async () => {
    stubTradeChannel();
    const { wrapper, request, writes, lose } = setup();
    const plan = openPlan(request);
    await flushPromises();
    lose();
    await wrapper.get(".trade-confirmation button").trigger("click");
    await flushPromises();
    expect(plan.find(".trade-confirmation").exists()).toBe(true);
    await wrapper.get("[data-retry-trade]").trigger("click");
    await flushPromises();
    expect(writes[1]).toEqual(writes[0]);
    expect(plan.find(".trade-confirmation").exists()).toBe(false);
    expect(plan.get(".daily-operations__inventory").text()).toContain("600股");
    expect(plan.text()).not.toContain("trade-1");
  });

  it("两张提醒页同时打开时，风险卖出后旧页自动撤销同一笔操作", async () => {
    stubTradeChannel();
    const { wrapper, request, writes, listAlerts } = setup({ signalType: "RISK_EXIT", nextStep: "REVIEW_RISK_EXIT",
      severity: "RISK", riskScope: { status: "RISK_EXIT", cause_revision: 6, core_qty: 0,
        tactical_qty: 500, unavailable_tactical_qty: 100 } });
    const other = mount(AlertsView, {
      props: { initialPage: wrapper.props("initialPage"), operations: operations({ listAlerts }) },
      global: { provide: { [apiFetchKey as symbol]: request } },
    });
    await flushPromises();
    expect(other.get(".trade-confirmation button").text()).toBe("已风险减仓 500 股");
    await wrapper.get(".trade-confirmation button").trigger("click");
    await flushPromises();
    expect(writes).toHaveLength(1);
    expect(listAlerts).toHaveBeenCalledTimes(2);
    expect(other.find(".trade-confirmation").exists()).toBe(false);
    expect(wrapper.find(".trade-confirmation").exists()).toBe(false);
  });

  it("忽略异源、异股或非法消息，收到同股通知后即使重读失败也不采用在途的旧复查结果", async () => {
    const receive = stubTradeChannel();
    const { wrapper, request, writes, listAlerts } = setup();
    await flushPromises();
    receive("003043.SZ", "https://invalid.example");
    receive("600000.SH");
    receive({ symbol: "003043.SZ" });
    expect(listAlerts).not.toHaveBeenCalled();
    let finish!: () => void;
    const original = request.getMockImplementation()!;
    request.mockImplementationOnce(async (...args) => {
      const result = await original(...args);
      await new Promise<void>(done => { finish = done; });
      return result;
    });
    await wrapper.get(".trade-confirmation button").trigger("click");
    await flushPromises();
    listAlerts.mockRejectedValueOnce(new Error("offline"));
    receive("003043.SZ");
    finish();
    await flushPromises();
    expect(listAlerts).toHaveBeenCalledOnce();
    expect(wrapper.find(".trade-confirmation").exists()).toBe(false);
    expect(writes).toHaveLength(0);
  });

  it("无广播时回到提醒页，自动核对计划页已完成的登记", async () => {
    vi.stubGlobal("BroadcastChannel", undefined);
    const { wrapper, request, writes } = setup();
    const plan = openPlan(request);
    await flushPromises();
    await plan.get(".trade-confirmation button").trigger("click");
    await flushPromises();
    window.dispatchEvent(new Event("focus"));
    await flushPromises();
    expect(writes).toHaveLength(1);
    expect(wrapper.find(".trade-confirmation").exists()).toBe(false);
  });

  it("计划页已完成登记时，即使没有广播提醒中心仍在提交前复查持仓版本，不再写入", async () => {
    vi.stubGlobal("BroadcastChannel", undefined);
    const { wrapper, request, writes } = setup();
    const plan = openPlan(request);
    await flushPromises();
    const alertButton = wrapper.get(".trade-confirmation button");
    await plan.get(".trade-confirmation button").trigger("click");
    await flushPromises();
    expect(plan.text()).toContain("100 股 → 600 股");
    await alertButton.trigger("click");
    await flushPromises();
    expect(writes).toHaveLength(1);
    expect(wrapper.text()).toContain("重新核对");
    expect(wrapper.find(".trade-confirmation").exists()).toBe(false);
  });

  it("风险退出核对本次可卖范围，不能登记不可卖的余量", async () => {
    const { wrapper, writes } = setup({ signalType: "RISK_EXIT", nextStep: "REVIEW_RISK_EXIT",
      severity: "RISK", riskScope: { status: "RISK_EXIT", cause_revision: 6, core_qty: 0,
        tactical_qty: 500, unavailable_tactical_qty: 100 } });
    await flushPromises();
    const action = wrapper.get(".trade-confirmation button");
    expect(action.text()).toBe("已风险减仓 500 股");
    await action.trigger("click");
    await flushPromises();
    expect(writes[0]?.body).toStrictEqual({ planVersionId: "v1", causeId: "s1", expectedCauseRevision: 6,
      expectedInventoryRevision: 8, quantity: 500 });
    expect(wrapper.text()).toContain("900 股 → 400 股");
  });

  it("仅确认提醒已查看时不发送同步请求", async () => {
    const { wrapper, writes } = setup();
    await flushPromises();
    await wrapper.get("[data-acknowledge]").trigger("click");
    await flushPromises();
    expect(writes).toHaveLength(0);
  });

  it("响应丢失后保留同键同体，收到原回执再刷新提醒", async () => {
    const { wrapper, lose, writes } = setup();
    await flushPromises();
    lose();
    await wrapper.get(".trade-confirmation button").trigger("click");
    await flushPromises();
    await wrapper.get("[data-retry-trade]").trigger("click");
    await flushPromises();
    expect(writes).toHaveLength(2);
    expect(writes[0]!.key).toBeTruthy();
    expect(writes[0]).toEqual(writes[1]);
    expect(wrapper.text()).toContain("trade-1");
    expect(wrapper.text()).toContain("100 股 → 600 股");
    expect(wrapper.find(".trade-confirmation button").exists()).toBe(false);
  });

  it.each([
    { currentActionable: false },
    { signalType: "REMINDER", alertKind: "RISK_ALERT", nextStep: "REVIEW_ALERT", quantity: null },
    { signalType: "REMINDER", alertKind: "EXCEPTION_REVIEW", nextStep: "REVIEW_ALERT", quantity: null },
    { signalType: "RISK_EXIT", nextStep: "REVIEW_RISK_EXIT", quantity: null },
  ] satisfies Partial<DailyAlertCenterView>[])("不向历史、仅提醒和待核验事件提供同步", async item => {
    const { wrapper, request } = setup(item);
    await flushPromises();
    expect(request).not.toHaveBeenCalled();
    expect(wrapper.find(".trade-confirmation").exists()).toBe(false);
  });

  it.each([{ state: "EXPIRED" }, { state: "SIMULATED" }, { revision: null }, { signalId: "another" },
    { planVersionId: "old" }, { executionExpiresAt: marketTime }])("拒绝失效或错配的信号 %o", async signal => {
    const { wrapper, writes } = setup({}, signal);
    await flushPromises();
    expect(wrapper.find(".trade-confirmation").exists()).toBe(false);
    expect(writes).toHaveLength(0);
  });
});

function alert(
  eventId: string,
  sequence: number,
  overrides: Partial<AlertView> = {},
): AlertView {
  return {
    acknowledgedAt: null,
    blockers: [
      {
        children: [],
        code: "MANUAL_EVENT_RISK_CLEAR",
        facts: [{ key: "risk_code", unit: "CODE", value: "待人工复核" }],
        kind: "CONDITION",
        missingInputs: ["MANUAL_EVENT_RISK"],
        outcome: "MISSING_INPUT",
      },
    ],
    bucket: "CORE",
    causeId: `episode-${sequence}`,
    createdAt: "2026-08-24T10:05:05+08:00",
    currentActionable: true,
    dataAgeSeconds: 5,
    dedupKey: sequence.toString(16).padStart(64, "0"),
    evaluatedAt: marketTime,
    eventId,
    marketDataAt: marketTime,
    matchedConditions: [
      {
        children: [],
        code: "PRICE_IN_ZONE",
        facts: [{ key: "current_price_fen", unit: "FEN", value: 6420 }],
        kind: "CONDITION",
        missingInputs: [],
        outcome: "SATISFIED",
      },
    ],
    messageText: "<img src=x onerror=alert(1)>服务端提醒",
    name: "华亚智能",
    nextStep: { code: "RECORD_CONFIRMED_FILL", requiredInputs: [] },
    planHash: "b".repeat(64),
    planId: "huaya-smart",
    planVersion: 1,
    positionPrefill: {
      action: "BUY",
      bucket: "CORE",
      quantity: 100,
      relatedAlertId: eventId,
      symbol: "003043.SZ",
      targetLotId: null,
    },
    priceFen: 6420,
    quantity: 100,
    relevantZone: {
      highFen: 6450,
      includeHigh: true,
      includeLow: true,
      lowFen: 6300,
      zone: "LOW_BUY",
    },
    revision: 0,
    riskLineFen: 6080,
    satisfiedConditions: [],
    sequence,
    severity: "ACTION",
    signalType: "BUY_CORE_READY",
    symbol: "003043.SZ",
    targetLotId: null,
    tradingDate: "2026-08-24",
    unmetConditions: [],
    zone: "LOW_BUY",
    ...overrides,
  };
}

function page(items: AlertView[], overrides: Partial<AlertPage> = {}): AlertPage {
  return {
    acknowledged: null,
    endAt: null,
    items,
    limit: 20,
    offset: 0,
    signalType: null,
    startAt: null,
    symbol: null,
    total: items.length,
    ...overrides,
  };
}

function operations(overrides: Partial<AlertOperations> = {}): AlertOperations {
  return {
    acknowledgeAlert: vi.fn(async ({ command }) =>
      alert(command.alertId, 21, {
        acknowledgedAt: "2026-08-24T10:06:00+08:00",
        revision: 1,
      }),
    ),
    listAlerts: vi.fn(async () => page([alert(firstId, 21)])),
    ...overrides,
  };
}

function streamEvent(
  type: "alert.created" | "alert.acknowledged",
  sequence: number,
  aggregateId: string,
): MonitorEventEnvelope {
  return {
    aggregateId,
    eventId:
      type === "alert.created"
        ? aggregateId
        : `00000000-0000-4000-8000-${sequence.toString().padStart(12, "0")}`,
    occurredAt: "2026-08-24T10:06:00+08:00",
    payload: {
      entityId: aggregateId,
      revision: type === "alert.created" ? 0 : 1,
      symbol: "003043.SZ",
    },
    schemaVersion: 1,
    sequence,
    type,
  };
}

describe("AlertsView", () => {
  it("v2 冷启动时首个快照重读被初始分页替代，仍能识别随后抵达的第一条新提醒", async () => {
    const history = alert(firstId, 21);
    let finish!: (value: AlertPage) => void;
    const listAlerts = vi.fn(async () => page([alert(secondId, 22), history]))
      .mockImplementationOnce(() => new Promise<AlertPage>(done => { finish = done; }));
    const wrapper = mount(AlertsView, {
      props: { initialPage: null, initialLoading: true, snapshotSequence: null, operations: operations({ listAlerts }) },
    });
    await wrapper.setProps({ snapshotSequence: 21 });
    await wrapper.setProps({ initialPage: page([history]), initialLoading: false });
    finish(page([history]));
    await flushPromises();
    expect(wrapper.text()).toContain("尚无新的实时提醒更新");
    await wrapper.setProps({ snapshotSequence: 22 });
    await flushPromises();
    expect(wrapper.findAll("[data-alert-id]")).toHaveLength(2);
    expect(wrapper.text()).toContain("已同步 1 条实时提醒更新");
  });

  it("v2 手动查询先读到的记录，在后续快照追上时不补计为新增", async () => {
    const listAlerts = vi.fn(async () => page([alert(firstId, 21)]));
    const wrapper = mount(AlertsView, {
      props: { initialPage: page([]), snapshotSequence: 20, operations: operations({ listAlerts }) },
    });
    await wrapper.get('form[aria-label="筛选提醒"]').trigger("submit");
    await flushPromises();
    expect(wrapper.findAll("[data-alert-id]")).toHaveLength(1);
    expect(wrapper.text()).toContain("尚无新的实时提醒更新");
    await wrapper.setProps({ snapshotSequence: 21 });
    await flushPromises();
    expect(listAlerts).toHaveBeenCalledTimes(2);
    expect(wrapper.text()).toContain("尚无新的实时提醒更新");
  });

  it("v2 仅在快照推进且相同查询返回新事件后计数，忽略历史、同一事件和仅确认更新", async () => {
    const live = alert(secondId, 22);
    const history = alert(firstId, 21);
    const listAlerts = vi.fn(async () => page([live, history]));
    const wrapper = mount(AlertsView, {
      props: { initialPage: page([]), snapshotSequence: 21, operations: operations({ listAlerts }) },
    });
    const status = () => wrapper.get(".alert-rail__status").text();
    expect(status()).toBe("尚无新的实时提醒更新");
    await wrapper.setProps({ snapshotSequence: 23 });
    await flushPromises();
    expect(status()).toBe("已同步 1 条实时提醒更新");
    listAlerts.mockResolvedValueOnce(page([{ ...live, revision: 1, acknowledgedAt: marketTime }, history]));
    await wrapper.setProps({ snapshotSequence: 24 });
    await flushPromises();
    expect(status()).toBe("已同步 1 条实时提醒更新");
    await wrapper.setProps({ snapshotSequence: 25 });
    await flushPromises();
    expect(status()).toBe("已同步 1 条实时提醒更新");
  });

  it("v2 加载失败不计数，重试成功按实际新增条数计数，迟到响应不能覆盖结果", async () => {
    let finish!: (value: AlertPage) => void;
    const listAlerts = vi.fn(async () => page([alert(firstId, 21), alert(secondId, 22)]))
      .mockImplementationOnce(() => new Promise<AlertPage>(done => { finish = done; }))
      .mockRejectedValueOnce(new Error("offline"));
    const wrapper = mount(AlertsView, {
      props: { initialPage: page([]), snapshotSequence: 20, operations: operations({ listAlerts }) },
    });
    await wrapper.setProps({ snapshotSequence: 21 });
    await wrapper.setProps({ snapshotSequence: 22 });
    await flushPromises();
    expect(wrapper.text()).toContain("尚无新的实时提醒更新");
    await wrapper.get("[data-retry-alerts]").trigger("click");
    await flushPromises();
    finish(page([alert(firstId, 21)]));
    await flushPromises();
    expect(wrapper.text()).toContain("已同步 2 条实时提醒更新");
    expect(wrapper.findAll("[data-alert-id]")).toHaveLength(2);
  });

  describe("可选桌面通知", () => {
    afterEach(() => vi.unstubAllGlobals());
    function setup(permission: NotificationPermission) {
      const requestPermission = vi.fn(async () => permission);
      const sent: { title: string; options: NotificationOptions; onclick?: () => void }[] = [];
      vi.stubGlobal("Notification", class {
        static requestPermission = requestPermission;
        static permission: NotificationPermission = "default";
        constructor(readonly title: string, readonly options: NotificationOptions) {
          sent.push(this);
        }
        close() {}
      });
      const sequence = shallowRef<number | null>(21);
      const events = [alert(firstId, 21)];
      const list = vi.fn(async ({ offset, limit }: { offset: number; limit: number }) =>
        page(events.slice(offset, offset + limit), { offset, limit, total: events.length }));
      const open = vi.fn();
      const wrapper = mount(defineComponent({
        setup() {
          const desktop = useDesktopAlerts({ sequence: () => sequence.value, list, open });
          provide(desktopAlertsKey, desktop);
          return () => h(AlertRail, { busy: false, liveUpdateCount: 0 });
        },
      }));
      return { wrapper, sent, requestPermission, list, sequence, events, open };
    }
    it("默认关闭，权限拒绝保留应用内提醒，重连不请求权限", async () => {
      const { wrapper, sent, requestPermission, sequence, list } = setup("denied");
      expect(requestPermission).not.toHaveBeenCalled();
      await wrapper.get("[data-desktop-alerts]").trigger("click");
      await flushPromises();
      sequence.value = 23;
      await flushPromises();
      expect(requestPermission).toHaveBeenCalledOnce();
      expect(wrapper.text()).toContain("应用内提醒");
      expect(sent).toHaveLength(0);
      expect(list).not.toHaveBeenCalled();
    });
    it("不重放历史，重连仅提示一次新事件，点击只打开提醒中心", async () => {
      const { wrapper, sent, sequence, events, open } = setup("granted");
      await wrapper.get("[data-desktop-alerts]").trigger("click");
      await flushPromises();
      expect(sent).toHaveLength(0);
      events.push(alert(secondId, 22));
      sequence.value = 22;
      await flushPromises();
      sequence.value = null;
      await flushPromises();
      sequence.value = 22;
      await flushPromises();
      sequence.value = 23;
      await flushPromises();
      expect(sent).toHaveLength(1);
      expect(JSON.stringify(sent)).not.toMatch(/003043|华亚智能|买入/);
      expect(open).not.toHaveBeenCalled();
      sent[0]!.onclick!();
      expect(open).toHaveBeenCalledOnce();
      await wrapper.get("[data-desktop-alerts]").trigger("click");
      events.push(alert(thirdId, 24));
      sequence.value = 24;
      await flushPromises();
      expect(sent).toHaveLength(1);
    });

    it("分页时不丢失快照位置之前的新提醒，也不提前提示后续事件", async () => {
      const { wrapper, sequence, events, sent, open } = setup("granted");
      await wrapper.get("[data-desktop-alerts]").trigger("click");
      await flushPromises();
      events.push(alert(secondId, 22));
      for (let index = 23; index <= 123; index++) {
        events.push(alert(String(index), index, { currentActionable: false }));
      }
      events.push(alert(thirdId, 124));
      sequence.value = 22;
      await flushPromises();
      expect(sent).toHaveLength(1);
      sent[0]!.onclick!();
      expect(open).toHaveBeenCalledWith(1);
      sequence.value = 124;
      await flushPromises();
      expect(sent).toHaveLength(2);
    });
  });

  it("links actionable buy and sell reminders to manual trade registration only", () => {
    const buy = alert(firstId, 21);
    const risk = alert(secondId, 22, {
      signalType: "RISK_BREACH",
      severity: "RISK",
      positionPrefill: null,
      quantity: null,
    });
    const sell = alert(thirdId, 23, { signalType: "RISK_EXIT_READY" });
    const wrapper = mount(AlertsView, {
      props: { initialPage: page([buy, risk, sell]), operations: operations() },
    });

    const links = wrapper.findAll('[data-trade-registration]');
    expect(links).toHaveLength(2);
    expect(links[0]?.attributes("href")).toBe("/stocks/003043.SZ#trade-registration");
    expect(links[1]?.attributes("href")).toBe("/stocks/003043.SZ#trade-registration");
    expect(links[0]?.text()).toContain("登记实际成交");
    expect(wrapper.text()).toContain("确认已查看（不代表成交）");
  });

  it("renders safe authoritative text, expandable evidence, event identity and chart-time links", async () => {
    const item = alert(firstId, 21, {
      satisfiedConditions: [
        {
          children: [],
          code: "AUTHORITATIVE_SATISFIED",
          facts: [],
          kind: "RULE",
          missingInputs: [],
          outcome: "SATISFIED",
        },
      ],
      unmetConditions: [
        {
          children: [],
          code: "AUTHORITATIVE_UNMET",
          facts: [],
          kind: "CONDITION",
          missingInputs: ["COMPLETE_5M_BAR"],
          outcome: "MISSING_INPUT",
        },
      ],
    });
    const wrapper = mount(AlertsView, {
      attachTo: document.body,
      props: {
        initialPage: page([item]),
        operations: operations(),
      },
    });

    expect(wrapper.text()).toContain("<img src=x onerror=alert(1)>服务端提醒");
    expect(wrapper.find("img").exists()).toBe(false);
    expect(wrapper.text()).toContain(firstId);
    expect(wrapper.text()).toContain("2026-08-24 10:05:05");
    expect(wrapper.get('a[aria-label="在图表中查看华亚智能提醒时间"]').attributes("href")).toBe(
      "/stocks/003043.SZ?at=2026-08-24T10%3A05%3A00%2B08%3A00",
    );

    await wrapper.get(`button[aria-controls="alert-evidence-${firstId}"]`).trigger("click");
    expect(wrapper.text()).toContain("PRICE_IN_ZONE");
    expect(wrapper.text()).toContain("MANUAL_EVENT_RISK_CLEAR");
    expect(wrapper.text()).toContain("risk_code=待人工复核 CODE");
    expect(wrapper.text()).toContain("AUTHORITATIVE_SATISFIED");
    expect(wrapper.text()).toContain("AUTHORITATIVE_UNMET");
    expect(wrapper.text()).toContain("缺失输入：COMPLETE_5M_BAR");
  });

  it("retains an expired alert as history without presenting it as current", () => {
    const wrapper = mount(AlertsView, {
      props: {
        initialPage: page([
          alert(firstId, 21, {
            currentActionable: false,
            positionPrefill: null,
          }),
        ]),
        operations: operations(),
      },
    });

    expect(wrapper.text()).toContain("历史提醒 · 当前不可操作");
    expect(wrapper.text()).toContain("服务端提醒");
  });

  it("issues pagination and symbol/type/time/acknowledgement filters as an authoritative query", async () => {
    const gateway = operations({
      listAlerts: vi.fn(async (query) => page([], { ...query, total: 42 })),
    });
    const wrapper = mount(AlertsView, {
      props: { initialPage: page([alert(firstId, 21)], { total: 42 }), operations: gateway },
    });

    await wrapper.get('input[name="alert-symbol"]').setValue("003043.SZ");
    await wrapper.get('select[name="alert-signal-type"]').setValue("RISK_BREACH");
    await wrapper.get('select[name="alert-acknowledged"]').setValue("false");
    await wrapper.get('input[name="alert-start-at"]').setValue("2026-08-24T09:30");
    await wrapper.get('input[name="alert-end-at"]').setValue("2026-08-24T15:00");
    await wrapper.get('button[type="submit"]').trigger("submit");
    await flushPromises();

    expect(gateway.listAlerts).toHaveBeenLastCalledWith({
      acknowledged: false,
      endAt: "2026-08-24T15:00:00+08:00",
      limit: 20,
      offset: 0,
      signalType: "RISK_BREACH",
      startAt: "2026-08-24T09:30:00+08:00",
      symbol: "003043.SZ",
    });

    await wrapper.get('button[aria-label="下一页提醒"]').trigger("click");
    await flushPromises();
    expect(gateway.listAlerts).toHaveBeenLastCalledWith(
      expect.objectContaining({ limit: 20, offset: 20 }),
    );
  });

  it("sends one idempotent acknowledgement and explicitly keeps acknowledgement separate from a fill", async () => {
    let resolveAcknowledgement!: (value: AlertView) => void;
    const acknowledgement = new Promise<AlertView>((resolve) => {
      resolveAcknowledgement = resolve;
    });
    const acknowledgedAlert = alert(firstId, 21, {
      acknowledgedAt: "2026-08-24T10:06:00+08:00",
      revision: 1,
    });
    const gateway = operations({
      acknowledgeAlert: vi.fn(() => acknowledgement),
      listAlerts: vi.fn(async () => page([acknowledgedAlert])),
    });
    const displayedPosition = { totalQuantity: 300 };
    const wrapper = mount(AlertsView, {
      attachTo: document.body,
      props: {
        createIdempotencyKey: () => "alert-ack-test",
        initialPage: page([alert(firstId, 21)]),
        operations: gateway,
      },
    });

    const button = wrapper.get(`button[data-acknowledge="${firstId}"]`);
    (button.element as HTMLElement).focus();
    await button.trigger("click");
    await button.trigger("click");
    expect(gateway.acknowledgeAlert).toHaveBeenCalledTimes(1);
    expect(gateway.acknowledgeAlert).toHaveBeenCalledWith({
      command: { alertId: firstId, expectedRevision: 0 },
      idempotencyKey: "alert-ack-test",
    });

    resolveAcknowledgement(acknowledgedAlert);
    await flushPromises();
    expect(wrapper.text()).toContain("已确认；确认提醒不代表成交，也不会修改持仓");
    expect(document.activeElement).toBe(
      wrapper.get(`button[data-acknowledge="${firstId}"]`).element,
    );
    expect(displayedPosition.totalQuantity).toBe(300);
  });

  it("refreshes once for unique live created/acknowledged invalidations and never duplicates snapshot rows", async () => {
    const first = alert(firstId, 21);
    const second = alert(secondId, 22);
    const acknowledged = alert(firstId, 21, {
      acknowledgedAt: "2026-08-24T10:07:00+08:00",
      revision: 1,
    });
    const listAlerts = vi
      .fn<AlertOperations["listAlerts"]>()
      .mockResolvedValueOnce(page([first, second]))
      .mockResolvedValueOnce(page([acknowledged, second]));
    const wrapper = mount(AlertsView, {
      props: { initialPage: page([first]), liveEvents: [], operations: operations({ listAlerts }) },
    });
    const created = streamEvent("alert.created", 22, secondId);

    await wrapper.setProps({ liveEvents: [created, created] });
    await flushPromises();
    expect(listAlerts).toHaveBeenCalledTimes(1);
    expect(wrapper.findAll(`[data-alert-id="${secondId}"]`)).toHaveLength(1);
    expect(wrapper.text()).toContain("已同步 1 条实时提醒更新");

    await wrapper.setProps({
      liveEvents: [created, created, streamEvent("alert.acknowledged", 23, firstId)],
    });
    await flushPromises();
    expect(listAlerts).toHaveBeenCalledTimes(2);
    expect(wrapper.findAll(`[data-alert-id="${firstId}"]`)).toHaveLength(1);
    expect(wrapper.text()).toContain("已确认；确认提醒不代表成交，也不会修改持仓");
  });

  it("rejects duplicate event IDs or sequences and keeps failures secret-safe", async () => {
    const rawError = new Error("authorization=secret-token storage payload");
    const gateway = operations({ listAlerts: vi.fn(async () => Promise.reject(rawError)) });
    const duplicate = alert(secondId, 21);
    const wrapper = mount(AlertsView, {
      props: {
        initialPage: page([alert(firstId, 21), duplicate]),
        operations: gateway,
      },
    });

    expect(wrapper.findAll("[data-alert-id]")).toHaveLength(0);
    expect(wrapper.get('[role="alert"]').text()).toBe("提醒数据无效，请重新加载。");
    expect(wrapper.get('[role="status"]').text()).toBe("");
    expect(wrapper.text()).not.toContain("secret-token");

    await wrapper.get('button[data-retry-alerts="true"]').trigger("click");
    await flushPromises();
    expect(wrapper.get('[role="alert"]').text()).toBe("提醒加载失败，请稍后重试。");
    expect(wrapper.text()).not.toContain("authorization");
  });

  it("refreshes authoritative state after a revision conflict without leaking the rejected error", async () => {
    const acknowledged = alert(firstId, 21, {
      acknowledgedAt: "2026-08-24T10:08:00+08:00",
      revision: 1,
    });
    const listAlerts = vi.fn(async () => page([acknowledged]));
    const gateway = operations({
      acknowledgeAlert: vi.fn(async () => {
        throw Object.assign(new Error("secret revision payload"), { status: 409 });
      }),
      listAlerts,
    });
    const wrapper = mount(AlertsView, {
      props: { initialPage: page([alert(firstId, 21)]), operations: gateway },
    });

    const acknowledgementButton = wrapper.get(`button[data-acknowledge="${firstId}"]`);
    (acknowledgementButton.element as HTMLElement).focus();
    await acknowledgementButton.trigger("click");
    await flushPromises();

    expect(gateway.acknowledgeAlert).toHaveBeenCalledTimes(1);
    expect(listAlerts).toHaveBeenCalledTimes(1);
    expect(wrapper.get('[role="alert"]').text()).toBe("提醒状态已更新，请核对最新状态。");
    expect(wrapper.text()).toContain("已确认；确认提醒不代表成交，也不会修改持仓");
    expect(wrapper.text()).not.toContain("secret revision payload");
  });

  it("requires paired time filters before issuing a query", async () => {
    const gateway = operations();
    const wrapper = mount(AlertsView, {
      props: { initialPage: page([alert(firstId, 21)]), operations: gateway },
    });

    await wrapper.get('input[name="alert-start-at"]').setValue("2026-08-24T09:30");
    await wrapper.get('button[type="submit"]').trigger("submit");

    expect(gateway.listAlerts).not.toHaveBeenCalled();
    expect(wrapper.get('[role="alert"]').text()).toBe("开始时间和结束时间必须同时填写。");
  });

  it("retries an uncommitted live invalidation after refresh failure before marking it synchronized", async () => {
    const second = alert(secondId, 22);
    const listAlerts = vi
      .fn<AlertOperations["listAlerts"]>()
      .mockRejectedValueOnce(new Error("secret transport response"))
      .mockResolvedValueOnce(page([alert(firstId, 21), second]));
    const created = streamEvent("alert.created", 22, secondId);
    const wrapper = mount(AlertsView, {
      props: {
        initialPage: page([alert(firstId, 21)]),
        liveEvents: [],
        operations: operations({ listAlerts }),
      },
    });

    await wrapper.setProps({ liveEvents: [created] });
    await flushPromises();
    expect(wrapper.text()).toContain("提醒加载失败，请稍后重试。");
    expect(wrapper.text()).toContain("尚无新的实时提醒更新");
    expect(wrapper.get('button[data-retry-alerts="true"]')).toBeDefined();

    await wrapper.get('button[data-retry-alerts="true"]').trigger("click");
    await flushPromises();
    expect(listAlerts).toHaveBeenCalledTimes(2);
    expect(wrapper.findAll(`[data-alert-id="${secondId}"]`)).toHaveLength(1);
    expect(wrapper.text()).toContain("已同步 1 条实时提醒更新");
  });

  it("removes an acknowledged row from an unacknowledged filter through an authoritative refresh", async () => {
    const unacknowledgedPage = page([alert(firstId, 21)], {
      acknowledged: false,
      total: 1,
    });
    const acknowledgedReceipt = alert(firstId, 21, {
      acknowledgedAt: "2026-08-24T10:09:00+08:00",
      messageText: "tampered receipt text",
      revision: 1,
    });
    const listAlerts = vi.fn(async (query) => page([], { ...query, total: 0 }));
    const wrapper = mount(AlertsView, {
      attachTo: document.body,
      props: {
        initialPage: unacknowledgedPage,
        operations: operations({
          acknowledgeAlert: vi.fn(async () => acknowledgedReceipt),
          listAlerts,
        }),
      },
    });

    const acknowledgementButton = wrapper.get(`button[data-acknowledge="${firstId}"]`);
    (acknowledgementButton.element as HTMLElement).focus();
    await acknowledgementButton.trigger("click");
    await flushPromises();

    expect(listAlerts).toHaveBeenCalledWith(
      expect.objectContaining({ acknowledged: false, offset: 0 }),
    );
    expect(wrapper.find(`[data-alert-id="${firstId}"]`).exists()).toBe(false);
    expect(wrapper.text()).not.toContain("tampered receipt text");
    expect(wrapper.text()).toContain("当前筛选条件下暂无提醒");
    expect(wrapper.get('[role="status"]').text()).toContain(
      "提醒已确认；确认提醒不代表成交，也不会修改持仓",
    );
    expect(document.activeElement).toBe(wrapper.get('[role="status"]').element);
  });

  it("prevents an older list response from overwriting acknowledgement recovery", async () => {
    let resolveOldList!: (value: AlertPage) => void;
    let resolveRecovery!: (value: AlertPage) => void;
    const oldList = new Promise<AlertPage>((resolve) => {
      resolveOldList = resolve;
    });
    const recovery = new Promise<AlertPage>((resolve) => {
      resolveRecovery = resolve;
    });
    const acknowledged = alert(firstId, 21, {
      acknowledgedAt: "2026-08-24T10:10:00+08:00",
      revision: 1,
    });
    const listAlerts = vi
      .fn<AlertOperations["listAlerts"]>()
      .mockImplementationOnce(() => oldList)
      .mockImplementationOnce(() => recovery);
    const wrapper = mount(AlertsView, {
      props: {
        initialPage: page([alert(firstId, 21)]),
        operations: operations({ listAlerts }),
      },
    });

    await wrapper.get('button[type="submit"]').trigger("submit");
    await wrapper.get(`button[data-acknowledge="${firstId}"]`).trigger("click");
    await flushPromises();
    resolveOldList(page([alert(firstId, 21)]));
    await flushPromises();
    resolveRecovery(page([acknowledged]));
    await flushPromises();

    expect(wrapper.text()).toContain("已确认；确认提醒不代表成交，也不会修改持仓");
    expect(wrapper.get(`button[data-acknowledge="${firstId}"]`).attributes("aria-disabled")).toBe(
      "true",
    );
  });

  it("does not strand a live invalidation when acknowledgement supersedes its in-flight refresh", async () => {
    let resolveLiveRead!: (value: AlertPage) => void;
    const liveRead = new Promise<AlertPage>((resolve) => {
      resolveLiveRead = resolve;
    });
    const second = alert(secondId, 22);
    const acknowledged = alert(firstId, 21, {
      acknowledgedAt: "2026-08-24T10:11:00+08:00",
      revision: 1,
    });
    const listAlerts = vi
      .fn<AlertOperations["listAlerts"]>()
      .mockImplementationOnce(() => liveRead)
      .mockResolvedValueOnce(page([acknowledged, second]));
    const wrapper = mount(AlertsView, {
      props: {
        initialPage: page([alert(firstId, 21)]),
        liveEvents: [],
        operations: operations({ listAlerts }),
      },
    });

    await wrapper.setProps({ liveEvents: [streamEvent("alert.created", 22, secondId)] });
    await wrapper.get(`button[data-acknowledge="${firstId}"]`).trigger("click");
    await flushPromises();
    expect(wrapper.findAll(`[data-alert-id="${secondId}"]`)).toHaveLength(1);
    expect(wrapper.text()).toContain("已同步 1 条实时提醒更新");

    resolveLiveRead(page([alert(firstId, 21)]));
    await flushPromises();
    expect(listAlerts).toHaveBeenCalledTimes(2);
    expect(wrapper.text()).toContain("已确认；确认提醒不代表成交，也不会修改持仓");
    expect(wrapper.findAll(`[data-alert-id="${secondId}"]`)).toHaveLength(1);
  });

  it("does not claim a successful conflict refresh when the authoritative read fails", async () => {
    const gateway = operations({
      acknowledgeAlert: vi.fn(async () => {
        throw Object.assign(new Error("secret conflict"), { status: 409 });
      }),
      listAlerts: vi.fn(async () => {
        throw new Error("secret refresh");
      }),
    });
    const wrapper = mount(AlertsView, {
      props: { initialPage: page([alert(firstId, 21)]), operations: gateway },
    });

    await wrapper.get(`button[data-acknowledge="${firstId}"]`).trigger("click");
    await flushPromises();
    expect(wrapper.get('[role="alert"]').text()).toBe("提醒加载失败，请稍后重试。");
    expect(wrapper.text()).not.toContain("最新状态");
    expect(wrapper.text()).not.toContain("secret");
  });

  it("contains hostile conflict accessors behind a fixed acknowledgement error", async () => {
    const hostile = new Proxy(
      {},
      {
        get() {
          throw new Error("secret getter");
        },
      },
    );
    const acknowledgeAlert = vi.fn(async () => Promise.reject(hostile));
    const wrapper = mount(AlertsView, {
      props: {
        initialPage: page([alert(firstId, 21)]),
        operations: operations({ acknowledgeAlert }),
      },
    });

    await wrapper.get(`button[data-acknowledge="${firstId}"]`).trigger("click");
    await flushPromises();
    expect(wrapper.get('[role="alert"]').text()).toBe("提醒确认失败，请稍后重试。");
    expect(wrapper.text()).not.toContain("secret getter");
    expect(wrapper.get(`button[data-acknowledge="${firstId}"]`).attributes("disabled")).toBeUndefined();

    await wrapper.get(`button[data-acknowledge="${firstId}"]`).trigger("click");
    await flushPromises();
    expect(acknowledgeAlert).toHaveBeenCalledTimes(2);
  });

  it("synchronizes filter controls when a new authoritative page changes the query", async () => {
    const wrapper = mount(AlertsView, {
      props: { initialPage: page([alert(firstId, 21)]), operations: operations() },
    });

    await wrapper.setProps({
      initialPage: page([], {
        acknowledged: true,
        signalType: "RISK_BREACH",
        symbol: "600000.SH",
      }),
    });
    expect(wrapper.get<HTMLInputElement>('input[name="alert-symbol"]').element.value).toBe(
      "600000.SH",
    );
    expect(wrapper.get<HTMLSelectElement>('select[name="alert-signal-type"]').element.value).toBe(
      "RISK_BREACH",
    );
    expect(wrapper.get<HTMLSelectElement>('select[name="alert-acknowledged"]').element.value).toBe(
      "true",
    );
  });

  it("keeps the latest user filter when acknowledgement recovery supersedes its pending read", async () => {
    let resolveAcknowledgement!: (value: AlertView) => void;
    let resolveFilterRead!: (value: AlertPage) => void;
    const acknowledgement = new Promise<AlertView>((resolve) => {
      resolveAcknowledgement = resolve;
    });
    const filterRead = new Promise<AlertPage>((resolve) => {
      resolveFilterRead = resolve;
    });
    const listAlerts = vi
      .fn<AlertOperations["listAlerts"]>()
      .mockImplementationOnce(() => filterRead)
      .mockImplementationOnce(async (query) => page([], { ...query, total: 0 }));
    const wrapper = mount(AlertsView, {
      props: {
        initialPage: page([alert(firstId, 21)]),
        operations: operations({
          acknowledgeAlert: vi.fn(() => acknowledgement),
          listAlerts,
        }),
      },
    });

    await wrapper.get(`button[data-acknowledge="${firstId}"]`).trigger("click");
    await wrapper.get('input[name="alert-symbol"]').setValue("600000.SH");
    await wrapper.get('form[aria-label="筛选提醒"]').trigger("submit");
    resolveAcknowledgement(
      alert(firstId, 21, {
        acknowledgedAt: "2026-08-24T10:12:00+08:00",
        revision: 1,
      }),
    );
    await flushPromises();
    resolveFilterRead(page([], { symbol: "600000.SH", total: 0 }));
    await flushPromises();

    expect(listAlerts).toHaveBeenCalledTimes(2);
    expect(listAlerts.mock.calls[1]?.[0]).toEqual(
      expect.objectContaining({ symbol: "600000.SH" }),
    );
    expect(wrapper.get<HTMLInputElement>('input[name="alert-symbol"]').element.value).toBe(
      "600000.SH",
    );
  });

  it("preserves an unsubmitted filter draft across a same-query live refresh", async () => {
    const listAlerts = vi.fn(async () => page([alert(firstId, 21), alert(secondId, 22)]));
    const wrapper = mount(AlertsView, {
      props: {
        initialPage: page([alert(firstId, 21)]),
        liveEvents: [],
        operations: operations({ listAlerts }),
      },
    });

    await wrapper.get('input[name="alert-symbol"]').setValue("600000.SH");
    await wrapper.setProps({
      liveEvents: [streamEvent("alert.created", 22, secondId)],
    });
    await flushPromises();

    expect(listAlerts).toHaveBeenCalledTimes(1);
    expect(wrapper.get<HTMLInputElement>('input[name="alert-symbol"]').element.value).toBe(
      "600000.SH",
    );
  });

  it("settles acknowledgement from a newer filter read that supersedes its recovery read", async () => {
    let resolveRecovery!: (value: AlertPage) => void;
    const recovery = new Promise<AlertPage>((resolve) => {
      resolveRecovery = resolve;
    });
    const receipt = alert(firstId, 21, {
      acknowledgedAt: "2026-08-24T10:13:00+08:00",
      revision: 1,
    });
    const listAlerts = vi
      .fn<AlertOperations["listAlerts"]>()
      .mockImplementationOnce(() => recovery)
      .mockImplementationOnce(async (query) => page([], { ...query, total: 0 }));
    const wrapper = mount(AlertsView, {
      attachTo: document.body,
      props: {
        initialPage: page([alert(firstId, 21)]),
        operations: operations({
          acknowledgeAlert: vi.fn(async () => receipt),
          listAlerts,
        }),
      },
    });
    const button = wrapper.get(`button[data-acknowledge="${firstId}"]`);
    (button.element as HTMLElement).focus();
    await button.trigger("click");
    await flushPromises();

    await wrapper.get('input[name="alert-symbol"]').setValue("600000.SH");
    await wrapper.get('form[aria-label="筛选提醒"]').trigger("submit");
    await flushPromises();
    resolveRecovery(page([alert(firstId, 21)]));
    await flushPromises();

    expect(listAlerts).toHaveBeenCalledTimes(2);
    expect(wrapper.get('[role="status"]').text()).toContain("提醒已确认；确认提醒不代表成交");
    expect(document.activeElement).toBe(wrapper.get('[role="status"]').element);
    expect(wrapper.get<HTMLInputElement>('input[name="alert-symbol"]').element.value).toBe(
      "600000.SH",
    );
  });

  it("restores focus when an invalid receipt is followed by a page that removes the row", async () => {
    const invalidReceipt = alert(firstId, 21, {
      acknowledgedAt: "2026-08-24T10:14:00+08:00",
      revision: 1,
      sequence: 999,
    });
    const wrapper = mount(AlertsView, {
      attachTo: document.body,
      props: {
        initialPage: page([alert(firstId, 21)], { acknowledged: false }),
        operations: operations({
          acknowledgeAlert: vi.fn(async () => invalidReceipt),
          listAlerts: vi.fn(async (query) => page([], { ...query, total: 0 })),
        }),
      },
    });
    const button = wrapper.get(`button[data-acknowledge="${firstId}"]`);
    (button.element as HTMLElement).focus();
    await button.trigger("click");
    await flushPromises();

    expect(wrapper.get('[role="status"]').text()).toContain("提醒确认回执无效");
    expect(document.activeElement).toBe(wrapper.get('[role="status"]').element);
  });

  it("reports authoritative acknowledgement after an uncertain command error proves success", async () => {
    const acknowledged = alert(firstId, 21, {
      acknowledgedAt: "2026-08-24T10:15:00+08:00",
      revision: 1,
    });
    const wrapper = mount(AlertsView, {
      props: {
        initialPage: page([alert(firstId, 21)]),
        operations: operations({
          acknowledgeAlert: vi.fn(async () => {
            throw new Error("secret uncertain response");
          }),
          listAlerts: vi.fn(async () => page([acknowledged])),
        }),
      },
    });

    await wrapper.get(`button[data-acknowledge="${firstId}"]`).trigger("click");
    await flushPromises();
    expect(wrapper.get('[role="status"]').text()).toContain("提醒已确认；确认提醒不代表成交");
    expect(wrapper.find('[role="alert"]').exists()).toBe(false);
    expect(wrapper.text()).not.toContain("secret uncertain response");
  });

  it("settles a retained acknowledgement context when a later retry loads authoritative success", async () => {
    const acknowledged = alert(firstId, 21, {
      acknowledgedAt: "2026-08-24T10:16:00+08:00",
      revision: 1,
    });
    const listAlerts = vi
      .fn<AlertOperations["listAlerts"]>()
      .mockRejectedValueOnce(new Error("secret first refresh"))
      .mockResolvedValueOnce(page([acknowledged]));
    const wrapper = mount(AlertsView, {
      props: {
        initialPage: page([alert(firstId, 21)]),
        operations: operations({ listAlerts }),
      },
    });

    await wrapper.get(`button[data-acknowledge="${firstId}"]`).trigger("click");
    await flushPromises();
    expect(wrapper.get('[role="status"]').text()).toContain("权威状态尚未同步");
    expect(wrapper.get(`button[data-acknowledge="${firstId}"]`).attributes("disabled")).toBeDefined();

    await wrapper.get('button[data-retry-alerts="true"]').trigger("click");
    await flushPromises();
    expect(wrapper.get('[role="status"]').text()).toContain("提醒已确认；确认提醒不代表成交");
    expect(wrapper.get(`button[data-acknowledge="${firstId}"]`).attributes("aria-disabled")).toBe(
      "true",
    );
  });

  it("lets an external authoritative page settle a superseded acknowledgement recovery", async () => {
    let resolveRecovery!: (value: AlertPage) => void;
    const recovery = new Promise<AlertPage>((resolve) => {
      resolveRecovery = resolve;
    });
    const acknowledged = alert(firstId, 21, {
      acknowledgedAt: "2026-08-24T10:17:00+08:00",
      revision: 1,
    });
    const wrapper = mount(AlertsView, {
      props: {
        initialPage: page([alert(firstId, 21)]),
        operations: operations({ listAlerts: vi.fn(() => recovery) }),
      },
    });

    await wrapper.get(`button[data-acknowledge="${firstId}"]`).trigger("click");
    await flushPromises();
    await wrapper.setProps({ initialPage: page([acknowledged]) });
    await flushPromises();
    expect(wrapper.get('[role="status"]').text()).toContain("提醒已确认；确认提醒不代表成交");

    resolveRecovery(page([alert(firstId, 21)]));
    await flushPromises();
    expect(wrapper.get(`button[data-acknowledge="${firstId}"]`).attributes("aria-disabled")).toBe(
      "true",
    );
    expect(wrapper.get('[role="status"]').text()).toContain("提醒已确认；确认提醒不代表成交");
  });

  it("reserves the bounded acknowledgement capacity before a slow gateway settles", async () => {
    const neverSettles = new Promise<AlertView>(() => undefined);
    const acknowledgeAlert = vi.fn(() => neverSettles);
    const event = (index: number): AlertView =>
      alert(`00000000-0000-4000-8000-${(index + 1).toString().padStart(12, "0")}`, index + 1);
    const wrapper = mount(AlertsView, {
      props: {
        initialPage: page([event(0)]),
        operations: operations({ acknowledgeAlert }),
      },
    });

    for (let index = 0; index <= 256; index += 1) {
      if (index > 0) {
        await wrapper.setProps({ initialPage: page([event(index)]) });
      }
      await wrapper
        .get(`button[data-acknowledge="${event(index).eventId}"]`)
        .trigger("click");
    }

    expect(acknowledgeAlert).toHaveBeenCalledTimes(256);
    expect(wrapper.get('[role="alert"]').text()).toBe(
      "待确认状态过多，请先重新加载权威提醒。",
    );
  });
});
