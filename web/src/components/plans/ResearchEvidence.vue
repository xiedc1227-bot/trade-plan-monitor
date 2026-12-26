<script setup lang="ts">
import type { Observation } from "../../api/research";
import { formatDisplayDateTime } from "../../formatters/dateTime";
import { researchLabel } from "./researchLabels";

defineProps<{ observations: Observation[]; prefix: string }>();

function display(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return researchLabel(String(value));
}

function observationValue(item: Observation) {
  const value = item.value;
  if (item.unit === "ohlcv" && value && typeof value === "object" && "open" in value && "high" in value
    && "low" in value && "close" in value && "volume" in value) {
    return `开 ${value.open}　高 ${value.high}　低 ${value.low}　收 ${value.close} 元　量 ${value.volume} 股`;
  }
  return [display(value), item.unit ? display(item.unit) : ""].join(" ").trim();
}
</script>

<template>
  <div class="evidence" role="region" tabindex="0" aria-label="冻结证据明细，可滚动">
    <table>
      <caption>证据明细 · 时间按上海时间显示，回看保留原采集时间</caption>
      <thead>
        <tr>
          <th scope="col">指标 / 引用</th>
          <th scope="col">观测值</th>
          <th scope="col">来源</th>
          <th scope="col">观测时点</th>
          <th scope="col">采集时间</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(item, index) in observations" :id="prefix + '-' + index"
          :key="item.evidenceId" tabindex="-1">
          <th scope="row">{{ index + 1 }} · {{ researchLabel(item.metric) }}<small>{{ item.evidenceId }}</small></th>
          <td>{{ observationValue(item) }}</td>
          <td>{{ item.source }}<small v-if="item.sourceUrl">{{ item.sourceUrl }}</small></td>
          <td>{{ formatDisplayDateTime(item.asOf) }}</td>
          <td>{{ formatDisplayDateTime(item.retrievedAt) }}</td>
        </tr>
      </tbody>
    </table>
    <p v-if="!observations.length">无可引用证据。</p>
  </div>
</template>

<style scoped>
.evidence { min-width: 0; overflow: auto; max-height: 28rem; border: var(--border-technical); border-radius: var(--radius-control); }
table { min-width: 47rem; width: 100%; border-spacing: 0; text-align: start; font-variant-numeric: tabular-nums; }
caption { text-align: start; padding: var(--space-3); color: var(--color-text-muted); }
th, td { text-align: start; padding: var(--space-2) var(--space-3); border-top: var(--border-technical);
  min-width: 8rem; max-width: 19rem; overflow-wrap: anywhere; }
thead th { position: sticky; top: 0; background: var(--color-surface-raised); }
tbody th { min-width: 13rem; color: var(--color-text-mineral); }
small { display: block; color: var(--color-text-muted); }
tr:focus { background: var(--color-surface-raised); outline: 2px solid var(--color-signal-watch-amber); outline-offset: -2px; }
tr { scroll-margin-top: 3rem; }
</style>
