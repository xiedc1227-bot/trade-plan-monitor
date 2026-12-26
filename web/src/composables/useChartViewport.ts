import { computed, shallowRef, watch, type Ref } from "vue";
import type { ChartSeriesView } from "../api/symbols";
import {
  indicesToRange, rangeToIndices, type ChartRange,
} from "../components/symbol/chartOptions";

export type ViewportAction = "earlier" | "later" | "wider" | "narrower" | "reset";

type Items = ChartSeriesView["items"];

// Follow the latest bar only if the user was already at the right edge.
// A historical selection instead keeps its dates across new bars and corrections.
function restoreRange(before: Items, after: Items, range: ChartRange): ChartRange | null {
  if (!before.length || !after.length) return null;
  const [first, last] = rangeToIndices(range, before.length);
  if (last === before.length - 1) {
    return indicesToRange(Math.max(0, after.length - (last - first + 1)), after.length - 1, after.length);
  }
  const left = after.findIndex(item => item.time >= before[first]!.time);
  const right = after.findLastIndex(item => item.time <= before[last]!.time);
  return left >= 0 && right >= left ? indicesToRange(left, right, after.length) : null;
}

export function useChartViewport(
  source: Readonly<Ref<ChartSeriesView | null>>,
  loading: Readonly<Ref<boolean>>,
  identity: () => string,
  onRange: (range: ChartRange) => void,
) {
  const retained = shallowRef<ChartSeriesView | null>(null);
  const range = shallowRef<ChartRange | null>(null);
  const activeTime = shallowRef<string | null>(null);
  const history = computed(() => source.value ?? (loading.value ? retained.value : null));
  const bars = computed(() => history.value?.items ?? []);
  const count = computed(() => bars.value.length);
  const bounds = computed(() => rangeToIndices(range.value, count.value));
  const visible = computed(() => bars.value.slice(bounds.value[0], bounds.value[1] + 1));
  const focused = computed(() =>
    visible.value.find(item => item.time === activeTime.value) ?? visible.value.at(-1));

  function reset(): void {
    retained.value = null;
    range.value = null;
    activeTime.value = null;
  }

  watch(identity, reset, { flush: "sync" });
  watch([source, loading], ([next, pending]) => {
    if (!next) {
      if (!pending) reset();
      return;
    }
    if (retained.value && retained.value !== next && range.value) {
      range.value = restoreRange(retained.value.items, next.items, range.value);
    }
    retained.value = next;
  }, { immediate: true });

  function setRange(next: ChartRange): void {
    range.value = next;
    onRange(next);
  }

  function move(action: ViewportAction): void {
    const [first, last] = bounds.value;
    const total = count.value;
    const width = last - first + 1;
    let size = width;
    let start = first;
    if (action === "reset") {
      [start] = rangeToIndices(null, total);
      size = total - start;
    } else if (action === "earlier" || action === "later") {
      start += (action === "earlier" ? -1 : 1) * Math.ceil(width / 2);
    } else {
      size = Math.min(total, Math.max(2, action === "wider" ? width * 2 : Math.ceil(width / 2)));
      start = last === total - 1 ? total - size : first + Math.floor((width - size) / 2);
    }
    start = Math.max(0, Math.min(total - size, start));
    activeTime.value = null;
    setRange(indicesToRange(start, start + size - 1, total));
  }

  return { history, activeTime, range, count, bounds, visible, focused, setRange, move };
}
