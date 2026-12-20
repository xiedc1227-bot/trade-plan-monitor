<script setup lang="ts">
import { shallowRef, watch } from "vue";
import type { ExternalDeliveryPage, ExternalDeliveryView } from "../../api/generated";
import { channelLabels } from "../../api/notificationTargets";
import { useNotificationRequest } from "../../composables/useNotificationRequest";
import { formatDisplayDateTime } from "../../formatters/dateTime";
import { outcome, retryBlock } from "./outcomes";

const props = defineProps<{ eventId: string; acknowledged: boolean }>();
const { api, busy, error, message, reset, run } = useNotificationRequest();
const page = shallowRef<ExternalDeliveryPage | null>(null);
const selected = shallowRef<ExternalDeliveryView | null>(null);

async function refresh() {
  selected.value = null;
  page.value = null;
  const result = await run(signal => api.history(props.eventId, signal), "无法读取投递明细，请稍后重试。");
  if (result) page.value = result;
}
watch(() => [props.eventId, props.acknowledged], () => {
  reset();
  void refresh();
}, { immediate: true });

function canRetry(row: ExternalDeliveryView) {
  return !busy.value && !error.value && !props.acknowledged && page.value?.externalEnabled && row.canRetry
    && row.retryBlockReason === null
    && ["UNKNOWN", "FAILED"].includes(row.status) && row.eventId === props.eventId && page.value.items.includes(row);
}
async function retry(row: ExternalDeliveryView) {
  const current = page.value;
  if (!current || !canRetry(row) || selected.value !== row) return;
  selected.value = null;
  const result = await run(signal => api.retry(row, signal), "重试结果尚未确认，请刷新投递明细并核对收件端，避免重复发送。");
  if (result && current === page.value) {
    page.value = { ...current, items: current.items.map(item => item === row ? result : item) };
    message.value = result.status === "PENDING"
      ? result.alias + " 已提交人工重试，请稍后刷新投递明细查看结果。"
      : result.alias + " 重试结果 · " + outcome(result);
  }
}
</script>

<template>
  <section class="delivery" aria-label="外发投递明细">
    <header>
      <h3>外发投递明细</h3>
      <button type="button" :disabled="busy" @click="refresh">刷新投递明细</button>
    </header>
    <p>投递记录与已读状态、模拟成交和持仓相互独立。</p>
    <p v-if="busy" role="status">正在核对投递状态…</p>
    <p v-if="message" role="status">{{ message }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-if="page">
      <p v-if="!page.externalEnabled" class="warning">外发已关闭，仅可查看投递记录。</p>
      <p v-if="!page.items.length">此提醒暂无外发记录。</p>
      <article v-for="item in page.items" :key="item.deliveryId" class="record">
        <header>
          <h4>{{ item.alias }} · {{ channelLabels[item.channel] }}</h4>
          <strong :class="{ warning: ['FAILED', 'UNKNOWN', 'HOLD'].includes(item.status) }">{{ outcome(item) }}</strong>
        </header>
        <p>目标版本 {{ item.targetRevision }} · 收件配置版本 {{ item.destinationRevision }}</p>
        <details v-if="item.attempts.length">
          <summary>查看 {{ item.attempts.length }} 次投递尝试</summary>
          <ul>
            <li v-for="attempt in item.attempts" :key="attempt.number">
              第 {{ attempt.number }} 次 · <time :datetime="attempt.startedAt">{{ formatDisplayDateTime(attempt.startedAt) }}</time>
              · {{ outcome(attempt) }}
            </li>
          </ul>
        </details>
        <p v-else>尚未发送</p>
        <p v-if="item.status === 'UNKNOWN'" class="warning">收件端可能已收到。系统不会自动重发，请先核对。</p>
        <p v-if="item.retryBlockReason" class="warning">{{ retryBlock(item.retryBlockReason) }}</p>
        <div v-if="selected === item" class="confirm">
          <p class="warning">仅重试 {{ item.alias }} 的原收件目标，可能重复送达。请先核对收件端和版本。</p>
          <button type="button" :disabled="!canRetry(item)" @click="retry(item)">已核对，确认重试</button>
          <button type="button" @click="selected = null">取消重试</button>
        </div>
        <button v-else-if="item.canRetry && item.retryBlockReason === null" type="button" :disabled="!canRetry(item)"
          @click="selected = item; message = ''">人工重试</button>
      </article>
    </template>
  </section>
</template>

<style scoped>
.delivery, .record { display: grid; gap: var(--space-2); min-width: 0; overflow-wrap: anywhere; }
.delivery { padding: var(--space-3); border-inline-start: .25rem solid var(--color-signal-info-cyan); }
.record { border-block-start: var(--border-technical); padding-block: var(--space-3); }
.delivery header { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: var(--space-2); }
.delivery h3, .delivery h4, .delivery p { margin: 0; }
.delivery p { line-height: 1.6; color: var(--color-text-muted); }
.delivery .warning { color: var(--color-signal-watch-amber); }
.delivery button, .delivery summary { min-height: 2.75rem; justify-self: start; cursor: pointer; }
.delivery summary { line-height: 2.75rem; }
.delivery button:disabled { cursor: not-allowed; }
.confirm { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.confirm p { flex-basis: 100%; }
</style>
