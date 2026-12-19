import type { CloseOverviewView } from "../api/generated-runtime-status";
import { isCalendarDate, isShanghaiDateTime, shanghaiDateTimeKey } from "../api/shanghaiTime";
import { exact, integer, isRecord, notLater } from "./values";

function validSchedule(value: unknown, observedAt: string): boolean {
  if (!isRecord(value) || !exact(value, ["closeAt", "attemptAt", "retryTimes"]) ||
    !isShanghaiDateTime(value.closeAt) || value.closeAt.slice(11, 19) !== "15:00:00" ||
    !Array.isArray(value.retryTimes) || value.retryTimes.length > 2 ||
    !notLater(observedAt, value.attemptAt)) return false;
  const day = value.closeAt.slice(0, 10);
  let previous = value.closeAt;
  for (const slot of [value.attemptAt, ...value.retryTimes]) {
    if (!isShanghaiDateTime(slot) || slot.slice(0, 10) !== day ||
      shanghaiDateTimeKey(slot) <= shanghaiDateTimeKey(previous)) return false;
    previous = slot;
  }
  return true;
}

export function isCloseOverview(value: unknown, observedAt: string): value is CloseOverviewView {
  if (!isRecord(value) || !exact(value, ["lastSession", "latestClose", "priceLevelsFen", "nextJudgment"])) return false;
  const { lastSession, latestClose: quote, priceLevelsFen: levels, nextJudgment } = value;
  if (lastSession !== null && (!isCalendarDate(lastSession) ||
    !notLater(lastSession + "T15:00:00+08:00", observedAt))) return false;
  if (quote !== null && (typeof lastSession !== "string" || !isRecord(quote) ||
    !exact(quote, ["tradeDate", "closeFen", "volumeShares", "receivedAt"]) ||
    !isCalendarDate(quote.tradeDate) || quote.tradeDate > lastSession ||
    !integer(quote.closeFen) || !quote.closeFen || !integer(quote.volumeShares) ||
    !notLater(quote.tradeDate + "T15:00:00+08:00", quote.receivedAt) ||
    !notLater(quote.receivedAt, observedAt))) return false;
  return Array.isArray(levels) && levels.length <= 50 &&
    levels.every((n, i) => integer(n) && n > (i ? levels[i - 1] : 0)) &&
    (nextJudgment === null || validSchedule(nextJudgment, observedAt));
}

/** A heartbeat carries no historical prices. Refresh the snapshot, never the provider. */
export function needsCloseRefresh(overview: CloseOverviewView, snapshotAt: string, now: string): boolean {
  const next = overview.nextJudgment;
  if (next && !notLater(now, next.attemptAt)) return true;
  if (snapshotAt.slice(0, 10) !== now.slice(0, 10) ||
    (snapshotAt.slice(11, 16) < "15:00" && now.slice(11, 16) >= "15:00")) return true;
  return (!overview.lastSession || overview.latestClose?.tradeDate !== overview.lastSession) &&
    shanghaiDateTimeKey(now) - shanghaiDateTimeKey(snapshotAt) >= 30_000_000n;
}
