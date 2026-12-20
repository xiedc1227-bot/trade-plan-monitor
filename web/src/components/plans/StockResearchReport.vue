<script setup lang="ts">
import { computed, shallowRef, useId } from "vue";
import type { StockReport } from "../../api/research";
import { formatDisplayDateTime } from "../../formatters/dateTime";
import { useChartCapabilities } from "../../composables/useChartHistory";
import ChartPanel from "../symbol/ChartPanel.vue";
import { formatChartValue } from "../symbol/chartOptions";
import { describeReasons, researchLabel } from "./researchLabels";
import ResearchSnapshotFacts from "./ResearchSnapshotFacts.vue";
import ResearchEvidence from "./ResearchEvidence.vue";
import ReportText from "./ReportText.vue";
import { reportFacts } from "./reportValues";

const props = defineProps<{ report: StockReport }>();
const { enhancedEnabled } = useChartCapabilities();
const snapshot = computed(() => props.report.snapshot);
const warnings = computed(() => describeReasons([...props.report.gateReasons, ...props.report.warnings]));
const claims: Record<string, string> = { thesis: "观点", risk: "风险", catalyst: "催化因素", counter_argument: "反证" };
const locate = shallowRef<{ day: string } | null>(null);
const prefix = useId();
const observations = computed(() => snapshot.value.evidence.observations);
const indices = computed(() => new Map(observations.value.map((item, i) => [item.evidenceId, i])));
// Values shown in prose come from the frozen snapshot, never from the model's spelling.
const facts = computed(() => reportFacts(snapshot.value));
function claimFacts(refs: string[]) {
  return facts.value.filter(fact => refs.includes(fact.evidenceId));
}
function revealEvidence(id: string) {
  const row = document.getElementById(prefix + "-" + indices.value.get(id));
  row?.focus({ preventScroll: true });
  row?.scrollIntoView?.({ block: "center", inline: "nearest" });
}
</script>

<template>
  <article class="report" aria-label="只读投研报告" data-testid="stock-research-report">
    <header>
      <h3>{{ report.symbol }} · {{ report.tradeDate }} 个股投研报告</h3>
      <span class="muted">历史快照 · {{ report.model }} · 生成于 {{ formatDisplayDateTime(report.createdAt) }}</span>
    </header>
    <div class="verdict">
      <span>核验后 <strong>{{ researchLabel(report.decision) }}</strong> · 置信度 {{ report.confidence }}/100</span>
      <span class="muted">模型原始倾向 {{ report.rawDecision }} · {{ report.rawConfidence }}/100</span>
    </div>
    <p v-if="!report.directionalAllowed" class="warning">方向性结论已被限制，仅供观察。</p>
    <p v-if="warnings" class="warning">核验提示 · {{ warnings }}</p>
    <p><ReportText :text="report.summary" :facts="facts" :indices="indices" @reveal="revealEvidence" /></p>
    <ResearchSnapshotFacts :snapshot="snapshot" />
    <div class="analysis">
      <div>
        <h4>技术面</h4>
        <p><ReportText :text="report.analysis.technical || '暂无技术分析依据。'" :facts="facts" :indices="indices"
          @reveal="revealEvidence" /></p>
      </div>
      <div>
        <h4>财务与新闻</h4>
        <p><ReportText :text="report.analysis.fundamental || '暂无财务分析依据。'" :facts="facts" :indices="indices"
          @reveal="revealEvidence" /></p>
        <p><ReportText :text="report.analysis.sentiment || '暂无新闻分析依据。'" :facts="facts" :indices="indices"
          @reveal="revealEvidence" /></p>
      </div>
      <div>
        <h4>风险与反证</h4>
        <p v-if="!report.risks.length">缺少可核验的风险分析。</p>
        <p v-for="(risk, i) in report.risks" :key="i">
          <ReportText :text="risk" :facts="facts" :indices="indices" @reveal="revealEvidence" />
        </p>
      </div>
    </div>
    <div v-if="report.evidenceClaims.length" class="citations">
      <div v-for="(item, i) in report.evidenceClaims" :key="i" class="citation">
        <span>{{ claims[item.kind] || "观点" }} · <ReportText :text="item.text" :facts="claimFacts(item.evidenceRefs)"
          :indices="indices" @reveal="revealEvidence" /></span>
        <button v-for="ref in item.evidenceRefs" :key="ref" type="button" @click="revealEvidence(ref)">
          证据 {{ (indices.get(ref) ?? 0) + 1 }}
        </button>
      </div>
    </div>

    <h4>参考价位 · 前复权</h4>
    <p v-if="!snapshot.levels.length" class="muted">当前快照缺少可核验的参考价位。</p>
    <div v-else class="levels">
      <div v-for="level in snapshot.levels" :key="level.levelId" class="level">
        <strong>{{ formatChartValue(level.priceYuan) }} 元</strong>
        <span>前 {{ level.windows.join(" / ") }} 个交易日{{ level.kind === "prior_low" ? "最低价" : "最高价" }}</span>
        <span>{{ level.tradeDate }}</span>
        <div class="citation">
          <button v-if="enhancedEnabled" type="button" @click="locate = { day: level.tradeDate }">定位 K 线</button>
          <button v-for="ref in level.evidenceRefs" :key="ref" type="button" @click="revealEvidence(ref)">
            证据 {{ (indices.get(ref) ?? 0) + 1 }}
          </button>
        </div>
      </div>
    </div>
    <ChartPanel v-if="enhancedEnabled" :key="snapshot.snapshotId" :symbol="report.symbol" :observed-at="snapshot.asOf"
      :snapshot-id="snapshot.snapshotId" :frozen="snapshot" :locate="locate" :can-prepare="false" />
    <ResearchEvidence :observations="observations" :prefix="prefix" />
    <details class="muted">
      <summary>报告与行情版本</summary>
      <p>报告 <code>{{ report.reportId }}</code></p>
      <p>报告摘要 <code>{{ report.reportHash }}</code></p>
      <p>快照 <code>{{ snapshot.snapshotId }}</code></p>
      <p>行情摘要 <code>{{ snapshot.seriesHash }}</code></p>
      <p>复权基准 <code>{{ snapshot.basisId }}</code></p>
      <p>指标版本 <code>{{ snapshot.formulaVersion }}</code></p>
    </details>
  </article>
</template>

<style scoped>
.report { min-width: 0; display: grid; grid-template-columns: minmax(0, 1fr); gap: var(--space-3);
  padding-block-start: var(--space-4); border-top: var(--border-technical); }
.report h3, .report h4, .report p { margin: 0; }
.report h3 { font-size: 1.125rem; }
.report p { white-space: pre-line; }
.muted { color: var(--color-text-muted); font-size: .875rem; }
.warning { color: var(--color-signal-watch-amber); }
.verdict, .citation { display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-2); }
.verdict { justify-content: space-between; }
.verdict strong { font-size: 1.25rem; color: var(--color-signal-live-sea-glass); }
.analysis, .levels { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(16rem, 100%), 1fr)); gap: var(--space-3); }
.analysis > div, .level { min-width: 0; background: var(--color-surface-ink); padding: var(--space-3);
  border-radius: var(--radius-control); display: grid; gap: var(--space-2); align-content: start; }
.analysis h4, .level strong { color: var(--color-signal-info-cyan); }
.level strong { font-family: var(--font-numeric); font-size: 1.125rem; }
.citations { display: grid; gap: var(--space-2); }
.citation button { color: var(--color-signal-info-cyan); padding: var(--space-1) var(--space-3); }
summary { cursor: pointer; }
</style>
