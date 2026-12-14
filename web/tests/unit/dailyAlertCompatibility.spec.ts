import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { AlertPage, DailyAlertCenterView, ObsoleteDailyAlertView } from "../../src/api/generated";
import { createAlertApi } from "../../src/api/alerts";
import AlertTable from "../../src/components/alerts/AlertTable.vue";
import AlertsView from "../../src/views/AlertsView.vue";

const at = "2026-09-22T10:00:00+08:00";
const identity = { eventId: "00000000-0000-4000-8000-000000000071", sequence: 71, dedupKey: "a".repeat(64),
  planId: "daily-plan", planVersion: 1, planHash: "b".repeat(64), symbol: "601021.SH", name: "日线示例", signalType: "BUY" as const,
  tradingDate: "2026-09-22", evaluatedAt: at, messageText: "历史服务端提醒40股成交记录，不代表新模拟成功", createdAt: at, acknowledgedAt: null, revision: 0 };
const obsolete: ObsoleteDailyAlertView = { ...identity, payloadSchemaVersion: "daily-plan-alert-v1", currentActionable: false,
  status: "UNSUPPORTED", reason: "DAILY_SIMULATION_LEGACY_DATA_UNSUPPORTED" };
const current: DailyAlertCenterView = { ...identity, eventId: "00000000-0000-4000-8000-000000000072", sequence: 72,
  payloadSchemaVersion: "daily-simulation-alert-v1", currentActionable: true, messageText: "日线模拟候选提醒", planVersionId: "version-current",
  reviewId: "review-current", activationRevision: 1, causeId: "ordinary-current", confirmedTradeDate: "2026-09-18", executionDate: "2026-09-22",
  quantity: 100, simulatedQty: 0, riskScope: null, ruleId: null, alertKind: null, evidence: [], nextStep: "CONFIRM_SIMULATED_TRADE", severity: "ACTION" };
const reminder: DailyAlertCenterView = { ...current, eventId: "00000000-0000-4000-8000-000000000073", sequence: 73,
  signalType: "REMINDER", severity: "RISK", nextStep: "REVIEW_ALERT", ruleId: "five-minute-low-risk", alertKind: "RISK_ALERT",
  confirmedTradeDate: "2026-09-22", executionDate: null, quantity: null, simulatedQty: 0, riskScope: null,
  messageText: "仅供风险提醒，不改变模拟仓位" };
const query = { acknowledged: null, endAt: null, limit: 20, offset: 0, signalType: null, startAt: null, symbol: null };
const page: AlertPage = { ...query, items: [obsolete, current], total: 2 };
function api(body: object) { return createAlertApi(async () => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } })); }

describe("daily alert compatibility boundary", () => {
  it.each([
    ["LOW", "LTE", "最低价", "≤"], ["HIGH", "GTE", "最高价", "≥"], ["CLOSE", "GTE", "收盘价", "≥"],
  ])("在列表直接展示 %s 的一分钟观察证据和延迟", async (field, operator, label, comparison) => {
    const observation = { ...reminder, evidence: [{ type: "MINUTE_PRICE_THRESHOLD", field, operator,
      price_fen: 1950, observed_fen: operator === "LTE" ? 1949 : 1951,
      bar_end: "2026-09-22T09:59:00+08:00", received_at: "2026-09-22T09:59:12.500000+08:00", delay_seconds: 12.5 }] };
    const result = await api({ ...page, items: [observation], total: 1 }).listAlerts(query);
    const wrapper = mount(AlertTable, { props: { busy: false, page: result,
      pendingAcknowledgements: new Set<string>(), query } });
    const row = wrapper.get("[data-minute-observation]");
    expect(row.text()).toContain("1 分钟" + label);
    expect(row.text()).toContain(operator === "LTE" ? "19.49" : "19.51");
    expect(row.text()).toContain(comparison + " 19.50 元");
    expect(row.text()).toContain("行情时间 2026-09-22 09:59:00");
    expect(row.text()).toContain("接收时间 2026-09-22 09:59:12");
    expect(row.text()).toContain("延迟 12.5 秒");
    expect(wrapper.find(".trade-confirmation").exists()).toBe(false);
  });

  it("缺失分钟证据时保留原始提醒且不猜时间和数值", async () => {
    const observation = { ...reminder, evidence: [{ type: "MINUTE_PRICE_THRESHOLD", delay_seconds: -1 }] };
    const wrapper = mount(AlertTable, { props: { busy: false, page: { ...page, items: [observation], total: 1 },
      pendingAcknowledgements: new Set<string>(), query } });
    expect(wrapper.text()).toContain("分钟观察数据不完整");
    expect(wrapper.text()).toContain(reminder.messageText);
    expect(wrapper.find(".trade-confirmation").exists()).toBe(false);
  });
  it.each([
    { ...current, ruleId: "entry", pretradeMode: "REQUIRED", capitalMode: "OPEN_COST_CAP" },
    { ...reminder, alertKind: "EXCEPTION_REVIEW", pretradeMode: "PREVIEW_ONLY" },
  ])("accepts linked purchases and exception review reminders", async item => {
    const supplied = { ...page, items: [item], total: 1 };
    await expect(api(supplied).listAlerts(query)).resolves.toEqual(supplied);
  });
  it.each([false, true])("acknowledges an unread reminder with an omitted timestamp: %s", async omitted => {
    const item = { ...reminder };
    if (omitted) delete item.acknowledgedAt;
    const supplied: AlertPage = { ...page, items: [item], total: 1 };
    const validated = await api(supplied).listAlerts(query);
    const wrapper = mount(AlertTable, { props: { busy: false, page: validated,
      pendingAcknowledgements: new Set<string>(), query } });
    await wrapper.get(`[data-acknowledge='${item.eventId}']`).trigger("click");
    expect(wrapper.emitted("acknowledge")).toEqual([[item]]);
  });
  it("reads obsolete and current daily reminders together without converting historical fills", async () => {
    await expect(api(page).listAlerts(query)).resolves.toEqual(page);
    const receipt = { ...obsolete, acknowledgedAt: at, revision: 1 };
    await expect(api(receipt).acknowledgeAlert({ alertId: obsolete.eventId, expectedRevision: 0 }, "obsolete-ack-1")).resolves.toEqual(receipt);
  });

  it("accepts the daily risk filter with its separate risk review boundary", async () => {
    const risk = { ...current, signalType: "RISK_EXIT", severity: "RISK", nextStep: "REVIEW_RISK_EXIT" } satisfies DailyAlertCenterView;
    const riskQuery = { ...query, signalType: "RISK_EXIT" as const };
    const riskPage: AlertPage = { ...riskQuery, items: [risk], total: 1 };
    await expect(api(riskPage).listAlerts(riskQuery)).resolves.toEqual(riskPage);
  });

  it("accepts current risk reminders in the risk-alert filter and acknowledgement flow", async () => {
    const riskQuery = { ...query, signalType: "RISK_ALERT" as const };
    const riskPage: AlertPage = { ...riskQuery, items: [reminder], total: 1 };
    await expect(api(riskPage).listAlerts(riskQuery)).resolves.toEqual(riskPage);
    const receipt = { ...reminder, acknowledgedAt: at, revision: 1 } satisfies DailyAlertCenterView;
    await expect(api(receipt).acknowledgeAlert({ alertId: reminder.eventId, expectedRevision: 0 }, "risk-reminder-ack"))
      .resolves.toEqual(receipt);
  });

  it.each([
    { ...reminder, severity: "ACTION" },
    { ...reminder, nextStep: "CONFIRM_SIMULATED_TRADE" },
    { ...reminder, ruleId: null },
    { ...reminder, alertKind: null },
    { ...reminder, quantity: 100 },
    { ...reminder, simulatedQty: 100 },
    { ...reminder, riskScope: {} },
    { ...reminder, executionDate: "2026-09-22" },
    { ...reminder, confirmedTradeDate: null },
    { ...current, ruleId: "five-minute-low-risk" },
    { ...current, pretradeMode: "UNKNOWN" },
    { ...reminder, capitalMode: "OPEN_COST_CAP" },
    { ...current, alertKind: "RISK_ALERT" },
    { ...reminder, filledQty: 100 },
  ])("rejects reminder authority drift and extra fields", async item => {
    await expect(api({ ...page, items: [item], total: 1 }).listAlerts(query))
      .rejects.toMatchObject({ code: "INVALID_RESPONSE" });
  });

  it.each([
    { ...obsolete, currentActionable: true },
    { ...obsolete, filledQty: 40 },
    { ...current, filledQty: 40 },
    { ...current, simulatedQty: 40 },
    { ...current, payloadSchemaVersion: "daily-plan-alert-v1" },
    { ...current, quantity: 40 },
  ])("rejects changed old authority or non-whole simulation quantities", async item => {
    await expect(api({ ...page, items: [item], total: 1 }).listAlerts(query)).rejects.toMatchObject({ code: "INVALID_RESPONSE" });
  });

  it("shows obsolete diagnosis and routes current candidates to the canonical plan version", async () => {
    const wrapper = mount(AlertTable, { props: { busy: false, page, pendingAcknowledgements: new Set<string>(), query } });
    const oldRow = wrapper.get(`[data-alert-id='${obsolete.eventId}']`);
    expect(oldRow.text()).toContain(obsolete.messageText);
    expect(oldRow.text()).toContain("旧日线记录 · 不支持模拟");
    expect(oldRow.find("[data-trade-registration]").exists()).toBe(false);
    expect(oldRow.find("[data-daily-plan]").exists()).toBe(false);
    const newRow = wrapper.get(`[data-alert-id='${current.eventId}']`);
    expect(newRow.get("[data-daily-plan]").attributes("href")).toBe("/plans/version-current#daily-operations");
    expect(newRow.find("[data-trade-registration]").exists()).toBe(false);
    await oldRow.findAll("button")[0]!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("仅供历史诊断，不能发送或确认模拟交易");
    expect(wrapper.text()).not.toContain("已完成模拟40股");
  });

  it("renders a pure risk reminder without quantity or trade authority", async () => {
    const wrapper = mount(AlertTable, { props: { busy: false, page: { ...page, items: [reminder], total: 1 },
      pendingAcknowledgements: new Set<string>(), query } });
    const row = wrapper.get(`[data-alert-id='${reminder.eventId}']`);
    expect(row.text()).toContain("风险提醒");
    expect(row.find("[data-trade-registration]").exists()).toBe(false);
    expect(row.get("[data-daily-plan]").text()).toContain("审核风险提醒");
    await row.findAll("button")[0]!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("不改变模拟仓位");
    expect(wrapper.text()).not.toContain("生成提醒时数量");
    expect(wrapper.text()).not.toContain("当时已模拟");
  });

  it("keeps a filtered reminder visible after the route validates the server page", async () => {
    const riskQuery = { ...query, signalType: "RISK_ALERT" as const };
    const riskPage: AlertPage = { ...riskQuery, items: [reminder], total: 1 };
    const wrapper = mount(AlertsView, { props: { initialPage: page, operations: {
      listAlerts: async () => riskPage,
      acknowledgeAlert: async () => reminder,
    } } });
    await wrapper.get('select[name="alert-signal-type"]').setValue("RISK_ALERT");
    await wrapper.get('form[aria-label="筛选提醒"]').trigger("submit");
    await flushPromises();
    expect(wrapper.find(`[data-alert-id='${reminder.eventId}']`).exists()).toBe(true);
    expect(wrapper.text()).not.toContain("提醒数据无效");
  });
});
