<script setup lang="ts">
import { computed, shallowRef, useTemplateRef, watch } from "vue";
import type { ChartInterval } from "../../api/symbols";
import { useChartViewport } from "../../composables/useChartViewport";
import { useChartHistory } from "../../composables/useChartHistory";
import type { ChartSeries } from "../../composables/useChartSeries";
import type { SymbolHistoryRange } from "../../composables/useSymbolDetail";
import { formatDisplayDateTime } from "../../formatters/dateTime";
import ChartDataTable from "./ChartDataTable.vue";
import IndicatorToolbar from "./IndicatorToolbar.vue";
import PriceChart, { type ChartRange } from "./PriceChart.vue";
import {
  formatChartValue,
  formatChartVolume,
  indicesToRange,
  studyColumns,
  type ChartStudy,
} from "./chartOptions";

const props = defineProps<{
  symbol: string;
  observedAt: string;
  canPrepare: boolean;
  historyRange?: SymbolHistoryRange | null;
  overlays?: ChartSeries;
  snapshotId?: string;
  frozen?: { seriesHash: string; basisId: string; formulaVersion: string };
  locate?: { day: string } | null;
  stale?: boolean;
  notice?: string;
}>();
const emit = defineEmits<{ rangeChange: [range: ChartRange] }>();

const interval = shallowRef<ChartInterval>("DAILY");
const studies = shallowRef<readonly ChartStudy[]>(["MA", "VOLUME"]);
const confirming = shallowRef(false);

watch([() => props.symbol, () => props.snapshotId], () => { interval.value = "DAILY"; });
watch([interval, () => props.symbol, () => props.snapshotId, () => props.historyRange], () => {
  confirming.value = false;
});
watch(() => props.canPrepare, () => { confirming.value = false; });

// Use the latest observation for explicit reads and after preparation without
// replacing a user's chart on every heartbeat.
let latest = props.observedAt;
watch(() => props.observedAt, next => {
  const rollover = latest.slice(0, 10) !== next.slice(0, 10)
    || (latest.slice(11, 16) < "15:00" && next.slice(11, 16) >= "15:00");
  latest = next;
  if (rollover && !props.snapshotId && !props.historyRange && !preparing.value) reload();
}, { flush: "sync" });

function defaultStart(): string {
  // A long suspension can put an old level outside the live view's date range.
  if (props.snapshotId) return "1990-01-01T00:00:00.000000+08:00";
  // Subtract calendar days from the Shanghai date, independent of the browser's time zone.
  const date = new Date(latest.slice(0, 10) + "T00:00:00Z");
  if (interval.value === "DAILY") date.setUTCDate(date.getUTCDate() - 800);
  return date.toISOString().slice(0, 10) + "T00:00:00.000000+08:00";
}

const { history: result, loading, error: requestError, preparing, prepare, reload } = useChartHistory(() => ({
  symbol: props.symbol,
  interval: interval.value,
  startAt: props.historyRange?.startAt ?? defaultStart(),
  endAt: props.historyRange?.endAt ?? latest,
  ...(props.snapshotId ? { snapshotId: props.snapshotId } : {}),
}), () => props.canPrepare);

const mismatch = computed(() => {
  const row = result.value;
  const binding = props.frozen;
  return !!row && !!binding && (!props.snapshotId || binding.seriesHash !== row.seriesHash
    || binding.basisId !== row.basisId || binding.formulaVersion !== row.formulaVersion);
});
const source = computed(() => mismatch.value ? null : result.value);
const error = computed(() => mismatch.value ? "图表与报告的行情版本不一致，已停止展示。" : requestError.value);

const { history, activeTime, range, count, bounds, visible, focused, setRange, move } = useChartViewport(
  source, loading,
  () => [props.symbol, interval.value, props.snapshotId, props.historyRange?.startAt, props.historyRange?.endAt].join("/"),
  next => emit("rangeChange", next),
);
const shownStudies = computed(() => interval.value === "ONE_MINUTE"
  ? studies.value.filter(key => key === "VOLUME")
  : studies.value);
const columns = computed(() => studyColumns(interval.value, shownStudies.value));
const warming = computed(() => visible.value.some(row => columns.value.some(key => row.indicators[key] == null)));

const readout = useTemplateRef<HTMLElement>("readout");
const missingDate = shallowRef(false);
watch([history, () => props.locate], ([row, selection]) => {
  missingDate.value = false;
  if (!row || !props.snapshotId || !selection) return;
  const index = row.items.findIndex(bar => bar.time.slice(0, 10) === selection.day);
  if (index < 0) {
    missingDate.value = true;
    return;
  }
  const size = Math.min(45, row.items.length);
  const start = Math.max(0, Math.min(row.items.length - size, index - Math.floor(size / 2)));
  setRange(indicesToRange(start, start + size - 1, row.items.length));
  activeTime.value = row.items[index]!.time;
  readout.value?.focus({ preventScroll: true });
  readout.value?.scrollIntoView?.({ block: "center" });
}, { flush: "post" });

const gaps = computed(() => history.value?.gaps ?? []);
const reasons = computed(() => new Set(gaps.value.map(gap => gap.code)));
const staleChart = computed(() => loading.value || reasons.value.has("STALE") || (!props.snapshotId && props.stale === true));
const gapMessages = computed(() => {
  const notes: string[] = [];
  for (const [code, label] of [["SUSPENDED", "停牌"], ["MISSING_BAR", "行情断档"]] as const) {
    const dates = gaps.value.filter(gap => gap.code === code);
    if (dates.length) {
      const first = dates[0]?.time;
      const date = interval.value === "DAILY" ? first?.slice(0, 10) : formatDisplayDateTime(first, "");
      notes.push((date ? date + " " : "") + label + (dates.length > 1 ? "，共 " + dates.length + " 处" : ""));
    }
  }
  if (reasons.value.has("STALE")) notes.push("本地日线已陈旧，请核对截止时间。");
  if (warming.value) notes.push("指标预热数据不足，缺值以 — 表示。");
  return notes;
});
const emptyMessage = computed(() => {
  if (reasons.value.has("SERIES_REFRESH_PENDING")) return "行情已更正，等待重新核验日线。";
  if (reasons.value.has("NO_VERIFIED_DAILY")) return "本地暂无已核验的前复权日线。";
  if (reasons.value.has("NO_DATA_IN_RANGE")) return "所选时间范围内暂无 K 线，请调整查询范围。";
  return "本地暂无该周期的 K 线数据。";
});
const offerPreparation = computed(() =>
  props.canPrepare && !props.snapshotId && interval.value === "DAILY" &&
  ["NO_VERIFIED_DAILY", "NO_LOCAL_DATA", "SERIES_REFRESH_PENDING", "STALE"].some(code => reasons.value.has(code)),
);

function confirmPreparation(): void {
  if (!confirming.value || !offerPreparation.value || preparing.value) return;
  confirming.value = false;
  void prepare();
}

function toggleStudy(key: ChartStudy): void {
  studies.value = studies.value.includes(key)
    ? studies.value.filter(item => item !== key)
    : [...studies.value, key];
}
</script>

<template>
  <section class="chart-panel" aria-label="增强行情图表" data-testid="chart-panel" :aria-busy="loading || preparing">
    <IndicatorToolbar
      :interval="interval" :studies="shownStudies" :daily-only="!!snapshotId"
      :first="bounds[0]" :last="bounds[1]" :count="count"
      @interval-change="interval = $event" @toggle="toggleStudy" @move="move"
    />

    <p v-if="loading || preparing" role="status" class="chart-note">
      {{ preparing ? "正在准备并核验日线资料…" : "正在读取本地行情…" }}
    </p>
    <div v-if="error" class="chart-note chart-warning" role="alert">
      {{ error }}
      <button type="button" :disabled="loading || preparing" @click="reload()">重新读取</button>
    </div>
    <div v-if="!loading && !preparing && history && !count" role="status" class="chart-note" data-testid="chart-empty">
      {{ emptyMessage }}
    </div>
    <ul v-if="gapMessages.length" class="chart-gaps" aria-label="行情与指标提示">
      <li v-for="message in gapMessages" :key="message">{{ message }}</li>
    </ul>
    <div v-if="offerPreparation && !loading && !preparing" class="preparation">
      <button v-if="!confirming" type="button" @click="confirming = true">准备日线资料</button>
      <template v-else>
        <p role="status">将为 {{ symbol }} 补齐日线资料，缺少本地数据时会请求行情供应商。确认后保存研究快照。</p>
        <button type="button" class="confirm" @click="confirmPreparation">确认准备</button>
        <button type="button" @click="confirming = false">取消</button>
      </template>
    </div>

    <template v-if="history && count">
      <div class="chart-meta">
        <span>{{ snapshotId ? "历史快照 · " : "" }}{{ interval === "DAILY" ? "前复权" : "原价" }} · {{ count }} 根</span>
        <span v-if="interval === 'DAILY' && !historyRange && !snapshotId">默认最多 500 根，提交查询后按所选范围显示</span>
        <span>{{ snapshotId ? "行情核验截止" : "截止" }} {{ formatDisplayDateTime(history.asOf) }}（上海）</span>
        <span v-if="history.formulaVersion">{{ history.formulaVersion }}</span>
        <button v-if="!error" type="button" :disabled="loading || preparing" @click="reload()">重新读取</button>
      </div>
      <p v-if="missingDate" role="status" class="chart-warning">本次快照没有该日的 K 线，未定位其他日期。</p>
      <div v-if="focused" ref="readout" tabindex="-1" class="chart-readout" data-testid="chart-readout">
        <time :datetime="focused.time">{{ formatDisplayDateTime(focused.time) }}</time>
        <span>开 <b>{{ formatChartValue(focused.openYuan) }}</b></span>
        <span>高 <b>{{ formatChartValue(focused.highYuan) }}</b></span>
        <span>低 <b>{{ formatChartValue(focused.lowYuan) }}</b></span>
        <span>收 <b>{{ formatChartValue(focused.closeYuan) }}</b> 元</span>
        <span>量 <b>{{ formatChartVolume(focused.volumeShares) }}</b> 股</span>
      </div>
      <PriceChart
        :history="history" :overlays="snapshotId ? undefined : overlays"
        :studies="shownStudies" :stale="staleChart" :notice="notice ?? ''" :range="range"
        @range-change="setRange" @focus-time="activeTime = $event"
      />
      <p v-if="interval === 'ONE_MINUTE'" class="minute-note">
        分钟线不含单列的 09:30 开盘记录。全天成交量以正式日线为准。
      </p>
      <ChartDataTable :items="visible" :columns="columns" :active-time="focused?.time ?? null" />
    </template>
  </section>
</template>

<style scoped>
.chart-panel {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-3);
  min-width: 0;
  background: var(--color-surface-graphite);
  border: var(--border-technical);
  border-radius: var(--radius-panel);
  padding: var(--space-4);
}

.chart-meta,
.chart-readout,
.chart-gaps,
.preparation {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-1) var(--space-4);
}

.chart-meta,
.chart-readout,
.minute-note,
.chart-gaps {
  color: var(--color-text-muted);
  font-size: .8125rem;
  margin: 0;
}

.chart-meta button { margin-inline-start: auto; min-height: 2rem; }
.chart-meta span:first-child { color: var(--color-signal-info-cyan); }
.chart-readout { font-family: var(--font-numeric); font-variant-numeric: tabular-nums; }
.chart-readout b,
.chart-readout time { color: var(--color-text-mineral); font-weight: 500; }
.chart-note {
  margin: 0;
  padding: var(--space-3);
  background: var(--color-surface-raised);
}
.chart-gaps { list-style: none; padding: 0; }
.chart-gaps,
.chart-warning { color: var(--color-signal-watch-amber); }
.preparation p { margin: 0; }
.preparation .confirm { color: var(--color-surface-ink); background: var(--color-signal-watch-amber); }

@media (max-width: 40rem) {
  .chart-panel { padding: var(--space-2); }
}
</style>
