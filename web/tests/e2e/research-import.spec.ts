import type { Page } from "@playwright/test";
import { createServer, type ViteDevServer } from "vite";
import { expect, test } from "./fixtures";
import { dailyCloseDashboard, runtimeHealth } from "../fixtures/runtimeStatus";
import { overviewFixture } from "../fixtures/indexOverview";
import sample from "../fixtures/researchReport.json" with { type: "json" };
import { extractionFixture, hash, ordinaryFixture, planFixture, sectionA, transferFixture, uid } from "../unit/researchImportFixture";

const { report, preview, history } = sample;
const { symbol, model, providerId, snapshot, asOf } = report;
const capabilities = { enabled: true, operations: sample.capabilities.operations.map(row => ({
  ...row, available: true, canImport: row.operation === "EXTRACT_PLAN", reasonCodes: [],
})) };
let server: ViteDevServer;
let origin: string;

test.beforeAll(async () => {
  server = await createServer({ configFile: "vite.config.ts", logLevel: "silent", cacheDir: "node_modules/.vite-research-import",
    server: { host: "127.0.0.1", port: 0, hmr: false } });
  await server.listen();
  const address = server.httpServer?.address();
  if (!address || typeof address === "string") throw new Error("Missing UI port");
  origin = "http://127.0.0.1:" + address.port;
});
test.afterAll(async () => { await server.close(); });

async function openWorkspace(page: Page, mode: "close" | "inclusive" | "ordinary" = "close") {
  const dashboard = dailyCloseDashboard();
  const { monitorContractVersion, sequence, runtimeGeneration, observedAt, runtimeStatus } = dashboard;
  const headers = { "X-Monitor-Contract-Version": "2" };
  const writes: string[] = [], modelCalls: string[] = [], external: string[] = [];
  const original = planFixture();
  if (mode === "inclusive") {
    original.risk_branches[0]!.condition.comparator = "LTE";
    original.alert_rules[0]!.condition.conditions[0]!.comparator = "GTE";
  }
  const { plan, transfer } = mode === "ordinary" ? ordinaryFixture() : { plan: original, transfer: transferFixture() };
  const { proposal } = transfer, position = transfer.position!;
  const jobs: Record<string, string> = { [uid(1)]: snapshot.snapshotId, [uid(2)]: report.reportId, [uid(3)]: proposal.proposalId };
  const ledger = { symbol, known: true, totalQty: position.currentQty, coreQty: position.coreQty, tacticalQty: position.tacticalQty, revision: 4, sellableCore: position.coreQty, sellableTactical: position.tacticalQty };
  const input = { symbol, providerId, position, modelBindingHash: proposal.modelBindingHash, tradeDate: report.tradeDate,
    reportId: report.reportId, reportHash: report.reportHash, templateHash: proposal.templateHash, templateVersion: proposal.templateVersion,
    candidates: proposal.rules, inputId: uid(7), inputHash: hash("pending"), status: "PENDING" };
  const confirmed = {
    ...input, inputId: proposal.inputId, inputHash: proposal.inputHash, previewHash: proposal.previewHash,
    status: "CONFIRMED", selectedCandidates: proposal.rules,
    excludedCandidateIds: [], requestBody: { model, max_tokens: 500, messages: [
      { role: "system", content: "根据证据选择候选" },
      { role: "user", content: JSON.stringify({ position, candidates: proposal.rules }) },
    ] },
  };
  let submitted = proposal.sectionA;
  await page.route("**/*", async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== origin) {
      external.push(url.href);
      return route.abort();
    }
    if (!url.pathname.startsWith("/api/v1/")) return route.continue();
    const path = url.pathname.slice("/api/v1/".length);
    const reply = (json: object, status = 200) => route.fulfill({ status, json });
    const queued = (jobId: string) => reply({ jobId, status: "QUEUED" }, 202);
    if (request.method() === "POST") {
      writes.push(path);
      expect(request.headers()["idempotency-key"]).toBeTruthy();
      const body = request.postDataJSON();
      if (path === "research/snapshots") {
        expect(body).toEqual({ symbol, allowFetch: false });
        return queued(uid(1));
      }
      if (path === "research/report-previews") return reply(preview);
      if (path === "research/reports") { modelCalls.push(path); return queued(uid(2)); }
      if (path === "research/plan-inputs") {
        expect(body).toMatchObject({ ...position, inventoryRevision: ledger.revision, positionSource: "REGISTERED" });
        return reply(input);
      }
      if (path === "research/plan-inputs/" + uid(7) + "/confirm") {
        expect(body.selectedCandidates.map((row: { priceFen: number }) => row.priceFen))
          .toEqual(mode === "ordinary" ? [950, 950] : [1125, 1588]);
        return reply(confirmed);
      }
      if (path === "research/proposals") {
        expect(body).toMatchObject({ providerId, inputId: proposal.inputId, previewHash: proposal.previewHash });
        modelCalls.push(path);
        return queued(uid(3));
      }
      if (path === "research/proposals/" + proposal.proposalId + "/prepare-import") {
        expect(body).toEqual({ providerId, proposalHash: proposal.proposalHash, modelBindingHash: transfer.modelBindingHash });
        return reply(transfer.source);
      }
      if (path === "plan-extractions") {
        modelCalls.push(path);
        submitted = body.sourceText;
        if (submitted.includes("11.24元")) original.risk_branches[0]!.condition.reference.value = "1124";
        expect(body).toEqual({ providerId, expectedRevision: 0, sourceText: submitted, researchImportId: transfer.source.importId });
        expect(submitted).not.toContain(proposal.sectionB);
        return reply({ kind: "PLAN_EXTRACTION", operationId: uid(8), status: "QUEUED", submittedAt: asOf }, 202);
      }
      const { preview: checked } = extractionFixture(providerId, submitted, plan);
      if (path === "plan-review-previews") {
        expect(body).toEqual({ candidateJson: checked.candidateJson, mapping: checked.review.mapping, sourceText: submitted });
        return reply(checked);
      }
      expect(path).toBe("plan-drafts");
      expect(body).toEqual({ planJson: checked.candidateJson, sourceText: submitted, dailyMapping: checked.review.mapping,
        expectedRevision: 14, extractionId: uid(8), basePlanVersionId: null, researchImportId: transfer.source.importId });
      return reply({ status: "DRAFT", canActivate: false, id: uid(9), planId: plan.plan_id, planJson: body.planJson, version: 1,
        symbol, planHash: hash(body.planJson), createdAt: asOf, sourceHash: hash(submitted), contentHash: checked.review.content_hash,
        dailyMapping: body.dailyMapping, sourceText: submitted, revision: 0, reviewId: null });
    }
    expect(request.method()).toBe("GET");
    if (path === "health") return route.fulfill({ headers, json: runtimeHealth() });
    if (path === "dashboard") return route.fulfill({ headers, json: dashboard });
    if (path === "market-indexes/overview") return reply(overviewFixture());
    if (path === "ai-runtime") return reply({ baseUrl: "https://example.invalid/", configured: true, enabled: true,
      displayName: "本地样本", maxInputChars: 50_000, maxOutputTokens: 4096, model, providerId, revision: 0 });
    if (path === "plan-editor-schema") return reply({ candidateSchema: { type: "object", properties: {} }, operationSchemas: {} });
    if (path === "plan-versions") return reply({ items: [], limit: 100, offset: 0, total: 0 });
    if (path === "research/capabilities") return reply(capabilities);
    if (path === "research/snapshots/" + snapshot.snapshotId) return reply(snapshot);
    if (path.startsWith("research/jobs/")) {
      const jobId = path.split("/").at(-1)!;
      return reply({ jobId, status: "SUCCEEDED", stage: "COMPLETE", resultId: jobs[jobId], errorCode: null, warnings: [] });
    }
    if (path === "research/reports") return reply(history);
    if (path === "research/reports/" + report.reportId) return reply(report);
    if (path === "research/proposals/" + proposal.proposalId) return reply(proposal);
    if (path === "charts/capabilities") return reply({ enhancedEnabled: false, canPrepare: false });
    if (path === "simulation-position-inventory") return reply({ status: "CURRENT", symbol, snapshot: ledger });
    if (path === "plan-runtime/" + symbol) return reply({ status: "INACTIVE", symbol, snapshot: null });
    if (path === "plan-extractions/" + uid(8)) return reply(extractionFixture(providerId, submitted, plan).extraction);
    expect(path).toBe("plan-activation-states/" + symbol);
    return reply({ active: false, changedAt: asOf, planVersionId: null, revision: 14, symbol });
  });
  await page.routeWebSocket(origin.replace("http:", "ws:") + "/ws/v1/monitor**", socket => {
    socket.send(JSON.stringify({ type: "heartbeat", monitorContractVersion, sequence, runtimeGeneration, observedAt, runtimeStatus }));
  });
  await page.goto(origin + "/plans");
  const panel = page.getByTestId("research-panel");
  const source = page.getByLabel("粘贴中文计划原文", { exact: true });
  await source.fill("原有未保存内容");
  await panel.getByRole("button", { name: /AI 个股投研/ }).click();
  await panel.getByLabel("股票代码").fill(symbol);
  await panel.getByRole("button", { name: "打开标的" }).click();
  await expect(panel.getByRole("navigation")).toContainText(report.tradeDate);
  await panel.getByRole("button", { name: "准备资料", exact: true }).click();
  await panel.getByLabel("报告模型").selectOption(providerId);
  await panel.getByRole("button", { name: "预览发送内容" }).click();
  await panel.getByLabel("已核对模型和内容").check();
  expect(modelCalls).toEqual([]);
  await panel.getByRole("button", { name: "确认生成报告" }).click();
  await panel.getByLabel("计划模型").selectOption(providerId);
  await panel.getByTestId("max-qty").fill("1800");
  await panel.getByTestId("prepare-candidates").click();
  const candidates = panel.getByTestId("plan-candidate");
  await expect(candidates).toHaveCount(2);
  for (const checkbox of await candidates.all()) {
    await expect(checkbox).not.toBeChecked();
    await checkbox.check();
  }
  await panel.getByTestId("confirm-candidates").click();
  await panel.getByTestId("approve-proposal").check();
  expect(modelCalls).toEqual(["research/reports"]);
  await panel.getByTestId("generate-proposal").click();
  await expect(panel.getByTestId("proposal-a")).toHaveText(proposal.sectionA);
  await expect(panel.getByTestId("proposal-b")).toHaveText(proposal.sectionB);
  const transferButton = panel.getByRole("button", { name: "带入 A 段原文" });
  page.once("dialog", async dialog => {
    expect(dialog.message()).toContain("覆盖");
    await dialog.dismiss();
  });
  await transferButton.click();
  await expect(source).toHaveValue("原有未保存内容");
  expect(writes.some(path => path.endsWith("prepare-import"))).toBe(false);
  page.once("dialog", dialog => dialog.accept());
  await transferButton.click();
  await expect(source).toHaveValue(proposal.sectionA);
  expect(modelCalls).toEqual(["research/reports", "research/proposals"]);
  return { source, writes, modelCalls, external };
}

test("three explicit model calls result only in a bound, inactive draft", async ({ page }) => {
  const { writes, modelCalls, external } = await openWorkspace(page);
  await page.getByRole("button", { name: "生成计划草稿" }).click();
  await expect(page.getByText("已保存版本 1 · 待审核")).toBeVisible();
  await expect(page.getByRole("button", { name: "启用当前审核绑定" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "保存待审核版本" })).toBeDisabled();
  await expect(page.getByText("建议原文、提取结果和预览中的规则一致。")).toBeVisible();
  expect(modelCalls).toEqual(["research/reports", "research/proposals", "plan-extractions"]);
  expect(writes.filter(path => !path.startsWith("research/"))).toEqual(["plan-extractions", "plan-review-previews", "plan-drafts"]);
  expect(external).toEqual([]);
});

test("inclusive comparisons at 11.25 and 15.88 block saving and locate both rules", async ({ page }) => {
  const { writes } = await openWorkspace(page, "inclusive");
  await page.getByRole("button", { name: "生成计划草稿" }).click();
  const review = page.getByRole("region", { name: "提取结果核对" });
  await expect(review).toContainText("risk_branches[0].condition.comparator");
  await expect(review).toContainText("alert_rules[0].condition.conditions[0].comparator");
  await expect(page.getByRole("button", { name: "保存待审核版本" })).toBeDisabled();
  expect(writes).not.toContain("plan-drafts");
});

test("an edit requires a fresh extraction and explicit review before saving", async ({ page }) => {
  const { source, writes } = await openWorkspace(page);
  const edited = sectionA.replace("11.25", "11.24");
  await source.fill(edited);
  await page.getByRole("button", { name: "生成计划草稿" }).click();
  const review = page.getByRole("region", { name: "提取结果核对" });
  await expect(review).toContainText(hash(sectionA));
  await expect(review).toContainText(hash(edited));
  await expect(review).toContainText("原文第 6 行");
  await expect(review).toContainText("risk_branches[0].condition.reference.value");
  const save = page.getByRole("button", { name: "保存待审核版本" });
  await expect(save).toBeDisabled();
  expect(writes).not.toContain("plan-drafts");
  await review.getByRole("checkbox").check();
  await save.click();
  await expect(page.getByText("已保存版本 1 · 待审核")).toBeVisible();
  expect(writes.filter(path => path === "plan-drafts")).toHaveLength(1);
});

test("ordinary A1 and A2 preserve both caps and their dependency in one inactive draft", async ({ page }) => {
  const { source, writes, external } = await openWorkspace(page, "ordinary");
  const lines = await source.inputValue();
  expect(lines).toContain("ordinary_rules[0].execution_open_max_fen = 950");
  expect(lines).toContain("ordinary_rules[1].execution_open_max_fen = 950");
  expect(lines).toContain('ordinary_rules[1].independent_signal.prior_rule_id = "A1"');
  await page.getByRole("button", { name: "生成计划草稿" }).click();
  await expect(page.getByText("已保存版本 1 · 待审核")).toBeVisible();
  await expect(page.getByRole("button", { name: "启用当前审核绑定" })).toBeDisabled();
  expect(writes.filter(path => !path.startsWith("research/"))).toEqual(["plan-extractions", "plan-review-previews", "plan-drafts"]);
  expect(external).toEqual([]);
});
