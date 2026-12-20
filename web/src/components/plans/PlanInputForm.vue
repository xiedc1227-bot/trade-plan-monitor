<script setup lang="ts">
import { computed, watch } from "vue";
import type { ResearchCapabilities } from "../../api/generated";
import type { PlanCandidate, ResearchTransfer, StockReport } from "../../api/research";
import { useResearchProposal } from "../../composables/useResearchProposal";
import { researchMessage } from "../../composables/useResearchWorkspace";
import PlanCandidateFacts from "./PlanCandidateFacts.vue";
import PlanProposalReview from "./PlanProposalReview.vue";

const props = defineProps<{
  report: StockReport;
  active: boolean;
  capabilities: ResearchCapabilities | null;
  names?: ReadonlyMap<string, string>;
  extractorId?: string | null | undefined;
  existingSource?: string | undefined;
  sourceOwner?: number | string | undefined;
  sourceBusy?: boolean | undefined;
}>();
const emit = defineEmits<{
  refreshModels: [];
  importSource: [data: ResearchTransfer];
  invalidateSource: [ref: { inputId: string; proposalId: string }];
}>();
const work = useResearchProposal(props);
const {
  models, model, available, providerId, inventory, day, currentQty, coreQty, maxQty, costFen, validCost, position,
  busy, error, progress, canPrepare, input, selected, selection, preview, approved, job, review,
} = work;
// Changing the holdings only marks this card read-only. The workspace keeps its own
// copy of any imported A text, so tell it which proposal is no longer current.
watch(() => review.value?.handle.positionChanged ? review.value.proposal : null, proposal => {
  if (proposal) emit("invalidateSource", { inputId: proposal.inputId, proposalId: proposal.proposalId });
}, { immediate: true, flush: "sync" });
const close = computed(() => props.report.snapshot.evidence.observations.find(item => item.metric === "quote.price")?.value);
const locked = computed(() => busy.value || !!job.value || !props.active);
const hasFirst = computed(() => input.value?.candidates.some(c => c.purpose === "A1" && selected.value.includes(c.candidateId)));

function dependsOnFirst(c: PlanCandidate) {
  return c.requiresFirstFill && !c.priorFillConfirmed;
}

function toggle(candidate: PlanCandidate) {
  const id = candidate.candidateId;
  if (!selected.value.includes(id)) {
    selected.value = [...selected.value, id];
    return;
  }
  const removed = new Set([id]);
  if (candidate.purpose === "A1") {
    for (const c of input.value!.candidates) if (dependsOnFirst(c)) removed.add(c.candidateId);
  }
  selected.value = selected.value.filter(item => !removed.has(item));
}
</script>

<template>
  <section v-if="models.length || review || job || error" class="plan-input" aria-label="生成交易计划建议">
    <h3>3　准备交易计划建议</h3>
    <div v-if="models.length" class="row">
      <label>计划模型
        <select v-model="providerId" :disabled="locked">
          <option value="">请选择模型</option>
          <option v-for="entry in models" :key="entry.providerId" :value="entry.providerId" :disabled="!entry.available">
            {{ names?.get(entry.providerId) ?? entry.providerId }} · {{ entry.model }}{{ entry.available ? "" : "（不可用）" }}
          </option>
        </select>
      </label>
      <button type="button" :disabled="locked" @click="emit('refreshModels')">刷新计划模型</button>
    </div>
    <p v-if="!models.some(m => m.available) && models.length" class="hint">
      {{ researchMessage(models[0]?.reasonCodes[0] ?? null, "没有可用的计划模型，请核对配置。") }}
    </p>
    <p v-if="progress" role="status">{{ progress }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <div v-if="job" class="row">
      <span class="hint">计划任务 {{ job.jobId }}</span>
      <button v-if="!busy" type="button" :disabled="!active" @click="work.resume">重新查询建议</button>
    </div>
    <template v-if="model && available && !job">
      <div class="row">
        <strong>{{ report.symbol }} · 报告 #{{ report.reportId.slice(-8) }}</strong>
        <span>{{ report.tradeDate }} 正式收盘 {{ close == null ? "缺失" : close + " 元" }}</span>
        <button type="button" :disabled="locked" @click="work.loadInventory">刷新模拟持仓</button>
      </div>
      <template v-if="inventory">
        <p v-if="inventory.known" class="hint">{{ day }} · 已登记模拟持仓 · 修订 {{ inventory.revision }} ·
          核心仓可卖 {{ inventory.sellableCore ?? "未知" }} · 机动仓可卖 {{ inventory.sellableTactical ?? "未知" }}（股）</p>
        <p v-else class="hint">{{ day }} · 未登记模拟持仓，请手工填写。仅用于本次计划，不登记持仓或推定可卖数量。</p>
        <div class="fields">
          <label>当前持仓（股）
            <input v-model="currentQty" data-testid="current-qty" :readonly="inventory.known" :disabled="locked" inputmode="numeric" />
          </label>
          <label>核心仓（股）
            <input v-model="coreQty" data-testid="core-qty" :readonly="inventory.known" :disabled="locked" inputmode="numeric"
              :placeholder="inventory.known ? undefined : '留空自动分配'" />
          </label>
          <label>持仓上限（股）
            <input v-model="maxQty" data-testid="max-qty" inputmode="numeric" :disabled="locked" />
          </label>
          <label>持仓成本（分，可选）
            <input v-model="costFen" inputmode="numeric" :disabled="locked" :aria-invalid="!validCost" />
          </label>
        </div>
        <p class="hint">数量按 100 股填写，核心仓 ≤ 当前持仓 ≤ 持仓上限。成本仅在本地说明中展示。</p>
        <p v-if="position">核对持仓 · 核心仓 {{ position.coreQty }} 股 ＋ 机动仓 {{ position.tacticalQty }} 股 ＝ {{ position.currentQty }} 股</p>
        <p v-else-if="maxQty && currentQty" role="alert">请核对持仓和上限，数量须为整手，上限须在 100 至 999999900 股之间。</p>
        <p v-if="!validCost" role="alert">成本须为非负整数分。</p>
        <div><button type="button" data-testid="prepare-candidates" :disabled="!canPrepare" @click="work.prepare">准备候选</button></div>
      </template>
      <div v-if="input?.candidates.length" class="choices">
        <h4>候选规则 · 保留 {{ selected.length }} 条，排除 {{ input.candidates.length - selected.length }} 条</h4>
        <p class="hint">勾选要保留的规则。未勾选的候选不会发送给模型。</p>
        <label v-for="c in input.candidates" :key="c.candidateId" class="candidate">
          <input type="checkbox" data-testid="plan-candidate" :checked="selected.includes(c.candidateId)"
            :disabled="locked || (dependsOnFirst(c) && !hasFirst)" @change="toggle(c)" />
          <PlanCandidateFacts :candidate="c" />
        </label>
        <div v-if="!preview">
          <button type="button" data-testid="confirm-candidates" :disabled="locked || !selection" @click="work.confirmCandidates">
            确认候选并预览
          </button>
        </div>
      </div>
      <p v-else-if="input" class="hint">没有符合证据和仓位约束的候选，无法生成计划。</p>
      <div v-if="preview" class="choices">
        <h4>完整出站请求 · {{ model.model }}</h4>
        <p class="hint">请核对模型、报告摘要、持仓及候选。本次仅生成建议，不会提取、保存或启用计划。</p>
        <pre tabindex="0" aria-label="完整出站请求">{{ JSON.stringify(preview.requestBody, null, 2) }}</pre>
        <label><input v-model="approved" data-testid="approve-proposal" type="checkbox" :disabled="locked" />
          已核对完整请求，允许本次发送</label>
        <div class="row">
          <button type="button" data-testid="generate-proposal" :disabled="locked || !approved" @click="work.submit">生成计划建议</button>
          <button type="button" :disabled="locked" @click="work.clearPreview">取消预览</button>
        </div>
      </div>
    </template>
    <p v-if="review?.handle.positionChanged" role="status">
      持仓资料已变化，以下建议仅供查阅。请核对当前持仓并重新生成建议。
    </p>
    <PlanProposalReview v-if="review" :key="review.proposal.proposalId" :proposal="review.proposal" :position="review.position"
      :capabilities="capabilities" :active="active && !busy && !review.handle.positionChanged"
      :extractor-id="extractorId" :existing-source="existingSource"
      :source-owner="sourceOwner" :source-busy="sourceBusy" @import-source="emit('importSource', $event)" />
  </section>
</template>

<style scoped>
.plan-input, .choices { min-width: 0; display: grid; grid-template-columns: minmax(0, 1fr); gap: var(--space-3); overflow-wrap: anywhere; }
.plan-input { padding-top: var(--space-4); border-top: var(--border-technical); }
.plan-input :is(h3, h4, p, pre) { margin: 0; }
.plan-input [role=alert] { color: var(--color-signal-risk-vermilion); }
.hint { color: var(--color-text-muted); font-size: .875rem; }
.row { display: flex; gap: var(--space-3); flex-wrap: wrap; align-items: center; }
.fields { display: grid; gap: var(--space-3); grid-template-columns: repeat(auto-fit, minmax(min(100%, 12rem), 1fr)); }
.fields label, .row label { display: grid; min-width: 0; gap: var(--space-1); }
.fields input, .row select { min-width: 0; max-width: 100%; }
.fields input[readonly] { color: var(--color-text-muted); }
.candidate { display: flex; align-items: start; border: var(--border-technical); border-radius: var(--radius-control);
  padding: var(--space-3); gap: var(--space-2); }
.candidate:has(:checked) { border-color: var(--color-signal-watch-amber); }
pre { max-height: 26rem; overflow: auto; white-space: pre-wrap; padding: var(--space-3); background: var(--color-surface-ink); }
</style>
