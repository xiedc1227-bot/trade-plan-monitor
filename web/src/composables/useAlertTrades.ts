import { computed, onScopeDispose, shallowRef, watch, type ShallowRef } from "vue";
import { resolveApiFetch } from "../api/context";
import { isDailySimulationAlert, type PublicAlertView } from "../api/alerts";
import { createConditionPlanApi } from "../api/conditionPlans";
import type { AlertPage, DailyAlertCenterView } from "../api/generated";
import { readTradeState, sameOffer, tradeOffer, useTradeConfirmation, type TradeOffer } from "./useTradeConfirmation";

type TradeState = Awaited<ReturnType<typeof readTradeState>>;

function actionable(item: PublicAlertView): item is DailyAlertCenterView {
  if (!isDailySimulationAlert(item) || !item.currentActionable || item.simulatedQty !== 0 ||
      !item.quantity || item.quantity <= 0 || item.alertKind != null) return false;
  if (item.signalType === "RISK_EXIT")
    return item.nextStep === "REVIEW_RISK_EXIT" && item.riskScope?.status === "RISK_EXIT";
  return (item.signalType === "BUY" || item.signalType === "SELL") && item.nextStep === "CONFIRM_SIMULATED_TRADE";
}

function matchOffer(item: DailyAlertCenterView, state: TradeState) {
  const { runtime, inventory } = state;
  const snapshot = runtime.snapshot, risk = item.signalType === "RISK_EXIT";
  if (!snapshot || snapshot.activationRevision !== item.activationRevision ||
      snapshot.reviewId !== item.reviewId || snapshot.planHash !== item.planHash ||
      snapshot.symbol !== item.symbol || snapshot.inventory?.revision !== inventory.snapshot?.revision) return null;
  const offer = tradeOffer(runtime, inventory, { id: item.planVersionId, symbol: item.symbol }, item.causeId, risk);
  if (!offer || offer.command.quantity !== item.quantity) return null;
  if (risk) {
    if (!item.riskScope || snapshot.riskAction.causeRevision !== item.riskScope.cause_revision ||
        snapshot.riskAction.coreQty !== item.riskScope.core_qty ||
        snapshot.riskAction.tacticalQty !== item.riskScope.tactical_qty) return null;
  } else {
    const signal = snapshot.signals.find(row => row.signalId === item.causeId);
    if (!signal || signal.side !== item.signalType || signal.executionDate !== item.executionDate ||
        signal.planVersionId !== item.planVersionId || signal.reviewId !== item.reviewId ||
        (item.ruleId != null && signal.ruleId !== item.ruleId)) return null;
  }
  return offer;
}

export function useAlertTrades(page: ShallowRef<AlertPage | null>, reload: () => Promise<void>) {
  const controller = new AbortController();
  onScopeDispose(() => controller.abort());
  const fetcher = resolveApiFetch();
  const { request } = createConditionPlanApi(fetcher, controller.signal);
  const trade = useTradeConfirmation(request, reload, invalidateTradeState);
  const checking = shallowRef(false);
  const refreshing = shallowRef(false);
  const offers = shallowRef<ReadonlyMap<string, TradeOffer>>(new Map());
  const changed = shallowRef("");
  const locked = computed(() => refreshing.value || checking.value || trade.submitting.value || !!trade.pending.value);
  const recheck = "提醒数量或当前授权已变化，请刷新并重新核对持仓和信号。";
  let activeReads: AbortController | undefined;

  function invalidateTradeState(symbol: string | null) {
    if (!page.value?.items?.some(row => actionable(row) && (!symbol || symbol === row.symbol))) return;
    activeReads?.abort();
    refreshing.value = false;
    offers.value = new Map([...offers.value].filter(([, offer]) => symbol && offer.symbol !== symbol));
    changed.value = recheck;
    void reload().catch(() => { /* Keep stale offers hidden until a successful read. */ });
  }

  // Multiple rows for the same symbol share one read of the current state per page.
  watch(page, async (current, _, onCleanup) => {
    const candidates = (current?.items ?? []).filter(actionable);
    // Preserve an edited price when the page refreshes with the same authority.
    offers.value = new Map(candidates.flatMap(item => {
      const current = offers.value.get(item.eventId);
      return current ? [[item.eventId, current] as const] : [];
    }));
    changed.value = "";
    refreshing.value = candidates.length > 0;
    if (!candidates.length) return;
    const reads = new AbortController();
    activeReads = reads;
    onCleanup(() => reads.abort());
    const api = createConditionPlanApi(fetcher, reads.signal).request;
    const symbols = new Set(candidates.map(item => item.symbol));
    const next = new Map<string, TradeOffer>();
    await Promise.all(Array.from(symbols, async symbol => {
      try {
        const state = await readTradeState(api, symbol);
        if (reads.signal.aborted) return;
        for (const item of candidates) {
          if (item.symbol !== symbol) continue;
          const offer = matchOffer(item, state);
          if (offer && !sameOffer(offer, trade.completed.value)) next.set(item.eventId, offer);
          else changed.value = recheck;
        }
      } catch {
        if (!reads.signal.aborted) changed.value = "无法读取最新交易状态，请刷新后重新核对。";
      }
    }));
    if (!reads.signal.aborted) {
      offers.value = next;
      refreshing.value = false;
    }
  }, { immediate: true });

  async function confirm(eventId: string, offer: TradeOffer) {
    const original = page.value;
    const item = original?.items?.find(row => row.eventId === eventId);
    if (locked.value || !item || !actionable(item) || !sameOffer(offer, offers.value.get(eventId) ?? null)) return;
    checking.value = true;
    try {
      const state = await readTradeState(request, item.symbol);
      if (controller.signal.aborted || original !== page.value || !offers.value.has(eventId)) return;
      const fresh = matchOffer(item, state);
      if (!sameOffer(offer, fresh) || offer.quoteFen !== fresh?.quoteFen) {
        offers.value = new Map();
        changed.value = recheck;
        return;
      }
      await trade.submit(offer);
      if (sameOffer(offer, trade.completed.value)) {
        const remaining = new Map(offers.value);
        remaining.delete(eventId);
        offers.value = remaining;
      }
    } catch {
      if (!controller.signal.aborted && original === page.value) {
        offers.value = new Map();
        changed.value = "提交前核验失败，请刷新并重新核对持仓和信号。";
      }
    } finally { checking.value = false; }
  }
  return { offers, changed, locked, confirm, ...trade };
}
