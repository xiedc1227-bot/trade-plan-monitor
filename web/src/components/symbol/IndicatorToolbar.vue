<script setup lang="ts">
import type { ChartInterval } from "../../api/symbols";
import type { ChartStudy } from "./chartOptions";

import type { ViewportAction } from "../../composables/useChartViewport";

const props = defineProps<{
  interval: ChartInterval;
  studies: readonly ChartStudy[];
  dailyOnly: boolean;
  first: number;
  last: number;
  count: number;
}>();

const emit = defineEmits<{
  intervalChange: [interval: ChartInterval];
  toggle: [study: ChartStudy];
  move: [action: ViewportAction];
}>();

const periods = [
  ["DAILY", "日线"],
  ["FIVE_MINUTES", "5 分钟"],
  ["ONE_MINUTE", "1 分钟"],
] as const;

const studyLabels = [
  ["MA", "均线"],
  ["BOLL", "布林带"],
  ["VOLUME", "成交量"],
  ["MACD", "MACD"],
  ["RSI14", "RSI14"],
  ["ATR14", "ATR14"],
] as const;

function supported(study: ChartStudy): boolean {
  return props.interval !== "ONE_MINUTE" || study === "VOLUME";
}
</script>

<template>
  <div class="indicator-toolbar">
    <div class="controls periods" role="group" aria-label="K 线周期">
      <button
        v-for="[key, label] in periods"
        :key="key"
        type="button"
        :aria-pressed="key === interval"
        :disabled="dailyOnly && key !== 'DAILY'"
        @click="emit('intervalChange', key)"
      >{{ label }}</button>
    </div>
    <div class="controls studies" role="group" aria-label="技术指标">
      <button
        v-for="[key, label] in studyLabels"
        :key="key"
        type="button"
        :aria-pressed="supported(key) && studies.includes(key)"
        :disabled="!supported(key)"
        @click="emit('toggle', key)"
      >{{ label }}</button>
    </div>
    <div class="controls viewport" role="group" aria-label="图表视窗">
      <button type="button" aria-label="向前查看" title="向前查看" :disabled="first <= 0" @click="emit('move', 'earlier')">‹</button>
      <button type="button" aria-label="放大视窗" title="放大视窗" :disabled="last - first < 2" @click="emit('move', 'narrower')">+</button>
      <button type="button" aria-label="缩小视窗" title="缩小视窗" :disabled="last - first + 1 >= count" @click="emit('move', 'wider')">−</button>
      <button type="button" aria-label="向后查看" title="向后查看" :disabled="last >= count - 1" @click="emit('move', 'later')">›</button>
      <button type="button" aria-label="重置视窗" title="重置视窗，查看最近的 K 线" :disabled="!count" @click="emit('move', 'reset')">重置</button>
    </div>
  </div>
  <p v-if="interval === 'ONE_MINUTE'" class="hint">1 分钟仅展示原始 K 线、成交量和事件，未计算技术指标。</p>
  <p v-if="dailyOnly" class="hint">历史快照仅含生成时的日线。</p>
</template>

<style scoped>
.indicator-toolbar,
.controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-1);
}

.indicator-toolbar {
  gap: var(--space-3);
  font-size: .875rem;
}

.controls button {
  min-height: 2.25rem;
  padding: var(--space-1) var(--space-3);
  font-weight: 600;
  background: transparent;
  color: var(--color-text-muted);
  border-color: transparent;
}

.periods {
  border: var(--border-technical);
  background: var(--color-surface-ink);
  padding: .125rem;
  border-radius: var(--radius-control);
}

.periods button[aria-pressed="true"] {
  background: var(--color-signal-watch-amber);
  color: var(--color-surface-ink);
}

.studies button[aria-pressed="true"] {
  background: var(--color-surface-raised);
  border-color: var(--color-signal-info-cyan);
  color: var(--color-signal-info-cyan);
}

.viewport { margin-inline-start: auto; }
.viewport button {
  border: var(--border-technical);
  padding-inline: var(--space-2);
  min-width: 2.25rem;
  font-size: 1.1rem;
  color: var(--color-text-mineral);
}
.viewport button:last-child { font-size: .875rem; }

.hint {
  color: var(--color-text-muted);
  font-size: .875rem;
  margin: 0;
}

@media (max-width: 55rem) {
  .viewport { margin-inline-start: 0; }
  .controls button { min-height: 2.75rem; }
  .studies button { padding-inline: var(--space-2); }
}
</style>
