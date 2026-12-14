<script setup lang="ts">
import { computed } from "vue";
import { isShanghaiDateTime } from "../../api/shanghaiTime";
import { formatDisplayDateTime } from "../../formatters/dateTime";

const props = defineProps<{ evidence: Record<string, unknown> }>();
const fields = { HIGH: "最高价", LOW: "最低价", CLOSE: "收盘价" };

function money(value: unknown) {
  return typeof value === "number" && Number.isSafeInteger(value) && value > 0
    ? (value / 100).toFixed(2) : null;
}

const observation = computed(() => {
  const { field, operator, price_fen, observed_fen, bar_end, received_at, delay_seconds } = props.evidence;
  const price = money(observed_fen), threshold = money(price_fen);
  if (!price || !threshold || (field !== "LOW" && field !== "HIGH" && field !== "CLOSE") ||
      (operator !== "GTE" && operator !== "LTE") || !isShanghaiDateTime(bar_end) ||
      !isShanghaiDateTime(received_at) || Date.parse(received_at) < Date.parse(bar_end) ||
      typeof delay_seconds !== "number" || !Number.isFinite(delay_seconds) || delay_seconds < 0) return null;
  return { field: fields[field], price, threshold, comparator: operator === "GTE" ? "≥" : "≤",
    barEnd: bar_end, received: received_at, delay: delay_seconds };
});
</script>

<template>
  <div class="minute-observation" data-minute-observation>
    <template v-if="observation">
      <strong>1 分钟{{ observation.field }} {{ observation.price }} 元 {{ observation.comparator }} {{ observation.threshold }} 元</strong>
      <span>行情时间 <time :datetime="observation.barEnd">{{ formatDisplayDateTime(observation.barEnd) }}</time></span>
      <span>接收时间 <time :datetime="observation.received">{{ formatDisplayDateTime(observation.received) }}</time></span>
      <span>数据延迟 {{ observation.delay }} 秒，仅供观察。</span>
    </template>
    <span v-else>分钟观察数据不完整，请核对提醒证据。</span>
  </div>
</template>

<style scoped>
.minute-observation { display: grid; gap: var(--space-1); margin-block: var(--space-2); font-variant-numeric: tabular-nums; }
.minute-observation time { display: inline; }
</style>
