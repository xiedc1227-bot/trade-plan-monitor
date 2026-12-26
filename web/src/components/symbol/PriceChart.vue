<script setup lang="ts">
import { BarChart, CandlestickChart, LineChart, ScatterChart } from "echarts/charts";
import {
  AriaComponent,
  DataZoomComponent,
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  TooltipComponent,
} from "echarts/components";
import { init, use } from "echarts/core";
import type { ECharts, EChartsCoreOption } from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";
import { computed, onBeforeUnmount, onMounted, shallowRef, useId, useTemplateRef, watch } from "vue";

import type { ChartSeriesView } from "../../api/symbols";
import { mapChartHistory, type ChartSeries } from "../../composables/useChartSeries";
import { formatDisplayDateTime } from "../../formatters/dateTime";
import {
  axisRange, buildHistoryOption, chartHeight, indicesToRange, rangeToIndices, visibleRange,
  type ChartRange, type ChartStudy,
} from "./chartOptions";
export type { ChartRange } from "./chartOptions";

interface Props {
  series?: ChartSeries;
  history?: ChartSeriesView;
  overlays?: ChartSeries | undefined;
  studies?: readonly ChartStudy[];
  range?: ChartRange | null;
  stale: boolean;
  notice?: string;
}

interface Emits {
  rangeChange: [range: ChartRange];
  focusTime: [time: string];
}

interface DataZoomPayload {
  batch?: Array<{ end?: number; start?: number }>;
  end?: number;
  start?: number;
}

const props = defineProps<Props>();
const emit = defineEmits<Emits>();
const statusId = useId();
const container = useTemplateRef<HTMLDivElement>("container");
const chart = shallowRef<ECharts | null>(null);
const enhanced = computed(() => props.history ? mapChartHistory(props.history, props.overlays) : null);
const height = computed(() => props.history
  ? chartHeight(props.history.interval, props.studies ?? []) + "px"
  : undefined);
let viewport: ChartRange | null = null;
let observer: ResizeObserver | undefined;

use([
  AriaComponent,
  ...(props.history ? [BarChart, LineChart] : []),
  CandlestickChart,
  CanvasRenderer,
  DataZoomComponent,
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  ScatterChart,
  TooltipComponent,
]);

watch(() => props.history, () => { viewport = null; });
watch([() => props.series, enhanced, () => props.studies], renderSeries, { flush: "post" });
watch(() => props.range, (range) => {
  if (!enhanced.value || !range || (
    range.startPercent === viewport?.startPercent && range.endPercent === viewport.endPercent
  )) return;
  viewport = range;
  applyZoom(axisRange(enhanced.value, range));
}, { flush: "post" });

onMounted(() => {
  if (container.value === null) return;
  chart.value = init(container.value);
  chart.value.on("datazoom", handleDataZoom);
  chart.value.on("updateAxisPointer", handlePointer);
  if (typeof ResizeObserver !== "undefined") {
    observer = new ResizeObserver(resizeChart);
    observer.observe(container.value);
  }
  window.addEventListener("resize", resizeChart);
  renderSeries();
});

onBeforeUnmount(() => {
  observer?.disconnect();
  window.removeEventListener("resize", resizeChart);
  chart.value?.off("datazoom", handleDataZoom);
  chart.value?.off("updateAxisPointer", handlePointer);
  chart.value?.dispose();
  chart.value = null;
});

function renderSeries(): void {
  const source = enhanced.value;
  if (source) {
    if (!viewport) {
      const count = source.history.items.length;
      viewport = props.range ?? indicesToRange(...rangeToIndices(null, count), count);
      if (!props.range) emit("rangeChange", viewport);
    }
    chart.value?.setOption(buildHistoryOption(source, props.studies ?? [], viewport), { notMerge: true });
  } else if (props.series) {
    chart.value?.setOption(buildOption(props.series), { notMerge: true });
  } else {
    chart.value?.clear();
  }
}

function resizeChart(): void {
  chart.value?.resize();
}

function applyZoom(zoom: ChartRange): void {
  chart.value?.dispatchAction({
    type: "dataZoom", start: zoom.startPercent, end: zoom.endPercent,
  }, { silent: true });
}

function handleDataZoom(...args: unknown[]): void {
  const payload = asDataZoomPayload(args[0]);
  if (payload === null) {
    return;
  }
  const range = payload.batch?.[0] ?? payload;
  if (
    typeof range.start !== "number" ||
    !Number.isFinite(range.start) ||
    typeof range.end !== "number" ||
    !Number.isFinite(range.end)
  ) {
    return;
  }
  const zoom = {
    endPercent: clampPercent(range.end),
    startPercent: clampPercent(range.start),
  };
  const source = enhanced.value;
  viewport = source ? visibleRange(source, zoom) : zoom;
  if (source) {
    // An empty gap can be selected with the slider. Keep the graph and table on
    // the same real bar without synthesizing a value at the missing timestamp.
    const [start, end] = rangeToIndices(zoom, source.slots.length);
    const [first] = rangeToIndices(viewport, source.positions.length);
    const position = source.positions[first];
    if (position !== undefined && (position < start || position > end)) {
      applyZoom(axisRange(source, viewport));
    }
  }
  emit("rangeChange", viewport);
}

function handlePointer(...args: unknown[]): void {
  if (!enhanced.value) return;
  const event = args[0] as { axesInfo?: { axisDim: string; value: number }[] };
  const point = event?.axesInfo?.find((axis) => axis.axisDim === "x");
  const slot = point && enhanced.value.slots[point.value];
  if (slot?.candle) emit("focusTime", slot.time);
}

function asDataZoomPayload(value: unknown): DataZoomPayload | null {
  return typeof value === "object" && value !== null ? (value as DataZoomPayload) : null;
}

function clampPercent(value: number): number {
  return Math.min(100, Math.max(0, value));
}

function buildOption(series: ChartSeries): EChartsCoreOption {
  const markLineData = series.priceLevels.map((level) => ({
    label: { formatter: `${level.label} ${level.valueYuan.toFixed(2)}` },
    name: level.label,
    yAxis: level.valueYuan,
  }));
  if (series.episodeLow !== null) {
    markLineData.push({
      label: {
        formatter: `${series.episodeLow.label} ${series.episodeLow.valueYuan.toFixed(2)}`,
      },
      name: series.episodeLow.label,
      yAxis: series.episodeLow.valueYuan,
    });
  }
  return {
    animation: false,
    aria: { enabled: true },
    dataZoom: [{ end: 100, start: 0, type: "inside" }, { end: 100, start: 0 }],
    grid: { bottom: 72, left: 64, right: 28, top: 32 },
    legend: { data: ["K 线", "指标证据", "提醒"] },
    series: [
      {
        data: series.candles.map((candle) => [
          candle.openYuan,
          candle.closeYuan,
          candle.lowYuan,
          candle.highYuan,
        ]),
        markLine: {
          data: markLineData,
          silent: true,
          symbol: ["none", "none"],
        },
        name: "K 线",
        type: "candlestick",
      },
      {
        data: series.indicators.flatMap((indicator) =>
          indicator.plotTime === null || indicator.value === null
            ? []
            : [{ name: indicator.label, value: [indicator.plotTime, indicator.value] }],
        ),
        name: "指标证据",
        symbol: "diamond",
        symbolSize: 9,
        type: "scatter",
      },
      {
        data: series.alertMarkers.flatMap((marker) =>
          marker.plotTime === null || marker.valueYuan === null
            ? []
            : [{ name: marker.label, value: [marker.plotTime, marker.valueYuan] }],
        ),
        name: "提醒",
        symbol: "pin",
        symbolSize: 14,
        type: "scatter",
      },
    ],
    tooltip: {
      axisPointer: {
        label: {
          formatter: (parameters: { value: string | number }) =>
            formatDisplayDateTime(String(parameters.value)),
        },
      },
      renderMode: "richText",
      trigger: "axis",
    },
    xAxis: {
      axisLabel: { formatter: (value: string) => formatDisplayDateTime(value) },
      data: series.candles.map((candle) => candle.time),
      type: "category",
    },
    yAxis: {
      name: "价格（元）",
      scale: true,
      type: "value",
    },
  };
}
</script>

<template>
  <div class="price-chart" :class="{ 'price-chart--enhanced': history }">
    <p v-if="stale" :id="statusId" class="price-chart__status" role="status">陈旧数据图表</p>
    <p v-else-if="notice" :id="statusId" class="price-chart__notice" role="status">{{ notice }}</p>
    <div
      ref="container"
      class="price-chart__canvas"
      :style="{ height }"
      data-testid="price-chart"
      role="img"
      :aria-describedby="stale || notice ? statusId : undefined"
      :aria-label="stale ? '个股价格图表，当前数据陈旧' : '个股价格图表'"
    />
  </div>
</template>

<style scoped>
.price-chart {
  position: relative;
  min-width: 0;
  background: var(--color-surface-graphite);
  border: var(--border-technical);
}

.price-chart__canvas {
  width: 100%;
  min-height: 28rem;
}

.price-chart--enhanced .price-chart__canvas {
  min-height: 0;
}

.price-chart--enhanced .price-chart__status {
  position: static;
}

.price-chart__notice {
  margin: 0;
  padding: var(--space-2) var(--space-3);
  color: var(--color-text-mineral);
  background: var(--color-surface-raised);
}

.price-chart__status {
  position: absolute;
  z-index: 1;
  inset-block-start: var(--space-2);
  inset-inline-end: var(--space-2);
  margin: 0;
  padding: var(--space-1) var(--space-2);
  color: var(--color-text-mineral);
  background: var(--color-surface-raised);
  border: var(--border-technical);
}

@media (max-width: 39.999rem) {
  .price-chart__canvas {
    min-height: 20rem;
  }
}
</style>
