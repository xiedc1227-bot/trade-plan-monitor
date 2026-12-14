import { createHash, webcrypto } from "node:crypto";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { afterEach, expect, it, vi } from "vitest";
import { apiFetchKey } from "../../src/api/context";
import type {
  DailyFieldBinding, DailyMapping, SourceCoverageSummaryView, SourceObligationView,
} from "../../src/api/generated";
import PlanWorkbench from "../../src/components/plans/PlanWorkbench.vue";
import PlanSourceExtraction from "../../src/components/plans/PlanSourceExtraction.vue";
import ExtractionEvidence from "../../src/components/plans/ExtractionEvidence.vue";
import ReviewRuleList from "../../src/components/plans/ReviewRuleList.vue";
import { reviewRules } from "../../src/components/plans/reviewRules";
import { summarizeAiReview } from "../../src/components/plans/aiReviewSummary";

const versionId = "00000000-0000-4000-8000-000000000001";
const reviewId = "00000000-0000-4000-8000-000000000002";
const v2 = "source-coverage-rules-v2";
const ratio = "ordinary_rules[0].condition.ratio";
const ratioReason = "以过去五日均量的 0.8 倍为上限";
const contextReason = "记录昨日走势";
const when = "2026-12-05T10:00:00+08:00";
const lines = ["回踩时明显缩量。", "昨日市场交投清淡。", "仍不当天追买。", "新阈值待定。", "缺少技术条件。"];
const source = lines.join("\n");
const digest = (s: string) => createHash("sha256").update(s).digest("hex");

function obligation(i: number, state: SourceObligationView["serverState"]): SourceObligationView {
  const excerpt = lines[i]!;
  const context = i === 1;
  const reason = context ? contextReason : ratioReason;
  return {
    version: "source-obligation-v1", rulesVersion: v2, sourceHash: digest(source),
    obligationId: digest("obligation-" + i), clauseId: "c" + i,
    start: source.indexOf(excerpt), end: source.indexOf(excerpt) + excerpt.length, excerpt,
    kind: context ? "CONTEXT" : "PREDICATE", scope: context ? "PLAN" : "BUY",
    serverState: state, paths: i === 0 ? [ratio] : [],
    semanticsJson: i > 1 ? null : JSON.stringify({
      treatment: context ? "AI_ACCEPTED_CONTEXT" : "AI_PROPOSED_QUANTIFICATION", reason,
    }),
    groupId: null, relationIds: [], humanSupplements: [],
    mappingProposal: {
      proposedDisposition: context ? "CONTEXT" : "POLICY", semanticRole: context ? "COMMENTARY" : "DIRECTIVE",
      reason, proposedPaths: i === 0 ? [ratio] : [],
    },
  };
}

const proposal: DailyFieldBinding = {
  origin: "AI_PROPOSED", path: ratio, value: "0.8", unit: "RATIO", clause_ids: ["c0"], supplement_id: null,
};

it("把 AI_ACCEPTED_CONTEXT 归入 AI 判为不需监控并显示逐句理由", () => {
  const summary = summarizeAiReview([obligation(1, "CONTEXT_VERIFIED"), obligation(0, "MAPPED")], []);
  expect(summary.notMonitored).toEqual([{ excerpt: lines[1], reason: contextReason }]);
});

it("将缺失参数定位到唯一原句，多个来源共用字段时保留参数路径", () => {
  const first = obligation(0, "MAPPED");
  const issue = { path: "ordinary_rules.0.condition.ratio", code: "PLAN_PARAMETER_REQUIRED",
    message: "Missing value", start: null, end: null };
  const single = summarizeAiReview([first], [], [issue]);
  expect(single.blockers[0]!.excerpt).toBe(lines[0]);
  expect(single.blockers[0]!.reason).toContain("请补齐参数 " + ratio);
  const another = { ...obligation(2, "MAPPED"), paths: [ratio] };
  expect(summarizeAiReview([first, another], [], [issue]).blockers[0]!.excerpt).toBe(ratio);
});

it("只把 AI_PROPOSED 归入 AI 补充的参数，显示原值和补充理由", () => {
  const interpreted: DailyFieldBinding = { ...proposal, origin: "SOURCE_INTERPRETATION",
    path: "ordinary_rules[0].condition.offset", value: 0 };
  const summary = summarizeAiReview([obligation(0, "MAPPED")], [proposal, interpreted]);
  expect(summary.aiSupplements).toEqual([{ path: ratio, value: "0.8", reason: ratioReason }]);
});

const wrappers: VueWrapper[] = [];
afterEach(() => {
  wrappers.splice(0).forEach(w => w.unmount());
  vi.unstubAllGlobals();
});

function mountPlan(options: { blocked?: boolean; rejectConfirmation?: boolean; failFirstCoverage?: boolean;
  replacement?: boolean; staleRuntime?: boolean; changedActivation?: boolean } = {}) {
  let failFirstCoverage = options.failFirstCoverage;
  const obligations = [obligation(0, "MAPPED"), obligation(1, "CONTEXT_VERIFIED")];
  if (options.blocked) obligations.push(obligation(2, "UNRESOLVED"), obligation(3, "CONFLICT"), obligation(4, "UNSUPPORTED"));
  const symbol = "600000.SH";
  const plan = { schema_version: 5, execution_mode: "CONDITION_PLAN", execution_version: "condition-plan-v1",
    ordinary_rules: [{ side: "BUY", quantity: 500, confirmation: { kind: "OFFICIAL_DAILY_CLOSE" },
      execution_window: "NEXT_EXCHANGE_SESSION_ONLY",
      condition: { type: "DAILY_VOLUME_RATIO", baseline: "MEAN", window: 5, comparator: "LTE", ratio: "0.8" } }],
    plan_id: "volume-plan", version: options.replacement ? 2 : 1, symbol, name: "缩量计划", position: { max_qty: 900 } };
  const previousId = "00000000-0000-4000-8000-000000000003";
  const previousJson = JSON.stringify({ ...plan, version: 1, ordinary_rules: [
    { ...plan.ordinary_rules[0], rule_id: "entry" },
    { ...plan.ordinary_rules[0], rule_id: "add", quantity: 300,
      independent_signal: { mode: "AFTER_RULE_COMPLETED", prior_rule_id: "entry" } },
  ] });
  if (options.replacement) plan.ordinary_rules = [{ ...plan.ordinary_rules[0]!, side: "SELL", quantity: 200 }];
  const planJson = JSON.stringify(plan);
  const mapping: DailyMapping = { mapping_version: "daily-mapping-v1", candidate_content_hash: digest("content"),
    clauses: obligations.map(row => ({ clause_id: row.clauseId, start: row.start, end: row.end,
      excerpt: row.excerpt, disposition: row.mappingProposal!.proposedDisposition,
      reason: row.mappingProposal!.reason, paths: row.paths })), bindings: [proposal], supplements: [] };
  let reviewed = false, active = false;
  const authorityCalls: { path: string; body: Record<string, unknown> }[] = [];
  function summary(): SourceCoverageSummaryView {
    return {
      authorityGranted: false, status: options.blocked ? "BLOCKED" : "COMPLETE", coverageComplete: !options.blocked,
      canConfirmReview: !options.blocked && !reviewed, currentReviewBound: reviewed,
      reviewState: options.blocked ? "NEEDS_REVIEW" : reviewed ? "CURRENT" : "UNCONFIRMED",
      reason: options.blocked ? "SOURCE_COVERAGE_REQUIRED" : null, origin: "AI_NEW", automaticFidelityVerified: false,
      rulesVersion: v2, candidatePlanHash: digest(planJson), sourceHash: digest(source), mappingHash: digest("mapping"),
      contentHash: digest("content"), originalReviewEvidenceHash: digest("review"), coverageEvidenceHash: digest("coverage"),
      coverageBundleHash: digest("bundle"), normalizationHash: digest("normalization"), coverageRevision: 1,
      reviewId: reviewed ? reviewId : null, reviewRevision: Number(reviewed), coverageReviewReceiptHash: reviewed ? digest("receipt") : null,
      obligationCount: obligations.length, totalRows: obligations.length, issueCount: 0, normalizationChangeCount: 0,
    };
  }
  const json = (body: unknown, status = 200) => new Response(JSON.stringify(body),
    { status, headers: { "Content-Type": "application/json" } });
  const activationState = () => ({ active: active || !!options.replacement,
    planVersionId: active ? versionId : options.replacement ? previousId : null,
    revision: active || reviewed && options.changedActivation ? 4 : 3, symbol, changedAt: when });
  const inventory = { symbol, revision: 7, known: true, totalQty: 900, coreQty: 100, tacticalQty: 800,
    sellableCore: 100, sellableTactical: 500 };
  const fetcher: typeof fetch = async (url, init) => {
    const { pathname, searchParams } = new URL(String(url), "http://localhost");
    const body = JSON.parse(String(init?.body ?? "{}"));
    if (pathname.endsWith("/plan-editor-schema")) return json({ candidateSchema: {}, operationSchemas: {} });
    if (pathname.endsWith("/ai-runtime")) return json({ providerId: versionId, configured: true, enabled: true, displayName: "离线" });
    if (pathname.endsWith("/plan-versions")) return json({ items: [], total: 0, limit: 100, offset: 0 });
    if (pathname.endsWith("/plan-versions/" + versionId)) {
      return json({ id: versionId, planId: plan.plan_id, version: plan.version, symbol, planJson, sourceText: source,
        planHash: digest(planJson), sourceHash: digest(source), contentHash: digest("content"), reviewEvidenceHash: digest("review"),
        reviewId: reviewed ? reviewId : null, reviewRevision: Number(reviewed), dailyMapping: mapping, dailyIssues: [],
        status: active ? "ACTIVE" : "DRAFT", canActivate: reviewed, revision: 0, createdAt: when, sourceCoverage: summary() });
    }
    if (pathname.endsWith("/plan-versions/" + previousId)) {
      return json({ id: previousId, planId: plan.plan_id, version: 1, symbol, planJson: previousJson, sourceText: source,
        planHash: digest(previousJson), sourceHash: digest(source), contentHash: digest("previous"), reviewEvidenceHash: digest("ref"),
        reviewId, reviewRevision: 1, dailyMapping: { ...mapping, candidate_content_hash: digest("previous") }, dailyIssues: [],
        status: "ACTIVE", canActivate: true, revision: 1, createdAt: when });
    }
    if (pathname.endsWith("/simulation-position-inventory")) return json({ status: "CURRENT", symbol, snapshot: inventory });
    if (pathname.endsWith("/plan-runtime/" + symbol)) return json({ status: "CURRENT", symbol, snapshot: {
      planVersionId: previousId, symbol, activationRevision: 3, contentHash: digest("previous"), reviewId, evaluatedAt: when,
      inventory: { ...inventory, revision: options.staleRuntime ? 6 : 7 },
      signals: [
        { signalId: "used", reviewId, ruleId: "entry", state: "SIMULATED", planVersionId: previousId, side: "BUY", plannedQty: 500 },
        { signalId: "old-signal", reviewId, ruleId: "add", state: "READY", planVersionId: previousId, side: "BUY", plannedQty: 300 },
      ],
      risks: [{ status: "CONFIRMED", kind: "ORDINARY_TECHNICAL", scopeEvidence: "保留底仓", targetCoreQty: 100, targetTacticalQty: 0 }],
    } });
    if (pathname.endsWith("/plan-review-previews")) return json({ candidateJson: planJson, supplementRevision: 0,
      review: { content_hash: digest("content"), source_hash: digest(source), evidence_hash: digest("review"), mapping, issues: [] } });
    if (pathname.includes("/plan-activation-states/")) return json(activationState());
    if (pathname.endsWith("/source-coverage")) {
      if (failFirstCoverage && !searchParams.has("cursor")) {
        failFirstCoverage = false;
        return json({ error: { code: "READ_FAILED", message: "offline fixture", details: [] } }, 500);
      }
      const second = searchParams.get("cursor") === "page-two";
      const slice = second ? obligations.slice(1) : obligations.slice(0, 1);
      return json({ authorityGranted: false, planVersionId: versionId, summary: summary(),
        limit: Number(searchParams.get("limit") ?? "50"), totalRows: obligations.length, returnedCount: slice.length,
        nextCursor: second ? null : "page-two",
        items: slice.map((entry, i) => ({ kind: "OBLIGATION", rowIndex: i + Number(second), obligation: entry })) });
    }
    if (pathname.endsWith("/plan-review-confirmations")) {
      authorityCalls.push({ path: pathname, body });
      if (options.rejectConfirmation) return json({ error: { code: "CONFLICT", message: "审核依据已改变", details: [] } }, 409);
      reviewed = true;
      return json({ canActivate: true, revision: 1 });
    }
    if (pathname.endsWith("/plan-activations")) {
      authorityCalls.push({ path: pathname, body });
      active = true;
      return json(activationState());
    }
    throw new Error("Unexpected fixture request " + pathname);
  };
  vi.stubGlobal("crypto", webcrypto);
  const wrapper = mount(PlanWorkbench, { props: { planVersionId: versionId }, global: {
    provide: { [apiFetchKey as symbol]: fetcher }, stubs: {
      PlanSourceExtraction: true, PlanSourceReview: true, PlanFieldEditor: true, PlanReadiness: true,
      PlanSimulationPanel: true, SourceCoverageReview: true, PlanExceptionPermissions: true,
      P2PolicyReview: true, P3PolicyReview: true,
    },
  } });
  wrappers.push(wrapper);
  const approve = () => wrapper.findAll("button").find(b => b.text() === "批准并启用");
  return { wrapper, approve, authorityCalls };
}

it("换版前展示两笔旧买入、新卖出与现有 900 股，区分普通信号和风险义务", async () => {
  const { wrapper, approve, authorityCalls } = mountPlan({ replacement: true });
  await vi.waitFor(() => expect(approve()?.element.disabled).toBe(false));
  const preview = wrapper.get(".replacement").text();
  expect(preview).toContain("当前启用 v1");
  expect(preview).toContain("本次候选 v2");
  expect(preview).toContain("买入 · 500 股");
  expect(preview).toContain("买入 · 300 股");
  expect(preview).toContain("须先整笔同步 entry");
  expect(preview).toContain("卖出 · 200 股");
  expect(preview).toContain("保留总持仓 900 股");
  expect(preview).toContain("核心仓 100 股、机动仓 800 股");
  expect(preview).toContain("old-signal");
  expect(preview).not.toContain("used");
  expect(preview).toContain("已确认，待履行");
  expect(authorityCalls).toHaveLength(0);
  await approve()!.trigger("click");
  await vi.waitFor(() => expect(wrapper.find(".replacement").exists()).toBe(false));
  expect(authorityCalls.map(call => call.path)).toEqual(["/api/v1/plan-review-confirmations", "/api/v1/plan-activations"]);
});

it("评估滞后于持仓时显示最新持仓，隐藏旧授权和风险结论", async () => {
  const { wrapper, approve } = mountPlan({ replacement: true, staleRuntime: true });
  await vi.waitFor(() => expect(approve()?.element.disabled).toBe(false));
  const preview = wrapper.get(".replacement").text();
  expect(preview).toContain("保留总持仓 900 股");
  expect(preview).toContain("旧信号与风险状态需重新核对");
  expect(preview).not.toContain("old-signal");
  expect(preview).not.toContain("已确认，待履行");
});

it("审核中另一个页面切换启用修订后，不能用未展示的新修订直接换版", async () => {
  const { wrapper, approve, authorityCalls } = mountPlan({ replacement: true, changedActivation: true });
  await vi.waitFor(() => expect(approve()?.element.disabled).toBe(false));
  await approve()!.trigger("click");
  await vi.waitFor(() => expect(wrapper.text()).toContain("本次未换版"));
  expect(authorityCalls.map(call => call.path)).toEqual(["/api/v1/plan-review-confirmations"]);
});

it("汇总后续页的三个阻断，显示数量并禁用批准", async () => {
  const { wrapper, approve, authorityCalls } = mountPlan({ blocked: true });
  await vi.waitFor(() => expect(wrapper.text()).toContain("仍有 3 处需处理"));
  expect(wrapper.text()).toContain(lines[2]);
  expect(wrapper.text()).toContain(lines[3]);
  expect(wrapper.text()).toContain(lines[4]);
  expect(wrapper.text()).toContain("尚未明确对应规则");
  expect(wrapper.text()).toContain("原文与规则存在冲突");
  expect(wrapper.text()).toContain("当前尚不支持");
  expect(approve()?.element.disabled).toBe(true);
  expect(authorityCalls).toEqual([]);
});

it("只展示与本版已核对原文匹配的规则，编辑来源后撤下旧摘要与批准操作", async () => {
  const { wrapper, approve, authorityCalls } = mountPlan();
  await vi.waitFor(() => expect(approve()?.element.disabled).toBe(false));
  const row = wrapper.get(".review-rule");
  expect(row.get("blockquote").text()).toBe(lines[0]);
  expect(row.text()).toContain("买入 · 500 股");
  expect(row.text()).toContain("正式日线收盘确认");
  expect(row.text()).toContain("下一交易日");
  wrapper.getComponent(PlanSourceExtraction).vm.$emit("sourceChange", "新计划");
  await flushPromises();
  expect(wrapper.find(".ai-review-summary").exists()).toBe(false);
  expect(approve()).toBeUndefined();
  expect(authorityCalls).toEqual([]);
});

it("逐条对应买入、卖出与观察原文，区分价格单位、边界、确认周期和执行窗口", () => {
  const text = "🧭收盘高于10元买500股。5分钟收盘在12至13元卖200股。低于9元时只提醒。";
  const paths = ["ordinary_rules[0].condition", "ordinary_rules[1].quantity", "alert_rules[0].condition"];
  let start = 0;
  const clauses: DailyMapping["clauses"] = text.match(/[^。]+。/gu)!.map((excerpt, i) => {
    const end = start + Array.from(excerpt).length;
    const clause = { clause_id: "c" + i, disposition: "POLICY" as const, reason: "原文条件",
      start, end, excerpt, paths: [paths[i]!] };
    start = end;
    return clause;
  });
  const mapping: DailyMapping = { candidate_content_hash: digest(text), mapping_version: "daily-mapping-v1",
    clauses, supplements: [], bindings: [] };
  const bar = { kind: "COMPLETED_BAR_CLOSE", timeframe_minutes: 5 };
  const candidate = {
    ordinary_rules: [
      { side: "BUY", quantity: 500, confirmation: { kind: "OFFICIAL_DAILY_CLOSE" },
        execution_window: "NEXT_EXCHANGE_SESSION_ONLY", condition: { type: "DAILY_PRICE_COMPARE",
          field: "close", offset: 0, comparator: "GT", reference: { mode: "FIXED", value: "1000", unit: "FEN" } } },
      { side: "SELL", quantity: 200, confirmation: bar, execution_window: "CURRENT_SESSION",
        condition: { type: "MINUTE_CLOSE_IN_RANGE", low_fen: 1200, high_fen: 1300, include_low: true, include_high: false } },
    ], alert_rules: [{ confirmation: bar, condition: { type: "MINUTE_CLOSE_BELOW", price_fen: 900 } }],
  };
  const rules = reviewRules(candidate, mapping, text);
  const wrapper = mount(ReviewRuleList, { props: { rules } });
  wrappers.push(wrapper);
  const rows = wrapper.findAll("article");
  expect(rows.map(row => row.get("blockquote").text())).toEqual(clauses.map(c => c.excerpt));
  expect(rows[0]!.text()).toContain("收盘价 > 10.00 元");
  expect(rows[1]!.text()).toContain("卖出 · 200 股");
  expect(rows[1]!.text()).toContain("≥ 12.00 元 且 < 13.00 元");
  expect(rows[1]!.text()).toContain("完整5分钟收盘确认");
  expect(rows[1]!.text()).toContain("当前交易时段");
  expect(rows[2]!.text()).toContain("仅观察提醒");
  expect(rows[2]!.text()).toContain("不产生买卖信号");
  expect(rows[2]!.text()).toContain("< 9.00 元");
  expect(reviewRules(candidate, mapping, "已改" + text).every(r => !r.sources.length)).toBe(true);
});

const severeClose = {
  kind: "SEVERE_TECHNICAL", evidence_mode: "STRUCTURE_AND_DETERIORATION",
  involves_core: true, target_core_qty: 0, target_tactical_qty: 0,
  condition: { type: "DAILY_PRICE_COMPARE", field: "close", offset: 0, comparator: "LT",
    reference: { mode: "FIXED", unit: "FEN", value: "1025" } },
};

it("区分计划持续有效、收盘确认及单次清仓仅下一交易日有效", async () => {
  const candidate = {
    activation: { mode: "FROM_TRADING_DAY", trading_day: "2026-12-09" },
    alert_rules: [{ kind: "RISK_ALERT", confirmation: { kind: "OFFICIAL_DAILY_CLOSE" },
      condition: severeClose.condition }],
    risk_branches: [{ ...severeClose, execution_window: "NEXT_EXCHANGE_SESSION_ONLY" }],
  };
  const wrapper = mount(ReviewRuleList, { props: { rules: reviewRules(candidate) } });
  wrappers.push(wrapper);
  expect(wrapper.text().match(/自 2026-12-09 起持续有效/g)).toHaveLength(1);
  const [alert, risk] = wrapper.findAll("article");
  expect(alert!.text()).toContain("不产生买卖信号");
  expect(risk!.text()).toContain("卖出全部持仓");
  expect(risk!.text()).toContain("目标持仓 0 股");
  expect(risk!.text()).toContain("收盘价 < 10.25 元");
  expect(risk!.text()).toContain("一次正式日线收盘确认");
  expect(risk!.text()).toContain("仅下一交易日有效，过期不顺延");
  const single = { ...candidate, activation: { ...candidate.activation, mode: "TRADING_DAY" } };
  await wrapper.setProps({ rules: reviewRules(single) });
  expect(wrapper.text()).toContain("仅 2026-12-09 当日有效");
  expect(wrapper.text()).not.toContain("持续有效");
});

it("核对风险目标留仓量，不能把限定批次、保留仓位或缺失字段显示成全部清仓", () => {
  const rows = reviewRules({ risk_branches: [
    { ...severeClose, target_core_qty: 600, evidence_mode: "TWO_OFFICIAL_CLOSES" },
    { ...severeClose, holding_scope: { mode: "FROM_TRADE_DATE", trade_date: "2026-11-30" } },
    { ...severeClose, involves_core: false },
    { ...severeClose, target_tactical_qty: null },
  ] });
  expect(rows[0]!.shares).toContain("保留核心仓 600 股");
  expect(rows[0]!.confirmation).toBe("两次正式日线收盘确认");
  for (const row of rows) {
    expect(row.side).not.toContain("全部持仓");
    expect(row.window).not.toContain("不顺延");
  }
});

it("缺少价格、股数和执行窗口时不补默认值", () => {
  const [row] = reviewRules({ ordinary_rules: [{ side: "BUY", quantity: null, confirmation: null,
    execution_window: null, condition: { type: "MINUTE_CLOSE_BELOW", price_fen: null } }] },
  { candidate_content_hash: digest(source), mapping_version: "daily-mapping-v1", clauses: [], bindings: [], supplements: [] }, source);
  expect(row?.shares).toBe("股数待明确");
  expect(row?.condition).toContain("价格待明确");
  expect(row?.window).toBe("执行窗口待明确");
  expect(row?.confirmation).toBe("确认周期待明确");
});

it.each([["CLOSE", "收盘价"], ["HIGH", "最高价"], ["LOW", "最低价"]])("1 分钟 %s 阈值仅供观察", (field, label) => {
  const rules = reviewRules({ alert_rules: [{ kind: "RISK_ALERT",
    condition: { type: "MINUTE_PRICE_THRESHOLD", timeframe_minutes: 1, field, operator: "LTE", price_fen: 3950 },
    confirmation: { kind: "COMPLETED_BAR_CLOSE", timeframe_minutes: 1 } }] });
  const wrapper = mount(ReviewRuleList, { props: { rules } });
  wrappers.push(wrapper);
  const row = wrapper.get("article");
  expect(row.text()).toContain(`1 分钟${label} ≤ 39.50 元`);
  expect(row.text()).toContain("完整 1 分钟 K 线结束后确认");
  expect(row.text()).toContain("每个交易日仅首次满足时提醒");
  expect(row.text()).toContain("数据时间与延迟以提醒事件为准");
  expect(row.text()).toContain("不产生买卖信号");
  expect(row.text()).not.toContain("5分钟收盘确认");
  expect(row.find("button").exists()).toBe(false);
});

function quantityFailure(rows: [string, string][]) {
  const validationIssues = rows.map(([path, message]) => ({
    path, message, severity: "ERROR" as const, activationBlocking: true, code: "AI_POSITION_QTY_MISMATCH",
  }));
  const wrapper = mount(ExtractionEvidence, { props: {
    extraction: { id: versionId, providerId: reviewId, submittedAt: when, status: "INVALID_OUTPUT", validationIssues },
  } });
  wrappers.push(wrapper);
  return wrapper.get('[role="alert"]');
}

it("持仓数量提取出错时逐项核对原文股数和提取股数，仅展示一次拦截结果", () => {
  const rows: [string, string][] = [
    ["position.max_qty", "持仓上限不一致。原文 1600 股，AI 提取 160000 股。"],
    ["position.current_qty", "当前持仓不一致。原文 800 股，AI 提取 80000 股。"],
    ["position.core_qty", "核心仓不一致。原文 800 股，AI 提取 80000 股。"],
  ];
  const alert = quantityFailure(rows);
  expect(alert.findAll("li").map(row => row.text())).toEqual(rows.map(([, message]) => message));
  expect(alert.text().match(/已拦截，未生成草稿，未变更持仓/g)).toHaveLength(1);
  expect(alert.text()).not.toMatch(/自动|缩放|换算|未保存为可执行规则/);
  expect(alert.find('[data-testid="retry-extraction"]').exists()).toBe(true);
});

it("按股展示 0 和最大安全整数，拒绝字段不符、超范围或夹带模型文本的差异", () => {
  const valid = "机动仓不一致。原文 0 股，AI 提取 9007199254740991 股。";
  const zero = "持仓上限不一致。原文 1600 股，AI 提取 0 股。";
  const alert = quantityFailure([
    ["position.tactical_qty", valid], ["position.max_qty", zero],
    ["position.core_qty", "核心仓不一致。原文 1 股，AI 提取 9007199254740992 股。"],
    ["position.current_qty", "当前持仓不一致。原文 2 股，AI 提取 3 股。模型内容"],
    ["模型路径", "模型错误"], ["position.core_qty", "持仓上限不一致。原文 600 股，AI 提取 10 股。"],
  ]);
  expect(alert.text()).toContain(valid);
  expect(alert.text()).toContain(zero);
  expect(alert.text()).not.toMatch(/模型内容|模型路径|模型错误|9007199254740992|600 股，AI 提取 10 股/);
});

it("全部清仓被误提取为留仓时明确说明两个仓位的退出目标和阻断结果", () => {
  const wrapper = mount(ExtractionEvidence, { props: {
    sourceText: "下一交易日卖出全部持仓。", extraction: { id: versionId, providerId: reviewId, submittedAt: when,
      status: "INVALID_OUTPUT", validationIssues: [{ activationBlocking: true, severity: "ERROR",
        path: "risk_branches[0].target_core_qty", code: "AI_FULL_EXIT_TARGET_MISMATCH",
        message: "Full exit target mismatch" }] },
  } });
  wrappers.push(wrapper);
  const alert = wrapper.get('[role="alert"]');
  expect(alert.text()).toContain("卖出全部持仓");
  expect(alert.text()).toContain("模型返回了保留股数");
  expect(alert.text()).toContain("清仓后核心仓和机动仓都应为 0 股");
  expect(alert.text()).toContain("未生成草稿");
  expect(alert.text()).not.toContain("Full exit target mismatch");
  expect(alert.get("code").text()).toContain("AI_FULL_EXIT_TARGET_MISMATCH");
});

it("逐笔触达缺少数据时仅展示码点位置与子句哈希都匹配的失败原句", async () => {
  vi.stubGlobal("crypto", webcrypto);
  const prefix = "🧭\n", excerpt = "盘中逐笔触达10元立即提醒。";
  const start = Array.from(prefix).length, end = start + Array.from(excerpt).length;
  const hash = digest(`plan-source-clause-v1\0${start}\0${end}\0${excerpt}`).slice(0, 16);
  const wrapper = mount(ExtractionEvidence, { props: {
    sourceText: prefix + excerpt, extraction: { id: versionId, providerId: reviewId, submittedAt: when,
      status: "INVALID_OUTPUT", validationIssues: [{ activationBlocking: true, severity: "ERROR",
        path: `source.clause-${hash}[${start}-${end}]`, code: "AI_TRADE_TOUCH_UNAVAILABLE", message: "Data unavailable" }] },
  } });
  wrappers.push(wrapper);
  await vi.waitFor(() => expect(wrapper.get("blockquote").text()).toBe(excerpt));
  expect(wrapper.text()).toContain("缺少可验证的逐笔成交数据");
  expect(wrapper.text()).toContain("无法用日线或 5 分钟收盘代替");
  await wrapper.setProps({ sourceText: prefix + excerpt.replace("10", "12") });
  await flushPromises();
  expect(wrapper.find("blockquote").exists()).toBe(false);
});

it.each([false, true])("点击批准按顺序提交，并在确认失败时停止（失败=%s）", async rejectConfirmation => {
  const { wrapper, approve, authorityCalls } = mountPlan({ rejectConfirmation });
  await vi.waitFor(() => expect(approve()?.element.disabled).toBe(false));
  expect(wrapper.text()).toContain(contextReason); // Only the second page contains this reason.
  expect(wrapper.text()).toContain("0.8");
  expect(wrapper.text()).toContain(ratioReason);
  expect(authorityCalls).toEqual([]);
  await approve()!.trigger("click");
  if (!rejectConfirmation) await vi.waitFor(() => expect(authorityCalls).toHaveLength(2));
  await flushPromises();
  const confirm = "/api/v1/plan-review-confirmations", activate = "/api/v1/plan-activations";
  expect(authorityCalls.map(c => c.path)).toEqual(rejectConfirmation ? [confirm] : [confirm, activate]);
  expect(authorityCalls[0]!.body).toMatchObject({ planVersionId: versionId, expectedRevision: 0,
    coverageEvidenceHash: digest("coverage"), coverageRulesVersion: v2 });
  if (!rejectConfirmation) expect(authorityCalls[1]!.body).toMatchObject({
    planVersionId: versionId, reviewId, reviewRevision: 1, expectedRevision: 3,
  });
});

it("摘要在首页读取失败时显示错误，并可从摘要重试后核对全部分页", async () => {
  const { wrapper, approve, authorityCalls } = mountPlan({ failFirstCoverage: true });
  const summary = () => wrapper.get("section.ai-review-summary");
  await vi.waitFor(() => expect(summary().get('[role="alert"]').text()).toContain("请重试"));
  expect(approve()?.element.disabled).toBe(true);
  const retry = summary().findAll("button").find(button => button.text() === "重新读取审核摘要");
  expect(retry).toBeDefined();
  await retry!.trigger("click");
  await vi.waitFor(() => expect(approve()?.element.disabled).toBe(false));
  expect(summary().find('[role="alert"]').exists()).toBe(false);
  expect(summary().text()).toContain(contextReason);
  expect(authorityCalls).toEqual([]);
});
