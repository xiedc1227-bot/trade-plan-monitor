import { createRequire } from "node:module";
import type { Page } from "@playwright/test";
import { createServer, type ViteDevServer } from "vite";
import { expect, test } from "./fixtures";
import { dailyCloseDashboard, runtimeHealth } from "../fixtures/runtimeStatus";
import { overviewFixture } from "../fixtures/indexOverview";
import sample from "../fixtures/researchReport.json" with { type: "json" };

// The first version is a recorded local SQLite + mock-provider response. Give the
// second version a different series, snapshot and receipt to catch latest-only reads.
const { report, capabilities, preview, chart } = sample;
const { symbol, model, providerId, modelBindingHash, snapshot } = report;
const second = {
  ...report, reportId: "00000000-0000-4000-8000-000000000001", snapshotId: "00000000-0000-4000-8000-000000000002",
  seriesHash: "c".repeat(64), reportHash: "d".repeat(64), summary: "另一版行情的报告。",
};
second.snapshot = { ...snapshot, snapshotId: second.snapshotId, seriesHash: second.seriesHash };
const prepareJob = "00000000-0000-4000-8000-000000000003";
const reportJob = "00000000-0000-4000-8000-000000000004";
let server: ViteDevServer;
let origin: string;

test.beforeAll(async () => {
  server = await createServer({ configFile: "vite.config.ts", logLevel: "silent",
    server: { host: "127.0.0.1", port: 0, hmr: false } });
  await server.listen();
  const address = server.httpServer?.address();
  if (!address || typeof address === "string") throw new Error("Missing UI port");
  origin = `http://127.0.0.1:${address.port}`;
});
test.afterAll(async () => { await server.close(); });

async function fixture(page: Page, settings = { enabled: true, charts: true, stale: false }) {
  const dashboard = dailyCloseDashboard();
  const { monitorContractVersion, sequence, runtimeGeneration, observedAt, runtimeStatus } = dashboard;
  const headers = { "X-Monitor-Contract-Version": "2" };
  const writes: string[] = [];
  const charts: string[] = [];
  const controls = { release: false };
  await page.route(`${origin}/api/v1/**`, async route => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname.slice("/api/v1/".length);
    if (request.method() === "POST") {
      writes.push(path);
      expect(request.headers()["idempotency-key"]).toBeTruthy();
      if (path === "research/snapshots") {
        expect(request.postDataJSON()).toEqual({ symbol, allowFetch: false });
        return route.fulfill({ status: 202, json: { jobId: prepareJob, status: "QUEUED" } });
      }
      if (path === "research/report-previews") {
        expect(request.postDataJSON()).toEqual({ snapshotId: snapshot.snapshotId, snapshotHash: snapshot.snapshotHash,
          providerId, modelBindingHash });
        return route.fulfill({ json: preview });
      }
      expect(path).toBe("research/reports");
      expect(request.postDataJSON()).toEqual({ previewId: preview.previewId, previewHash: preview.previewHash,
        providerId, modelBindingHash });
      return route.fulfill({ status: 202, json: { jobId: reportJob, status: "QUEUED" } });
    }
    expect(request.method()).toBe("GET");
    if (path === "health") return route.fulfill({ headers, json: runtimeHealth() });
    if (path === "dashboard") return route.fulfill({ headers, json: dashboard });
    if (path === "market-indexes/overview") return route.fulfill({ json: overviewFixture() });
    if (path === "ai-runtime") return route.fulfill({ json: { baseUrl: "https://example.invalid/", configured: true,
      enabled: true, displayName: "本地样本", maxInputChars: 50_000, maxOutputTokens: 4096, model, providerId, revision: 0 } });
    if (path === "plan-editor-schema") return route.fulfill({ json: { candidateSchema: { type: "object", properties: {} }, operationSchemas: {} } });
    if (path === "plan-versions") return route.fulfill({ json: { items: [], limit: 100, offset: 0, total: 0 } });
    if (path === "research/capabilities") return route.fulfill({ json: { ...capabilities, enabled: settings.enabled } });
    if (path === "research/snapshots/" + snapshot.snapshotId) return route.fulfill({ json: snapshot });
    if (path.startsWith("research/jobs/")) {
      const preparing = path.endsWith(prepareJob);
      const done = preparing || controls.release;
      return route.fulfill({ json: { jobId: preparing ? prepareJob : reportJob, status: done ? "SUCCEEDED" : "RUNNING",
        stage: done ? "COMPLETE" : "MODEL", resultId: done ? preparing ? snapshot.snapshotId : report.reportId : null,
        errorCode: null, warnings: [] } });
    }
    if (path === "research/reports") {
      expect(url.searchParams.get("symbol")).toBe(symbol);
      return route.fulfill({ json: { items: [second, ...sample.history.items], nextCursor: null } });
    }
    if (path === "research/reports/" + report.reportId) return route.fulfill({ json: report });
    if (path === "research/reports/" + second.reportId) return route.fulfill({ json: second });
    if (path === "charts/capabilities") return route.fulfill({ json: { enhancedEnabled: settings.charts, canPrepare: false } });
    expect(path).toBe("symbols/" + symbol + "/chart-series");
    const selected = url.searchParams.get("snapshotId")!;
    expect([second.snapshotId, report.snapshotId]).toContain(selected);
    expect(url.searchParams.get("interval")).toBe("DAILY");
    expect(url.searchParams.get("endAt")).toBe(snapshot.asOf);
    charts.push(selected);
    const seriesHash = selected === second.snapshotId && !settings.stale ? second.seriesHash : chart.seriesHash;
    return route.fulfill({ json: { ...chart, seriesHash } });
  });
  await page.routeWebSocket(`${origin.replace("http:", "ws:")}/ws/v1/monitor**`, socket => {
    socket.send(JSON.stringify({ type: "heartbeat", monitorContractVersion, sequence, runtimeGeneration, observedAt, runtimeStatus }));
  });
  await page.goto(origin + "/plans");
  const panel = page.getByTestId("research-panel");
  const source = page.getByLabel("粘贴中文计划原文", { exact: true });
  await source.fill("未保存的编辑内容");
  await panel.getByRole("button", { name: /AI 个股投研/ }).click();
  await panel.getByLabel("股票代码").fill(symbol);
  await panel.getByRole("button", { name: "打开标的" }).click();
  await expect(panel.getByRole("navigation")).toContainText(report.tradeDate);
  return { panel, source, writes, charts, controls, view: panel.getByTestId("stock-research-report") };
}

async function auditPanel(page: Page) {
  await page.addScriptTag({ path: createRequire(import.meta.url).resolve("axe-core/axe.min.js") });
  const issues = await page.evaluate(async () => {
    const axe = (globalThis as typeof globalThis & { axe: typeof import("axe-core") }).axe;
    const result = await axe.run('[data-testid="research-panel"]');
    return result.violations.map(v => v.id);
  });
  expect(issues).toEqual([]);
}

test("previews the exact request, preserves plan input and resumes by job ID without another submission", async ({ page }) => {
  const { panel, source, writes, controls, view } = await fixture(page);
  await panel.getByRole("button", { name: "准备资料", exact: true }).click();
  const previewButton = panel.getByRole("button", { name: "预览发送内容" });
  await expect(previewButton).toBeDisabled();
  await panel.getByLabel("报告模型").selectOption(providerId);
  await previewButton.click();
  await expect(panel.getByTestId("request-body")).toBeVisible();
  expect(JSON.parse((await panel.getByTestId("request-body").textContent())!)).toEqual(preview.requestBody);
  const submit = panel.getByRole("button", { name: "确认生成报告" });
  await expect(submit).toBeDisabled();
  await auditPanel(page);
  await panel.getByLabel("已核对模型和内容").check();
  expect(writes).toEqual(["research/snapshots", "research/report-previews"]);
  await submit.click();
  await expect(panel).toContainText("正在生成并核对报告");
  await expect(source).toHaveValue("未保存的编辑内容");
  controls.release = true;
  await page.reload();
  await expect(view).toContainText(report.summary);
  await expect(view).toContainText(report.confidence + "/100");
  expect(writes).toEqual(["research/snapshots", "research/report-previews", "research/reports"]);
});

test("binds each report to its frozen daily bars, locates the dated level and restores an explicit choice", async ({ page }) => {
  const { panel, view, writes, charts, source } = await fixture(page);
  const versions = panel.getByRole("navigation").getByRole("button");
  await expect(view).toHaveCount(0);
  await versions.first().click();
  await expect(view).toContainText(second.summary);
  await expect(view.locator("canvas").first()).toBeVisible();
  await versions.last().click();
  await expect(view).toContainText(report.summary);
  await expect(view.locator("canvas").first()).toBeVisible();
  expect(charts).toEqual([second.snapshotId, report.snapshotId]);
  await expect(view.getByTestId("chart-readout")).toContainText(report.tradeDate);
  await view.getByRole("button", { name: "定位 K 线" }).first().click();
  await expect(view.getByTestId("chart-readout")).toContainText(snapshot.levels[0]!.tradeDate);
  await view.getByRole("button", { name: "证据 1", exact: true }).first().click();
  await expect(view.getByRole("row").filter({ hasText: "收盘价" }).first()).toBeFocused();
  await expect(source).toHaveValue("未保存的编辑内容");
  await page.reload();
  await expect(view).toContainText(report.summary);
  await expect(view.locator("canvas").first()).toBeVisible();
  await auditPanel(page);
  for (const width of [360, 820, 1440]) {
    await page.setViewportSize({ width, height: 1100 });
    expect(await panel.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
  }
  expect(writes).toEqual([]);
});

test("retains evidence with research and enhanced charts off", async ({ page }) => {
  const { panel, view, writes, charts } = await fixture(page, { enabled: false, charts: false, stale: false });
  await panel.getByRole("navigation").getByRole("button").last().click();
  await expect(view.getByRole("table")).toContainText(snapshot.evidence.observations[0]!.evidenceId);
  await expect(view.getByTestId("chart-panel")).toHaveCount(0);
  await expect(panel.getByRole("button", { name: "准备资料", exact: true })).toHaveCount(0);
  expect(charts).toEqual([]);
  expect(writes).toEqual([]);
});

test("rejects a series hash mismatch without replacing or hiding the report", async ({ page }) => {
  const { panel, view, writes } = await fixture(page, { enabled: true, charts: true, stale: true });
  await panel.getByRole("navigation").getByRole("button").first().click();
  await expect(view).toContainText("图表与报告的行情版本不一致");
  await expect(view).toContainText(second.summary);
  await expect(view.locator("canvas")).toHaveCount(0);
  expect(writes).toEqual([]);
});
