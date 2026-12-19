import { createServer, type ViteDevServer } from "vite";
import type { Page } from "@playwright/test";
import { test, expect } from "./fixtures";
import { dailyCloseDashboard, emptyDashboard, runtimeHealth } from "../fixtures/runtimeStatus";
import { overviewFixture } from "../fixtures/indexOverview";

let server: ViteDevServer;
let origin: string;

test.beforeAll(async () => {
  server = await createServer({ configFile: "vite.config.ts", logLevel: "silent",
    server: { host: "127.0.0.1", port: 0, hmr: false } });
  await server.listen();
  const address = server.httpServer?.address();
  if (!address || typeof address === "string") throw new Error("Missing isolated UI port");
  origin = `http://127.0.0.1:${address.port}`;
});
test.afterAll(async () => { await server.close(); });

async function prepare(page: Page, overview: ReturnType<typeof overviewFixture>, dashboard = emptyDashboard()): Promise<void> {
  const health = runtimeHealth();
  dashboard.observedAt = overview.observedAt;
  health.observedAt = overview.observedAt;
  overview.runtimeGeneration = dashboard.runtimeGeneration;
  overview.sequence = dashboard.sequence;
  await page.route(`${origin}/api/v1/**`, async route => {
    const path = new URL(route.request().url()).pathname;
    expect(route.request().method()).toBe("GET");
    if (path === "/api/v1/charts/capabilities") {
      return route.fulfill({ json: { enhancedEnabled: false, canPrepare: false } });
    }
    expect(["/api/v1/dashboard", "/api/v1/health", "/api/v1/market-indexes/overview"]).toContain(path);
    await route.fulfill({ json: path.endsWith("/health") ? health : path.endsWith("/overview") ? overview : dashboard,
      headers: { "X-Monitor-Contract-Version": "2" } });
  });
  await page.routeWebSocket(`${origin.replace("http:", "ws:")}/ws/v1/monitor**`, socket => {
    socket.send(JSON.stringify({ type: "heartbeat", monitorContractVersion: 2,
      observedAt: dashboard.observedAt, runtimeGeneration: dashboard.runtimeGeneration,
      sequence: dashboard.sequence, runtimeStatus: dashboard.runtimeStatus }));
  });
}

async function prepareFirstEvaluation(page: Page) {
  const dashboard = dailyCloseDashboard();
  const overview = overviewFixture();
  const row = dashboard.symbols[0]!;
  row.observedAt = overview.observedAt;
  dashboard.runtimeStatus.reasonCode = "SESSION_CLOSED";
  row.closeOverview = {
    lastSession: "2026-10-09", priceLevelsFen: [1125, 1588],
    latestClose: { tradeDate: "2026-10-09", receivedAt: "2026-10-09T15:27:00+08:00",
      closeFen: 1000, volumeShares: 600000 },
    nextJudgment: { closeAt: "2026-10-12T15:00:00+08:00", attemptAt: "2026-10-12T15:20:00+08:00",
      retryTimes: ["2026-10-12T16:00:00+08:00", "2026-10-12T17:00:00+08:00"] },
  };
  await prepare(page, overview, dashboard);
  return dashboard;
}

test("a daily plan shows the last close and next attempt during the first evaluation wait", async ({ page }) => {
  await prepareFirstEvaluation(page);
  await page.goto(origin);
  const card = page.locator("article[data-symbol]");
  for (const width of [320, 768, 1440]) {
    await page.setViewportSize({ width, height: 1000 });
    const close = card.getByRole("region", { name: "收盘行情与判断安排" });
    await expect(close).toBeVisible();
    await expect(close).toContainText("10.00 元");
    await expect(close).toContainText("600,000 股");
    await expect(close).toContainText("2026-10-12 15:20");
    await expect(close).toContainText("16:00、17:00");
    await expect(card).toContainText("等待首次求值");
    await expect(card.locator("button, [data-actionable=true]")).toHaveCount(0);
    expect(await card.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  }
});

test("stock history separates the first evaluation wait from stale or missing data", async ({ page }) => {
  const dashboard = await prepareFirstEvaluation(page);
  const { monitorContractVersion, sequence, runtimeGeneration, observedAt, runtimeStatus } = dashboard;
  const summary = dashboard.symbols[0]!;
  const path = `${origin}/api/v1/symbols/${summary.symbol}`;
  const detail = { monitorContractVersion, sequence, runtimeGeneration, observedAt, runtimeStatus, summary, legacyDetails: null };
  await page.route(path, route => route.fulfill({ json: detail, headers: { "X-Monitor-Contract-Version": "2" } }));
  let mode: "ready" | "empty" | "invalid" = "ready";
  await page.route(`${path}/**`, route => {
    const url = new URL(route.request().url());
    const query = url.searchParams;
    expect(route.request().method()).toBe("GET");
    expect(["bars", "events"]).toContain(url.pathname.split("/").pop());
    const bars = url.pathname.endsWith("/bars");
    const items = bars && mode === "ready" ? [{
      symbol: summary.symbol, interval: query.get("interval"), barEnd: "2026-10-09T15:00:00+08:00",
      openFen: 998, highFen: 1000, lowFen: 998, closeFen: 1000, volumeShares: 500,
      amountYuan: "4995", receivedAt: observedAt, formulaVersion: null,
    }] : [];
    return route.fulfill({ json: bars && mode === "invalid" ? {} : {
      startAt: query.get("startAt"), endAt: query.get("endAt"), limit: 100, offset: 0, total: items.length, items,
    } });
  });
  await page.goto(`${origin}/stocks/${summary.symbol}`);
  const history = page.getByRole("region", { name: "历史K线与事件" });
  const chart = history.getByTestId("price-chart");
  await expect(history.locator("tbody tr")).toHaveCount(1);
  await expect(history).not.toContainText("陈旧数据图表");
  await expect(history.getByRole("status").filter({ hasText: "等待首次评估" })).toBeVisible();
  await expect(chart).toHaveAccessibleDescription(/等待首次评估.*历史 K 线/);
  await history.locator("summary").click();
  await expect(history.getByText(/09:30 开盘记录/)).toBeVisible();
  await expect(history.locator("tbody")).toContainText("500");
  mode = "empty";
  await history.getByLabel("K线周期").selectOption("ONE_MINUTE");
  await expect(history.getByText("暂无 K 线数据。")).toBeVisible();
  await expect(history).not.toContainText("等待首次评估");
  mode = "invalid";
  await history.getByRole("button", { name: "查询历史" }).click();
  await expect(history.getByText(/当前投影暂不可用/)).toBeVisible();
  await expect(history).not.toContainText("等待首次评估");
});

test("closed SSE uses the same 48 bars and point after a failed later acquisition", async ({ page }) => {
  const overview = overviewFixture();
  let chartModule = "";
  page.on("request", request => { if (request.url().includes("/echarts_core.js")) chartModule = request.url(); });
  await prepare(page, overview);
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const width of [320, 768, 1024, 1440]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto(origin);
    const card = page.getByTestId("market-index-trend-card");
    await expect(card.getByRole("heading", { name: "上证指数", exact: true })).toBeVisible();
    await expect(page.getByTestId("market-index-health")).toContainText("已收市");
    await expect(card).not.toContainText("阻断");
    await expect(card).toContainText("3813.79");
    await expect(card).toContainText("最近更新失败，保留已取得行情");
    await expect(card.getByRole("img")).toHaveAttribute("aria-label", /最新点位 3813.791.*15:00.*已收市/);
    await expect.poll(async () => {
      if (!chartModule) return null;
      return page.evaluate(async url => {
        const core = await import(url);
        const element = document.querySelector(".market-index-sparkline");
        const chart = element ? core.getInstanceByDom(element) : null;
        if (!chart) return null;
        const option = chart.getOption();
        const data = option.series[0].data;
        return { count: data.length, last: data.at(-1), at: option.xAxis[0].data.at(-1) };
      }, chartModule);
    }).toEqual({ count: 49, last: 3813.791, at: "2026-10-09T15:00:00+08:00" });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
    await expect(card.locator(".market-index-trend-card__health-symbol--live")).toHaveCount(0);
  }
  const selector = page.getByRole("button", { name: /深证成指/ });
  await selector.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("market-index-trend-card").getByRole("heading", { name: "深证成指" })).toBeVisible();
});

test("a cold start labels the last stored close without claiming today's data", async ({ page }) => {
  const overview = overviewFixture();
  overview.observedAt = "2026-10-12T19:00:00+08:00";
  overview.marketSession.sessionDate = "2026-10-12";
  overview.marketSession.expectedBucketAt = "2026-10-12T15:00:00+08:00";
  for (const item of overview.indexes) {
    item.dataStatus = "CACHED";
    item.latestAcquisition = null;
  }
  await prepare(page, overview);
  for (const width of [320, 1440]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto(origin);
    const card = page.getByTestId("market-index-trend-card");
    await expect(page.locator("#market-index-strip-title")).toContainText("2026-10-09");
    await expect(card).toContainText("3813.79");
    await expect(card).not.toContainText("实时");
    await expect(page.getByTestId("market-turnover-card")).not.toContainText("今日");
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  }
});

test("missing close retains partial data and makes the closed session explicit", async ({ page }) => {
  const overview = overviewFixture();
  const index = overview.indexes[0]!;
  index.dataStatus = "INCOMPLETE";
  index.data!.bars.pop();
  index.data!.completedBucketAt = index.data!.bars.at(-1)!.barAt;
  await prepare(page, overview);
  await page.goto(origin);
  await expect(page.getByTestId("market-index-health")).toContainText("已收市 · 数据待补齐");
  await expect(page.getByTestId("market-index-trend-card").getByRole("img")).toHaveAttribute("aria-label", /14:55/);
  await expect(page.getByTestId("market-index-trend-card")).toContainText("3813.79");
});
