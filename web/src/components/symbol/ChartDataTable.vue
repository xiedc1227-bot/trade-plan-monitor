<script setup lang="ts">
import { computed, shallowRef, useTemplateRef, watch } from "vue";
import type { ChartSeriesView } from "../../api/symbols";
import { formatDisplayDateTime } from "../../formatters/dateTime";
import { formatChartValue, formatChartVolume, studyLabel } from "./chartOptions";

const props = defineProps<{
  items: ChartSeriesView["items"];
  columns: readonly string[];
  activeTime: string | null;
}>();

// Bound the DOM even when a 10,000-bar minute history is fully zoomed out.
const pageSize = 50;
const page = shallowRef(0);
const pages = computed(() => Math.ceil(props.items.length / pageSize));
const visible = computed(() => props.items.slice(page.value * pageSize, (page.value + 1) * pageSize));
const timeIndex = computed(() => new Map(props.items.map((item, i) => [item.time, i])));
watch([timeIndex, () => props.activeTime], ([index, time]) => {
  const row = time ? index.get(time) : undefined;
  page.value = row === undefined ? Math.max(0, pages.value - 1) : Math.floor(row / pageSize);
}, { immediate: true });

// Scroll the table only. Moving the crosshair must not scroll the whole page.
const scroller = useTemplateRef<HTMLDivElement>("scroller");
function revealFocus(): void {
  const area = scroller.value;
  if (!area?.clientHeight) return;
  const current = area.querySelector("tr[aria-current]")?.getBoundingClientRect();
  if (!current) return;
  const top = area.getBoundingClientRect().top;
  const heading = area.querySelector("thead")?.offsetHeight ?? 0;
  if (current.top < top + heading) area.scrollTop += current.top - top - heading;
  else if (current.bottom > top + area.clientHeight) area.scrollTop += current.bottom - top - area.clientHeight;
}
watch(() => props.activeTime, revealFocus, { flush: "post" });
</script>

<template>
  <details class="data-table" @toggle="revealFocus">
    <summary>图表数据表格替代 <span>当前视窗 {{ items.length }} 根</span></summary>
    <div v-if="pages > 1" class="pagination">
      <button type="button" :disabled="page === 0" @click="page--">上一页</button>
      <span>第 {{ page + 1 }} / {{ pages }} 页</span>
      <button type="button" :disabled="page >= pages - 1" @click="page++">下一页</button>
    </div>
    <div ref="scroller" class="scroller" tabindex="0" role="region" aria-label="图表数据，可横向滚动">
      <table data-testid="chart-data-table">
        <caption>上海时间 · 价格单位为元 · — 表示该时点没有可用值</caption>
        <thead>
          <tr>
            <th scope="col">时间</th>
            <th scope="col">开</th>
            <th scope="col">高</th>
            <th scope="col">低</th>
            <th scope="col">收</th>
            <th scope="col">成交量（股）</th>
            <th v-for="column in columns" :key="column" scope="col">{{ studyLabel(column) }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in visible" :key="item.time" :aria-current="activeTime === item.time ? 'true' : undefined">
            <th scope="row"><time :datetime="item.time">{{ formatDisplayDateTime(item.time) }}</time></th>
            <td>{{ formatChartValue(item.openYuan) }}</td>
            <td>{{ formatChartValue(item.highYuan) }}</td>
            <td>{{ formatChartValue(item.lowYuan) }}</td>
            <td>{{ formatChartValue(item.closeYuan) }}</td>
            <td>{{ formatChartVolume(item.volumeShares) }}</td>
            <td v-for="column in columns" :key="column">{{ formatChartValue(item.indicators[column]) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </details>
</template>

<style scoped>
.data-table {
  min-width: 0;
  border-block-start: var(--border-technical);
}

.data-table summary {
  cursor: pointer;
  padding-block: var(--space-3);
  font-weight: 600;
}

.data-table summary span,
.data-table caption,
.pagination {
  font-size: .8125rem;
  color: var(--color-text-muted);
  font-weight: 400;
}

.data-table summary span { margin-inline-start: var(--space-2); }
.pagination {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2);
  margin-block-end: var(--space-2);
}

.scroller { max-height: 24rem; overflow: auto; }
.data-table table { width: 100%; border-spacing: 0; font-family: var(--font-numeric); }
.data-table caption { text-align: start; font-family: var(--font-interface); }
.data-table :is(th, td) {
  text-align: right;
  padding: var(--space-2);
  white-space: nowrap;
  border-block-end: var(--border-technical);
}
.data-table thead th {
  position: sticky;
  top: 0;
  background: var(--color-surface-raised);
}
.data-table :is(th, td):first-child { text-align: left; }
.data-table tr[aria-current] :is(th, td) {
  background: var(--color-surface-raised);
  color: var(--color-signal-watch-amber);
}
</style>
