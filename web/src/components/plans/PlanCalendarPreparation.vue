<script setup lang="ts">
import { computed, onBeforeUnmount, shallowRef } from "vue";
import type { PlanCalendarCommand, PlanCalendarReceipt } from "../../api/generated";
import { ApiClientError } from "../../api/transport";
import { shanghaiDay, type TradeRequest } from "../../composables/useTradeConfirmation";

const props = defineProps<{
  planVersionId: string;
  contentHash: string;
  symbol: string;
  request: TradeRequest;
  busy: boolean;
  visible: boolean;
}>();
const emit = defineEmits<{ pending: [value: boolean] }>();
const exchange = computed(() => {
  if (props.symbol.endsWith(".SH")) return "SSE";
  if (props.symbol.endsWith(".SZ")) return "SZSE";
  if (props.symbol.endsWith(".BJ")) return "BSE";
  return null;
});
const names = { SSE: "上交所", SZSE: "深交所", BSE: "北交所" };
const pending = shallowRef(false);
const receipt = shallowRef<PlanCalendarReceipt | null>(null);
const error = shallowRef("");
const stale = "草稿或日期已变化，请重新打开草稿后准备交易日历。";
let disposed = false;
let midnight: number | undefined;

// The owner keys this component by draft, content hash and symbol.
onBeforeUnmount(() => {
  disposed = true;
  window.clearTimeout(midnight);
  if (pending.value) emit("pending", false);
});

function failureMessage(cause: unknown) {
  if (cause instanceof ApiClientError) {
    if (cause.details.some(item => item.code === "PLAN_CALENDAR_STALE")) return stale;
    if (cause.details.some(item => item.code === "PLAN_CALENDAR_CONFLICT"))
      return "新数据与已有日历冲突，请核对交易所和日期后再登记。";
  }
  return "交易日历暂不可用或数据不完整，请稍后重试。";
}

async function prepare() {
  if (!props.visible || pending.value || props.busy || receipt.value || !exchange.value) return;
  pending.value = true;
  emit("pending", true);
  error.value = "";
  const requestedDay = shanghaiDay();
  try {
    const command: PlanCalendarCommand = { planVersionId: props.planVersionId, contentHash: props.contentHash };
    const result = await props.request<PlanCalendarReceipt>("/api/v1/plan-calendar-preparations", command, crypto.randomUUID());
    if (disposed) return;
    if (result.planVersionId !== props.planVersionId || result.symbol !== props.symbol ||
        result.exchange !== exchange.value || result.asOf !== requestedDay || result.asOf !== shanghaiDay()) {
      error.value = stale;
      return;
    }
    receipt.value = result;
    const tomorrow = Date.parse(`${result.asOf}T00:00:00+08:00`) + 86_400_000;
    midnight = window.setTimeout(() => { receipt.value = null; }, tomorrow - Date.now());
  } catch (cause) {
    if (!disposed) error.value = failureMessage(cause);
  } finally {
    if (!disposed) {
      pending.value = false;
      emit("pending", false);
    }
  }
}
</script>

<template>
  <section v-if="visible && exchange" class="plan-calendar" aria-label="期初仓位交易日历">
    <p>仅核对{{ names[exchange] }}交易日历，缺失时从数据服务获取。已有日历可直接登记。此操作不登记仓位，也不启用计划。</p>
    <button type="button" data-prepare-calendar :disabled="busy || pending || !!receipt" @click="prepare">
      {{ pending ? "正在准备交易日历…" : "准备交易日历" }}
    </button>
    <p v-if="receipt" role="status">
      {{ names[exchange] }}交易日历已就绪（{{ receipt.source === "CACHE" ? "本地缓存" : "数据服务" }}）。
      {{ receipt.asOf }} 前一交易日为 {{ receipt.previousOpen }}，当日或之后首个交易日为 {{ receipt.firstOpen }}，再下一交易日为 {{ receipt.nextOpen }}。
    </p>
    <p v-if="error" role="alert">{{ error }}</p>
  </section>
</template>

<style scoped>
.plan-calendar { display: grid; justify-items: start; gap: var(--space-2); padding: var(--space-3); border: var(--border-technical); }
.plan-calendar p { margin: 0; }
</style>
