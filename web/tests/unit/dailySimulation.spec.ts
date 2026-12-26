import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from "vitest";
import type { DailyAlertCenterView, PlanVersionView } from "../../src/api/generated";
import { createConditionPlanApi } from "../../src/api/conditionPlans";
import { ApiClientError } from "../../src/api/transport";
import DailyOperationsPanel from "../../src/components/plans/PlanSimulationPanel.vue";
import PlanOperationForm from "../../src/components/plans/PlanOperationForm.vue";
import AlertTable from "../../src/components/alerts/AlertTable.vue";
import linkedDecision from "../fixtures/market-linkage.json";
import reviewedVersion from "../fixtures/workbench-reviewed-version.json";

const version = { id: "version-1", symbol: "601021.SH", contentHash: "a".repeat(64) } as PlanVersionView;

function fixture(state: object = { status: "AWAITING_EVALUATION", snapshot: null }, known = false,
                 at = "2026-09-22T10:00:00+08:00") {
  const snapshot = "snapshot" in state && state.snapshot && typeof state.snapshot === "object" ? state.snapshot : null;
  const quote = { symbol: version.symbol, quote_at: at, available_at: at, price_fen: 3970, tradable: true,
    special_state_verified: true, liquidity_available: true };
  const respond = async (url: string, body?: object) => {
    if (url.endsWith("editor-schema")) return { operationSchemas: { POSITION: { type: "object", properties: {
      symbol: { type: "string" }, coreQty: { type: "integer" }, tacticalQty: { type: "integer" }, expectedRevision: { type: "integer" },
    } }, FACT: { type: "object", properties: { tradeDate: { type: "string", format: "date" }, evidence: { type: "string" } } } } };
    if (url.includes("position-inventory")) return { status: "CURRENT", symbol: version.symbol, evaluatedAt: at,
      snapshot: { symbol: version.symbol, known, revision: 3, totalQty: 100, coreQty: 100, tacticalQty: 0, sellableCore: 100, sellableTactical: 0 } };
    if (url.includes("plan-runtime")) return snapshot ? { ...state, snapshot: { quote, ...snapshot } } : state;
    if (url.endsWith("simulated-trades")) {
      const { quantity, causeId, actualPriceFen } = body as { quantity: number; causeId: string; actualPriceFen?: number };
      const risk = causeId === "risk-1";
      return { simulationId: "simulation-1", side: risk ? "SELL" : "BUY", quantity, priceFen: actualPriceFen ?? 3970,
        inventoryRevision: 4, signalId: risk ? null : causeId,
        inventory: { symbol: version.symbol, revision: 4, known: true, totalQty: risk ? 0 : 100 + quantity } };
    }
    return body;
  };
  const request = vi.fn(async (url: string, body?: object, _key?: string): Promise<unknown> => respond(url, body));
  return request;
}

function apiRequest(request: ReturnType<typeof fixture>) {
  return async <T>(url: string, body?: object, key?: string): Promise<T> => await request(url, body, key) as T;
}

it("reuses the workspace operation contract without skipping runtime or inventory reads", async () => {
  const request = fixture();
  const wrapper = mount(DailyOperationsPanel, { props: { version, request: apiRequest(request),
    operationSchemas: { FACT: { type: "object", properties: { evidence: { type: "string" } } } } } });
  onTestFinished(() => wrapper.unmount());
  await flushPromises();
  const calls = request.mock.calls.map(([url]) => url);
  expect(calls.filter(url => url.includes("editor-schema"))).toHaveLength(0);
  expect(calls.filter(url => url.includes("position-inventory"))).toHaveLength(1);
  expect(calls.filter(url => url.includes("plan-runtime"))).toHaveLength(1);
  expect(wrapper.findComponent(PlanOperationForm).exists()).toBe(true);
});

describe("technical risk evidence and execution window", () => {
  const tradeDate = "2026-12-17";
  const expired = "SEVERE_RISK_WINDOW_EXPIRED";
  const close = { bars: [{ trade_date: tradeDate, official: true }] };

  async function mountRiskState(state: object) {
    const request = fixture(state);
    const wrapper = mount(DailyOperationsPanel, { props: { version, request: apiRequest(request) } });
    onTestFinished(() => wrapper.unmount());
    await flushPromises();
    return wrapper;
  }

  function riskPanel(snapshot = {}, risk = {}, status = "CURRENT") {
    return mountRiskState({ status, snapshot: {
      planVersionId: version.id, dataBlockers: [], signals: [], riskAction: { status: "NONE" },
      riskInputKnown: true, officialTradeDate: tradeDate, dailyEvidence: close,
      risks: [{ kind: "SEVERE_TECHNICAL", status: "CLEAR", blockers: [], ...risk }], ...snapshot,
    } });
  }

  it.each([
    { snapshot: { riskInputKnown: false, dailyEvidence: null, dataBlockers: ["DAILY_SESSION_OR_BASIS_UNVERIFIED"] } },
    { snapshot: { riskInputKnown: false } },
    { snapshot: { riskInputKnown: undefined } },
    { snapshot: { dailyEvidence: null } },
    { snapshot: { officialTradeDate: null } },
    { snapshot: { officialTradeDate: "2026-12-18" } },
    { snapshot: { dailyEvidence: { bars: [{ trade_date: tradeDate, official: false }] } } },
    { snapshot: { dataBlockers: ["DAILY_SESSION_OR_BASIS_UNVERIFIED"] } },
    { snapshot: { dataBlockers: ["DAILY_TARGET_BAR_MISSING"] } },
    { snapshot: { dataBlockers: ["DAILY_QFQ_FACTOR_UNAVAILABLE"] } },
    { snapshot: { dataBlockers: ["CURRENT_QUOTE_BASIS_UNVERIFIED"] } },
    { snapshot: { planVersionId: "previous" } },
    { snapshot: {}, status: "AWAITING_EVALUATION" },
    { snapshot: {}, risk: { blockers: ["PERSISTED_RISK_BASIS_EQUIVALENCE_REQUIRED"] } },
  ])("does not interpret an unevaluated CLEAR as a negative result (%#)", async ({ snapshot, risk, status }) => {
    const panel = await riskPanel(snapshot, risk, status);
    const card = panel.get(".daily-risk");
    expect(card.get("h4").text()).toContain("等待评估");
    expect(card.text()).not.toContain("未触发");
    expect(panel.text()).not.toMatch(/DAILY_|CURRENT_QUOTE_BASIS|PERSISTED_RISK_BASIS/);
  });

  it("keeps an unsupported historical CLEAR separate from a current evaluation", async () => {
    const panel = await mountRiskState({ status: "UNSUPPORTED", snapshot: null, risks: [
      { kind: "SEVERE_TECHNICAL", status: "CLEAR", scopeEvidence: "历史风险说明" },
    ] });
    expect(panel.get(".daily-risk h4").text()).toContain("历史判断依据不足");
    expect(panel.get(".daily-risk").text()).not.toContain("未触发");
  });

  it("shows a verified negative with its close date even when buying is blocked independently", async () => {
    const panel = await riskPanel({ dataBlockers: ["BUY_LOCKED_AFTER_RISK_EXIT"] });
    const card = panel.get(".daily-risk");
    expect(card.get("h4").text()).toContain("严重技术风险 · 未触发");
    expect(card.text()).toContain(tradeDate);
  });

  it.each([null, "2026-12-21"])("keeps an unfilled expiry visible even without new close data (%s)", async day => {
    const panel = await riskPanel({ riskInputKnown: false, dailyEvidence: null }, {
      blockers: [expired], executionWindow: "NEXT_EXCHANGE_SESSION_ONLY",
      causeCutoverDate: "2026-12-18", earliestExecutionDate: day,
    });
    const card = panel.get(".daily-risk");
    expect(card.get("h4").text()).toContain("已触发，执行期已过");
    expect(card.text()).toContain("2026-12-18");
    expect(card.text()).toContain(day ?? "下一交易日");
    expect(card.text()).not.toContain("2026-12-19");
    expect(card.text()).toContain("未成交，不顺延");
    expect(card.text()).not.toMatch(/未触发|等待风险确认|SEVERE_RISK_WINDOW_EXPIRED/);
    expect(card.find("button").exists()).toBe(false);
  });

  it("keeps an expired tactical stop separate from a severe exit", async () => {
    const panel = await riskPanel({}, {
      kind: "ORDINARY_TECHNICAL", blockers: ["ORDINARY_RISK_WINDOW_EXPIRED"],
      executionWindow: "NEXT_EXCHANGE_SESSION_ONLY", targetCoreQty: 600, targetTacticalQty: 0,
    });
    const card = panel.get(".daily-risk");
    expect(card.get("h4").text()).toContain("普通技术风险 · 已触发，执行期已过");
    expect(card.text()).toContain("未成交，不顺延");
    expect(card.text()).toContain("保护CORE");
    expect(card.text()).not.toMatch(/严重风险|未触发|ORDINARY_RISK_WINDOW_EXPIRED/);
  });

  it.each([["PENDING", "等待下一收盘确认"], ["OBSERVATION", "继续观察"],
    ["CONFIRMED", "已确认"], ["FULFILLED", "风险退出已完成"]])(
    "retains the %s obligation during a market data outage", async (status, label) => {
      const panel = await riskPanel({ riskInputKnown: false, dailyEvidence: null }, { status });
      expect(panel.get(".daily-risk h4").text()).toContain(label);
    });
});

describe("draft trading calendar preparation", () => {
  const endpoint = "/api/v1/plan-calendar-preparations";
  const draft: PlanVersionView = { ...version, status: "DRAFT" };
  const receipt = { planVersionId: draft.id, symbol: draft.symbol, exchange: "SSE", source: "PROVIDER",
    asOf: "2026-09-19", previousOpen: "2026-09-18", firstOpen: "2026-09-21", nextOpen: "2026-09-22" };
  const button = '[data-prepare-calendar]';
  const mountPanel = async (request = fixture(), plan = draft) => {
    const wrapper = mount(DailyOperationsPanel, { props: { version: plan, request: apiRequest(request) } });
    await flushPromises();
    await wrapper.get("#daily-operation-kind").setValue("POSITION");
    return wrapper;
  };
  const rejection = (code: string) => new ApiClientError({
    code: "CONFLICT", status: 409, message: "provider-secret",
    details: [{ location: [], code, message: "provider-secret" }],
  });
  function delayedResponse() {
    let resolve!: (value: unknown) => void;
    const promise = new Promise<unknown>(done => { resolve = done; });
    return { resolve, promise };
  }
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date", "setTimeout", "clearTimeout"] });
    vi.setSystemTime(new Date("2026-09-19T23:59:59+08:00"));
  });
  afterEach(() => vi.useRealTimers());

  it("requires a separate click, preserves edits and expires the receipt at Shanghai midnight", async () => {
    const request = fixture();
    const wrapper = await mountPanel(request);
    const inputs = wrapper.get("form").findAll("input[type='number']");
    await inputs[0]!.setValue("300");
    await inputs[1]!.setValue("0");
    expect(wrapper.get('button[type="submit"]').attributes("disabled")).toBeUndefined();
    expect(request.mock.calls.filter(([, body]) => body)).toHaveLength(0);
    const pending = delayedResponse();
    request.mockReturnValueOnce(pending.promise);
    const prepare = wrapper.get(button);
    expect(prepare.text()).toBe("准备交易日历");
    expect(prepare.attributes("type")).toBe("button");
    await prepare.trigger("click");
    await prepare.trigger("click");
    expect(prepare.attributes("disabled")).toBeDefined();
    expect(request.mock.calls.filter(([, body]) => body)).toEqual([[endpoint,
      { planVersionId: draft.id, contentHash: draft.contentHash }, expect.any(String)]]);
    pending.resolve(receipt);
    await flushPromises();
    expect(wrapper.text()).toContain("上交所");
    for (const date of [receipt.previousOpen, receipt.firstOpen, receipt.nextOpen]) expect(wrapper.text()).toContain(date);
    expect((inputs[0]!.element as HTMLInputElement).value).toBe("300");
    expect(prepare.attributes("disabled")).toBeDefined();
    await wrapper.get("#daily-operation-kind").setValue("FACT");
    expect(wrapper.find(button).exists()).toBe(false);
    await wrapper.get("#daily-operation-kind").setValue("POSITION");
    expect(wrapper.get(button).attributes("disabled")).toBeDefined();
    await vi.advanceTimersByTimeAsync(1100);
    expect(wrapper.text()).not.toContain(receipt.firstOpen);
    expect(wrapper.get(button).attributes("disabled")).toBeUndefined();
    expect(request.mock.calls.filter(([, body]) => body)).toHaveLength(1);
    wrapper.unmount();
  });

  it("ignores a late response after switching drafts and hides the command outside a saved draft", async () => {
    const request = fixture();
    const wrapper = await mountPanel(request);
    const pending = delayedResponse();
    request.mockReturnValueOnce(pending.promise);
    await wrapper.get(button).trigger("click");
    const next = { ...draft, id: "version-2", symbol: "000001.SZ" };
    await wrapper.setProps({ version: next });
    await flushPromises();
    request.mockResolvedValueOnce({ ...receipt, source: "CACHE", planVersionId: next.id, symbol: next.symbol, exchange: "SZSE" });
    await wrapper.get(button).trigger("click");
    await flushPromises();
    pending.resolve(receipt);
    await flushPromises();
    expect(wrapper.text()).toContain("深交所");
    expect(wrapper.text()).toContain("本地缓存");
    expect(wrapper.text()).not.toContain("上交所");
    await wrapper.setProps({ version: { ...next, status: "ACTIVE" } });
    expect(wrapper.find(button).exists()).toBe(false);
    await wrapper.setProps({ version: { ...next, contentHash: null } });
    expect(wrapper.find(button).exists()).toBe(false);
    wrapper.unmount();
  });

  it.each([
    ["PLAN_CALENDAR_STALE", "重新打开草稿"],
    ["PLAN_CALENDAR_CONFLICT", "已有日历"],
    ["PLAN_CALENDAR_UNAVAILABLE", "稍后重试"],
  ])("explains %s and allows a manual retry without leaking provider errors", async (code, expected) => {
    const request = fixture();
    const wrapper = await mountPanel(request);
    request.mockRejectedValueOnce(rejection(code!));
    await wrapper.get(button).trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain(expected);
    expect(wrapper.text()).not.toContain("provider-secret");
    expect(wrapper.get(button).attributes("disabled")).toBeUndefined();
    wrapper.unmount();
  });

  it("keeps registration separate and explains how to prepare a missing calendar", async () => {
    const request = fixture();
    const wrapper = await mountPanel(request);
    const form = wrapper.get("form");
    for (const input of form.findAll("input[type='number']")) await input.setValue("0");
    request.mockRejectedValueOnce(rejection("TRADING_CALENDAR_MISSING"));
    await form.trigger("submit");
    await flushPromises();
    expect(wrapper.get('[role="alert"]').text()).toContain("准备交易日历");
    expect(wrapper.text()).not.toContain("provider-secret");
    expect(request.mock.calls.some(([url]) => url === endpoint)).toBe(false);
    wrapper.unmount();
  });

  it.each([{ planVersionId: "wrong" }, { symbol: "000001.SZ" }, { exchange: "BSE" },
    { asOf: "2026-09-18", previousOpen: "2026-09-17" }])("rejects a mismatched receipt %o", async change => {
    const request = fixture();
    const wrapper = await mountPanel(request);
    request.mockResolvedValueOnce({ ...receipt, ...change });
    await wrapper.get(button).trigger("click");
    await flushPromises();
    expect(wrapper.find('[role="alert"]').exists()).toBe(true);
    expect(wrapper.text()).not.toContain(receipt.firstOpen);
    wrapper.unmount();
  });

  it("validates the calendar transport, identity header, source and ordered trading dates", async () => {
    const response = (body: object) => new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" } });
    const fetcher = vi.fn<typeof fetch>().mockResolvedValueOnce(response(receipt));
    const api = createConditionPlanApi(fetcher);
    const body = { planVersionId: draft.id, contentHash: draft.contentHash };
    await expect(api.request(endpoint, body, "calendar-test")).resolves.toEqual(receipt);
    const call = fetcher.mock.calls[0]!;
    expect(call[1]?.method).toBe("POST");
    expect(new Headers(call[1]?.headers).get("Idempotency-Key")).toBe("calendar-test");
    for (const change of [{ nextOpen: receipt.firstOpen }, { firstOpen: "2026-09-18" },
      { previousOpen: receipt.asOf }, { nextOpen: "2026-09-31" }, { source: "unexpected" }]) {
      fetcher.mockResolvedValueOnce(response({ ...receipt, ...change }));
      await expect(api.request(endpoint, body)).rejects.toMatchObject({ code: "INVALID_RESPONSE" });
    }
  });
});

describe("daily simulation operations", () => {
  it("preserves edited quantities on an equivalent binding refresh but resets changed authority", async () => {
    const binding = { symbol: "601021.SH", expectedRevision: 0 };
    const wrapper = mount(PlanOperationForm, { props: {
      schema: { type: "object", properties: { coreQty: { type: "integer" }, tacticalQty: { type: "integer" } } },
      binding, title: "期初模拟仓位", description: "", operation: "POSITION", busy: false,
    } });
    const inputs = wrapper.findAll("input[type='number']");
    await inputs[0]!.setValue("100");
    await inputs[1]!.setValue("0");
    await wrapper.setProps({ binding: { ...binding } });
    expect((inputs[0]!.element as HTMLInputElement).value).toBe("100");
    expect((inputs[1]!.element as HTMLInputElement).value).toBe("0");
    await wrapper.get("form").trigger("submit");
    expect(wrapper.emitted("submit")?.[0]).toEqual([{ ...binding, coreQty: 100, tacticalQty: 0 }]);
    await wrapper.setProps({ binding: { ...binding, expectedRevision: 1 } });
    expect((inputs[0]!.element as HTMLInputElement).value).toBe("");
    expect(wrapper.get("button").attributes("disabled")).toBeDefined();
  });

  it("shows simulation ownership and removes broker controls", async () => {
    const wrapper = mount(DailyOperationsPanel, { props: { version, request: apiRequest(fixture()) } });
    await flushPromises();
    expect(wrapper.text()).toContain("模拟仓位与技术核验");
    expect(wrapper.text()).toContain("提醒不会改变模拟仓位");
    expect(wrapper.text()).not.toMatch(/实际成交或订单状态|未成交买单|未知占额|内部扣账/);
    expect(wrapper.find("option[value='REPORT']").exists()).toBe(false);
  });

  it("initializes only aggregate whole-lot simulation stock", async () => {
    const request = fixture();
    const wrapper = mount(DailyOperationsPanel, { props: { version, request: apiRequest(request) } });
    await flushPromises();
    await wrapper.get("select#daily-operation-kind").setValue("POSITION");
    const form = wrapper.get("form");
    const inputs = form.findAll("input[type='number']");
    expect(inputs).toHaveLength(2);
    await inputs[0]!.setValue("40");
    await inputs[1]!.setValue("0");
    expect(form.get("button[type='submit']").attributes("disabled")).toBeDefined();
    await inputs[0]!.setValue("100");
    await inputs[1]!.setValue("0");
    await form.trigger("submit");
    await flushPromises();
    const mutation = request.mock.calls.find(([url]) => url.endsWith("simulation-position-confirmations"));
    expect(mutation?.[1]).toEqual({ symbol: "601021.SH", coreQty: 100, tacticalQty: 0, expectedRevision: 3 });
    expect(form.text()).not.toMatch(/具体核验证据|软件实际可卖|期初余额明确分类|全部有效未成交/);
  });

  it.each(["ordinary", "risk"])("binds the full %s simulation to the current authority without editable broker fields", async kind => {
    const signal = { signalId: "ordinary-1", state: "READY", side: "BUY", revision: 2, plannedQty: 100,
      simulatedQty: 0, executableQty: 100, blockers: [], confirmedTradeDate: "2026-09-18", executionDate: "2026-09-22", evidence: [] };
    const request = fixture({ status: "CURRENT", snapshot: { planVersionId: version.id, dataBlockers: [],
      signals: kind === "ordinary" ? [signal] : [], risks: [], riskAction: kind === "risk"
        ? { status: "RISK_EXIT", causeId: "risk-1", causeRevision: 4, coreQty: 100, tacticalQty: 100, unavailableCoreQty: 0, unavailableTacticalQty: 0 }
        : { status: "NONE" } } }, true);
    const wrapper = mount(DailyOperationsPanel, { props: { version, request: apiRequest(request) } });
    await flushPromises();
    const button = wrapper.findAll("button").find(b => b.text().startsWith(
      kind === "ordinary" ? "已在交易软件" : "确认一次模拟",
    ))!;
    expect(button.attributes("disabled")).toBeUndefined();
    await button.trigger("click");
    await flushPromises();
    const mutation = request.mock.calls.find(([url]) => url.endsWith("simulated-trades"));
    expect(mutation?.[1]).toEqual({ planVersionId: version.id, causeId: kind === "ordinary" ? "ordinary-1" : "risk-1",
      expectedCauseRevision: kind === "ordinary" ? 2 : 4, expectedInventoryRevision: 3, quantity: kind === "ordinary" ? 100 : 200 });
    expect(mutation?.[2]).toBeTruthy();
    expect(wrapper.findAll(".daily-signal input[type='number']")).toHaveLength(0);
    expect(wrapper.findAll(".daily-risk input")).toHaveLength(0);
    expect(wrapper.text()).not.toMatch(/内部扣账|外部订单编号|本次实际成交/);
  });

  it.each([
    { runtimeStatus: "CURRENT", state: "SIMULATED", plannedQty: 100, simulatedQty: 100, executableQty: 0, planVersionId: version.id },
    { runtimeStatus: "CURRENT", state: "READY", plannedQty: 100, simulatedQty: 0, executableQty: 0, planVersionId: "other-version" },
    { runtimeStatus: "CURRENT", state: "READY", plannedQty: 100, simulatedQty: 0, executableQty: 40, planVersionId: version.id },
    { runtimeStatus: "INACTIVE", state: "READY", plannedQty: 100, simulatedQty: 0, executableQty: 100, planVersionId: version.id },
  ])("does not offer consumed, stale or incomplete authority $state/$executableQty", async variant => {
    const request = fixture({ status: variant.runtimeStatus, snapshot: { planVersionId: variant.planVersionId, dataBlockers: [], risks: [], riskAction: { status: "NONE" },
      signals: [{ ...variant, signalId: "ordinary-1", side: "BUY", revision: 2, blockers: [], evidence: [] }] } }, true);
    const wrapper = mount(DailyOperationsPanel, { props: { version, request: apiRequest(request) } });
    await flushPromises();
    const button = wrapper.findAll("button").find(b => b.text().startsWith("已在交易软件"));
    expect(!button || button.attributes("disabled") !== undefined).toBe(true);
    await wrapper.findAll("button").find(b => b.text() === "刷新当前状态")!.trigger("click");
    await flushPromises();
    expect(request.mock.calls.filter(([, body]) => body !== undefined)).toHaveLength(0);
  });

  it.each([
    ["A1_OPEN_PRICE_UNVERIFIED", "等待核验执行日正式开盘价"],
    ["A1_OPEN_PRICE_ABOVE_LIMIT", "执行日正式开盘价高于计划上限，今天不买入"],
  ])("explains the opening-price veto without offering a fill for %s", async (code, explanation) => {
    const request = fixture({ status: "CURRENT", snapshot: {
      planVersionId: version.id, dataBlockers: [], risks: [], riskAction: { status: "NONE" },
      signals: [{ signalId: "ordinary-1", state: "CONFIRMED", side: "BUY", revision: 2,
        plannedQty: 100, simulatedQty: 0, executableQty: 0, blockers: [code], evidence: [] }],
    } }, true);
    const wrapper = mount(DailyOperationsPanel, { props: { version, request: apiRequest(request) } });
    await flushPromises();
    const signal = wrapper.get(".daily-signal");
    expect(signal.text()).toContain(explanation);
    expect(signal.find("button").exists()).toBe(false);
    expect(request.mock.calls.filter(([, body]) => body !== undefined)).toHaveLength(0);
  });

  it("explains a confirmation-day index veto before there is a buy signal", async () => {
    const request = fixture({ status: "CURRENT", snapshot: {
      planVersionId: version.id, dataBlockers: ["CONFIRMATION_INDEX_WEAK"], signals: [],
      risks: [], riskAction: { status: "NONE" },
    } }, true);
    const wrapper = mount(DailyOperationsPanel, { props: { version, request: apiRequest(request) } });
    await flushPromises();
    expect(wrapper.text()).toContain("确认日指数偏弱，未确认买入");
    expect(wrapper.find(".daily-signal").exists()).toBe(false);
  });

  it.each([null, { price_fen: 3970, symbol: version.symbol, tradable: true, special_state_verified: true,
    liquidity_available: true, quote_at: "2026-09-22T09:54:59+08:00", available_at: "2026-09-22T09:55:00+08:00" }])
    ("即使有 READY 信号，行情缺失或超过五分钟时仍不能同步", async quote => {
      const request = fixture({ status: "CURRENT", snapshot: { planVersionId: version.id, dataBlockers: [],
        quote, risks: [], riskAction: { status: "NONE" }, signals: [{ signalId: "ordinary-1", side: "BUY",
          state: "READY", revision: 2, plannedQty: 100, simulatedQty: 0, executableQty: 100, blockers: [], evidence: [] }] } }, true);
      const wrapper = mount(DailyOperationsPanel, { props: { version, request: apiRequest(request) } });
      await flushPromises();
      expect(wrapper.find(".trade-confirmation").exists()).toBe(false);
      expect(request.mock.calls.filter(([, body]) => body !== undefined)).toHaveLength(0);
    });

  it.each(["09:29", "11:30", "12:59", "15:00"])("时段外 %s 的旧 READY 不能登记", async clock => {
    const request = fixture({ status: "CURRENT", snapshot: {
      planVersionId: version.id, dataBlockers: [], risks: [], riskAction: { status: "NONE" },
      signals: [{ signalId: "ordinary-1", side: "BUY", state: "READY", executionDate: "2026-09-22",
        revision: 2, plannedQty: 100, simulatedQty: 0, executableQty: 100, blockers: [], evidence: [] }],
    } }, true, `2026-09-22T${clock}:00+08:00`);
    const wrapper = mount(DailyOperationsPanel, { props: { version, request: apiRequest(request) } });
    await flushPromises();
    expect(wrapper.find(".trade-confirmation").exists()).toBe(false);
  });

  it("reuses the exact idempotency key when a simulation response is unavailable", async () => {
    const request = fixture({ status: "CURRENT", snapshot: { planVersionId: version.id, dataBlockers: [], risks: [], riskAction: { status: "NONE" },
      signals: [{ signalId: "ordinary-1", side: "BUY", state: "READY", executionDate: "2026-09-22",
        revision: 2, plannedQty: 100, simulatedQty: 0, executableQty: 100, blockers: [], evidence: [] }] } }, true);
    const respond = request.getMockImplementation()!;
    let failOnce = true;
    request.mockImplementation(async (url: string, body?: object, key?: string): Promise<unknown> => {
      if (url.endsWith("simulated-trades") && failOnce) { failOnce = false; throw new Error("Temporary response failure"); }
      return respond(url, body, key);
    });
    const wrapper = mount(DailyOperationsPanel, { props: { version, request: apiRequest(request) } });
    await flushPromises();
    const button = wrapper.findAll("button").find(b => b.text().startsWith("已在交易软件"))!;
    await button.trigger("click");
    await flushPromises();
    expect(wrapper.get("[role='alert']").text()).toBe("Temporary response failure");
    await button.trigger("click");
    await flushPromises();
    const attempts = request.mock.calls.filter(([url]) => url.endsWith("simulated-trades"));
    expect(attempts).toHaveLength(2);
    expect(attempts[0]?.[1]).toEqual(attempts[1]?.[1]);
    expect(attempts[0]?.[2]).toBe(attempts[1]?.[2]);
    expect(wrapper.get("[role='status']").text()).toContain("已一次完成模拟买入100股");
  });

  it("keeps technical risk history visible for unsupported old data without a simulation control", async () => {
    const request = fixture({ status: "UNSUPPORTED", snapshot: null, risks: [{ kind: "ORDINARY_TECHNICAL", status: "PENDING", targetCoreQty: 100,
      targetTacticalQty: 0, scopeEvidence: "Preserved independently reviewed technical risk" }] });
    const respond = request.getMockImplementation()!;
    request.mockImplementation(async (url: string, body?: object, key?: string): Promise<unknown> => url.includes("position-inventory")
      ? { status: "UNSUPPORTED", snapshot: null } : respond(url, body, key));
    const wrapper = mount(DailyOperationsPanel, { props: { version, request: apiRequest(request) } });
    await flushPromises();
    expect(wrapper.text()).toContain("历史数据不支持模拟");
    expect(wrapper.get("section[aria-label='保留的技术风险历史']").text()).toContain("等待下一收盘确认");
    expect(wrapper.text()).toContain("Preserved independently reviewed technical risk");
    expect(wrapper.findAll("button").filter(b =>
      b.text().startsWith("确认一次模拟") || b.text().startsWith("已在交易软件"))).toHaveLength(0);
  });

  it("submits the reviewed fact date chosen by the user rather than a frozen initial date", async () => {
    const request = fixture();
    const wrapper = mount(DailyOperationsPanel, { props: { version, request: apiRequest(request) } });
    await flushPromises();
    await wrapper.get("input[type='date']").setValue("2026-09-23");
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    const mutation = request.mock.calls.find(([url]) => url.endsWith("plan-facts"));
    expect(mutation?.[1]).toMatchObject({ tradeDate: "2026-09-23", planVersionId: version.id, expectedRevision: 0 });
  });
});

describe("reminder-only drafts with legacy simulation protection", () => {
  function reminderVersion(reviewed = false): PlanVersionView {
    const policy = {
      ...JSON.parse(reviewedVersion.planJson), ordinary_rules: [], risk_branches: [],
      alert_rules: [{ kind: "RISK_ALERT", rule_id: "price-reminder", condition: {
        type: "DAILY_PRICE_COMPARE", field: "close", offset: 0, comparator: "LT",
        reference: { mode: "FIXED", value: "4000", unit: "FEN", as_of: "2026-09-18", source: "Synthetic threshold" },
      }, confirmation: { kind: "OFFICIAL_DAILY_CLOSE" } }],
    };
    return { ...reviewedVersion, status: "DRAFT", reviewId: reviewed ? reviewedVersion.reviewId : null,
      canActivate: reviewed, reviewRevision: reviewed ? 1 : 0, planJson: JSON.stringify(policy) } as PlanVersionView;
  }

  function protectedRequest(state: object = { status: "UNSUPPORTED", snapshot: null, risks: [] }) {
    const request = fixture(state);
    const respond = request.getMockImplementation()!;
    request.mockImplementation(async (url: string, body?: object, key?: string): Promise<unknown> => url.includes("position-inventory")
      ? { status: "UNSUPPORTED", reason: "DAILY_SIMULATION_LEGACY_DATA_UNSUPPORTED", snapshot: null }
      : respond(url, body, key));
    return request;
  }

  it.each([false, true])("separates pending reminder draft state from simulation restrictions, reviewed=%s", async reviewed => {
    const selectedVersion = reminderVersion(reviewed);
    const original = JSON.stringify(selectedVersion);
    const request = protectedRequest();
    const wrapper = mount(DailyOperationsPanel, { props: { version: selectedVersion, request: apiRequest(request) } });
    await flushPromises();
    expect(wrapper.get("h3").text()).toBe(reviewed ? "仅提醒草稿：已审核，尚未启用" : "仅提醒草稿：待审核，尚未启用");
    expect(wrapper.text()).toContain("模拟库存受历史记录或存储结构兼容性限制");
    expect(wrapper.text()).toContain("仅提醒规则不依赖模拟库存");
    expect(wrapper.text()).toContain("该版本尚未启用，暂不执行技术提醒监测");
    expect(wrapper.text()).not.toContain("计划当前状态：历史数据不支持模拟");
    expect(wrapper.findAll("button").filter(b =>
      b.text().startsWith("确认一次模拟") || b.text().startsWith("已在交易软件"))).toHaveLength(0);
    expect(wrapper.get("form button[type='submit']").attributes("disabled")).toBeDefined();
    expect(request.mock.calls.filter(([, body]) => body !== undefined)).toHaveLength(0);
    expect(JSON.stringify(selectedVersion)).toBe(original);
  });

  it("shows an active technical reminder alongside the simulation restriction without trade controls", async () => {
    const selectedVersion = { ...reminderVersion(true), status: "ACTIVE" as const };
    const request = protectedRequest({ status: "CURRENT", snapshot: { planVersionId: selectedVersion.id,
      dataBlockers: [], signals: [], risks: [], riskAction: { status: "NONE" }, alerts: [{
        rule_id: "price-reminder", alert_kind: "RISK_ALERT", outcome: "SATISFIED",
        confirmation_kind: "OFFICIAL_DAILY_CLOSE", confirmed_trade_date: "2026-09-18", evidence: [],
      }] } });
    const wrapper = mount(DailyOperationsPanel, { props: { version: selectedVersion, request: apiRequest(request) } });
    await flushPromises();
    expect(wrapper.get("h3").text()).toBe("计划当前状态：当前评估");
    expect(wrapper.text()).toContain("仅提醒规则不依赖模拟库存");
    expect(wrapper.findAll(".daily-reminder")).toHaveLength(1);
    expect(wrapper.get(".daily-reminder").text()).toContain("price-reminder · 已满足");
    expect(wrapper.findAll("button").filter(b =>
      b.text().startsWith("确认一次模拟") || b.text().startsWith("已在交易软件"))).toHaveLength(0);
    expect(request.mock.calls.filter(([, body]) => body !== undefined)).toHaveLength(0);
  });

  it.each(["ordinary", "risk", "missing", "invalid", "historical"])("does not infer reminder-only authority for %s policy", async kind => {
    const selectedVersion = reminderVersion();
    const policy = JSON.parse(selectedVersion.planJson);
    if (kind === "ordinary") policy.ordinary_rules = [{ side: "BUY" }];
    if (kind === "risk") policy.risk_branches = [{ kind: "ORDINARY_TECHNICAL" }];
    if (kind === "missing") delete policy.ordinary_rules;
    if (kind === "historical") policy.schema_version = 4;
    selectedVersion.planJson = kind === "invalid" ? "invalid JSON" : JSON.stringify(policy);
    const request = protectedRequest();
    const wrapper = mount(DailyOperationsPanel, { props: { version: selectedVersion, request: apiRequest(request) } });
    await flushPromises();
    expect(wrapper.get("h3").text()).toBe("计划当前状态：历史数据不支持模拟");
    expect(wrapper.text()).not.toContain("仅提醒草稿：");
    expect(request.mock.calls.filter(([, body]) => body !== undefined)).toHaveLength(0);
  });

  it("keeps a genuine read failure visible instead of presenting it as a reminder-only success", async () => {
    const request = protectedRequest();
    const respond = request.getMockImplementation()!;
    request.mockImplementation(async (url: string, body?: object, key?: string) => {
      if (url.includes("plan-runtime")) throw new Error("Synthetic storage read failure");
      return respond(url, body, key);
    });
    const wrapper = mount(DailyOperationsPanel, { props: { version: reminderVersion(), request: apiRequest(request) } });
    await flushPromises();
    expect(wrapper.get("[role='alert']").text()).toBe("Synthetic storage read failure");
    expect(wrapper.find(".daily-runtime").exists()).toBe(false);
    expect(request.mock.calls.filter(([, body]) => body !== undefined)).toHaveLength(0);
  });
});

describe("按实际成交同步持仓", () => {
  async function readySignal(linked = false) {
    const signal = { signalId: "ordinary-1", ruleId: linkedDecision.rule_id,
      side: "BUY", state: "READY", revision: 2, executionDate: "2026-09-22",
      plannedQty: 500, executableQty: linked ? 300 : 500,
      simulatedQty: 0, blockers: [], evidence: [], marketLinkage: linked ? linkedDecision : null };
    const request = fixture({ status: "CURRENT", snapshot: {
      planVersionId: version.id, signals: [signal], risks: [], riskAction: { status: "NONE" },
      dataBlockers: [], quote: { price_fen: 4000, symbol: version.symbol, tradable: true, special_state_verified: true,
        liquidity_available: true, quote_at: "2026-09-22T10:00:00+08:00", available_at: "2026-09-22T10:00:00+08:00" },
    } }, true);
    const wrapper = mount(DailyOperationsPanel, { props: {
      version: { ...version, planJson: reviewedVersion.planJson }, request: apiRequest(request),
    } });
    await flushPromises();
    const article = wrapper.get(".daily-signal");
    const inputs = article.findAll("input");
    function namedInput(name: string) {
      const input = inputs.find(({ element }) => element.getAttribute("aria-label") === name
        || Array.from(element.labels ?? []).some(label => label.textContent?.trim() === name));
      if (!input) throw new Error(`Missing signal input: ${name}`);
      return input;
    }
    expect(article.find("input[type='number']").exists()).toBe(false);
    return { price: namedInput("实际成交价（元）"), button: article.get("button"), request, wrapper };
  }

  it("按成交价一次同步全部授权数量，展示回执及持仓变化", async () => {
    const { price, button, request, wrapper } = await readySignal();
    expect(price.element.value).toBe("");
    await price.setValue("39.65");
    expect(button.text()).toBe("已在交易软件买入，同步 500 股");
    expect(button.attributes("disabled")).toBeUndefined();
    await Promise.all([button.trigger("click"), button.trigger("click")]);
    await flushPromises();
    const writes = request.mock.calls.filter(([url]) => url.endsWith("/simulated-trades"));
    expect(writes).toHaveLength(1);
    expect(writes[0]![1]).toStrictEqual({ planVersionId: version.id, causeId: "ordinary-1",
      expectedCauseRevision: 2, expectedInventoryRevision: 3, quantity: 500, actualPriceFen: 3965 });
    expect(wrapper.text()).toContain("100 股 → 600 股");
    expect(wrapper.text()).toContain("simulation-1");
    expect(wrapper.text()).toContain("实际成交价");
    expect(wrapper.find(".daily-signal button").exists()).toBe(false);
  });

  it.each(["27.99", "52.01", "39.651", "0", "-1"])("价格 %s 元无效时禁用同步", async yuan => {
    const { price, button, request } = await readySignal();
    await price.setValue(yuan);
    expect(button.attributes("disabled")).toBeDefined();
    await button.trigger("click");
    expect(request.mock.calls.filter(([, body]) => body !== undefined)).toHaveLength(0);
  });

  it.each(["28", "52"])("恰好偏离行情价 30% 时允许同步 %s 元", async yuan => {
    const { price, button } = await readySignal();
    await price.setValue(yuan);
    expect(button.attributes("disabled")).toBeUndefined();
  });

  it("清空成交价时省略 actualPriceFen 并标明采用行情价", async () => {
    const { price, button, request, wrapper } = await readySignal();
    await price.setValue("39.65");
    await price.setValue("");
    await button.trigger("click");
    await flushPromises();
    const writes = request.mock.calls.filter(([url]) => url.endsWith("/simulated-trades"));
    expect(writes).toHaveLength(1);
    expect(writes[0]![1]).toStrictEqual({ planVersionId: version.id, causeId: "ordinary-1",
      expectedCauseRevision: 2, expectedInventoryRevision: 3, quantity: 500 });
    expect(wrapper.text()).toContain("行情价");
  });

  it("市场联动只允许同步冻结的完整数量", async () => {
    const { price, button, request } = await readySignal(true);
    expect(button.text()).toBe("已在交易软件买入，同步 300 股");
    expect(price.element.disabled || price.element.readOnly).toBe(false);
    expect(button.attributes("disabled")).toBeUndefined();
    await button.trigger("click");
    await flushPromises();
    const writes = request.mock.calls.filter(([url]) => url.endsWith("/simulated-trades"));
    expect(writes).toHaveLength(1);
    expect(writes[0]![1]).toStrictEqual({ planVersionId: version.id, causeId: "ordinary-1",
      expectedCauseRevision: 2, expectedInventoryRevision: 3, quantity: 300 });
  });

  it("风险减仓只有完整价量授权，不允许输入部分成交数量", async () => {
    const request = fixture({ status: "CURRENT", snapshot: {
      planVersionId: version.id, signals: [], risks: [], dataBlockers: [],
      riskAction: { status: "RISK_EXIT", causeId: "risk-1", causeRevision: 4, coreQty: 100,
        tacticalQty: 100, unavailableCoreQty: 0, unavailableTacticalQty: 300 },
    } }, true);
    const wrapper = mount(DailyOperationsPanel, { props: { version, request: apiRequest(request) } });
    await flushPromises();
    const actions = wrapper.get(".daily-runtime");
    expect(actions.findAll("input[type='number']")).toHaveLength(0);
    await actions.get("input[inputmode='decimal']").setValue("39.65");
    const button = actions.findAll("button").find(item => item.text() === "确认一次模拟风险减仓200股")!;
    expect(button.attributes("disabled")).toBeUndefined();
    await button.trigger("click");
    await flushPromises();
    const writes = request.mock.calls.filter(([url]) => url.endsWith("/simulated-trades"));
    expect(writes).toHaveLength(1);
    expect(writes[0]![1]).toStrictEqual({ planVersionId: version.id, causeId: "risk-1",
      expectedCauseRevision: 4, expectedInventoryRevision: 3, quantity: 200, actualPriceFen: 3965 });
  });

  it("提醒页查看计划链接直达该版本的同步面板", async () => {
    const at = "2026-09-22T10:00:00+08:00";
    const current: DailyAlertCenterView = {
      activationRevision: 1, causeId: "ordinary-1", confirmedTradeDate: "2026-09-18",
      createdAt: at, currentActionable: true, dedupKey: "a".repeat(64), evaluatedAt: at,
      eventId: "event-1", evidence: [], executionDate: "2026-09-22", messageText: "买入提醒",
      name: "离线计划", nextStep: "CONFIRM_SIMULATED_TRADE", payloadSchemaVersion: "daily-simulation-alert-v1",
      planHash: "b".repeat(64), planId: "daily-plan", planVersion: 1, planVersionId: version.id,
      quantity: 300, reviewId: "review-1", revision: 1, riskScope: null, sequence: 1,
      severity: "ACTION", signalType: "BUY", simulatedQty: 0, symbol: version.symbol, tradingDate: "2026-09-22",
    };
    const query = { acknowledged: null, endAt: null, limit: 20, offset: 0, signalType: null,
      startAt: null, symbol: null };
    const wrapper = mount(AlertTable, { props: { busy: false, pendingAcknowledgements: new Set<string>(),
      query, page: { ...query, total: 1, items: [current] } } });
    expect(wrapper.get("a[data-daily-plan]").attributes("href")).toBe(`/plans/${version.id}#daily-operations`);
    const panel = mount(DailyOperationsPanel, { props: { version, request: apiRequest(fixture()) } });
    await flushPromises();
    expect(panel.get(".daily-operations").attributes("id")).toBe("daily-operations");
  });
});
