import { computed, shallowRef, watch, type ShallowRef } from "vue";
import type {
  ActivePlanView, DailyInventoryApiView, DailyInventoryResource, DailyStateView,
  DailyEvaluationApiView, PlanVersionView,
} from "../api/generated";
import type { PlanApi } from "../api/plans";
import { shanghaiDay, type TradeRequest } from "./useTradeConfirmation";

export interface ReplacementPreview {
  previous: PlanVersionView | null;
  inventory: DailyInventoryApiView | null;
  evaluation: DailyEvaluationApiView | null;
}

/** Bind the displayed facts to a single candidate and active version. Fills can precede reevaluation. */
export function usePlanReplacement(
  saved: ShallowRef<PlanVersionView | null>, active: ShallowRef<ActivePlanView | null>,
  reads: Pick<PlanApi, "getPlanVersion">, request: TradeRequest,
) {
  const preview = shallowRef<ReplacementPreview | null>(null);
  const loading = shallowRef(false);
  const binding = computed(() => {
    const candidate = saved.value, state = active.value;
    if (candidate?.status !== "DRAFT" || !state?.active || !state.planVersionId ||
        state.symbol !== candidate.symbol || state.planVersionId === candidate.id) return null;
    return JSON.stringify([candidate.id, candidate.planHash, state.symbol, state.planVersionId, state.revision]);
  });
  watch(binding, async (key, _, onCleanup) => {
    const state = active.value;
    preview.value = null;
    loading.value = false;
    if (!key || !state?.planVersionId) return;
    const controller = new AbortController();
    onCleanup(() => controller.abort());
    loading.value = true;
    const { symbol, planVersionId } = state;
    const [plan, stock, runtime] = await Promise.allSettled([
      reads.getPlanVersion(planVersionId, { signal: controller.signal }),
      request<DailyInventoryResource>(`/api/v1/simulation-position-inventory?symbol=${symbol}&asOfTradeDate=${shanghaiDay()}`),
      request<DailyStateView>(`/api/v1/plan-runtime/${symbol}`),
    ]);
    if (controller.signal.aborted || key !== binding.value) return;
    const previous = plan.status === "fulfilled" && plan.value.id === planVersionId &&
      plan.value.status === "ACTIVE" && plan.value.symbol === symbol ? plan.value : null;
    const snapshot = stock.status === "fulfilled" && stock.value.status === "CURRENT" && stock.value.symbol === symbol
      ? stock.value.snapshot : null;
    const inventory = snapshot?.known && snapshot.symbol === symbol && snapshot.totalQty != null &&
      snapshot.coreQty != null && snapshot.tacticalQty != null && snapshot.coreQty + snapshot.tacticalQty === snapshot.totalQty
      ? snapshot : null;
    const head = runtime.status === "fulfilled" && runtime.value.status === "CURRENT" && runtime.value.symbol === symbol
      ? runtime.value.snapshot : null;
    const evaluation = previous && inventory && head && head.planVersionId === previous.id &&
      head.symbol === symbol && head.activationRevision === state.revision &&
      head.contentHash === previous.contentHash && head.reviewId === previous.reviewId &&
      head.inventory?.revision === inventory.revision && head.inventory.symbol === symbol &&
      head.inventory.totalQty === inventory.totalQty ? head : null;
    preview.value = { previous, inventory, evaluation };
    loading.value = false;
  }, { immediate: true, flush: "sync" });
  return { preview, loading };
}
