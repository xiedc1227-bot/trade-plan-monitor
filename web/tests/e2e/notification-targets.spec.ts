import { createRequire } from "node:module";
import type { Page } from "@playwright/test";
import { createServer, type ViteDevServer } from "vite";
import { expect, test } from "./fixtures";
import { emptyDashboard, runtimeHealth } from "../fixtures/runtimeStatus";
import { overviewFixture } from "../fixtures/indexOverview";

const id = (n: number) => "00000000-0000-4000-8000-" + String(n).padStart(12, "0");
const at = "2026-09-14T10:10:00+08:00";
const eventId = id(4);
const alert = {
  eventId, sequence: 7, dedupKey: "a".repeat(64), planId: "demo-plan", planVersion: 1, planHash: "b".repeat(64),
  symbol: "600000.SH", name: "模拟标的", tradingDate: "2026-09-14", evaluatedAt: at, createdAt: at,
  acknowledgedAt: null, revision: 0, payloadSchemaVersion: "daily-simulation-alert-v1",
  currentActionable: true, messageText: "仅供风险提醒，不改变模拟持仓", planVersionId: "version-1",
  reviewId: "review-1", activationRevision: 1, causeId: "synthetic", confirmedTradeDate: "2026-09-14",
  executionDate: null, quantity: null, simulatedQty: 0, riskScope: null, ruleId: "watch",
  alertKind: "RISK_ALERT", evidence: [], nextStep: "REVIEW_ALERT", severity: "RISK", signalType: "REMINDER",
};
const channels = ["FEISHU", "EMAIL", "DINGTALK", "WECOM", "WEBHOOK"];
const destinations = ["desk", "watch", "backup", "team", "local-hook"].map((alias, i) =>
  ({ alias, channel: channels[i]!, destinationId: String(i + 1).repeat(64), destinationRevision: i + 1 }));
const desk = destinations[0]!;
const saved = { ...desk, targetId: id(10), available: true, enabled: true, revision: 1, categories: ["REMINDER"], symbols: ["600000.SH"] };
const initial = { ...saved, ...destinations[1]!, targetId: id(11), categories: ["RISK", "REMINDER"], symbols: [] };
const delivered = { status: "SENT", reasonCode: "ACCEPTED" };

async function fixture(page: Page, origin: string, legacy: boolean) {
  const dashboard = emptyDashboard();
  const { sequence, observedAt, monitorContractVersion, runtimeGeneration, runtimeStatus } = dashboard;
  const headers = { "X-Monitor-Contract-Version": "2" };
  const { database, delivery, executor, startedAt } = runtimeHealth();
  const oldHealth = {
    observedAt, database, delivery, executor, startedAt, status: "BLOCKED", readOnly: true, blockReason: "NEEDS_RESTART",
    gaps: [], cooldownUntil: null, providers: [], lastCompletedMinute: null, lastCompletedMinuteAgeSeconds: null,
    latestEvaluationAgeSeconds: null, latestEvaluationAt: null, nextPollAt: null, nextRetryAt: null, stoppedAt: null,
  };
  const controls = { enabled: true, settingsReads: 0, historyReads: 0 };
  const writes: string[] = [];
  const keys = new Set<string>();
  const targets: (typeof saved)[] = [initial];
  const history = [
    ["UNKNOWN", "TIMEOUT"], ["SENT", "ACCEPTED"], ["FAILED", "AUTH_FAILED"],
    ["HOLD", "ADMISSION_UNAVAILABLE"], ["SUPPRESSED", "TARGET_CHANGED"],
  ].map(([status, reasonCode], i) => ({
    ...destinations[i]!, deliveryId: id(20 + i), eventId, targetId: id(10 + i), targetRevision: 2, revision: 3,
    status, reasonCode, canRetry: i === 0, retryBlockReason: null as string | null,
    attempts: i < 3 ? [{ status, reasonCode, number: 1, startedAt: at }] : [],
  }));
  await page.route(origin + "/api/v1/**", async route => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname.slice("/api/v1/".length);
    if (request.method() !== "GET") {
      const key = request.headers()["idempotency-key"]!;
      expect(key).toBeTruthy();
      expect(keys.has(key)).toBe(false);
      keys.add(key);
      writes.push(request.method() + " " + path);
      const body = request.postDataJSON();
      if (path === "notification-targets") {
        expect(body).toEqual({ ...desk, enabled: true, categories: ["REMINDER"], symbols: ["600000.SH"] });
        targets.unshift(saved);
        return route.fulfill({ json: saved });
      }
      if (path === "notification-targets/" + saved.targetId) {
        expect(body).toEqual({ ...desk, enabled: false, categories: ["REMINDER"], symbols: ["600000.SH"], expectedRevision: 1 });
        targets[0] = { ...saved, enabled: false, revision: 2 };
        return route.fulfill({ json: targets[0] });
      }
      expect(controls.enabled).toBe(true);
      const confirm = { confirmed: true, destinationId: desk.destinationId, destinationRevision: 1 };
      if (path === "notification-targets/" + saved.targetId + "/test") {
        expect(body).toEqual({ ...confirm, expectedRevision: 1 });
        return route.fulfill({ json: delivered });
      }
      expect(path).toBe("notification-deliveries/" + id(20) + "/retry");
      expect(body).toEqual({ ...confirm, expectedRevision: 3 });
      const original = history[0]!;
      history[0] = { ...original, ...delivered, revision: 4, canRetry: false,
        attempts: [...original.attempts, { ...delivered, number: 2, startedAt: observedAt }] };
      return route.fulfill({ json: { ...original, revision: 4, canRetry: false, status: "PENDING", reasonCode: "MANUAL_RETRY" } });
    }
    if (path === "dashboard") return legacy
      ? route.fulfill({ json: { availability: "UNAVAILABLE", observedAt, reason: "NO_ACTIVE_PLANS", sequence: 0 } })
      : route.fulfill({ headers, json: dashboard });
    if (path === "health") return legacy ? route.fulfill({ json: oldHealth }) : route.fulfill({ headers, json: runtimeHealth() });
    if (!legacy && path === "system/close-history") return route.fulfill({ json: { observedAt, rows: [] } });
    if (path === "market-indexes/overview") return route.fulfill({ json: overviewFixture() });
    if (path === "alerts") return route.fulfill({ json: { items: [alert], total: 1, offset: 0, limit: 20,
      acknowledged: null, symbol: null, startAt: null, endAt: null, signalType: null } });
    if (path === "notification-deliveries") {
      expect(url.searchParams.get("eventId")).toBe(eventId);
      controls.historyReads++;
      return route.fulfill({ json: { items: history, externalEnabled: controls.enabled } });
    }
    expect(path).toBe("notification-targets");
    controls.settingsReads++;
    return route.fulfill({ json: { destinations, items: targets, externalEnabled: controls.enabled } });
  });
  await page.routeWebSocket(origin.replace("http:", "ws:") + "/ws/v1/monitor**", socket => {
    if (!legacy) socket.send(JSON.stringify({ type: "heartbeat", monitorContractVersion,
      sequence, runtimeGeneration, observedAt, runtimeStatus }));
  });
  return { controls, writes };
}

async function audit(page: Page, selector: string) {
  await page.addScriptTag({ path: createRequire(import.meta.url).resolve("axe-core/axe.min.js") });
  const violations = await page.evaluate(async region => {
    const axe = (globalThis as typeof globalThis & { axe: typeof import("axe-core") }).axe;
    return (await axe.run(region)).violations.map(v => v.id);
  }, selector);
  expect(violations).toEqual([]);
}

for (const legacy of [true, false]) {
  test.describe(legacy ? "v1" : "v2", () => {
    let server: ViteDevServer;
    let origin: string;
    test.beforeAll(async () => {
      server = await createServer({ configFile: legacy ? "vite.legacy-test.config.ts" : "vite.config.ts", logLevel: "silent",
        server: { host: "127.0.0.1", port: 0, hmr: false } });
      await server.listen();
      const address = server.httpServer?.address();
      if (!address || typeof address === "string") throw Error("Missing test server port");
      origin = "http://127.0.0.1:" + address.port;
    });
    test.afterAll(async () => { await server.close(); });

    test("configures a target and tests only after explicit confirmation", async ({ page }, testInfo) => {
      const { controls, writes } = await fixture(page, origin, legacy);
      await page.goto(origin + "/system");
      const panel = page.getByRole("region", { name: "多渠道消息通知" });
      await expect(panel).toBeVisible();
      expect(controls.settingsReads).toBe(0);
      await panel.getByRole("button", { name: "管理外发目标" }).click();
      await panel.getByRole("button", { name: "新增目标" }).click();
      await expect(panel.getByRole("option")).toHaveCount(6);
      await panel.getByLabel("本机收件别名").selectOption("desk");
      await panel.getByLabel("提醒", { exact: true }).check();
      await panel.getByLabel("股票代码").fill("600000.SH");
      await panel.getByLabel("启用此目标").check();
      for (const width of [360, 820, 1440]) {
        await page.setViewportSize({ width, height: 900 });
        expect(await panel.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
      }
      await panel.getByRole("button", { name: "保存目标" }).click();
      await expect(panel.getByRole("heading", { name: "desk" })).toBeVisible();
      expect(writes).toEqual(["POST notification-targets"]);
      await panel.getByRole("button", { name: "发送测试" }).first().click();
      await expect(panel).toContainText("仅向 desk（飞书）");
      await expect(panel).toContainText("模拟交易 · 仅提醒，不会自动下单");
      expect(writes).toHaveLength(1);
      await audit(page, ".notification-settings");
      if (!legacy) await panel.screenshot({ path: testInfo.outputPath("quantdinger-m2n-system.png") });
      await panel.getByRole("button", { name: "确认发送一次" }).click();
      await expect(panel).toContainText("desk 测试已发送");
      await panel.getByRole("button", { name: "停用", exact: true }).first().click();
      await expect(panel).toContainText("目标已停用");
      controls.enabled = false;
      await panel.getByRole("button", { name: "刷新目标" }).click();
      await expect(panel).toContainText("外发已关闭");
      await expect(panel.getByRole("button", { name: "发送测试" }).last()).toBeDisabled();
      expect(writes).toEqual(["POST notification-targets", "POST notification-targets/" + id(10) + "/test",
        "PUT notification-targets/" + id(10)]);
    });

    for (const disabled of ["Telegram", "Discord"]) {
      test("disables " + disabled + " without blocking the other chat destination", async ({ page }) => {
        const { writes } = await fixture(page, origin, legacy);
        const labels = [disabled, disabled === "Telegram" ? "Discord" : "Telegram"];
        const chat = labels.map((name, i) => ({
          channel: name.toUpperCase(), alias: "chat-" + i, destinationRevision: i + 1, destinationId: String(6 + i).repeat(64),
        }));
        const rows = chat.map((entry, i) => ({ ...saved, ...entry, targetId: id(30 + i) }));
        await page.route(origin + "/api/v1/notification-targets**", async route => {
          const req = route.request();
          const path = new URL(req.url()).pathname;
          if (req.method() === "GET") return route.fulfill({ json: { externalEnabled: true, destinations: chat, items: rows } });
          expect(req.headers()["idempotency-key"]).toBeTruthy();
          writes.push(req.method() + " " + path);
          if (req.method() === "PUT") {
            expect(path).toBe("/api/v1/notification-targets/" + id(30));
            expect(req.postDataJSON()).toEqual({ ...chat[0], categories: ["REMINDER"], symbols: ["600000.SH"],
              expectedRevision: 1, enabled: false });
            rows[0] = { ...rows[0]!, enabled: false, revision: 2 };
            return route.fulfill({ json: rows[0] });
          }
          expect(path).toBe("/api/v1/notification-targets/" + id(31) + "/test");
          expect(req.postDataJSON()).toEqual({ confirmed: true, expectedRevision: 1,
            destinationId: chat[1]!.destinationId, destinationRevision: 2 });
          return route.fulfill({ json: delivered });
        });
        await page.goto(origin + "/system");
        const panel = page.getByRole("region", { name: "多渠道消息通知" });
        await panel.getByRole("button", { name: "管理外发目标" }).click();
        const items = panel.getByRole("listitem");
        await expect(items.first()).toContainText(disabled);
        await items.first().getByRole("button", { name: "停用", exact: true }).click();
        await expect(items.first().getByRole("button", { name: "发送测试" })).toBeDisabled();
        await items.last().getByRole("button", { name: "发送测试" }).click();
        await expect(items.last()).toContainText("仅向 chat-1（" + labels[1] + "）");
        await items.last().getByRole("button", { name: "确认发送一次" }).click();
        await expect(panel).toContainText("收件端送达状态未验证");
        expect(writes).toEqual(["PUT /api/v1/notification-targets/" + id(30),
          "POST /api/v1/notification-targets/" + id(31) + "/test"]);
      });
    }

    test("checks original delivery history and resends without acknowledgements or trades", async ({ page }, testInfo) => {
      const { controls, writes } = await fixture(page, origin, legacy);
      await page.setViewportSize({ width: 1440, height: 1100 });
      await page.goto(origin + "/alerts");
      const open = page.getByRole("button", { name: "查看投递" });
      await expect(open).toBeVisible();
      expect(controls.historyReads).toBe(0);
      await open.click();
      const history = page.getByRole("region", { name: "外发投递明细" });
      for (const text of ["已发送", "结果未知", "失败", "已暂停", "已抑制", "渠道认证失败", "尚未发送"])
        await expect(history).toContainText(text);
      await history.getByText("查看 1 次投递尝试").first().click();
      await expect(history).toContainText("10:10:00");
      await history.getByRole("button", { name: "人工重试" }).click();
      await expect(history).toContainText("可能重复送达");
      expect(writes).toHaveLength(0);
      await audit(page, ".delivery");
      if (!legacy) await history.screenshot({ path: testInfo.outputPath("quantdinger-m2n-alerts.png") });
      await history.getByRole("button", { name: "已核对，确认重试" }).click();
      await expect(history).toContainText("desk 已提交人工重试");
      await history.getByRole("button", { name: "刷新投递明细" }).click();
      await expect(history.getByRole("article").first()).toContainText("已发送");
      await expect(history).toContainText("查看 2 次投递尝试");
      await expect(page.getByRole("button", { name: "确认已查看（不代表成交）" })).toBeEnabled();
      expect(writes).toEqual(["POST notification-deliveries/" + id(20) + "/retry"]);
    });
  });
}
