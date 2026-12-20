import type {
  ExternalDeliveryPage, ExternalDeliveryView, NotificationConfirmation, NotificationDestinationView,
  NotificationTargetCreate, NotificationTargetPage, NotificationTargetUpdate, NotificationTargetView,
  NotificationTestResult,
} from "./generated";
import { isShanghaiDateTime } from "./shanghaiTime";
import { invalidResponse, requestJson } from "./transport";

export const channelLabels: Readonly<Record<NotificationDestinationView["channel"], string>> = {
  WEBHOOK: "HTTPS Webhook", FEISHU: "飞书", DINGTALK: "钉钉", WECOM: "企业微信", EMAIL: "邮件",
  TELEGRAM: "Telegram", DISCORD: "Discord",
};
export const categoryLabels = { TRADE: "买卖", RISK: "风险", REMINDER: "提醒" } as const;
export const symbolPattern = /^\d{6}\.(?:SH|SZ|BJ)$/;
const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
const destinationKeys = ["alias", "channel", "destinationId", "destinationRevision"];
const targetKeys = [...destinationKeys, "enabled", "categories", "symbols"];
const deliveryStates = ["PENDING", "HOLD", "CLAIMED", "SENT", "RETRY_WAIT", "FAILED", "SUPPRESSED", "UNKNOWN"];
const transportStates = ["SENT", "RETRY_WAIT", "FAILED", "UNKNOWN"];
const base = "/api/v1/notification-";

type Row = Record<string, unknown>;
function exact(value: unknown, keys: string[]): value is Row {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    && Object.keys(value).length === keys.length && keys.every(k => Object.hasOwn(value, k));
}
function matches(value: unknown, pattern: RegExp): value is string {
  return typeof value === "string" && pattern.test(value);
}
function revision(value: unknown): value is number {
  return typeof value === "number" && Number.isSafeInteger(value) && value >= 0;
}
function isDestination(value: Row) {
  return matches(value.alias, /^[A-Za-z0-9_-]{1,128}$/)
    && typeof value.channel === "string" && Object.hasOwn(channelLabels, value.channel)
    && matches(value.destinationId, /^[A-Za-z0-9_-]{1,128}$/)
    && revision(value.destinationRevision) && value.destinationRevision > 0;
}
function isSubscription(value: Row) {
  return isDestination(value) && typeof value.enabled === "boolean"
    && Array.isArray(value.categories) && value.categories.length > 0
    && new Set(value.categories).size === value.categories.length
    && value.categories.every(v => typeof v === "string" && Object.hasOwn(categoryLabels, v))
    && Array.isArray(value.symbols) && value.symbols.length <= 500 && value.symbols.every(v => matches(v, symbolPattern))
    && new Set(value.symbols).size === value.symbols.length;
}
function target(value: unknown): value is NotificationTargetView {
  return exact(value, [...targetKeys, "targetId", "available", "revision"]) && isSubscription(value)
    && matches(value.targetId, uuid) && typeof value.available === "boolean" && revision(value.revision);
}
export function sameDestination(a: NotificationDestinationView, b: NotificationDestinationView) {
  return a.alias === b.alias && a.channel === b.channel && a.destinationId === b.destinationId
    && a.destinationRevision === b.destinationRevision;
}
function result(value: Row, states: string[]) {
  return typeof value.status === "string" && states.includes(value.status)
    && matches(value.reasonCode, /^[A-Z][A-Z0-9_]{0,95}$/);
}
function delivery(value: unknown, eventId: string): value is ExternalDeliveryView {
  return exact(value, [...destinationKeys, "eventId", "targetId", "deliveryId", "revision", "targetRevision",
    "canRetry", "retryBlockReason", "attempts", "status", "reasonCode"]) && isDestination(value) && value.eventId === eventId
    && matches(value.deliveryId, uuid) && matches(value.targetId, uuid) && revision(value.revision)
    && revision(value.targetRevision) && typeof value.canRetry === "boolean" && result(value, deliveryStates)
    && (value.retryBlockReason === null
      || (!value.canRetry && matches(value.retryBlockReason, /^[A-Z][A-Z0-9_]{0,95}$/)))
    && Array.isArray(value.attempts) && value.attempts.every(a =>
      exact(a, ["number", "status", "reasonCode", "startedAt"]) && revision(a.number) && a.number > 0
      && result(a, [...transportStates, "IN_FLIGHT"]) && isShanghaiDateTime(a.startedAt));
}
function confirmation(row: NotificationTargetView | ExternalDeliveryView): NotificationConfirmation {
  return { confirmed: true, expectedRevision: row.revision,
    destinationId: row.destinationId, destinationRevision: row.destinationRevision };
}

export function createNotificationApi(fetcher: typeof fetch) {
  async function call(path: string, signal: AbortSignal, data?: object, method = "POST") {
    const { status, body } = await requestJson(fetcher, base + path, {
      cache: "no-store", redirect: "error", signal,
      method: data ? method : "GET",
      headers: data
        ? { Accept: "application/json", "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() }
        : { Accept: "application/json" },
      ...(data ? { body: JSON.stringify(data) } : {}),
    });
    if (status !== 200) throw invalidResponse(status);
    return body;
  }

  return {
    async targets(signal: AbortSignal): Promise<NotificationTargetPage> {
      const page = await call("targets", signal);
      if (!exact(page, ["externalEnabled", "items", "destinations"]) || typeof page.externalEnabled !== "boolean"
        || !Array.isArray(page.destinations) || !page.destinations.every(d => exact(d, destinationKeys) && isDestination(d))
        || new Set(page.destinations.map(d => d.alias)).size !== page.destinations.length
        || !Array.isArray(page.items) || !page.items.every(target)
        || new Set(page.items.map(t => t.targetId)).size !== page.items.length) throw invalidResponse(200);
      return page as NotificationTargetPage;
    },
    async save(command: NotificationTargetCreate, original: NotificationTargetView | null, signal: AbortSignal) {
      if (!exact(command, targetKeys) || !isSubscription(command) || (original && !target(original))) throw invalidResponse(0);
      const row = original
        ? await call("targets/" + original.targetId, signal,
          { ...command, expectedRevision: original.revision } satisfies NotificationTargetUpdate, "PUT")
        : await call("targets", signal, command);
      if (!target(row) || !sameDestination(row, command) || row.enabled !== command.enabled
        || (original && row.targetId !== original.targetId)) throw invalidResponse(200);
      return row;
    },
    async test(row: NotificationTargetView, signal: AbortSignal): Promise<NotificationTestResult> {
      if (!target(row) || !row.enabled || !row.available) throw invalidResponse(0);
      const response = await call("targets/" + row.targetId + "/test", signal, confirmation(row));
      if (!exact(response, ["status", "reasonCode"]) || !result(response, [...transportStates, "SUPPRESSED"]))
        throw invalidResponse(200);
      return response as NotificationTestResult;
    },
    async history(eventId: string, signal: AbortSignal): Promise<ExternalDeliveryPage> {
      if (!matches(eventId, uuid)) throw invalidResponse(0);
      const page = await call("deliveries?eventId=" + eventId, signal);
      if (!exact(page, ["externalEnabled", "items"]) || typeof page.externalEnabled !== "boolean"
        || !Array.isArray(page.items) || !page.items.every(d => delivery(d, eventId))
        || new Set(page.items.map(d => d.deliveryId)).size !== page.items.length) throw invalidResponse(200);
      return page as ExternalDeliveryPage;
    },
    async retry(original: ExternalDeliveryView, signal: AbortSignal) {
      if (!matches(original.eventId, uuid) || !delivery(original, original.eventId)
        || !original.canRetry || original.retryBlockReason !== null || !["UNKNOWN", "FAILED"].includes(original.status))
        throw invalidResponse(0);
      const row = await call("deliveries/" + original.deliveryId + "/retry", signal, confirmation(original));
      if (!delivery(row, original.eventId) || row.deliveryId !== original.deliveryId || row.targetId !== original.targetId
        || row.targetRevision !== original.targetRevision || !sameDestination(row, original)) throw invalidResponse(200);
      return row;
    },
  };
}
