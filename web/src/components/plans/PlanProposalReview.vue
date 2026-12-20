<script setup lang="ts">
import { computed, onScopeDispose, shallowRef, watch } from "vue";
import { resolveApiFetch } from "../../api/context";
import type { ResearchCapabilities } from "../../api/generated";
import { createResearchApi, type PlanPosition, type PlanProposal, type ResearchTransfer } from "../../api/research";
import { researchMessage } from "../../composables/useResearchWorkspace";
import PlanCandidateFacts from "./PlanCandidateFacts.vue";

const props = defineProps<{
  proposal: PlanProposal;
  capabilities: ResearchCapabilities | null;
  active: boolean;
  extractorId?: string | null | undefined;
  existingSource?: string | undefined;
  sourceOwner?: number | string | undefined;
  sourceBusy?: boolean | undefined;
  position?: PlanPosition | undefined;
}>();
const emit = defineEmits<{ importSource: [data: ResearchTransfer] }>();
const api = createResearchApi(resolveApiFetch());
const pending = shallowRef<AbortController | null>(null);
const error = shallowRef("");
const extractor = computed(() => props.capabilities?.operations.find(
  row => row.operation === "EXTRACT_PLAN" && row.providerId === props.extractorId,
));
const required = computed(() => Math.max(props.proposal.requiredInputChars, Array.from(props.proposal.sectionA).length));

const reasons = computed(() => {
  const { proposal } = props;
  const model = extractor.value;
  const items = [...proposal.issues];
  for (const code of proposal.reasonCodes) items.push(researchMessage(code, "建议暂不可带入。"));
  if (!proposal.sectionA || !proposal.rules.length) items.push("没有可带入的 A 段规则。");
  if (!proposal.importable && !items.length) items.push("建议暂不可带入，请重新核对版本。");
  if (!props.capabilities?.enabled) items.push("研究功能未开启或模型配置不可用。");
  if (!model) items.push("请在工作台选择可用的提取模型。");
  else {
    for (const code of model.reasonCodes) items.push(researchMessage(code, "提取模型不支持带入。"));
    if ((!model.available || !model.canImport) && !model.reasonCodes.length) items.push("服务端未允许此提取模型带入建议。");
    if (required.value > model.maxInputChars) items.push("完整提取请求超出模型输入上限，请选择支持更长输入的提取模型。");
  }
  return [...new Set(items)];
});
const disabled = computed(() => !props.active || props.sourceBusy || !!pending.value || !!reasons.value.length);

function cancel() {
  pending.value?.abort();
  pending.value = null;
  error.value = "";
}
watch([() => props.proposal, () => props.active, () => props.existingSource, () => props.sourceOwner,
  () => props.sourceBusy, () => props.extractorId, extractor, reasons], cancel, { flush: "sync" });
onScopeDispose(cancel);

async function transfer() {
  const model = extractor.value;
  if (!model || disabled.value) return;
  const { proposal, position } = props;
  const overwrite = props.existingSource && props.existingSource !== proposal.sectionA;
  const prompt = overwrite ? "工作台已有原文，继续将覆盖当前原文及编辑内容。" : "";
  if (!window.confirm(prompt + "确认仅将 A 段带入工作台？请另行提交提取，核对无差异后自动保存未启用草稿。修改原文后需重新提取、核对并手动保存。")) return;
  pending.value = new AbortController();
  const { signal } = pending.value;
  error.value = "";
  try {
    const { providerId, modelBindingHash } = model;
    const current = await api.capabilities(signal);
    signal.throwIfAborted();
    const live = current.operations.find(row => row.operation === "EXTRACT_PLAN" && row.providerId === providerId);
    if (!current.enabled || !live?.available || !live.canImport || live.reasonCodes.length
      || live.modelBindingHash !== modelBindingHash || required.value > live.maxInputChars) {
      error.value = "提取模型或输入上限已变化，请刷新模型后重新确认。";
      return;
    }
    const source = await api.prepareImport(proposal, { providerId, modelBindingHash, proposalHash: proposal.proposalHash }, signal);
    signal.throwIfAborted();
    emit("importSource", { source, proposal, providerId, modelBindingHash, ...(position && { position }) });
  } catch {
    if (!signal.aborted) error.value = "建议、持仓或提取模型未通过核对，请刷新并重新准备带入。";
  } finally {
    if (!signal.aborted) pending.value = null;
  }
}
</script>

<template>
  <section class="review" aria-label="交易计划建议">
    <h3>4　核对交易计划建议</h3>
    <p class="hint">{{ proposal.symbol }} · {{ proposal.tradeDate }} · {{ proposal.model }} · 建议 #{{ proposal.proposalId.slice(-8) }}</p>
    <h4>A 段 · 工作台原文</h4>
    <pre data-testid="proposal-a">{{ proposal.sectionA }}</pre>
    <details v-if="proposal.rules.length" open>
      <summary>逐条依据（{{ proposal.rules.length }}）</summary>
      <ol>
        <li v-for="c in proposal.rules" :key="c.number"><PlanCandidateFacts :candidate="c" /></li>
      </ol>
    </details>
    <h4>B 段 · 研究说明，仅供核对</h4>
    <pre data-testid="proposal-b">{{ proposal.sectionB }}</pre>
    <p v-for="warning in proposal.warnings" :key="warning" class="warning">{{ warning }}</p>
    <p v-if="extractor">工作台提取模型 {{ extractor.model }} · 完整提取请求 {{ required }} / {{ extractor.maxInputChars }} 字符</p>
    <p v-for="reason in reasons" :key="reason" class="warning">{{ reason }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <div>
      <button type="button" :disabled="disabled" @click="transfer">{{ pending ? "正在核对原文…" : "带入 A 段原文" }}</button>
    </div>
  </section>
</template>

<style scoped>
.review { min-width: 0; display: grid; grid-template-columns: minmax(0, 1fr); gap: var(--space-3); overflow-wrap: anywhere;
  border-top: var(--border-technical); padding-top: var(--space-4); }
.review :is(p, h3, h4, pre) { margin: 0; }
.hint { color: var(--color-text-muted); font-size: .875rem; }
.warning { color: var(--color-signal-watch-amber); }
[role=alert] { color: var(--color-signal-risk-vermilion); }
pre { white-space: pre-wrap; background: var(--color-surface-ink); padding: var(--space-3);
  border-radius: var(--radius-control); line-height: 1.65; }
summary { cursor: pointer; }
li + li { margin-top: var(--space-3); }
</style>
