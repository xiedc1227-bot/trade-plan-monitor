<script setup lang="ts">
import { computed, shallowRef, watch } from "vue";
import { RouterLink } from "vue-router";
import { ApiClientError } from "../api/transport";
import PageIntro from "../components/common/PageIntro.vue";
import ReferenceMarketPanel from "../components/market-index/ReferenceMarketPanel.vue";
import { useChartCapabilities } from "../composables/useChartHistory";
import { useRuntimeContext } from "./context";
import PlanRow from "./PlanRow.vue";
import StatusBoard from "./StatusBoard.vue";
import HistoryPanel from "./HistoryPanel.vue";
import { historyChartState } from "./presentation";
import { useRuntimeRead } from "./useRuntimeRead";
const props = defineProps<{ symbol: string }>();
const { api, store } = useRuntimeContext();
const { enhancedEnabled, canPrepare, ready } = useChartCapabilities();
const enhanced = computed(() => enhancedEnabled.value && !props.symbol.endsWith(".BJ"));
const { value: detail, error, loading } = useRuntimeRead(async (signal) => {
  try {
    return await api.getSymbol(props.symbol, signal);
  } catch (cause) {
    if (cause instanceof ApiClientError && cause.status === 404 && cause.code === "NOT_FOUND") return { missingProjection: true } as const;
    throw cause;
  }
}, [() => props.symbol, () => store.observedAt, () => store.snapshot]);
const currentDetail = computed(() => {
  const value = detail.value;
  const snapshot = store.snapshot;
  if (!value || "missingProjection" in value || !snapshot || value.runtimeGeneration !== snapshot.runtimeGeneration || value.sequence < snapshot.sequence) return null;
  if (!("summary" in value)) return value;
  const installed = snapshot.symbols.find(row => row.symbol === props.symbol);
  return installed && installed.planVersionId === value.summary.planVersionId && installed.planHash === value.summary.planHash &&
    installed.activationRevision === value.summary.activationRevision ? value : null;
});
// A monitor refresh briefly clears currentDetail. Only retain the browsing cutoff,
// never the plan or decision. A new generation or symbol starts with a fresh chart.
const chartCutoff = shallowRef<string | null>(null);
const retainedMissing = shallowRef(false);
watch([() => props.symbol, () => store.snapshot?.runtimeGeneration], () => {
  chartCutoff.value = null;
  retainedMissing.value = false;
});
watch(currentDetail, current => {
  if (current) chartCutoff.value = current.observedAt;
});
const localEligible = computed(() => enhancedEnabled.value && /^\d{6}\.(?:SH|SZ)$/.test(props.symbol) &&
  !!store.snapshot && !store.snapshot.symbols.some(item => item.symbol === props.symbol));
const missing = computed(() => !!detail.value && "missingProjection" in detail.value);
// While a refresh is pending, detail and error are both empty and the last outcome is kept.
watch([detail, error, localEligible], () => {
  if (missing.value || error.value) chartCutoff.value = null;
  if (error.value || detail.value || !localEligible.value) {
    retainedMissing.value = missing.value && localEligible.value;
  }
});
const localOnly = computed(() => localEligible.value && retainedMissing.value);
const displayError = computed(() => error.value ?? (missing.value && !localOnly.value
  ? "当前投影暂不可用；等待下一次权威状态观察。" : null));
const row = computed(() => currentDetail.value && "summary" in currentDetail.value
  ? currentDetail.value.summary : null);
const historyAt = computed(() => {
  if (localOnly.value) return store.observedAt ?? store.snapshot?.observedAt;
  return enhanced.value
    ? chartCutoff.value
    : ready.value && row.value ? currentDetail.value?.observedAt : null;
});
</script>

<template>
  <section class="runtime-page">
    <PageIntro :title="`个股详情 · ${symbol}`" description="从当前判断到原始证据，逐项核对这份计划。" />
    <p v-if="loading" role="status">正在读取当前计划投影。</p>
    <p v-if="displayError" role="status">{{ displayError }}</p>
    <p v-if="localOnly" role="status">该股票没有监控投影，仅展示本地历史 K 线。</p>
    <template v-if="currentDetail">
      <StatusBoard :status="currentDetail.runtimeStatus" :historical="store.transport !== 'LIVE' || !!store.error" />
      <template v-if="'summary' in currentDetail">
        <PlanRow :row="currentDetail.summary" detail />
        <ReferenceMarketPanel v-if="currentDetail.legacyDetails && currentDetail.summary.availability !== 'UNAVAILABLE' && currentDetail.summary.planFamily === 'LEGACY_LOW_BUY'"
          :plan="currentDetail.summary.decision" :reference="currentDetail.legacyDetails.referenceMarket" :evidence="currentDetail.legacyDetails.indexConditionEvidence" />
      </template>
      <p v-else>该股票当前没有活动计划。</p>
    </template>
    <HistoryPanel v-if="historyAt" :key="symbol" :symbol="symbol" :observed-at="historyAt"
      :enhanced="enhanced" :can-prepare="canPrepare" :chart-only="localOnly"
      :decision="row && row.availability !== 'UNAVAILABLE' && row.planFamily === 'LEGACY_LOW_BUY' ? row.decision : null"
      :chart-state="row ? historyChartState(row, store.transport) : (!currentDetail && !localOnly) || store.transport !== 'LIVE' ? 'STALE' : 'CURRENT'" />
    <RouterLink v-if="row" :to="`/plans/${row.planVersionId}`">查看计划与模拟仓位</RouterLink>
  </section>
</template>
