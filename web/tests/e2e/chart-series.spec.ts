import { createRequire } from "node:module";
import type { Page } from "@playwright/test";
import { createServer, type ViteDevServer } from "vite";
import { expect, test } from "./fixtures";
import { dailyCloseDashboard, runtimeHealth } from "../fixtures/runtimeStatus";
import { overviewFixture } from "../fixtures/indexOverview";

let server: ViteDevServer;
let origin: string;
const stock = "003043.SZ";
const unmonitored = "000001.SZ";
const id = "23167c18-9015-4546-939e-7744d38f4e27";

test.beforeAll(async () => {
  server = await createServer({ configFile: "vite.config.ts", logLevel: "silent",
    server: { host: "127.0.0.1", port: 0, hmr: false } });
  await server.listen();
  const address = server.httpServer?.address();
  if (!address || typeof address === "string") throw new Error("Missing UI port");
  origin = `http://127.0.0.1:${address.port}`;
});
test.afterAll(async () => { await server.close(); });

function series(symbol: string, interval: string, empty: boolean) {
  const daily = interval === "DAILY";
  const one = interval === "ONE_MINUTE";
  const size = daily ? 44 : one ? 40 : 8;
  const items = Array.from({ length: empty ? 0 : size }, (_, i) => {
    const open = 12 + Math.sin(i / 4) / 3 + i / 90;
    const close = open + Math.sin(i) * 0.14;
    const dt = daily ? Date.UTC(2026, 8, 11 - (size - 1 - i), 15)
      : Date.UTC(2026, 8, 14, 9, 30 + (i + 1) * (one ? 1 : 5));
    return {
      time: new Date(dt).toISOString().replace(".000Z", "+08:00"),
      openYuan: open.toFixed(2), closeYuan: close.toFixed(2),
      lowYuan: (Math.min(open, close) - 0.05).toFixed(2), highYuan: (Math.max(open, close) + 0.1).toFixed(2),
      volumeShares: 25000 + i * 100,
      indicators: one ? {} : {
        MA20: i < 3 ? null : (open + 0.1).toFixed(4),
        ...(daily ? { MA60: "12.0123" } : { MA50: "12.1", MA200: "12.03" }),
        BOLL_UPPER: (open + 0.45).toFixed(3), BOLL_MIDDLE: open.toFixed(4),
        BOLL_LOWER: (open - 0.45).toFixed(3), MACD_DIF: "0.27", MACD_DEA: "0.16",
        MACD_HIST: daily ? "0.22" : "0.11", RSI14: "62.4371", ATR14: "0.331",
      },
    };
  });
  return {
    symbol, interval, asOf: items.at(-1)?.time ?? null, seriesHash: empty ? null : "a".repeat(64),
    basisId: empty ? null : daily ? "qfq-frozen" : "RAW",
    formulaVersion: daily ? "daily-ta-v2" : one ? null : "ta-v1", items,
    gaps: empty ? [{ code: "NO_VERIFIED_DAILY", time: null }] : daily
      ? [{ code: "SUSPENDED", time: "2026-07-29T15:00:00+08:00" }, { code: "STALE", time: null }]
      : one ? [{ code: "INDICATORS_UNAVAILABLE", time: null }] : [],
  };
}

async function mountStock(page: Page, research = false) {
  const dashboard = dailyCloseDashboard();
  const { monitorContractVersion, sequence, runtimeGeneration, observedAt, runtimeStatus } = dashboard;
  const envelope = { monitorContractVersion, sequence, runtimeGeneration, observedAt, runtimeStatus };
  const calls: string[] = [];
  const headers = { "X-Monitor-Contract-Version": "2" };
  let prepared = false;
  let enhancedEnabled = true;
  await page.route(`${origin}/api/v1/**`, async route => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname.slice("/api/v1/".length);
    const query = url.searchParams;
    calls.push(request.method() + " " + path);
    if (path === "charts/capabilities") return route.fulfill({ json: { enhancedEnabled, canPrepare: research && enhancedEnabled } });
    if (path === "research/snapshots" && research) {
      expect(request.method()).toBe("POST");
      expect(request.headers()["idempotency-key"]).toBeTruthy();
      expect(request.postDataJSON()).toEqual({ symbol: stock, allowFetch: true });
      return route.fulfill({ status: 202, json: { jobId: id, status: "QUEUED" } });
    }
    expect(request.method()).toBe("GET");
    if (path === "research/jobs/" + id && research) {
      prepared = true;
      return route.fulfill({ json: { jobId: id, status: "SUCCEEDED", stage: "COMPLETE",
        errorCode: null, resultId: id, warnings: [] } });
    }
    if (path === "health") return route.fulfill({ headers, json: runtimeHealth() });
    if (path === "dashboard") return route.fulfill({ headers, json: dashboard });
    if (path === "market-indexes/overview") return route.fulfill({ json: overviewFixture() });
    const symbol = path.split("/")[1];
    if (path === "symbols/" + unmonitored) {
      return route.fulfill({ headers: { ...headers, "x-test-contract-status": "404" }, json: {
        error: { code: "NOT_FOUND", message: "missing", requestId: "a".repeat(32), details: [] },
      } });
    }
    if (path === "symbols/" + symbol) {
      return route.fulfill({ headers, json: symbol === stock
        ? { ...envelope, summary: dashboard.symbols[0], legacyDetails: null }
        : { ...envelope, symbol, reasonCode: "NO_ACTIVE_PLAN", availability: "UNAVAILABLE" } });
    }
    if (path.endsWith("/chart-series")) {
      expect(query.has("allowFetch")).toBe(false);
      const interval = query.get("interval")!;
      return route.fulfill({ json: series(symbol!, interval, research && !prepared && symbol !== unmonitored) });
    }
    expect(["bars", "events"]).toContain(path.split("/").pop());
    return route.fulfill({ json: {
      startAt: query.get("startAt"), endAt: query.get("endAt"), limit: 100, offset: 0, total: 0, items: [],
    } });
  });
  await page.routeWebSocket(`${origin.replace("http:", "ws:")}/ws/v1/monitor**`, socket => {
    socket.send(JSON.stringify({ type: "heartbeat", ...envelope }));
  });
  await page.goto(`${origin}/stocks/${stock}`);
  const panel = page.getByTestId("chart-panel");
  await expect(panel).toBeVisible();
  return { panel, calls, disable: () => { enhancedEnabled = false; } };
}

test("local daily studies, zoom, minute history, inactive stock and switch-off remain read-only", async ({ page }) => {
  const { panel, calls, disable } = await mountStock(page);
  const button = (name: string) => panel.getByRole("button", { name, exact: true });
  const table = panel.getByTestId("chart-data-table");
  const summary = panel.locator("summary");
  await expect(panel.locator("canvas").first()).toBeVisible();
  await expect(panel).toContainText("daily-ta-v2");
  await expect(panel).toContainText("停牌");
  await expect(panel).toContainText("预热");
  await expect(panel).toContainText("陈旧");
  await expect(button("准备日线资料")).toHaveCount(0);
  await button("放大视窗").press("Enter");
  await expect(summary).toContainText("22 根");
  for (const name of ["布林带", "MACD", "RSI14", "ATR14"]) {
    await button(name).click();
    await expect(button(name)).toHaveAttribute("aria-pressed", "true");
    await expect(summary).toContainText("22 根");
  }
  await summary.click();
  await expect(table.locator("tbody tr")).toHaveCount(22);
  const last = table.locator("tbody tr").last();
  for (const text of ["29,300", "0.22", "62.4371", "0.331", "12.0123"]) {
    await expect(last).toContainText(text);
  }
  await page.addScriptTag({ path: createRequire(import.meta.url).resolve("axe-core/axe.min.js") });
  const issues = await page.evaluate(async () => {
    const axe = (globalThis as typeof globalThis & { axe: typeof import("axe-core") }).axe;
    const result = await axe.run('[data-testid="chart-panel"]');
    return result.violations.map((v: { id: string }) => v.id);
  });
  expect(issues).toEqual([]);
  for (const width of [360, 820, 1440]) {
    await page.setViewportSize({ width, height: 1000 });
    expect(await panel.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
  }
  await button("5 分钟").click();
  await expect(panel).toContainText("ta-v1");
  await expect(summary).toContainText("8 根");
  await expect(table).toContainText("MA200");
  await expect(table).toContainText("0.11");
  await button("1 分钟").click();
  await expect(panel).toContainText("未计算技术指标");
  await expect(button("MACD")).toBeDisabled();
  await expect(table).not.toContainText("MA200");
  await button("日线").click();
  await expect(summary).toContainText("44 根");
  await page.goto(`${origin}/stocks/600000.SH`);
  await expect(page.getByText("该股票当前没有活动计划。")).toBeVisible();
  await expect(panel).toContainText("daily-ta-v2");
  expect(calls).toContain("GET symbols/600000.SH/chart-series");
  expect(calls.some(path => path.endsWith("/bars"))).toBe(false);
  disable();
  await page.goto(`${origin}/stocks/${stock}`);
  await expect(page.getByLabel("K线周期")).toBeVisible();
  await expect(panel).toHaveCount(0);
  expect(calls).toContain("GET symbols/" + stock + "/bars");
  expect(calls.filter(path => !path.startsWith("GET ") || /research|notification|inference/.test(path))).toEqual([]);
});

test("a stock without a saved plan shows only its local chart across routes", async ({ page }) => {
  // Chromium logs wire 404s as console errors, which the shared fixture rejects.
  // Restore the contract status inside the page so the app still sees a real 404.
  await page.addInitScript(() => {
    const nativeFetch = globalThis.fetch.bind(globalThis);
    globalThis.fetch = async (...args: Parameters<typeof fetch>) => {
      const response = await nativeFetch(...args);
      if (response.headers.get("x-test-contract-status") !== "404") return response;
      const headers = new Headers(response.headers);
      headers.delete("x-test-contract-status");
      return new Response(await response.text(), { status: 404, headers });
    };
  });
  const { panel, calls } = await mountStock(page, true);
  const notice = page.getByText("该股票没有监控投影，仅展示本地历史 K 线。");
  await expect(notice).toHaveCount(0);
  await page.goto(`${origin}/stocks/${unmonitored}`);
  await expect(notice).toBeVisible();
  await expect(panel).toContainText("daily-ta-v2");
  await expect(panel.getByRole("button", { name: "准备日线资料" })).toHaveCount(0);
  await expect(page.getByLabel("已提交事件")).toHaveCount(0);
  await panel.getByRole("button", { name: "5 分钟", exact: true }).click();
  await expect(panel).toContainText("ta-v1");
  await page.getByRole("button", { name: "查询历史" }).click();
  await expect(panel).toContainText("ta-v1");
  expect(calls).toContain(`GET symbols/${unmonitored}/chart-series`);
  expect(calls).not.toContain(`GET symbols/${unmonitored}/events`);
  expect(calls).not.toContain(`GET symbols/${unmonitored}/bars`);
  await page.goto(`${origin}/stocks/${stock}`);
  await expect(panel).toBeVisible();
  await expect(notice).toHaveCount(0);
  await expect(page.getByLabel("已提交事件")).toHaveCount(1);
  expect(calls.filter(path => !path.startsWith("GET "))).toEqual([]);
});

test("no preparation on view or cancel and only one POST on confirmation", async ({ page }) => {
  const { panel, calls } = await mountStock(page, true);
  const prepare = panel.getByRole("button", { name: "准备日线资料" });
  await expect(panel.getByTestId("chart-empty")).toContainText("暂无已核验");
  await prepare.click();
  await panel.getByRole("button", { name: "取消" }).click();
  expect(calls.filter(path => path.includes("research"))).toEqual([]);
  await prepare.click();
  await panel.getByRole("button", { name: "确认准备" }).click();
  await expect(panel).toContainText("daily-ta-v2");
  expect(calls.filter(path => path.startsWith("POST "))).toEqual(["POST research/snapshots"]);
  expect(calls.filter(path => path.endsWith("/chart-series"))).toHaveLength(2);
});
