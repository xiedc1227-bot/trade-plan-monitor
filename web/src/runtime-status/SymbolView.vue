<script setup lang="ts">
import { computed, shallowRef, watch } from "vue";
import { RouterLink } from "vue-router";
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
const { value: detail, error, loading } = useRuntimeRead((signal) => api.getSymbol(props.symbol, signal), [() => props.symbol, () => store.observedAt, () => store.snapshot]);
const currentDetail = computed(() => {
  const value = detail.value;
  const snapshot = store.snapshot;
  if (!value || !snapshot || value.runtimeGeneration !== snapshot.runtimeGeneration || value.sequence < snapshot.sequence) return null;
  if (!("summary" in value)) return value;
  const installed = snapshot.symbols.find(row => row.symbol === props.symbol);
  return installed && installed.planVersionId === value.summary.planVersionId && installed.planHash === value.summary.planHash &&
    installed.activationRevision === value.summary.activationRevision ? value : null;
});
// A monitor refresh briefly clears currentDetail. Only retain the browsing cutoff,
// never the plan or decision. A new generation or symbol starts with a fresh chart.
const chartCutoff = shallowRef<string | null>(null);
watch([() => props.symbol, () => store.snapshot?.runtimeGeneration], () => {
  chartCutoff.value = null;
});
watch(currentDetail, current => {
  if (current) chartCutoff.value = current.observedAt;
});
const row = computed(() => currentDetail.value && "summary" in currentDetail.value
  ? currentDetail.value.summary : null);
const historyAt = computed(() => enhanced.value
  ? chartCutoff.value
  : ready.value && row.value ? currentDetail.value?.observedAt : null);
</script>

<template>
  <section class="runtime-page">
    <PageIntro :title="`个股详情 · ${symbol}`" description="从当前判断到原始证据，逐项核对这份计划。" />
    <p v-if="loading" role="status">正在读取当前计划投影。</p>
    <p v-if="error" role="status">{{ error }}</p>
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
      :enhanced="enhanced" :can-prepare="canPrepare"
      :decision="row && row.availability !== 'UNAVAILABLE' && row.planFamily === 'LEGACY_LOW_BUY' ? row.decision : null"
      :chart-state="row ? historyChartState(row, store.transport) : !currentDetail || store.transport !== 'LIVE' ? 'STALE' : 'CURRENT'" />
    <RouterLink v-if="row" :to="`/plans/${row.planVersionId}`">查看计划与模拟仓位</RouterLink>
  </section>
</template>
