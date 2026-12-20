<script setup lang="ts">
import { computed, onMounted, shallowRef, useId, watch } from "vue";
import type { ConfiguredAIRuntimeView, PlanVersionSummary, SupplementIn } from "../../api/generated";
import { researchSymbol, type ResearchTransfer } from "../../api/research";
import { supplementImportDisabled, useResearchWorkspace } from "../../composables/useResearchWorkspace";
import { formatDisplayDateTime } from "../../formatters/dateTime";
import { describeReasons, researchLabel } from "./researchLabels";
import ResearchPreview from "./ResearchPreview.vue";
import ResearchSnapshotFacts from "./ResearchSnapshotFacts.vue";
import ResearchSupplementImport from "./ResearchSupplementImport.vue";
import StockResearchReport from "./StockResearchReport.vue";
import PlanInputForm from "./PlanInputForm.vue";

const props = defineProps<{
  providers: readonly ConfiguredAIRuntimeView[];
  versions: readonly PlanVersionSummary[];
  currentSymbol?: string | undefined;
  extractorId?: string | null | undefined;
  existingSource?: string | undefined;
  sourceBusy?: boolean | undefined;
  sourceOwner?: number | string | undefined;
}>();
const emit = defineEmits<{
  importSource: [data: ResearchTransfer];
  invalidateSource: [ref: { inputId: string; proposalId: string }];
}>();

const work = useResearchWorkspace();
const {
  symbol, report, history, snapshot, preview, confirmed, models, model, providerId, progress,
  cursor, loading, job, error, enabled, importAllowed, canPreview, canSubmit, capabilities,
} = work;

const expanded = shallowRef(!!symbol.value);
const input = shallowRef(symbol.value);
const allowFetch = shallowRef(false);
const importOpen = shallowRef(false);
// Bumping the revision remounts the import form, discarding pasted or chosen material.
const draft = shallowRef(0);
const listId = useId();
const requested = computed(() => input.value.trim().toUpperCase());
const candidates = computed(() => [...new Set(props.versions.map(plan => plan.symbol)
  .filter(value => researchSymbol.test(value)))]);
const names = computed(() => new Map(props.providers.map(item => [item.providerId, item.displayName])));
const unavailable = computed(() => models.value.filter(entry => !entry.available));
const active = computed(() => requested.value === symbol.value && !!symbol.value);
const waiting = computed(() => loading.value || !!job.value);
const invalid = computed(() => !!requested.value && !researchSymbol.test(requested.value));
let initialized = false;

function initialize() {
  if (!expanded.value || initialized) return;
  initialized = true;
  if (!input.value && props.currentSymbol && researchSymbol.test(props.currentSymbol)) input.value = props.currentSymbol;
  void work.selectSymbol(symbol.value);
}
onMounted(initialize);
watch(expanded, initialize);
watch(requested, () => {
  allowFetch.value = false;
  confirmed.value = false;
  importOpen.value = false;
  draft.value++;
});
// Three distinct states: switched off by configuration, busy with another task, or ready.
const importState = computed(() => !importAllowed.value ? "disabled" : waiting.value ? "busy" : "ready");
const importBlocked = computed(() => importState.value === "disabled" ? supplementImportDisabled
  : importState.value === "busy" ? "正在处理当前任务，结束后可导入。" : "");
async function importSupplement(data: SupplementIn) {
  if (importState.value !== "ready") return;
  const target = symbol.value;
  await work.prepare(false, data);
  if (symbol.value !== target) return;
  draft.value++;
  if (!error.value && snapshot.value) importOpen.value = false;
}
function select() {
  if (invalid.value || !requested.value) return;
  if (symbol.value && !active.value && !window.confirm("切换至 " + requested.value + "？已提交的任务将继续运行，旧预览将清除。")) {
    input.value = symbol.value;
    return;
  }
  input.value = requested.value;
  void work.selectSymbol(requested.value);
}
</script>

<template>
  <div class="research" data-testid="research-panel">
    <h2 class="title">
      <button class="toggle" type="button" :aria-expanded="expanded" :aria-controls="expanded ? listId + '-panel' : undefined"
        @click="expanded = !expanded">
        <strong>AI 个股投研</strong>
        <span>{{ symbol || "查看历史或准备新报告" }}</span>
        <span aria-hidden="true">{{ expanded ? "收起 −" : "展开 +" }}</span>
      </button>
    </h2>
    <section v-show="expanded" :id="listId + '-panel'" class="body" aria-label="AI 个股投研">
      <form @submit.prevent="select">
        <label class="field">股票代码
          <input v-model="input" :list="listId" autocomplete="off" placeholder="如 001234.SZ" :aria-invalid="invalid" />
        </label>
        <datalist :id="listId"><option v-for="item in candidates" :key="item" :value="item" /></datalist>
        <button type="submit" :disabled="!requested || invalid || (active && waiting)">
          {{ active ? "刷新资料与历史" : symbol ? "切换标的" : "打开标的" }}
        </button>
        <span class="hint">{{ invalid ? "请输入六位代码和 .SH 或 .SZ 后缀。" : "可输入新标的或选择已有计划。投研不修改计划和持仓。" }}</span>
      </form>
      <p v-if="expanded && !loading && !capabilities" role="alert">暂时无法读取模型配置，仍可查看历史报告。
        <button type="button" @click="work.refreshModels">重新读取</button>
      </p>
      <p v-else-if="capabilities && !enabled" class="hint">研究功能已关闭，可查询历史报告。</p>
      <p v-if="error" role="alert">{{ error }}</p>
      <div v-if="progress || job" class="row" role="status">
        <span>{{ progress }}</span>
        <span v-if="job" class="hint">任务号 <code>{{ job.id }}</code></span>
        <button v-if="job && !loading" type="button" @click="work.resume">重新查询任务</button>
      </div>
      <template v-if="active">
        <div v-if="enabled" class="step">
          <div class="row">
            <h3>1　准备资料</h3>
            <label><input v-model="allowFetch" :disabled="waiting" type="checkbox" /> 允许向供应商补取缺失的行情和已配置的公司、财务及公告资料</label>
            <button type="button" :disabled="waiting" @click="work.prepare(allowFetch)">准备资料</button>
            <button type="button" :aria-expanded="importOpen" data-testid="toggle-import"
              @click="importOpen = !importOpen">{{ importOpen ? "收起导入" : "导入资料" }}</button>
            <span v-if="importState === 'disabled'" class="hint" data-testid="import-disabled">资料导入已由本机配置关闭</span>
          </div>
          <ResearchSupplementImport v-if="importOpen" :key="symbol + ':' + draft" :symbol="symbol"
            :blocked="importBlocked" :disabled="importState === 'disabled'" @submit="importSupplement" />
          <ResearchSnapshotFacts v-if="snapshot" :snapshot="snapshot" :importable="importState !== 'disabled'"
            :import-disabled="importState === 'disabled' ? supplementImportDisabled : undefined" @import="importOpen = true" />
        </div>
        <div v-if="enabled && snapshot" class="step">
          <div class="row">
            <h3>2　核对模型请求</h3>
            <label class="field">报告模型
              <select v-model="providerId" :disabled="waiting">
                <option value="">请选择模型</option>
                <option v-for="entry in models" :key="entry.providerId" :value="entry.providerId" :disabled="!entry.available">
                  {{ names.get(entry.providerId) ?? entry.providerId }} · {{ entry.model }}{{ entry.available ? "" : "（不可用）" }}
                </option>
              </select>
            </label>
            <button type="button" :disabled="waiting" @click="work.refreshModels">刷新模型</button>
            <button type="button" :disabled="!canPreview" @click="work.previewReport">预览发送内容</button>
          </div>
          <p v-if="model" class="hint">模型输入上限 {{ model.maxInputChars }} 字符</p>
          <p v-else-if="!models.some(entry => entry.available)" class="hint">当前没有可用的报告模型，历史报告仍可阅读。</p>
          <p v-for="entry in unavailable" :key="entry.providerId" class="hint">
            {{ entry.model }} 不可用 · {{ describeReasons(entry.reasonCodes) || "请检查配置" }}
          </p>
          <ResearchPreview v-if="preview" v-model:confirmed="confirmed" :preview="preview"
            :busy="waiting" :can-submit="canSubmit" @submit="work.submitReport" />
        </div>
        <nav class="step" aria-label="投研报告历史">
          <h3>{{ symbol }} · 历史报告</h3>
          <p v-if="!history.length && !loading && !error" class="hint">暂未保存报告。</p>
          <div v-if="history.length" class="versions">
            <button v-for="item in history" :key="item.reportId" type="button" :disabled="waiting"
              :aria-current="item.reportId === report?.reportId ? 'true' : undefined" @click="work.openReport(item)">
              <strong>{{ item.tradeDate }} · {{ researchLabel(item.decision) }}</strong>
              <span>{{ item.model }} · {{ formatDisplayDateTime(item.createdAt) }} · #{{ item.reportId.slice(-8) }}</span>
            </button>
          </div>
          <button v-if="cursor" type="button" :disabled="waiting" @click="work.more">加载更多报告</button>
        </nav>
        <StockResearchReport v-if="report" :key="report.reportId" :report="report" />
      </template>
      <PlanInputForm v-if="report" v-show="active" :key="report.reportId" :report="report"
        :active="active && !waiting && expanded" :capabilities="capabilities" :names="names"
        :extractor-id="extractorId" :existing-source="existingSource" :source-busy="sourceBusy" :source-owner="sourceOwner"
        @refresh-models="work.refreshModels" @import-source="emit('importSource', $event)"
        @invalidate-source="emit('invalidateSource', $event)" />
    </section>
  </div>
</template>

<style scoped>
.research { border: var(--border-technical); border-radius: var(--radius-panel); background: var(--color-surface-graphite); }
.title { margin: 0; }
.toggle { display: flex; flex-wrap: wrap; align-items: center; text-align: start; gap: var(--space-3);
  width: 100%; padding: var(--space-3) var(--space-4); border-radius: var(--radius-panel); }
.toggle strong { font-size: 1.0625rem; }
.toggle span { font-size: .875rem; font-weight: 400; color: var(--color-text-muted); }
.toggle span:last-child { margin-inline-start: auto; color: var(--color-signal-watch-amber); }
.research .body { display: grid; min-width: 0; grid-template-columns: minmax(0, 1fr); gap: var(--space-4);
  padding: clamp(.75rem, 2vw, 1.5rem); }
.body p, .body h3 { margin: 0; }
.body [role=alert] { color: var(--color-signal-risk-vermilion); }
.row, .body form { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-3); }
.step { display: grid; min-width: 0; grid-template-columns: minmax(0, 1fr); padding-top: var(--space-4);
  border-top: var(--border-technical); gap: var(--space-3); }
.field { display: flex; flex-wrap: wrap; min-width: 0; gap: var(--space-2); align-items: center; }
.field select, .field input { max-width: 100%; min-width: 0; }
.hint, .versions span { color: var(--color-text-muted); font-size: .875rem; }
.versions { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 21rem), 1fr)); gap: var(--space-2); }
.versions button { display: grid; gap: var(--space-1); text-align: start; min-width: 0; overflow-wrap: anywhere; }
.versions [aria-current] { color: var(--color-signal-watch-amber); border-color: currentColor; }
</style>
