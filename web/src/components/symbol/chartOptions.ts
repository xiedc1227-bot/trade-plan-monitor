import type { ChartInterval } from "../../api/symbols";
import type { ChartHistorySeries, ChartSlot } from "../../composables/useChartSeries";
import { formatDisplayDateTime } from "../../formatters/dateTime";

export type ChartStudy = "MA" | "BOLL" | "VOLUME" | "MACD" | "RSI14" | "ATR14";
export interface ChartRange {
  endPercent: number;
  startPercent: number;
}

const columns = {
  BOLL: ["BOLL_UPPER", "BOLL_MIDDLE", "BOLL_LOWER"],
  MACD: ["MACD_DIF", "MACD_DEA", "MACD_HIST"],
  RSI14: ["RSI14"], ATR14: ["ATR14"],
};
const labels: Record<string, string> = {
  BOLL_UPPER: "布林上轨", BOLL_MIDDLE: "布林中轨", BOLL_LOWER: "布林下轨",
  MACD_DIF: "DIF", MACD_DEA: "DEA", MACD_HIST: "MACD 柱",
};
const ink = "#181b19";
const muted = "#a7afa4";
const rule = "#394039";
const amber = "#e4bc72";
const up = "#f58b77";
const down = "#87c6a5";
const colors: Record<string, string> = {
  MA20: amber, MA50: "#78cddd", MA60: "#78cddd", MA200: "#c3a9f7",
  BOLL_UPPER: "#f398bc", BOLL_MIDDLE: "#e0e5df", BOLL_LOWER: down,
  MACD_DIF: amber, MACD_DEA: "#78cddd", RSI14: "#c3a9f7", ATR14: "#78cddd",
};

export function studyLabel(key: string): string {
  return labels[key] ?? key;
}

function priceStudies(interval: ChartInterval, studies: readonly ChartStudy[]): string[] {
  if (interval === "ONE_MINUTE") return [];
  const names: string[] = [];
  if (studies.includes("MA")) {
    names.push(...(interval === "DAILY" ? ["MA20", "MA60"] : ["MA20", "MA50", "MA200"]));
  }
  if (studies.includes("BOLL")) names.push(...columns.BOLL);
  return names;
}

export function studyColumns(interval: ChartInterval, studies: readonly ChartStudy[]): string[] {
  const names = priceStudies(interval, studies);
  for (const key of panes(interval, studies)) {
    if (key !== "VOLUME") names.push(...columns[key]);
  }
  return names;
}

export function formatChartValue(value: string | null | undefined): string {
  if (value == null) return "—";
  const [whole, fraction = ""] = value.split(".");
  return `${whole}.${fraction.replace(/0+$/, "").padEnd(2, "0")}`;
}

const shares = new Intl.NumberFormat("zh-CN");

export function formatChartVolume(value: number): string {
  return shares.format(value);
}

export function rangeToIndices(range: ChartRange | null, length: number): [number, number] {
  if (!range) return [Math.max(0, length - 120), length - 1];
  if (length === 0) return [0, -1];
  const index = (percent: number) =>
    Math.max(0, Math.min(length - 1, Math.round((percent * (length - 1)) / 100)));
  const first = index(range.startPercent);
  return [first, Math.max(first, index(range.endPercent))];
}

export function indicesToRange(first: number, last: number, length: number): ChartRange {
  if (length < 2) return { startPercent: 0, endPercent: 100 };
  const percent = (index: number) => Math.max(0, Math.min(100, (100 * index) / (length - 1)));
  return { startPercent: percent(first), endPercent: percent(last) };
}

// ECharts has a category for each gap. Public zoom and table indexes count real bars only.
export function axisRange(series: ChartHistorySeries, range: ChartRange | null): ChartRange {
  const { slots, positions } = series;
  const [first, last] = rangeToIndices(range, positions.length);
  return indicesToRange(
    first === 0 ? 0 : positions[first]!,
    last === positions.length - 1 ? slots.length - 1 : positions[last]!,
    slots.length,
  );
}

export function visibleRange(series: ChartHistorySeries, range: ChartRange): ChartRange {
  const { slots, positions } = series;
  const [start, end] = rangeToIndices(range, slots.length);
  const first = Math.min(slots[start]?.index ?? 0, positions.length - 1);
  const tail = slots[end];
  const last = tail ? tail.index - (tail.gap ? 1 : 0) : first;
  return indicesToRange(first, Math.max(first, last), positions.length);
}

function panes(interval: ChartInterval, studies: readonly ChartStudy[]) {
  return (["VOLUME", "MACD", "RSI14", "ATR14"] as const).filter(
    (name) => studies.includes(name) && (name === "VOLUME" || interval !== "ONE_MINUTE"),
  );
}

const mainTop = 54;
const mainHeight = 258;
const paneHeight = 86;
const panePitch = paneHeight + 30;

export function chartHeight(interval: ChartInterval, studies: readonly ChartStudy[]): number {
  return mainTop + mainHeight + panes(interval, studies).length * panePitch + 78;
}

function gapLabel(slot: ChartSlot): string {
  return slot.gap === "SUSPENDED" ? "停牌" : "缺失";
}

function priceSeries(series: ChartHistorySeries) {
  const prices = series.levels.map((level) => ({
    name: level.label, yAxis: level.valueYuan,
    label: { formatter: `${level.label} ${level.valueYuan.toFixed(2)}`, position: "insideEndTop" },
  }));
  const gaps = series.slots.filter((slot) => slot.gap).map((slot) => ({
    xAxis: slot.time, name: gapLabel(slot),
    lineStyle: { type: "dotted", color: muted },
    label: { formatter: gapLabel(slot), position: "insideEndTop", color: muted },
  }));
  return {
    name: "K 线", type: "candlestick",
    data: series.slots.map((slot) => slot.candle ?? [null, null, null, null]),
    itemStyle: { color: up, color0: down, borderColor: up, borderColor0: down },
    barMaxWidth: 22,
    markLine: {
      silent: true, symbol: ["none", "none"], lineStyle: { color: amber },
      label: { color: amber, backgroundColor: ink, padding: 2 },
      data: [...prices, ...gaps],
    },
  };
}

function line(name: string, index: number, slots: readonly ChartSlot[]) {
  return {
    name: studyLabel(name), type: "line", xAxisIndex: index, yAxisIndex: index,
    data: slots.map((slot) => slot.values[name] ?? null),
    connectNulls: false, showSymbol: false, smooth: false, symbol: "none",
    itemStyle: { color: colors[name] },
    lineStyle: { width: 1.45, type: name.startsWith("BOLL_") ? "dashed" : "solid" },
  };
}

function bars(name: "VOLUME" | "MACD_HIST", index: number, slots: readonly ChartSlot[]) {
  const volume = name === "VOLUME";
  return {
    name: volume ? "成交量" : studyLabel(name), type: "bar", barMaxWidth: 22,
    xAxisIndex: index, yAxisIndex: index,
    data: slots.map((slot) => volume ? slot.volumeShares : slot.values[name] ?? null),
    itemStyle: {
      color({ dataIndex, value }: { dataIndex: number; value: number }) {
        const candle = slots[dataIndex]?.candle;
        return (volume && candle ? candle[1] >= candle[0] : value >= 0) ? up : down;
      },
    },
  };
}

function plotSeries(source: ChartHistorySeries, studies: readonly ChartStudy[]) {
  const { slots, history } = source;
  const plots: Array<{ name: string; data: unknown[]; [key: string]: unknown }> = [priceSeries(source)];
  for (const field of priceStudies(history.interval, studies)) plots.push(line(field, 0, slots));
  if (source.evidence.length) plots.push({
    name: "指标证据", type: "scatter", data: [...source.evidence], symbol: "diamond",
    symbolSize: 10, itemStyle: { color: "#e0edff" }, z: 8,
  });
  if (source.alerts.length) plots.push({
    name: "提醒", type: "scatter", data: [...source.alerts], symbol: "pin",
    symbolSize: 24, itemStyle: { color: amber }, z: 9,
  });
  panes(history.interval, studies).forEach((name, position) => {
    const index = position + 1;
    if (name === "VOLUME") plots.push(bars(name, index, slots));
    else {
      for (const field of columns[name]) {
        plots.push(field === "MACD_HIST" ? bars(field, index, slots) : line(field, index, slots));
      }
    }
  });
  return plots;
}

function tooltipText(source: ChartHistorySeries, fields: readonly string[], itemIndex: number) {
  const slot = source.slots[itemIndex];
  if (!slot) return "";
  const time = formatDisplayDateTime(slot.time);
  const item = source.history.items[slot.index];
  if (slot.gap || !item) return `${time}  ${gapLabel(slot)}`;
  return [
    time,
    `开  ${formatChartValue(item.openYuan)}`,
    `高  ${formatChartValue(item.highYuan)}`,
    `低  ${formatChartValue(item.lowYuan)}`,
    `收  ${formatChartValue(item.closeYuan)}`,
    `成交量  ${formatChartVolume(item.volumeShares)} 股`,
    ...fields.map((key) => `${studyLabel(key)}  ${formatChartValue(item.indicators[key])}`),
  ].join("\n");
}

function axisNumber(value: number) {
  if (Math.abs(value) >= 100000000) return `${+(value / 100000000).toFixed(1)}亿`;
  if (Math.abs(value) >= 10000) return `${+(value / 10000).toFixed(1)}万`;
  return String(+value.toPrecision(5));
}

export function buildHistoryOption(
  source: ChartHistorySeries, studies: readonly ChartStudy[], range: ChartRange | null,
) {
  const { history, slots } = source;
  const fields = studyColumns(history.interval, studies);
  const times = slots.map((slot) => slot.time);
  const axisNames = ["价格（元）", ...panes(history.interval, studies).map(
    (name) => name === "VOLUME" ? "成交量（股）" : name,
  )];
  const zoom = axisRange(source, range);
  const sharedZoom = {
    xAxisIndex: axisNames.map((_, index) => index), start: zoom.startPercent, end: zoom.endPercent,
  };
  const plots = plotSeries(source, studies);
  return {
    animation: false,
    aria: { enabled: true, label: { description: `${history.symbol} 价格与指标，共 ${history.items.length} 根 K 线` } },
    grid: axisNames.map((_, index) => ({
      left: 69, right: 24, height: index ? paneHeight : mainHeight,
      top: index ? mainTop + mainHeight + index * panePitch - paneHeight : mainTop,
    })),
    legend: {
      type: "scroll", selectedMode: false, top: 5, left: 12, right: 14,
      itemWidth: 14, itemHeight: 9, textStyle: { color: "#f0f0e8", fontSize: 12 },
      pageTextStyle: { color: muted }, pageIconColor: amber, pageIconInactiveColor: rule,
      data: plots.map((plot) => plot.name),
    },
    xAxis: axisNames.map((_, index) => ({
      type: "category", data: times, gridIndex: index, boundaryGap: true,
      axisLine: { onZero: false, lineStyle: { color: rule } },
      axisTick: { show: false },
      axisLabel: {
        color: muted, hideOverlap: true, show: index === axisNames.length - 1,
        formatter: (value: string) => history.interval === "DAILY"
          ? value.slice(0, 10) : formatDisplayDateTime(value).slice(5, 16),
      },
      axisPointer: { label: { show: false } },
    })),
    yAxis: axisNames.map((name, index) => ({
      type: "value", name, gridIndex: index, scale: name !== "成交量（股）" && name !== "MACD",
      ...(name === "RSI14" ? { min: 0, max: 100 } : {}),
      nameGap: 9, nameTextStyle: { color: muted, align: "left" },
      splitNumber: index ? 2 : 5,
      axisLabel: { color: muted, hideOverlap: true, formatter: axisNumber },
      splitLine: { lineStyle: { color: rule, opacity: 0.55 } },
    })),
    axisPointer: { link: [{ xAxisIndex: "all" }] },
    tooltip: {
      trigger: "axis", confine: true, renderMode: "richText",
      textStyle: { color: "#f0f0e8", fontSize: 12 }, backgroundColor: "#222622", borderColor: rule,
      axisPointer: {
        type: "cross", lineStyle: { color: muted }, crossStyle: { color: muted },
        label: { color: ink, backgroundColor: amber },
      },
      formatter: (params: Array<{ dataIndex: number }>) =>
        tooltipText(source, fields, params[0]?.dataIndex ?? -1),
    },
    dataZoom: [
      { ...sharedZoom, type: "inside", moveOnMouseWheel: false, zoomOnMouseWheel: true },
      {
        ...sharedZoom, type: "slider", height: 22, bottom: 10, showDetail: false,
        brushSelect: false, fillerColor: "rgba(135,198,165,0.15)", borderColor: rule,
        handleStyle: { color: down, borderColor: down }, dataBackground: {
          lineStyle: { color: down }, areaStyle: { color: down },
        },
      },
    ],
    series: plots,
  };
}
