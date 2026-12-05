import { createHash, webcrypto } from "node:crypto";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { afterEach, expect, it, vi } from "vitest";
import { apiFetchKey } from "../../src/api/context";
import type {
  DailyFieldBinding, DailyMapping, SourceCoverageSummaryView, SourceObligationView,
} from "../../src/api/generated";
import PlanWorkbench from "../../src/components/plans/PlanWorkbench.vue";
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

function mountPlan(options: { blocked?: boolean; rejectConfirmation?: boolean; failFirstCoverage?: boolean } = {}) {
  let failFirstCoverage = options.failFirstCoverage;
  const obligations = [obligation(0, "MAPPED"), obligation(1, "CONTEXT_VERIFIED")];
  if (options.blocked) obligations.push(obligation(2, "UNRESOLVED"), obligation(3, "CONFLICT"), obligation(4, "UNSUPPORTED"));
  const symbol = "600000.SH";
  const plan = { schema_version: 5, execution_mode: "CONDITION_PLAN", execution_version: "condition-plan-v1",
    plan_id: "volume-plan", version: 1, symbol, name: "缩量计划", position: { max_qty: 300 } };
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
  const activationState = () => ({ active, planVersionId: active ? versionId : null,
    revision: active ? 4 : 3, symbol, changedAt: when });
  const fetcher: typeof fetch = async (url, init) => {
    const { pathname, searchParams } = new URL(String(url), "http://localhost");
    const body = JSON.parse(String(init?.body ?? "{}"));
    if (pathname.endsWith("/plan-editor-schema")) return json({ candidateSchema: {}, operationSchemas: {} });
    if (pathname.endsWith("/ai-runtime")) return json({ providerId: versionId, configured: true, enabled: true, displayName: "离线" });
    if (pathname.endsWith("/plan-versions")) return json({ items: [], total: 0, limit: 100, offset: 0 });
    if (pathname.endsWith("/plan-versions/" + versionId)) {
      return json({ id: versionId, planId: plan.plan_id, version: 1, symbol, planJson, sourceText: source,
        planHash: digest(planJson), sourceHash: digest(source), contentHash: digest("content"), reviewEvidenceHash: digest("review"),
        reviewId: reviewed ? reviewId : null, reviewRevision: Number(reviewed), dailyMapping: mapping, dailyIssues: [],
        status: active ? "ACTIVE" : "DRAFT", canActivate: reviewed, revision: 0, createdAt: when, sourceCoverage: summary() });
    }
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

it("汇总后续页的三个阻断，显示数量并禁用批准", async () => {
  const { wrapper, approve, authorityCalls } = mountPlan({ blocked: true });
  await vi.waitFor(() => expect(wrapper.text()).toContain("仍有 3 处需处理"));
  expect(wrapper.text()).toContain(lines[2]);
  expect(wrapper.text()).toContain(lines[3]);
  expect(wrapper.text()).toContain(lines[4]);
  expect(approve()?.element.disabled).toBe(true);
  expect(authorityCalls).toEqual([]);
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
