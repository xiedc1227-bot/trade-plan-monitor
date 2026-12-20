import type { Page } from "@playwright/test";
import { createServer, type ViteDevServer } from "vite";
import { expect, test } from "./fixtures";
import { dailyCloseDashboard, runtimeHealth } from "../fixtures/runtimeStatus";
import { overviewFixture } from "../fixtures/indexOverview";
import sample from "../fixtures/researchReport.json" with { type: "json" };

const { report, capabilities, preview, chart, history } = sample;
const { symbol, model, providerId, snapshot } = report;
const prepareJob = "00000000-0000-4000-8000-000000000003";
const reportJob = "00000000-0000-4000-8000-000000000004";

async function mockWorkspace(page: Page, origin: string, legacy: boolean) {
  const dashboard = dailyCloseDashboard();
  const { monitorContractVersion, sequence, runtimeGeneration, observedAt, runtimeStatus } = dashboard;
  const headers = { "X-Monitor-Contract-Version": "2" };
  const { database, delivery, executor, startedAt } = runtimeHealth();
  const oldHealth = {
    observedAt, database, delivery, executor, startedAt, status: "BLOCKED", readOnly: true, blockReason: "NEEDS_RESTART",
    gaps: [], cooldownUntil: null, providers: [], lastCompletedMinute: null, lastCompletedMinuteAgeSeconds: null,
    latestEvaluationAgeSeconds: null, latestEvaluationAt: null, nextPollAt: null, nextRetryAt: null, stoppedAt: null,
  };
  const controls = { enabled: true, timedOut: false, recoveredReads: 0, chartReads: 0 };
  const writes: string[] = [];
  await page.route("**/*", route => {
    const request = route.request();
    const url = new URL(request.url());
    expect(url.origin).toBe(origin);
    if (!url.pathname.startsWith("/api/v1/")) return route.continue();
    const path = url.pathname.slice("/api/v1/".length);
    const reply = (json: unknown, status = 200) => route.fulfill({ json, status });
    if (request.method() !== "GET") {
      writes.push(path);
      expect(request.method()).toBe("POST");
      expect(controls.enabled && !controls.timedOut).toBe(true);
      expect(request.headers()["idempotency-key"]).toBeTruthy();
      if (path === "research/snapshots") {
        expect(request.postDataJSON()).toEqual({ symbol, allowFetch: false });
        return reply({ jobId: prepareJob, status: "QUEUED" }, 202);
      }
      if (path === "research/report-previews") return reply(preview);
      expect(path).toBe("research/reports");
      expect(request.postDataJSON().previewId).toBe(preview.previewId);
      return reply({ jobId: reportJob, status: "QUEUED" }, 202);
    }
    if (path === "health") return legacy ? reply(oldHealth) : route.fulfill({ headers, json: runtimeHealth() });
    if (path === "dashboard") return legacy
      ? reply({ availability: "UNAVAILABLE", observedAt, reason: "NO_ACTIVE_PLANS", sequence: 0 })
      : route.fulfill({ headers, json: dashboard });
    if (path === "market-indexes/overview") return reply(overviewFixture());
    if (path === "ai-runtime") return reply({ baseUrl: "https://example.invalid/", configured: true, enabled: true,
      displayName: "本地样本", maxInputChars: 50_000, maxOutputTokens: 4096, model, providerId, revision: 0 });
    if (path === "plan-editor-schema") return reply({ candidateSchema: { type: "object", properties: {} }, operationSchemas: {} });
    if (path === "plan-versions") return reply({ items: [], limit: 100, offset: 0, total: 0 });
    if (path === "research/capabilities") return reply({ ...capabilities, enabled: controls.enabled });
    if (path === "research/jobs/" + prepareJob) return reply({ jobId: prepareJob, status: "SUCCEEDED",
      stage: "COMPLETE", resultId: snapshot.snapshotId, errorCode: null, warnings: [] });
    if (path === "research/snapshots/" + snapshot.snapshotId) return reply(snapshot);
    if (path === "research/jobs/" + reportJob) {
      expect(controls.enabled).toBe(true);
      if (controls.timedOut) controls.recoveredReads++;
      return reply({ jobId: reportJob, stage: "MODEL", status: controls.timedOut ? "UNKNOWN" : "RUNNING",
        resultId: null, errorCode: controls.timedOut ? "MODEL_TIMEOUT" : null, warnings: [] });
    }
    if (path === "research/reports") return reply(history);
    if (path === "research/reports/" + report.reportId) return reply(report);
    if (path === "charts/capabilities") return reply({ enhancedEnabled: true, canPrepare: false });
    expect(path).toBe("symbols/" + symbol + "/chart-series");
    expect(url.searchParams.get("snapshotId")).toBe(snapshot.snapshotId);
    controls.chartReads++;
    return reply(chart);
  });
  await page.routeWebSocket(origin.replace("http:", "ws:") + "/ws/v1/monitor**", socket => {
    if (!legacy) socket.send(JSON.stringify({ type: "heartbeat", monitorContractVersion,
      sequence, runtimeGeneration, observedAt, runtimeStatus }));
  });
  return { controls, writes };
}

for (const legacy of [false, true]) {
  test.describe(legacy ? "v1" : "v2", () => {
    let server: ViteDevServer;
    let origin: string;
    test.beforeAll(async () => {
      server = await createServer({ configFile: legacy ? "vite.legacy-test.config.ts" : "vite.config.ts",
        cacheDir: "node_modules/.vite-option2-" + (legacy ? "v1" : "v2"), logLevel: "silent",
        server: { host: "127.0.0.1", port: 0, hmr: false } });
      await server.listen();
      const address = server.httpServer?.address();
      if (!address || typeof address === "string") throw new Error("Missing UI port");
      origin = "http://127.0.0.1:" + address.port;
    });
    test.afterAll(async () => { await server.close(); });

    test("preserves pinned charts and manual input while an interrupted job recovers without replay", async ({ page }, info) => {
      const { controls, writes } = await mockWorkspace(page, origin, legacy);
      await page.goto(origin + "/plans");
      const panel = page.getByTestId("research-panel");
      const view = panel.getByTestId("stock-research-report");
      const source = page.getByLabel("粘贴中文计划原文", { exact: true });
      const historyItem = panel.getByRole("navigation").getByRole("button");
      const prepare = panel.getByRole("button", { name: "准备资料", exact: true });
      await panel.getByRole("button", { name: /AI 个股投研/ }).click();
      await panel.getByLabel("股票代码").fill(symbol);
      await panel.getByRole("button", { name: "打开标的" }).click();
      await historyItem.click();
      await expect(view.locator("canvas").first()).toBeVisible();
      await prepare.click();
      await panel.getByLabel("报告模型").selectOption(providerId);
      await panel.getByRole("button", { name: "预览发送内容" }).click();
      await panel.getByLabel("已核对模型和内容").check();
      await panel.getByRole("button", { name: "确认生成报告" }).click();
      await expect(panel).toContainText("正在生成并核对报告");
      await expect(panel).toContainText(reportJob);
      await source.fill("模型运行中也可手工编辑");
      await view.getByRole("button", { name: "定位 K 线" }).first().click();
      await expect(view.getByTestId("chart-readout")).toContainText(snapshot.levels[0]!.tradeDate);
      await expect(source).toHaveValue("模型运行中也可手工编辑");

      // The restarted service has no research worker. History and the frozen chart still work.
      await page.goto("about:blank");
      controls.enabled = false;
      controls.timedOut = true;
      await page.goto(origin + "/plans");
      await expect(panel).toContainText("研究功能已关闭");
      await expect(prepare).toHaveCount(0);
      await expect(view).toContainText(report.summary);
      await expect(view.locator("canvas").first()).toBeVisible();
      await source.fill("关闭投研后手工粘贴的原文");
      expect(controls.chartReads).toBe(2);
      expect(controls.recoveredReads).toBe(0);

      // Re-enable and query the original handle once. UNKNOWN must not restore consent or retry.
      controls.enabled = true;
      await panel.getByRole("button", { name: "刷新资料与历史" }).click();
      await expect(panel.getByRole("alert")).toContainText("发送结果未知，系统不会重发");
      await expect(source).toHaveValue("关闭投研后手工粘贴的原文");
      await expect(panel.getByRole("button", { name: "确认生成报告" })).toHaveCount(0);
      await expect(prepare).toBeEnabled();
      await panel.screenshot({ path: info.outputPath("option2-model-timeout.png") });
      await historyItem.click();
      await expect(view).toContainText(report.summary);
      await expect(view.locator("canvas").first()).toBeVisible();
      expect(controls.recoveredReads).toBe(1);
      expect(writes).toEqual(["research/snapshots", "research/report-previews", "research/reports"]);
    });
  });
}
