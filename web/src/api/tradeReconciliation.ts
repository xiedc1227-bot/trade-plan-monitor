import type { InventoryReviewView, TradeReconciliationOption, TradeReconciliationReceipt } from "./generated";
import { isCalendarDate, isShanghaiDateTime } from "./shanghaiTime";

function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}
function identifier(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0 && value.length <= 128;
}
function nonnegative(value: unknown): value is number {
  return typeof value === "number" && Number.isSafeInteger(value) && value >= 0;
}
function validTrade(value: unknown): value is Record<string, unknown> {
  return record(value) && (value.action === "REGISTER" || value.action === "REVERSE") &&
    (value.side === "BUY" || value.side === "SELL") && nonnegative(value.quantity) &&
    value.quantity > 0 && value.quantity % 100 === 0;
}

export function validInventoryReview(value: unknown): value is InventoryReviewView {
  return record(value) && typeof value.paused === "boolean" && nonnegative(value.revision) &&
    nonnegative(value.inventoryRevision) && (value.reason === null ||
      typeof value.reason === "string" && value.reason.trim().length > 0 && Array.from(value.reason).length <= 300);
}

export function validReconciliationOption(value: unknown): value is TradeReconciliationOption {
  return validTrade(value) && identifier(value.causeId) && identifier(value.ruleId) &&
    nonnegative(value.causeRevision) && nonnegative(value.inventoryRevision) &&
    isCalendarDate(value.executionDate) && (value.blocker === null || identifier(value.blocker)) &&
    ((value.action === "REGISTER" || value.blocker !== null) && value.simulationId === null && value.priceFen === null ||
     (value.action === "REVERSE" || value.blocker !== null) && identifier(value.simulationId) &&
      nonnegative(value.priceFen) && value.priceFen > 0);
}

export function validReconciliationReceipt(value: unknown): value is TradeReconciliationReceipt {
  if (!validTrade(value) || !identifier(value.simulationId) || !nonnegative(value.priceFen) ||
      value.priceFen === 0 || !isShanghaiDateTime(value.executedAt) || !isShanghaiDateTime(value.recordedAt)) return false;
  const stock = value.inventory;
  return record(stock) && stock.known === true && identifier(stock.symbol) && nonnegative(stock.revision) &&
    nonnegative(stock.totalQty) && nonnegative(stock.coreQty) && nonnegative(stock.tacticalQty) &&
    stock.totalQty === stock.coreQty + stock.tacticalQty && nonnegative(stock.sellableCore) &&
    stock.sellableCore <= stock.coreQty && nonnegative(stock.sellableTactical) && stock.sellableTactical <= stock.tacticalQty;
}
