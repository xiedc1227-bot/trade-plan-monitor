import { computed, onScopeDispose, shallowRef, watch } from "vue";
import { resolveApiFetch } from "../api/context";
import type {
  ResearchReportPreview, ResearchReportSummary, SupplementIn,
} from "../api/generated";
import {
  createResearchApi, researchId, researchSymbol, type FrozenSnapshot, type ResearchFeatureCapabilities,
  type StockReport,
} from "../api/research";
import { ApiClientError } from "../api/transport";

type Job = { kind: "snapshot" | "report"; id: string };
type Session = { job?: Job; snapshotId?: string; reportId?: string };
const key = "trade-plan-monitor.research.v1";

// Store opaque local handles only. Reloading must never replay a POST or restore consent.
function savedSymbol(): string {
  try {
    const last = sessionStorage.getItem(key);
    if (last && researchSymbol.test(last)) return last;
  } catch { /* Session storage is optional. */ }
  return "";
}

function savedSession(symbol: string): Session {
  try {
    const state = JSON.parse(sessionStorage.getItem(key + "." + symbol) ?? "{}");
    return {
      ...(typeof state?.snapshotId === "string" && researchId.test(state.snapshotId) && { snapshotId: state.snapshotId }),
      ...(typeof state?.reportId === "string" && researchId.test(state.reportId) && { reportId: state.reportId }),
      ...(typeof state?.job?.id === "string" && researchId.test(state.job.id)
        && ["snapshot", "report"].includes(state.job.kind) && { job: state.job }),
    };
  } catch { return {}; }
}

const messages: Record<string, string> = {
  DAILY_BARS_BLOCKED_PERMISSION: "没有读取日线资料的权限。",
  TRADING_CALENDAR_BLOCKED_PERMISSION: "没有读取交易日历的权限。",
  PRICE_BASIS_UNVERIFIED: "未能核验复权基准。",
  DAILY_SESSION_OR_SUSPENSION_UNVERIFIED: "交易日或停牌依据不完整。",
  OFFICIAL_CLOSE_UNAVAILABLE: "正式收盘资料尚未发布。",
  TUSHARE_NOT_CONFIGURED: "没有配置行情服务。",
  RESEARCH_DISABLED: "研究功能已关闭。可以查阅已有报告。",
  RESEARCH_HISTORY_MISSING: "本地尚无已核验的日线资料。如需补齐，请勾选允许向供应商取数后再准备。",
  RESEARCH_HISTORY_STALE: "本地行情已过期。请更新正式收盘资料后重新准备。",
  MODEL_RATE_LIMITED: "模型额度或调用频率受限，已保存的报告仍可查阅。",
  MODEL_AUTHENTICATION: "所选模型认证失败，请检查本机凭据配置。",
  MODEL_INVALID_RESPONSE: "模型返回的内容不完整或格式无效，本次未保存报告。",
  RESEARCH_INPUT_TOO_LONG: "必需证据超出输入上限，请选择支持更长内容的模型。",
  RESEARCH_RESPONSE_INVALID: "模型输出未通过报告校验，请核对模型和输入后再试。",
  RESEARCH_INPUT_CHANGED: "模型或资料已变更，请重新准备资料并预览。",
  MODEL_UNAVAILABLE: "模型不可用，请核对模型配置。",
  RECONFIRM_REQUIRED: "模型或资料已变更，请重新预览并确认。",
  PROPOSAL_DISABLED: "交易计划建议功能已关闭。",
  RESEARCH_SELECTION_INVALID: "所选候选不符合规则或超出模型输入上限，请调整后重新预览。",
  EXTRACTION_V14_REQUIRED: "提取模型需要使用 plan-extract-v14。",
  CLAUSE_TREATMENTS_DISABLED: "提取模型尚未接受条款处理。",
  NO_IMPORTABLE_RULES: "没有可带入的规则，请重新核对候选。",
  EXTRACTION_UNAVAILABLE: "没有满足输入上限和条款处理要求的提取模型。",
  RESEARCH_IDENTITY_CONFLICT: "导入资料的标的或公司身份与当前标的不一致，请核对后重新导入。",
  RESEARCH_IMPORT_DISABLED: "本机配置已关闭资料导入（research.allow_supplement_import），本次未导入任何资料。"
    + "可改用“准备资料”，或由管理员开启该设置并重启服务后再导入。",
};

export const supplementImportDisabled = "本机配置已关闭资料导入（research.allow_supplement_import），不能提交导入资料。"
  + "可改用“准备资料”，或由管理员开启该设置并重启服务后再导入。";

function importDisabled(cause: unknown): boolean {
  return cause instanceof ApiClientError && cause.status === 403
    && cause.details.some(detail => detail.code === "RESEARCH_IMPORT_DISABLED");
}

function supplementRejected(cause: ApiClientError): string {
  const paths = [...new Set(cause.details.map(detail => {
    const location = Array.isArray(detail.location) ? detail.location.map(String) : [];
    const start = location.indexOf("supplement");
    return start < 0 ? "" : location.slice(start + 1).join(".");
  }).filter(Boolean))].slice(0, 5);
  return "导入资料未通过校验，请修正后重新导入" + (paths.length ? "：" + paths.join("、") : "") + "。";
}

export function researchMessage(code: string | null, fallback: string): string {
  if (!code || !/^[A-Z0-9_]{1,80}$/.test(code)) return fallback;
  return messages[code] ?? fallback + "（" + code + "）";
}

export function waitForResearchJob(signal: AbortSignal): Promise<void> {
  return new Promise(resolve => {
    const done = () => {
      clearTimeout(timer);
      signal.removeEventListener("abort", done);
      resolve();
    };
    const timer = setTimeout(done, 800);
    signal.addEventListener("abort", done, { once: true });
  });
}

export function useResearchWorkspace() {
  const api = createResearchApi(resolveApiFetch());
  const symbol = shallowRef(savedSymbol());
  const capabilities = shallowRef<ResearchFeatureCapabilities | null>(null);
  const models = computed(() => capabilities.value?.operations.filter(item => item.operation === "RESEARCH_REPORT") ?? []);
  const providerId = shallowRef("");
  const model = computed(() => models.value.find(item => item.providerId === providerId.value));
  const snapshot = shallowRef<FrozenSnapshot | null>(null);
  const preview = shallowRef<ResearchReportPreview | null>(null);
  const confirmed = shallowRef(false);
  const history = shallowRef<ResearchReportSummary[]>([]);
  const cursor = shallowRef<string | null>(null);
  const report = shallowRef<StockReport | null>(null);
  const job = shallowRef<Job | null>(null);
  const error = shallowRef("");
  const progress = shallowRef("");
  const loading = shallowRef(false);
  const enabled = computed(() => capabilities.value?.enabled === true);
  // Absent (older server) counts as allowed; the server still rejects with 403 when switched off.
  const importAllowed = computed(() => enabled.value && capabilities.value?.allowSupplementImport !== false);
  const canPreview = computed(() => enabled.value && !!snapshot.value && model.value?.available === true
    && !loading.value && !job.value);
  const canSubmit = computed(() => canPreview.value && !!preview.value && confirmed.value
    && preview.value.snapshotHash === snapshot.value?.snapshotHash
    && preview.value.snapshotId === snapshot.value?.snapshotId && preview.value.symbol === symbol.value
    && preview.value.modelBindingHash === model.value?.modelBindingHash && preview.value.providerId === providerId.value);
  let pausedJob: Job | undefined;
  let pending: AbortController | null = null;
  let retry: { identity: string; key: string } | null = null;

  function resetPreview() {
    preview.value = null;
    confirmed.value = false;
  }
  watch([() => providerId.value, () => model.value?.modelBindingHash, () => model.value?.available, enabled,
    () => snapshot.value?.snapshotHash], resetPreview, { flush: "sync" });
  watch(preview, () => { confirmed.value = false; }, { flush: "sync" });
  onScopeDispose(() => pending?.abort());

  function persist() {
    if (!symbol.value) return;
    try {
      sessionStorage.setItem(key, symbol.value);
      sessionStorage.setItem(key + "." + symbol.value, JSON.stringify({
        job: job.value ?? pausedJob, snapshotId: snapshot.value?.snapshotId, reportId: report.value?.reportId,
      }));
    } catch { /* Opening and generating reports also work without persisted browser state. */ }
  }

  async function run(label: string, action: (signal: AbortSignal) => Promise<void>) {
    pending?.abort();
    const controller = new AbortController();
    const signal = controller.signal;
    pending = controller;
    loading.value = true;
    progress.value = label;
    error.value = "";
    try {
      await action(signal);
    } catch (cause) {
      if (signal.aborted) return;
      confirmed.value = false;
      if (cause instanceof ApiClientError && cause.status === 409) {
        resetPreview();
        error.value = "资料或模型版本已变化，请核对所选模型，重新准备资料并预览。";
      } else {
        error.value = researchMessage(cause instanceof ApiClientError ? cause.details[0]?.code ?? null : null,
          job.value ? "暂时无法确认任务结果。请重新查询任务，系统不会自动重发。" :
            "操作未完成，请检查资料或刷新后再试。");
      }
    } finally {
      if (!signal.aborted) {
        pending = null;
        loading.value = false;
        if (error.value || progress.value === label) progress.value = "";
      }
    }
  }

  async function readModels(signal: AbortSignal) {
    try {
      const result = await api.capabilities(signal);
      signal.throwIfAborted();
      capabilities.value = result;
      if (!model.value) providerId.value = "";
    } catch {
      signal.throwIfAborted();
      capabilities.value = null;
    }
  }

  async function readHistory(signal: AbortSignal, next: string | null = null) {
    const page = await api.history(symbol.value, next, signal);
    signal.throwIfAborted();
    history.value = next ? [...history.value, ...page.items] : page.items;
    cursor.value = page.nextCursor;
  }

  async function follow(task: Job, signal: AbortSignal) {
    for (let count = 0; count < 180; count++) {
      const state = await api.job(task.id, signal);
      signal.throwIfAborted();
      if (state.status === "QUEUED" || state.status === "RUNNING") {
        progress.value = state.status === "QUEUED" ? "任务已排队" :
          task.kind === "report" ? "正在生成并核对报告…" : "正在核验日线和资料…";
        await waitForResearchJob(signal);
        signal.throwIfAborted();
        continue;
      }
      if (state.status === "SUCCEEDED" && state.resultId) {
        if (task.kind === "snapshot") {
          const result = await api.snapshot(state.resultId, symbol.value, signal);
          signal.throwIfAborted();
          snapshot.value = result;
          progress.value = "资料已就绪，请选择报告模型并预览。";
        } else {
          const result = await api.report(state.resultId, symbol.value, signal);
          signal.throwIfAborted();
          report.value = result;
          progress.value = "报告已保存，可离线回看。";
        }
      } else {
        error.value = state.status === "UNKNOWN" ? "发送结果未知，系统不会重发。请先核对历史报告和服务记录。" :
          state.status === "RECONFIRM_REQUIRED" ? messages.RECONFIRM_REQUIRED! :
            researchMessage(state.errorCode, "任务未完成，请检查数据来源或模型配置。");
      }
      job.value = null;
      persist();
      if (task.kind === "report" && state.status === "SUCCEEDED") await readHistory(signal);
      return;
    }
    error.value = "任务仍在处理，可稍后重新查询。";
  }

  async function queue(kind: Job["kind"], signal: AbortSignal, request: Parameters<typeof api.prepare>[0] | Parameters<typeof api.submit>[0]) {
    // A dropped receipt may mean the server already has the command.
    const identity = JSON.stringify(request);
    if (retry?.identity !== identity) retry = { identity, key: crypto.randomUUID() };
    const receipt = await ("symbol" in request ? api.prepare(request, retry.key, signal) : api.submit(request, retry.key, signal));
    signal.throwIfAborted();
    retry = null;
    const task = { kind, id: receipt.jobId };
    job.value = task;
    resetPreview();
    persist();
    await follow(task, signal);
  }

  function selectSymbol(next: string) {
    if (next && !researchSymbol.test(next)) return;
    symbol.value = next;
    report.value = null;
    snapshot.value = null;
    providerId.value = "";
    resetPreview();
    history.value = [];
    cursor.value = null;
    const saved = savedSession(next);
    pausedJob = undefined;
    job.value = saved.job ?? null;
    return run("正在读取本地资料…", async signal => {
      await readModels(signal);
      if (!next) return;
      // A disabled worker cannot answer job queries. Keep the handle for a later
      // restart while leaving saved reports navigable in this session.
      if (!enabled.value && job.value) {
        pausedJob = job.value;
        job.value = null;
      }
      if (job.value) {
        const task = job.value;
        await follow(task, signal);
        if (task.kind !== "report" || !report.value) await readHistory(signal);
        return;
      }
      await readHistory(signal);
      try {
        if (saved.reportId) {
          const item = await api.report(saved.reportId, next, signal);
          signal.throwIfAborted();
          report.value = item;
        }
        if (saved.snapshotId && enabled.value) {
          const item = await api.snapshot(saved.snapshotId, next, signal);
          signal.throwIfAborted();
          snapshot.value = item;
        }
      } finally {
        if (!signal.aborted) persist();
      }
    });
  }

  function previewReport() {
    if (!canPreview.value) return;
    const current = model.value!;
    const data = snapshot.value!;
    resetPreview();
    return run("正在核对请求内容…", async signal => {
      await readModels(signal);
      if (!enabled.value || !model.value?.available || current.providerId !== providerId.value
        || current.modelBindingHash !== model.value.modelBindingHash) {
        error.value = messages.RECONFIRM_REQUIRED!;
        return;
      }
      const result = await api.preview({
        snapshotId: data.snapshotId, snapshotHash: data.snapshotHash, providerId: current.providerId,
        modelBindingHash: current.modelBindingHash,
      }, data.symbol, current.model, signal);
      signal.throwIfAborted();
      if (model.value === undefined || current.providerId !== providerId.value
        || current.modelBindingHash !== model.value.modelBindingHash) return;
      preview.value = result;
    });
  }

  function submitReport() {
    if (!canSubmit.value) return;
    const receipt = preview.value!;
    confirmed.value = false;
    return run("正在提交报告任务…", async signal => {
      await readModels(signal);
      if (preview.value !== receipt) {
        error.value = messages.RECONFIRM_REQUIRED!;
        return;
      }
      const { previewId, previewHash, providerId, modelBindingHash } = receipt;
      await queue("report", signal, { previewId, previewHash, providerId, modelBindingHash });
    });
  }

  function openReport(item: ResearchReportSummary) {
    if (item.symbol !== symbol.value || job.value) return;
    resetPreview();
    return run("正在读取历史报告…", async signal => {
      const result = await api.report(item.reportId, symbol.value, signal);
      signal.throwIfAborted();
      if (result.reportHash !== item.reportHash || result.snapshotId !== item.snapshotId || result.seriesHash !== item.seriesHash) {
        error.value = "历史版本与所选记录不一致，请刷新列表。";
        return;
      }
      report.value = result;
      persist();
    });
  }

  return {
    symbol, snapshot, report, history, cursor, preview, confirmed, job, loading, error, progress,
    models, model, providerId, capabilities, enabled, importAllowed, canPreview, canSubmit,
    selectSymbol, openReport, previewReport, submitReport,
    refreshModels: () => run("正在刷新模型…", async signal => {
      await readModels(signal);
      if (enabled.value && pausedJob) {
        job.value = pausedJob;
        pausedJob = undefined;
        await follow(job.value, signal);
      }
    }),
    more: () => run("正在读取报告列表…", signal => readHistory(signal, cursor.value)),
    resume: () => job.value && run("正在查询任务…", signal => follow(job.value!, signal)),
    prepare(allowFetch: boolean, supplement?: SupplementIn) {
      if (!symbol.value || !enabled.value || loading.value || job.value) return;
      if (supplement && (supplement.symbol !== symbol.value || !importAllowed.value)) return;
      resetPreview();
      snapshot.value = null;
      if (!supplement) {
        return run("正在准备资料…", signal => queue("snapshot", signal, { symbol: symbol.value, allowFetch }));
      }
      // Imported material replaces vendor access for this run; it never triggers a fetch.
      const request = { symbol: symbol.value, allowFetch: false, supplement };
      return run("正在导入资料并准备…", async signal => {
        try {
          await queue("snapshot", signal, request);
        } catch (cause) {
          signal.throwIfAborted();
          if (importDisabled(cause)) {
            // The server switch may be newer than the capabilities read; reflect it locally.
            retry = null;
            if (capabilities.value) capabilities.value = { ...capabilities.value, allowSupplementImport: false };
            error.value = messages.RESEARCH_IMPORT_DISABLED!;
            return;
          }
          if (!(cause instanceof ApiClientError) || cause.code !== "VALIDATION_ERROR") throw cause;
          error.value = supplementRejected(cause);
        }
      });
    },
  };
}
