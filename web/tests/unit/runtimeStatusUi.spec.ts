import { createPinia, setActivePinia } from "pinia";
import { flushPromises, mount } from "@vue/test-utils";
import { defineComponent } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { PlanVersionView } from "../../src/api/generated";
import PlanSimulationPanel from "../../src/components/plans/PlanSimulationPanel.vue";
import DashboardView from "../../src/runtime-status/DashboardView.vue";
import PlanRow from "../../src/runtime-status/PlanRow.vue";
import StatusBoard from "../../src/runtime-status/StatusBoard.vue";
import SystemView from "../../src/runtime-status/SystemView.vue";
import { createRuntimeApi } from "../../src/runtime-status/client";
import { runtimeContextKey } from "../../src/runtime-status/context";
import { closedPlanSession } from "../../src/runtime-status/closedRisk";
import { closedSession, currentEvaluation, historyChartState } from "../../src/runtime-status/presentation";
import { createMonitorProtocol } from "../../src/runtime-status/protocol";
import { useRuntimeMonitorStore } from "../../src/runtime-status/store";
import { createRuntimeMonitor } from "../../src/runtime-status/stream";
import { isRuntimeDashboard, isRuntimeHealth } from "../../src/runtime-status/validators";
import { dailyCloseDashboard, emptyDashboard, explicitDashboard, planScope, runtimeHealth, runtimeStatus } from "../fixtures/runtimeStatus";

afterEach(() => vi.useRealTimers());
function context(value = explicitDashboard()) {
  const pinia = createPinia(); setActivePinia(pinia);
  const store = useRuntimeMonitorStore();
  if (!isRuntimeDashboard(value)) throw new Error("invalid fixture");
  store.applySnapshot(value, performance.now(), performance.now()); store.setTransport("LIVE");
  const protocol = createMonitorProtocol({ origin: window.location.origin, validateHealth: isRuntimeHealth });
  const api = createRuntimeApi(protocol);
  return { pinia, store, api, monitor: createRuntimeMonitor({ api, protocol, store, origin: window.location.origin }) };
}
async function routerFor(component: typeof DashboardView | ReturnType<typeof defineComponent>) {
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: "/", component }] });
  await router.push("/"); await router.isReady(); return router;
}

describe("runtime status UI", () => {
  it("labels a completed closed session across all three pages without changing eligibility", async () => {
    const value = dailyCloseDashboard(), row = value.symbols[0]!;
    const tradeDate = "2026-09-11";
    const weekend = "2026-09-12T10:10:15.000000+08:00";
    const inventory = { symbol: row.symbol, known: true, revision: 1, totalQty: 600, coreQty: 600,
      tacticalQty: 0, sellableCore: 600, sellableTactical: 0 };
    const risk = { riskId: "risk-id", ruleId: "severe", kind: "SEVERE_TECHNICAL", revision: 1, status: "CLEAR",
      blockers: [], targetCoreQty: 0, targetTacticalQty: 0, involvesCore: true };
    const branch = { kind: risk.kind, rule_id: risk.ruleId };
    const contentHash = "b".repeat(64), reviewId = "00000000-0000-4000-8000-000000000003";
    const snapshot = {
      symbol: row.symbol, planVersionId: row.planVersionId, planHash: row.planHash, activationRevision: 1,
      evaluatedAt: "2026-09-11T16:10:15.123456+08:00", officialTradeDate: tradeDate,
      dailyEvidence: { bars: [{ trade_date: tradeDate, official: true }] },
      inventory, signals: [], dataBlockers: [], riskAction: { status: "NONE", blockers: [] }, risks: [risk], alerts: [],
      riskInputKnown: true, contentHash, reviewId,
    };
    value.observedAt = weekend;
    value.runtimeStatus.reasonCode = "SESSION_CLOSED";
    value.runtimeStatus.lastProgressAt = weekend;
    value.runtimeStatus.nextWakeAt = value.runtimeStatus.coordinator.progressDueAt = "2026-09-12T10:10:45+08:00";
    Object.assign(value.runtimeStatus.scopes[0]!, {
      requiredTarget: { kind: "OFFICIAL_CLOSE", tradeDate }, reasonCode: "SESSION_CLOSED",
    });
    delete row.projectionState;
    delete row.reasonCode;
    Object.assign(row, { availability: "CACHED", observedAt: weekend, planRuntime: snapshot });
    value.counts.stale = 1;
    const ctx = context(value);
    const installed = ctx.store.snapshot!.symbols[0]!;
    const router = await routerFor(DashboardView);
    const global = { plugins: [ctx.pinia, router], provide: { [runtimeContextKey as symbol]: ctx } };
    const version = { id: row.planVersionId, symbol: row.symbol, planHash: row.planHash, status: "ACTIVE",
      contentHash, reviewId, planJson: JSON.stringify({ risk_branches: [branch] }) } as PlanVersionView;
    let inventoryReads = 0;
    const request = async <T>(url: string): Promise<T> => {
      if (url.includes("plan-runtime")) return { status: "CURRENT", snapshot } as T;
      if (!url.includes("simulation-position-inventory")) return { snapshot: null } as T;
      inventoryReads++;
      return { symbol: row.symbol, evaluatedAt: weekend, status: "CURRENT", reason: "SESSION_CLOSED",
        snapshot: { ...inventory, sellableCore: null, sellableTactical: null } } as T;
    };
    ctx.store.setTransport("AWAITING_HEARTBEAT");
    const overview = mount(PlanRow, { global, props: { row: installed } });
    const detail = mount(PlanSimulationPanel, { global, props: { version, request, operationSchemas: {} } });
    const system = mount(SystemView, { global: { plugins: [ctx.pinia], provide: {
      [runtimeContextKey as symbol]: { ...ctx, api: { ...ctx.api, getHealth: async () => runtimeHealth() } },
    } } });
    const pages = [overview, detail, system];
    await flushPromises();
    expect(detail.get(".daily-risk").text()).not.toContain("未触发");
    for (const page of pages) expect(page.text()).not.toContain("收盘判断已完成");
    ctx.store.setTransport("LIVE");
    await flushPromises();
    for (const page of pages) {
      expect(page.text()).toContain("休市待机");
      expect(page.text()).toContain("上一交易日收盘判断已完成");
      expect(page.text()).toContain("历史评估时间：2026-09-11 16:10:15");
      expect(page.text()).toContain("2026-09-14 15:20");
      expect(page.text()).not.toMatch(/收盘判断待核验|缺少当前判断依据|当前提醒有效|完成：1 \/ 1/);
      expect(page.find("[data-actionable=true]").exists()).toBe(false);
    }
    expect(detail.text()).toContain("上一交易日可卖 600 股");
    expect(detail.get(".daily-risk h4").text()).toBe("严重技术风险 · 历史记录 · 上次收盘未触发");
    expect(detail.get(".daily-risk").text()).toContain("2026-09-11");
    expect(detail.get(".daily-risk").text()).toContain("本轮尚未判断");
    expect(ctx.store.isActionable(installed)).toBe(false);
    expect(currentEvaluation(ctx.store, installed)).toBe(false);
    expect(installed.scope.progress.completedCount).toBe(0);
    const heartbeat = { monitorContractVersion: 2, runtimeGeneration: ctx.store.snapshot!.runtimeGeneration,
      type: "heartbeat", sequence: 7, observedAt: weekend, runtimeStatus: ctx.store.runtimeStatus! } as const;
    const status = heartbeat.runtimeStatus;
    if (installed.planFamily !== "CONDITION_PLAN" || installed.availability !== "CACHED") throw new Error("fixture");
    expect(closedSession(ctx.store, installed, { ...installed.planRuntime, activationRevision: 2 })).toBeNull();
    expect(closedSession(ctx.store, installed, { ...installed.planRuntime, dataBlockers: ["MISSING_DATA"] })).toBeNull();
    const history = (draft: Partial<PlanVersionView> = {}, change: Partial<typeof installed.planRuntime> = {}) =>
      closedPlanSession(ctx.store, installed, { ...version, ...draft }, { ...installed.planRuntime, ...change })?.riskHistory;
    expect(history()).toEqual([{ riskId: risk.riskId, ownerId: risk.ruleId, revision: 1, kind: risk.kind, contentHash }]);
    expect(history({ reviewId: null })).toEqual([]);
    expect(history({ contentHash: "d".repeat(64) })).toEqual([]);
    expect(history({ planJson: JSON.stringify({ risk_branches: [{ ...branch, rule_id: "unrelated" }] }) })).toEqual([]);
    expect(history({ planJson: JSON.stringify({ risk_branches: [branch, branch] }) })).toEqual([]);
    expect(history({}, { riskInputKnown: false })).toEqual([]);
    expect(history({}, { risks: [{ ...installed.planRuntime.risks[0]!, revision: 2 }] })).toEqual([]);
    expect(history({}, { riskAction: { ...installed.planRuntime.riskAction, status: "WAITING" } })).toEqual([]);
    ctx.store.applyObservation({ ...heartbeat, runtimeStatus: { ...status, scopes: status.scopes.map(scope =>
      ({ ...scope, reasonCode: "STATE_UNAVAILABLE" })) } });
    await flushPromises();
    for (const page of pages) expect(page.text()).not.toContain("收盘判断已完成");
    expect(detail.text()).not.toContain("上一交易日可卖");
    expect(detail.get(".daily-risk").text()).not.toContain("未触发");
    ctx.store.applyObservation(heartbeat);
    ctx.store.setTransport("DISCONNECTED");
    await flushPromises();
    expect(detail.get(".daily-risk").text()).not.toContain("未触发");
    for (const page of pages) expect(page.text()).not.toContain("收盘判断已完成");
    ctx.store.setTransport("LIVE");
    ctx.store.applyObservation({ ...heartbeat, runtimeStatus: { ...status, mode: "BLOCKED", reasonCode: "COORDINATOR_STALLED" } });
    await flushPromises();
    for (const page of pages) expect(page.text()).not.toContain("收盘判断已完成");
    expect(inventoryReads).toBe(1);
    const monday = "2026-09-14T09:00:00+08:00";
    ctx.store.applyObservation({ ...heartbeat, observedAt: monday });
    await flushPromises();
    for (const page of pages) expect(page.text()).not.toContain("收盘判断已完成");
    ctx.store.applyObservation({ ...heartbeat, observedAt: "2026-09-14T09:00:30+08:00" });
    await flushPromises();
    expect(inventoryReads).toBe(2);
    for (const page of pages) page.unmount();
  });

  it.each(["CACHED", "CURRENT"])("reports the same daily close across the overview, plan and system for %s", async availability => {
    const value = dailyCloseDashboard();
    const row = value.symbols[0]!;
    const ready = availability === "CURRENT";
    const tradeDate = "2026-09-11";
    const snapshot = {
      symbol: row.symbol, planVersionId: row.planVersionId, planHash: row.planHash, activationRevision: row.activationRevision,
      evaluatedAt: "2026-09-11T16:10:15.123456+08:00", runtimeGeneration: "00000000-0000-4000-8000-000000000099",
      officialTradeDate: tradeDate, dailyEvidence: { bars: [{ trade_date: tradeDate, official: true }] },
      signals: [], dataBlockers: [], riskInputKnown: true, riskAction: { status: "NONE" },
      risks: [{ kind: "SEVERE_TECHNICAL", status: "CLEAR", blockers: [] }],
      alerts: [{ rule_id: "breakout", alert_kind: "RISK_ALERT", outcome: "UNSATISFIED", confirmation_kind: "OFFICIAL_DAILY_CLOSE" }],
    };
    delete row.projectionState;
    delete row.reasonCode;
    Object.assign(row, { availability, planRuntime: snapshot });
    Object.assign(value.runtimeStatus.scopes[0]!, {
      requiredTarget: { kind: "OFFICIAL_CLOSE", tradeDate }, status: ready ? "READY" : "WAITING",
      progress: { completedCount: ready ? 1 : 0, requiredCount: 1 }, reasonCode: ready ? null : "STATE_UNAVAILABLE",
    });
    value.counts[ready ? "normal" : "stale"] = 1;
    const ctx = context(value);
    ctx.store.setTransport("AWAITING_HEARTBEAT");
    const router = await routerFor(DashboardView);
    const global = { plugins: [ctx.pinia, router], provide: { [runtimeContextKey as symbol]: ctx } };
    const overview = mount(PlanRow, { global, props: { row: ctx.store.snapshot!.symbols[0]! } });
    const health = runtimeHealth();
    const api = { ...ctx.api, getHealth: async () => health };
    const system = mount(SystemView, { global: { plugins: [ctx.pinia],
      provide: { [runtimeContextKey as symbol]: { ...ctx, api } } } });
    const version = { id: row.planVersionId, symbol: row.symbol, planHash: row.planHash, status: "ACTIVE" } as PlanVersionView;
    const request = async <T>(url: string): Promise<T> => (url.endsWith("editor-schema") ? { operationSchemas: {} } :
      url.includes("plan-runtime") ? { status: "CURRENT", snapshot } : { snapshot: null }) as T;
    const detail = mount(PlanSimulationPanel, { global, props: { version, request } });
    await flushPromises();
    for (const page of [overview, system, detail]) {
      expect(page.text()).toContain("等待首次心跳");
      expect(page.text()).toContain("历史评估时间：2026-09-11 16:10:15");
      expect(page.text()).not.toMatch(/收盘判断已完成|当前提醒有效|当前提醒无效|当前暂无可操作提醒/);
      expect(page.find("[data-actionable=true]").exists()).toBe(false);
      expect(page.text().includes("已有收盘记录")).toBe(ready);
    }
    if (ready) {
      expect(overview.text()).not.toMatch(/CURRENT|READY/);
      expect(system.text()).toContain("上次读取 READY");
      expect(system.text()).toContain("上次进度：1 / 1");
      expect(detail.get(".daily-risk").text()).not.toMatch(/等待评估|依据不足|未触发/);
      expect(detail.get(".daily-risk").text()).toContain("历史记录");
    }
    expect(detail.get(".daily-reminder h5").text()).toContain("上次评估未满足");
    ctx.store.setTransport("LIVE");
    await flushPromises();
    for (const page of [overview, system, detail]) {
      expect(page.text()).toContain(`${tradeDate} 收盘判断${ready ? "已完成" : "待核验"}`);
    }
    expect(system.text()).toContain("未提供汇总时间，请查看各计划的评估时间");
    for (const page of [overview, system, detail]) {
      expect(page.text()).toContain("评估时间：2026-09-11 16:10:15");
      expect(page.text().includes("历史评估时间")).toBe(!ready);
      expect(page.find("[data-actionable=true]").exists()).toBe(false);
    }
    if (ready) {
      expect(overview.text()).toContain("当前暂无可操作提醒");
      expect(detail.get(".daily-risk").text()).toContain("未触发");
      expect(detail.get(".daily-reminder").text()).toContain("breakout · 未满足");
      const entry = ctx.store.snapshot!.symbols[0]!;
      if (entry.availability !== "CURRENT" || entry.planFamily !== "CONDITION_PLAN") throw new Error("expected a restored plan");
      for (const mismatch of [{ activationRevision: 2 }, { planVersionId: "other" }, { planHash: "b".repeat(64) },
        { officialTradeDate: "2026-09-10" }, { evaluatedAt: "2026-09-11T16:10:15.123457+08:00" }]) {
        expect(currentEvaluation(ctx.store, entry, { ...entry.planRuntime, ...mismatch })).toBe(false);
      }
      ctx.store.setTransport("DISCONNECTED");
      await flushPromises();
      for (const page of [overview, system, detail]) {
        expect(page.text()).toContain("连接中断");
        expect(page.text()).not.toMatch(/等待首次心跳|已有收盘记录/);
      }
    }
    expect(overview.text()).toContain("只读核对");
    expect(overview.text()).not.toContain("收盘判断已完成");
    expect(system.text()).not.toContain("收盘判断已完成");
    expect(detail.text()).toContain("只读核对");
    expect(detail.get(".daily-reminders h4").text()).toContain("历史记录");
    expect(detail.text()).not.toMatch(/当前评估|未触发|未启用/);
    detail.unmount(); system.unmount(); overview.unmount();
  });

  it("does not confirm a completed scope without a matching evaluation in the health view", async () => {
    const scope = planScope();
    Object.assign(scope, { planFamily: "CONDITION_PLAN", status: "READY",
      requiredTarget: { kind: "OFFICIAL_CLOSE", tradeDate: "2026-09-11" },
      progress: { completedCount: 1, requiredCount: 1 } });
    const ctx = context(dailyCloseDashboard());
    const status = { ...runtimeStatus(), scopes: [scope] } as NonNullable<typeof ctx.store.runtimeStatus>;
    const board = mount(StatusBoard, { props: { status, closeTimes: new Map() } });
    expect(board.text()).toContain("收盘判断待核验");
    expect(board.text()).not.toContain("收盘判断已完成");
    board.unmount();
  });

  it("distinguishes first evaluation, missing monitor data and a draft without an evaluation", async () => {
    const ctx = context(dailyCloseDashboard());
    const row = ctx.store.snapshot!.symbols[0]!;
    const version = { id: row.planVersionId, symbol: row.symbol, planHash: row.planHash, status: "ACTIVE" } as PlanVersionView;
    const request = async <T>(url: string): Promise<T> => (url.endsWith("editor-schema") ? { operationSchemas: {} } :
      { status: "AWAITING_EVALUATION", snapshot: null }) as T;
    const detail = mount(PlanSimulationPanel, { props: { version, request }, global: {
      plugins: [ctx.pinia], provide: { [runtimeContextKey as symbol]: ctx },
    } });
    await flushPromises();
    expect(detail.get(".daily-runtime h3").text()).toContain("等待首次评估");
    ctx.store.setError("暂时无法读取监控状态");
    await flushPromises();
    expect(detail.get(".daily-runtime h3").text()).toContain("监控结果待核验");
    expect(detail.get(".daily-runtime").text()).not.toMatch(/未启用|等待首次评估|未触发/);
    await detail.setProps({ version: { ...version, status: "DRAFT" } });
    expect(detail.get(".daily-runtime h3").text()).toContain("未启用");
    detail.unmount();
  });

  it("distinguishes provider verification, plan progress and delivery receipts", async () => {
    const ctx = context(dailyCloseDashboard());
    const initial = runtimeHealth();
    const health = { ...initial, providers: [{ capability: "daily_bars", status: "UNVERIFIED",
      checkedAt: initial.startedAt, errorCode: null, nextRetryAt: null, latencyMs: 0 }] };
    if (!isRuntimeHealth(health)) throw new Error("invalid health fixture");
    const api = { ...ctx.api, getHealth: async () => health };
    const wrapper = mount(SystemView, { global: { plugins: [ctx.pinia],
      provide: { [runtimeContextKey as symbol]: { ...ctx, api } } } });
    await flushPromises();
    expect(wrapper.text()).toContain("目标交易日和完成进度");
    expect(wrapper.text()).toContain("单条提醒是否送达");
    expect(wrapper.text()).not.toContain("已送达");
    wrapper.unmount();
  });

  it("only treats an explicit first evaluation wait on a live connection as neutral", () => {
    const waiting = context(dailyCloseDashboard()).store.snapshot!.symbols[0]!;
    if (waiting.availability !== "UNAVAILABLE") throw new Error("expected a pending plan");
    expect(historyChartState(waiting, "LIVE")).toBe("WAITING");
    expect(historyChartState(waiting, "DISCONNECTED")).toBe("STALE");
    expect(historyChartState(waiting, "RECONNECTING")).toBe("STALE");
    expect(historyChartState({ ...waiting, reasonCode: "STATE_UNAVAILABLE" }, "LIVE")).toBe("STALE");
    expect(historyChartState({ ...waiting, projectionState: "RECOVERING" }, "LIVE")).toBe("STALE");
    expect(historyChartState({ ...waiting, projectionState: "BLOCKED" }, "LIVE")).toBe("STALE");
    const current = context().store.snapshot!.symbols[0]!;
    expect(historyChartState(current, "LIVE")).toBe("CURRENT");
    expect(historyChartState(current, "RELOAD_REQUIRED")).toBe("STALE");
  });

  it("keeps a cached daily evaluation visible and read-only with a missing QFQ input", async () => {
    const value = dailyCloseDashboard();
    const row = value.symbols[0]!;
    delete row.projectionState;
    delete row.reasonCode;
    Object.assign(value.runtimeStatus.scopes[0]!, { reasonCode: "STATE_UNAVAILABLE" });
    const runtime = {
      symbol: row.symbol, planVersionId: row.planVersionId, planHash: row.planHash,
      activationRevision: row.activationRevision, evaluatedAt: row.observedAt,
      signals: [], risks: [{ status: "CLEAR" }], riskAction: { status: "NONE" },
      dataBlockers: ["DAILY_QFQ_PROVIDER_UNAVAILABLE", "DAILY_TARGET_BAR_MISSING"] as unknown[],
    };
    Object.assign(row, { availability: "CACHED", planRuntime: runtime });
    value.counts.stale = 1;
    const ctx = context(value);
    expect(historyChartState(ctx.store.snapshot!.symbols[0]!, "LIVE")).toBe("STALE");
    const router = await routerFor(DashboardView);
    const wrapper = mount(DashboardView, {
      global: { plugins: [ctx.pinia, router], provide: { [runtimeContextKey as symbol]: ctx } },
    });
    const card = wrapper.get("article[data-symbol]");
    expect(card.text()).toContain("前复权日线");
    expect(card.text()).toContain("缺少目标交易日的正式日线");
    expect(card.text()).not.toMatch(/DAILY_TARGET_BAR_MISSING|尚未发布/);
    expect(card.text()).toContain("11.50 元");
    expect(card.text()).toContain("2026-09-14 15:20");
    expect(card.text()).toContain("当前提醒无效");
    expect(card.findAll("[data-actionable=true]")).toHaveLength(0);
    wrapper.unmount();
    runtime.dataBlockers.push("PRICE_BASIS_UNVERIFIED");
    expect(isRuntimeDashboard(value)).toBe(true);
    for (const invalid of ["", "a".repeat(129), 42, null]) {
      runtime.dataBlockers[1] = invalid;
      expect(isRuntimeDashboard(value)).toBe(false);
    }
  });

  it("displays the historical close and next daily attempt without authorizing any action", async () => {
    const ctx = context(dailyCloseDashboard());
    const router = await routerFor(DashboardView);
    const wrapper = mount(DashboardView, {
      global: { plugins: [ctx.pinia, router], provide: { [runtimeContextKey as symbol]: ctx } },
    });
    const card = wrapper.get("article[data-symbol]");
    expect(card.text()).toContain("等待首次求值");
    for (const expected of ["11.50 元", "2026-09-11", "2,000,000 股", "10.00 元 高 1.50 元",
      "11.50 元 持平", "12.35 元 低 0.85 元", "2026-09-14 15:20", "16:00、17:00"]) {
      expect(card.text()).toContain(expected);
    }
    expect(card.text()).not.toContain("10:10:30");
    expect(card.findAll("button, [data-actionable=true]")).toHaveLength(0);
    expect(ctx.store.snapshot?.counts.actionable).toBe(0);
    wrapper.unmount();
  });

  it("keeps expired BUY separate from current risk and displays the original risk dates", async () => {
    const ctx = context(); const router = await routerFor(DashboardView);
    const wrapper = mount(DashboardView, { global: { plugins: [ctx.pinia, router], provide: { [runtimeContextKey as symbol]: ctx } } });
    expect(wrapper.get('[data-rule-id="buy"]').attributes("data-actionable")).toBe("false");
    expect(wrapper.get('[data-rule-id="risk"]').attributes("data-actionable")).toBe("true");
    expect(wrapper.get('[data-rule-id="risk"]').text()).toContain("2026-09-11 15:00:00");
    expect(wrapper.text()).not.toContain("T10:10");
    ctx.store.invalidatePresentation(); await wrapper.vm.$nextTick();
    expect(wrapper.get('[data-rule-id="risk"]').attributes("data-actionable")).toBe("false");
    wrapper.unmount();
  });

  it("shows a waiting sibling without hiding the healthy explicit plan", async () => {
    const value = explicitDashboard();
    const scope = { ...planScope(), scopeKey: "plan:600000.SH", symbol: "600000.SH", planFamily: "LEGACY_LOW_BUY",
      planVersionId: "00000000-0000-4000-8000-000000000004", status: "WAITING", reasonCode: "AWAITING_FIRST_EVALUATION", readOnly: true };
    value.runtimeStatus.scopes.push(scope);
    value.symbols.push({ symbol: "600000.SH", name: "等待标的", planFamily: scope.planFamily, planVersionId: scope.planVersionId,
      planHash: scope.planHash, activationRevision: scope.activationRevision, observedAt: value.observedAt, scope,
      availability: "UNAVAILABLE", projectionState: "WAITING", reasonCode: "AWAITING_FIRST_EVALUATION", currentActionable: false });
    const ctx = context(value); const router = await routerFor(DashboardView);
    const wrapper = mount(DashboardView, { global: { plugins: [ctx.pinia, router], provide: { [runtimeContextKey as symbol]: ctx } } });
    expect(wrapper.findAll("article[data-symbol]")).toHaveLength(2);
    expect(wrapper.get('[data-symbol="600000.SH"]').text()).toContain("等待首次求值");
    expect(wrapper.get('[data-symbol="003043.SZ"] [data-rule-id="risk"]').attributes("data-actionable")).toBe("true");
    wrapper.unmount();
  });

  it("presents standby honestly without a stale-data recovery warning", () => {
    const ctx = context(emptyDashboard());
    const wrapper = mount(StatusBoard, { props: { status: ctx.store.runtimeStatus! } });
    expect(wrapper.text()).toContain("待机"); expect(wrapper.text()).toContain("等待下一次所需工作");
    expect(wrapper.text()).not.toContain("正在恢复"); expect(wrapper.text()).not.toContain("陈旧数据");
    wrapper.unmount();
  });

  it("shows stalled coordinator separately from resource lifecycle", () => {
    const status = runtimeStatus(); status.mode = "BLOCKED"; status.reasonCode = "COORDINATOR_STALLED"; status.coordinator.state = "STALLED";
    const ctx = context(); const frozen = { ...ctx.store.runtimeStatus!, ...status, scopes: [] };
    const wrapper = mount(StatusBoard, { props: { status: frozen as NonNullable<typeof ctx.store.runtimeStatus> } });
    expect(wrapper.text()).toContain("RUNNING"); expect(wrapper.text()).toContain("协调器进展已逾期");
    expect(wrapper.text()).toContain("传输心跳不能恢复"); wrapper.unmount();
  });

});
