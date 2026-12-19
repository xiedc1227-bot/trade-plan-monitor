import { shallowRef } from "vue";
import type {
  DailyInventoryResource, DailySimulationCommand, DailySimulationReceipt, DailyStateView,
} from "../api/generated";
import { ApiClientError } from "../api/transport";
import { isShanghaiDateTime } from "../api/shanghaiTime";
import { useTradeInvalidation } from "./useTradeInvalidation";

export type TradeRequest = <T>(url: string, body?: object, key?: string) => Promise<T>;
export function parseTradePrice(input: string): number | null | undefined {
  const value = input.trim();
  if (!value) return undefined;
  if (!/^(?:\d+(?:\.\d{1,2})?|\.\d{1,2})$/.test(value)) return null;
  const [yuan, fraction = ""] = value.split(".");
  const fen = Number(yuan) * 100 + Number(fraction.padEnd(2, "0"));
  return Number.isSafeInteger(fen) && fen > 0 ? fen : null;
}

export interface TradeOffer {
  command: DailySimulationCommand;
  symbol: string;
  side: "BUY" | "SELL";
  risk: boolean;
  before: number;
  quoteFen: number | null;
}

export const shanghaiDay = () => new Intl.DateTimeFormat("en-CA", {
  timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit",
}).format(new Date());

export async function readTradeState(request: TradeRequest, symbol: string) {
  const [inventory, runtime] = await Promise.all([
    request<DailyInventoryResource>(`/api/v1/simulation-position-inventory?symbol=${symbol}&asOfTradeDate=${shanghaiDay()}`),
    request<DailyStateView>(`/api/v1/plan-runtime/${symbol}`),
  ]);
  return { inventory, runtime };
}

function nonnegativeInteger(value: number | null | undefined): value is number {
  return value != null && Number.isSafeInteger(value) && value >= 0;
}

/** A trade requires a current evaluation and independently read inventory for the same stock. */
export function tradeOffer(
  runtime: DailyStateView | null, inventory: DailyInventoryResource | null,
  version: { id: string; symbol: string }, causeId: string | null | undefined, risk = false,
): TradeOffer | null {
  const view = runtime?.snapshot, stock = inventory?.snapshot;
  if (!causeId || runtime?.status !== "CURRENT" || !view || view.planVersionId !== version.id ||
      inventory?.status !== "CURRENT" || !stock?.known || !nonnegativeInteger(stock.revision) ||
      !nonnegativeInteger(stock.totalQty) || stock.symbol !== version.symbol || inventory.symbol !== version.symbol ||
      (view.inventory && view.inventory.revision !== stock.revision) ||
      (runtime.symbol && runtime.symbol !== version.symbol) || (view.symbol && view.symbol !== version.symbol)) return null;

  // Use server time so the two entry points agree across client time zones.
  if (!isShanghaiDateTime(inventory.evaluatedAt)) return null;
  const clock = inventory.evaluatedAt.slice(11, 16);
  if (!(clock >= "09:30" && clock < "11:30" || clock >= "13:00" && clock < "15:00")) return null;
  const quote = view.quote, now = Date.parse(inventory.evaluatedAt);
  if (!quote || !Number.isSafeInteger(quote.price_fen) || quote.price_fen <= 0 ||
      quote.symbol !== version.symbol || !quote.tradable || !quote.special_state_verified ||
      !quote.liquidity_available || !(Date.parse(quote.available_at) <= now) ||
      !(Date.parse(quote.quote_at) <= now && now - Date.parse(quote.quote_at) <= 300_000)) return null;
  const action = view.riskAction;
  let side: TradeOffer["side"], quantity: number, revision: number | null | undefined;
  if (risk) {
    if (action.status !== "RISK_EXIT" || action.causeId !== causeId ||
        !nonnegativeInteger(action.coreQty) || !nonnegativeInteger(action.tacticalQty)) return null;
    side = "SELL";
    quantity = action.coreQty + action.tacticalQty;
    revision = action.causeRevision;
  } else {
    const signal = view.signals.find(item => item.signalId === causeId);
    if (!signal || signal.state !== "READY" || signal.simulatedQty !== 0 || signal.riskInvalidated ||
        signal.executionDate !== inventory.evaluatedAt.slice(0, 10) ||
        (signal.side !== "BUY" && signal.side !== "SELL") ||
        (signal.planVersionId && signal.planVersionId !== version.id) ||
        (signal.reviewId && signal.reviewId !== view.reviewId) ||
        signal.blockers.some(code => code === "A1_OPEN_PRICE_UNVERIFIED" || code === "A1_OPEN_PRICE_ABOVE_LIMIT") ||
        (signal.executionExpiresAt && !(now < Date.parse(signal.executionExpiresAt)))) return null;
    side = signal.side;
    quantity = signal.executableQty;
    revision = signal.revision;
  }
  if (!nonnegativeInteger(revision) || !Number.isSafeInteger(quantity) || quantity <= 0 || quantity % 100 !== 0) return null;
  return {
    command: { planVersionId: version.id, causeId, expectedCauseRevision: revision,
      expectedInventoryRevision: stock.revision, quantity },
    symbol: version.symbol, side, risk, before: stock.totalQty, quoteFen: quote.price_fen,
  };
}

export function sameOffer(a: TradeOffer, b: TradeOffer | null) {
  return !!b && a.side === b.side && a.symbol === b.symbol && a.risk === b.risk &&
    a.command.planVersionId === b.command.planVersionId && a.command.causeId === b.command.causeId &&
    a.command.expectedCauseRevision === b.command.expectedCauseRevision &&
    a.command.expectedInventoryRevision === b.command.expectedInventoryRevision &&
    a.command.quantity === b.command.quantity;
}

type Attempt = { offer: TradeOffer; key: string };

/** Retain the exact command on ambiguous failures. Never retry with refreshed revisions or price. */
export function useTradeConfirmation(request: TradeRequest, refresh: () => Promise<void>, invalidate: (symbol: string | null) => void) {
  const notify = useTradeInvalidation(invalidate);
  const submitting = shallowRef(false);
  const pending = shallowRef<Attempt | null>(null);
  const completed = shallowRef<TradeOffer | null>(null);
  const message = shallowRef("");
  const failure = shallowRef("");
  function reset() {
    pending.value = null;
    completed.value = null;
    message.value = "";
    failure.value = "";
  }
  async function submit(offer: TradeOffer) {
    if (submitting.value || sameOffer(offer, completed.value)) return;
    if (pending.value && !sameOffer(offer, pending.value.offer)) return;
    const attempt = pending.value ?? { offer, key: crypto.randomUUID() };
    pending.value = attempt;
    failure.value = "";
    message.value = "";
    submitting.value = true;
    try {
      const { command, side, before, symbol } = attempt.offer;
      const receipt = await request<DailySimulationReceipt>("/api/v1/simulated-trades", command, attempt.key);
      if (pending.value !== attempt) return;
      if (receipt.side !== side || receipt.quantity !== command.quantity ||
          receipt.signalId !== (attempt.offer.risk ? null : command.causeId) ||
          receipt.inventory?.symbol !== symbol || receipt.inventory.revision !== receipt.inventoryRevision ||
          receipt.inventory.totalQty == null || (command.actualPriceFen != null && command.actualPriceFen !== receipt.priceFen))
        throw new Error("成交回执与本次登记不一致，请核对原回执。");
      completed.value = attempt.offer;
      pending.value = null;
      notify(symbol);
      const priceSource = command.actualPriceFen == null ? "当前行情价" : "实际成交价";
      message.value = `已一次完成模拟${side === "BUY" ? "买入" : "卖出"}${receipt.quantity}股，` +
        `${priceSource}${(receipt.priceFen / 100).toFixed(2)}元。${symbol} 持仓 ${before} 股 → ${receipt.inventory.totalQty} 股。回执 ${receipt.simulationId}`;
      try { await refresh(); }
      catch { if (completed.value === attempt.offer) failure.value = "已同步，当前状态读取失败，请刷新。"; }
    } catch (error) {
      if (pending.value !== attempt) return;
      if (error instanceof ApiClientError && error.status >= 400 && error.status < 500) {
        pending.value = null;
        failure.value = "未同步，授权、持仓或价格可能已变化，请刷新后核对。";
        await refresh().catch(() => {});
      } else {
        failure.value = error instanceof Error ? error.message : "未取得回执，请用原请求重试。";
      }
    } finally { submitting.value = false; }
  }
  return { submitting, pending, completed, message, failure, submit, reset };
}
