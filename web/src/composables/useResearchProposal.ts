import { computed, onScopeDispose, shallowRef, watch } from "vue";
import { resolveApiFetch } from "../api/context";
import type { DailyInventoryApiView, ResearchCapabilities, ResearchConfirmation, ResearchProposalCommand } from "../api/generated";
import { createResearchApi, researchId, type PlanPosition, type PlanProposal, type ProposalInput, type StockReport } from "../api/research";
import { ApiClientError } from "../api/transport";
import { researchMessage, waitForResearchJob } from "./useResearchWorkspace";
import { shanghaiDay } from "./useTradeConfirmation";

type Handle = { jobId: string; inputId: string; proposalId?: string; positionChanged?: boolean };
type Review = { proposal: PlanProposal; position?: PlanPosition; handle: Handle };
type Context = { active: boolean; report: StockReport; capabilities: ResearchCapabilities | null };

function shares(value: string): number | null {
  const amount = Number(value);
  return /^\d+$/.test(value) && amount <= 999999900 && amount % 100 === 0 ? amount : null;
}

function readHandle(key: string): Handle | null {
  try {
    const value = JSON.parse(sessionStorage.getItem(key) ?? "null");
    if (typeof value?.jobId === "string" && researchId.test(value.jobId)
      && typeof value.inputId === "string" && researchId.test(value.inputId))
      return {
        jobId: value.jobId, inputId: value.inputId,
        ...(typeof value.proposalId === "string" && researchId.test(value.proposalId) && { proposalId: value.proposalId }),
        ...(value.positionChanged === true && { positionChanged: true }),
      };
  } catch { /* Browser storage is optional. */ }
  return null;
}

function sameLedger(a: DailyInventoryApiView, b: DailyInventoryApiView) {
  return a.known === b.known && a.revision === b.revision && a.totalQty === b.totalQty
    && a.coreQty === b.coreQty && a.tacticalQty === b.tacticalQty
    && a.sellableCore === b.sellableCore && a.sellableTactical === b.sellableTactical;
}

export function useResearchProposal(context: Context) {
  const api = createResearchApi(resolveApiFetch());
  const key = computed(() => "trade-plan-monitor.proposal.v1." + context.report.reportId);
  const models = computed(() => context.capabilities?.operations.filter(m => m.operation === "PLAN_PROPOSAL") ?? []);
  const providerId = shallowRef("");
  const model = computed(() => models.value.find(m => m.providerId === providerId.value));
  const available = computed(() => !!context.capabilities?.enabled && !!model.value?.available);
  const inventory = shallowRef<DailyInventoryApiView | null>(null);
  const day = shallowRef("");
  const currentQty = shallowRef("");
  const coreQty = shallowRef("");
  const maxQty = shallowRef("");
  const costFen = shallowRef("");
  const position = computed<PlanPosition | null>(() => {
    const cap = shares(maxQty.value);
    const current = shares(currentQty.value);
    if (!inventory.value || !cap || current === null || current > cap) return null;
    const core = !inventory.value.known && !coreQty.value
      ? Math.min(current, Math.max(100, Math.floor(cap / 300) * 100)) : shares(coreQty.value);
    if (core === null || core > current) return null;
    return { currentQty: current, coreQty: core, tacticalQty: current - core, maxQty: cap };
  });
  const validCost = computed(() => !costFen.value || (/^\d+$/.test(costFen.value) && Number.isSafeInteger(Number(costFen.value))));
  const input = shallowRef<ProposalInput | null>(null);
  const selected = shallowRef<string[]>([]);
  const preview = shallowRef<ProposalInput | null>(null);
  const approved = shallowRef(false);
  const job = shallowRef<Handle | null>(null);
  const review = shallowRef<Review | null>(null);
  const progress = shallowRef("");
  const error = shallowRef("");
  const busy = computed(() => !!progress.value);
  const canPrepare = computed(() => context.active && !busy.value && !job.value && available.value && !!position.value && validCost.value);
  let pending: AbortController | undefined;
  let retry: { identity: string; key: string } | undefined;

  function idempotency(command: object) {
    const identity = JSON.stringify(command);
    if (retry?.identity !== identity) retry = { identity, key: crypto.randomUUID() };
    return retry.key;
  }

  function clearPreview() {
    approved.value = false;
    preview.value = null;
  }

  function clearCandidates() {
    input.value = null;
    selected.value = [];
    clearPreview();
  }

  function stop() {
    pending?.abort();
    progress.value = "";
    clearPreview();
  }

  function remember(handle: Handle | null) {
    job.value = handle?.proposalId ? null : handle;
    try {
      if (handle) sessionStorage.setItem(key.value, JSON.stringify(handle));
      else sessionStorage.removeItem(key.value);
    } catch { /* Never save text, positions, or the user's approval in the browser. */ }
  }

  // A manual holding has no server revision. Preserve the historical result on
  // reload, but never make it transferable again after its inputs were changed.
  function invalidatePosition() {
    clearCandidates();
    const saved = review.value;
    if (!saved || saved.handle.positionChanged) return;
    const handle = { ...saved.handle, positionChanged: true };
    review.value = { ...saved, handle };
    remember(handle);
  }

  async function run(label: string, action: (signal: AbortSignal) => Promise<void>) {
    if (!context.active || busy.value) return;
    pending = new AbortController();
    const { signal } = pending;
    progress.value = label;
    error.value = "";
    try {
      await action(signal);
    } catch (cause) {
      if (signal.aborted) return;
      approved.value = false;
      if (cause instanceof ApiClientError && cause.status === 409) {
        clearCandidates();
        error.value = "报告、持仓或模型已变化，请刷新并重新准备候选。";
      } else {
        error.value = researchMessage(cause instanceof ApiClientError ? cause.details[0]?.code ?? null : null,
          job.value ? "暂时无法读取计划建议，请重新查询。系统不会自动重发。" : "操作未完成，请核对持仓与模型配置后重试。");
      }
    } finally {
      if (!signal.aborted) progress.value = "";
    }
  }

  function applyInventory(row: DailyInventoryApiView | null, date: string) {
    if (inventory.value || !row) invalidatePosition();
    day.value = date;
    currentQty.value = row?.known ? String(row.totalQty) : "";
    coreQty.value = row?.known ? String(row.coreQty) : "";
    // The first ledger prefill after restoring a saved result is not a user edit.
    inventory.value = row;
    if (!row) error.value = "当前模拟持仓不支持生成计划，请先核对模拟账本。";
  }

  function loadInventory() {
    if (!available.value || job.value) return;
    return run("正在读取模拟持仓…", async signal => {
      const date = shanghaiDay();
      const row = await api.inventory(context.report.symbol, date, signal);
      signal.throwIfAborted();
      if (row && inventory.value && sameLedger(row, inventory.value) && day.value === date) return;
      applyInventory(row, date);
    });
  }

  // The ledger and binding can change independently of this tab. The server also
  // verifies both in its transaction before accepting a confirmation or a job.
  async function stillCurrent(signal: AbortSignal) {
    const date = shanghaiDay();
    const [row, capabilities] = await Promise.all([
      api.inventory(context.report.symbol, date, signal), api.capabilities(signal),
    ]);
    signal.throwIfAborted();
    const binding = capabilities.operations.find(m => m.operation === "PLAN_PROPOSAL" && m.providerId === providerId.value);
    if (!row || !inventory.value || !sameLedger(row, inventory.value) || date !== day.value) {
      applyInventory(row, date);
      error.value = "模拟持仓或核对日期已变更，请核对最新持仓并重新准备候选。";
      return false;
    }
    if (!capabilities.enabled || !binding?.available || binding.modelBindingHash !== model.value?.modelBindingHash) {
      clearCandidates();
      error.value = "计划模型已变更，请刷新模型并重新准备候选。";
      return false;
    }
    return true;
  }

  function prepare() {
    if (!canPrepare.value) return;
    const { providerId, modelBindingHash } = model.value!;
    const { known, revision } = inventory.value!;
    const { reportId, reportHash } = context.report;
    clearCandidates();
    review.value = null;
    return run("正在核对版本与候选…", async signal => {
      if (!await stillCurrent(signal)) return;
      const result = await api.planInput({
        reportId, reportHash, providerId, modelBindingHash, asOfTradeDate: day.value,
        positionSource: known ? "REGISTERED" : "MANUAL", inventoryRevision: known ? revision : null,
        ...position.value!, costFen: costFen.value ? Number(costFen.value) : null, templateVersion: "cn-daily-plan-v1",
      }, context.report, signal);
      signal.throwIfAborted();
      input.value = result;
    });
  }

  const selection = computed<ResearchConfirmation | null>(() => {
    if (!input.value || !selected.value.length) return null;
    const { inputHash, modelBindingHash, candidates } = input.value;
    const kept = candidates.filter(c => selected.value.includes(c.candidateId));
    if (!kept.length || kept.some(c => c.requiresFirstFill && !c.priorFillConfirmed)
      && !kept.some(c => c.purpose === "A1")) return null;
    return {
      inputHash, modelBindingHash,
      selectedCandidates: kept.map(({ candidateId, levelId, priceFen, purpose, evidenceRefs }) =>
        ({ candidateId, levelId, priceFen, purpose, evidenceRefs })),
      excludedCandidateIds: candidates.filter(c => !kept.includes(c)).map(c => c.candidateId),
    };
  });

  function confirmCandidates() {
    const command = selection.value;
    if (!command || !canPrepare.value || !input.value) return;
    clearPreview();
    return run("正在核对所选候选…", async signal => {
      if (!await stillCurrent(signal)) return;
      const key = idempotency({ inputId: input.value!.inputId, ...command });
      const result = await api.confirmInput(input.value!, command, model.value!.model, key, signal);
      signal.throwIfAborted();
      input.value = result;
      preview.value = result;
    });
  }

  async function readProposal(handle: Handle, id: string, signal: AbortSignal, command?: ResearchProposalCommand) {
    const proposal = await api.proposal(id, context.report, signal);
    signal.throwIfAborted();
    if (proposal.inputId !== handle.inputId || command && (proposal.inputHash !== command.inputHash
      || proposal.previewHash !== command.previewHash || proposal.providerId !== command.providerId
      || proposal.modelBindingHash !== command.modelBindingHash)) {
      remember(null);
      error.value = "建议与确认的输入版本不一致，请重新核对。";
      return;
    }
    const completed = { ...handle, proposalId: id };
    review.value = { proposal, handle: completed, ...(command && position.value && { position: position.value }) };
    // A completed proposal remains readable even if the research worker is disabled on restart.
    remember(completed);
  }

  async function follow(handle: Handle, signal: AbortSignal, command?: ResearchProposalCommand) {
    if (handle.proposalId) return readProposal(handle, handle.proposalId, signal);
    for (let attempt = 0; attempt < 180; attempt++) {
      const state = await api.job(handle.jobId, signal);
      signal.throwIfAborted();
      if (state.status === "QUEUED" || state.status === "RUNNING") {
        progress.value = state.status === "QUEUED" ? "计划任务已排队" : "正在生成并核对交易计划建议…";
        await waitForResearchJob(signal);
        signal.throwIfAborted();
        continue;
      }
      if (state.status === "SUCCEEDED" && state.resultId) {
        await readProposal(handle, state.resultId, signal, command);
      } else {
        remember(null);
        error.value = state.status === "UNKNOWN" ? "发送结果未知，系统不会重发。请先核对服务记录。" :
          researchMessage(state.errorCode, "计划任务未完成，请核对材料并重新确认。");
      }
      return;
    }
    error.value = "计划任务仍在处理，可稍后重新查询。";
  }

  function submit() {
    const data = preview.value;
    if (!canPrepare.value || !approved.value || !data?.previewHash || data.status !== "CONFIRMED") return;
    const { inputId, inputHash, previewHash, providerId, modelBindingHash } = data;
    const command = { inputId, inputHash, previewHash, providerId, modelBindingHash };
    approved.value = false;
    return run("正在提交计划建议任务…", async signal => {
      if (!await stillCurrent(signal) || data !== preview.value) return;
      const { jobId } = await api.submitProposal(command, idempotency(command), signal);
      signal.throwIfAborted();
      const handle = { jobId, inputId };
      remember(handle);
      clearCandidates();
      await follow(handle, signal, command);
    });
  }

  function resume() {
    const handle = job.value;
    if (handle) return run("正在读取计划建议…", signal => follow(handle, signal));
  }

  watch(selected, clearPreview, { flush: "sync" });
  watch([currentQty, coreQty, maxQty, costFen], () => {
    if (inventory.value) invalidatePosition();
  }, { flush: "sync" });
  watch([providerId, available, () => model.value?.modelBindingHash], () => {
    stop();
    clearCandidates();
    if (available.value && !inventory.value) void loadInventory();
  });
  watch([() => context.active, key], ([active, reportKey], old) => {
    stop();
    if (reportKey !== old?.[1]) {
      clearCandidates();
      review.value = null;
      job.value = readHandle(reportKey);
    }
    if (active && job.value) void resume();
    else if (active && available.value && !inventory.value) void loadInventory();
  }, { immediate: true, flush: "sync" });
  onScopeDispose(stop);

  return {
    models, model, providerId, available, inventory, day, currentQty, coreQty, maxQty, costFen, position, validCost,
    input, selected, selection, preview, approved, progress, busy, canPrepare, review, job, error,
    loadInventory, prepare, confirmCandidates, submit, resume, clearPreview,
  };
}
