import { computed, onScopeDispose, shallowRef, watch } from "vue";
import { resolveApiFetch } from "../api/context";
import { createChartApi, type ChartQuery, type ChartSeriesView } from "../api/symbols";
import { ApiClientError } from "../api/transport";

export function useChartCapabilities() {
  const api = createChartApi(resolveApiFetch());
  const controller = new AbortController();
  const settings = shallowRef<{ enhancedEnabled: boolean; canPrepare: boolean } | null>(null);
  const fallback = { enhancedEnabled: false, canPrepare: false };
  const timer = setTimeout(() => {
    controller.abort();
    settings.value = fallback;
  }, 3000);
  onScopeDispose(() => {
    clearTimeout(timer);
    controller.abort();
  });
  void api.capabilities(controller.signal).catch(() => fallback).then(value => {
    clearTimeout(timer);
    if (!controller.signal.aborted) settings.value = value;
  });
  return {
    ready: computed(() => settings.value !== null),
    enhancedEnabled: computed(() => settings.value?.enhancedEnabled === true),
    canPrepare: computed(() => settings.value?.canPrepare === true),
  };
}

const reasons: Readonly<Record<string, string>> = {
  CHART_WINDOW_TOO_LARGE: "含预热的行情超过 10,000 根。请将查询结束时间提前。",
  CHART_SERIES_NOT_FOUND: "无法找到对应股票的历史快照。",
  CHART_SOURCE_CHANGED: "行情版本已变更，请重新读取。",
  CHART_HISTORY_UNAVAILABLE: "本地行情暂时不可用，请稍后重试。",
  DAILY_BARS_BLOCKED_PERMISSION: "当前账号缺少日线读取权限。",
  TRADING_CALENDAR_BLOCKED_PERMISSION: "当前账号缺少交易日历权限。",
  PRICE_BASIS_UNVERIFIED: "未能核验复权基准，暂不能绘制日线。",
  DAILY_SESSION_OR_SUSPENSION_UNVERIFIED: "缺少交易日行情或停牌依据。",
  OFFICIAL_CLOSE_UNAVAILABLE: "正式收盘数据尚未发布。",
  MARKET_ADMISSION_CHANGED: "运行状态已变化，请重新检查行情配置。",
  TUSHARE_NOT_CONFIGURED: "尚未配置行情服务。",
};

function explanation(cause: unknown): string {
  const code = cause instanceof ApiClientError ? cause.details[0]?.code : undefined;
  return (code && reasons[code]) || "暂时无法读取图表，请检查时间范围或重试。";
}

function waitForJob(signal: AbortSignal): Promise<void> {
  return new Promise(resolve => {
    const finish = () => {
      clearTimeout(timer);
      signal.removeEventListener("abort", finish);
      resolve();
    };
    const timer = setTimeout(finish, 750);
    signal.addEventListener("abort", finish, { once: true });
  });
}

export function useChartHistory(query: () => ChartQuery, canPrepare: () => boolean = () => false) {
  const api = createChartApi(resolveApiFetch());
  const history = shallowRef<ChartSeriesView | null>(null);
  const loading = shallowRef(false);
  const preparing = shallowRef(false);
  const error = shallowRef<string | null>(null);
  const revision = shallowRef(0);
  let pending: AbortController | undefined;
  let retry: { symbol: string; key: string } | undefined;

  watch([query, revision], async ([params], _old, cleanup) => {
    const request = new AbortController();
    cleanup(() => {
      request.abort();
      pending?.abort();
      pending = undefined;
      preparing.value = false;
    });
    if (retry?.symbol !== params.symbol) retry = undefined;
    history.value = null;
    loading.value = true;
    error.value = null;
    try {
      const result = await api.read(params, request.signal);
      if (!request.signal.aborted) history.value = result;
    } catch (cause) {
      if (!request.signal.aborted) error.value = explanation(cause);
    } finally {
      if (!request.signal.aborted) loading.value = false;
    }
  }, { immediate: true, flush: "sync" });

  function reload() {
    if (!preparing.value) revision.value += 1;
  }

  // Only the panel's confirmation action calls this method. Ordinary reads and
  // retries of a chart never create jobs, even when the local database is empty.
  async function prepare(): Promise<void> {
    const { symbol, interval, snapshotId } = query();
    if (!canPrepare() || interval !== "DAILY" || snapshotId || pending || loading.value) return;
    const controller = new AbortController();
    pending = controller;
    const signal = controller.signal;
    preparing.value = true;
    error.value = null;
    try {
      // Reuse the idempotency key after a lost receipt or a polling timeout.
      retry ??= { symbol, key: globalThis.crypto.randomUUID() };
      const receipt = await api.prepare(symbol, retry.key, signal);
      for (let attempt = 0; attempt < 160 && !signal.aborted; attempt++) {
        const job = await api.job(receipt.jobId, signal);
        if (signal.aborted) return;
        if (job.status === "SUCCEEDED") {
          retry = undefined;
          revision.value += 1;
          return;
        }
        if (job.status === "FAILED" || job.status === "UNKNOWN") {
          retry = undefined;
          error.value = job.status === "UNKNOWN"
            ? "取数已中断，结果未知。系统不会自动重发。"
            : reasons[job.errorCode ?? ""] ?? "日线准备失败，请检查数据来源和权限。";
          return;
        }
        await waitForJob(signal);
      }
      if (!signal.aborted) error.value = "准备仍在进行，可稍后重新读取本地行情。";
    } catch {
      if (!signal.aborted) error.value = "暂时无法确认准备结果，再次确认将查询同一任务。";
    } finally {
      if (pending === controller) {
        pending = undefined;
        preparing.value = false;
      }
    }
  }

  return { history, loading, error, preparing, prepare, reload };
}
