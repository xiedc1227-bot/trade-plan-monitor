<script setup lang="ts">
import { computed, useId } from "vue";
import type { PlanVersionView } from "../../api/generated";
import { isConditionPlanJson } from "../../api/conditionPlans";
import type { ReplacementPreview } from "../../composables/usePlanReplacement";
import { formatDisplayDateTime } from "../../formatters/dateTime";
import { reviewRules } from "./reviewRules";

const props = defineProps<{ candidate: PlanVersionView; preview: ReplacementPreview | null; busy: boolean }>();
const emit = defineEmits<{ refresh: [] }>();
const title = useId();
function ordinaryRules(version: PlanVersionView | null) {
  if (!version || !isConditionPlanJson(version.planJson)) return null;
  const document = JSON.parse(version.planJson);
  if (!Array.isArray(document.ordinary_rules) || document.symbol !== version.symbol) return null;
  return reviewRules(document).filter(rule => rule.path.startsWith("ordinary_rules["));
}
const groups = computed(() => [
  { label: "当前启用", version: props.preview?.previous ?? null },
  { label: "本次候选", version: props.candidate },
].map(group => ({ ...group, rules: ordinaryRules(group.version) })));
const inventory = computed(() => props.preview?.inventory);
const evaluation = computed(() => props.preview?.evaluation);
const signals = computed(() => evaluation.value?.signals.filter(signal =>
  signal.planVersionId === evaluation.value?.planVersionId && signal.reviewId === evaluation.value?.reviewId &&
  (signal.state === "CONFIRMED" || signal.state === "READY") && !signal.riskInvalidated) ?? []);
const riskStates = new Map(Object.entries({
  PENDING: "待确认", OBSERVATION: "观察中", CONFIRMED: "已确认，待履行",
}));
const risks = computed(() => evaluation.value?.risks.filter(risk => riskStates.has(risk.status)) ?? []);
</script>

<template>
  <section class="replacement" :aria-labelledby="title" :aria-busy="!preview">
    <h2 :id="title">{{ candidate.symbol }} · 换版前核对</h2>
    <p v-if="!preview" role="status">正在读取当前计划、持仓和评估记录…</p>
    <template v-else>
      <p>新版本需要独立审核并明确启用。换版不改变持仓，旧版未执行的普通信号不能用于新版，未履行的风险义务仍需核对。</p>
      <p v-if="inventory"><strong>保留总持仓 {{ inventory.totalQty }} 股</strong>，其中核心仓 {{ inventory.coreQty }} 股、机动仓 {{ inventory.tacticalQty }} 股。</p>
      <p v-else role="status">当前持仓未核实，不能从计划股数推算实际持仓。</p>
      <div class="replacement-columns">
        <article v-for="group in groups" :key="group.label" class="replacement-rules">
          <h3>{{ group.label }} <template v-if="group.version">v{{ group.version.version }}</template></h3>
          <p v-if="!group.rules">无法核对该版普通买卖规则，请重新读取。</p>
          <p v-else-if="!group.rules.length">无普通买卖规则</p>
          <ul v-else>
            <li v-for="rule in group.rules" :key="rule.path">
              <strong>{{ rule.side }} · {{ rule.shares }}</strong> {{ rule.ruleId }}
              <p>{{ rule.condition }}</p>
              <p>{{ rule.confirmation }} · {{ rule.window }}</p>
            </li>
          </ul>
        </article>
      </div>
      <template v-if="evaluation">
        <p>评估时间 {{ formatDisplayDateTime(evaluation.evaluatedAt) }}</p>
        <h3>换版后失效的普通信号</h3>
        <ul v-if="signals.length">
          <li v-for="signal in signals" :key="signal.signalId">
            {{ signal.ruleId }} · {{ signal.side === "BUY" ? "买入" : "卖出" }} · 计划 {{ signal.plannedQty }} 股 · {{ signal.signalId }}
          </li>
        </ul>
        <p v-else>本次评估中没有待执行的旧版普通信号。</p>
        <h3>待核对的风险义务</h3>
        <ul v-if="risks.length">
          <li v-for="(risk, index) in risks" :key="risk.riskId ?? index">
            {{ risk.kind === "ORDINARY_TECHNICAL" ? "普通技术风险" : "严重技术风险" }} · {{ riskStates.get(risk.status) }} ·
            目标保留核心仓 {{ risk.targetCoreQty }} 股、机动仓 {{ risk.targetTacticalQty }} 股。{{ risk.scopeEvidence }}
          </li>
        </ul>
        <p v-else>本次评估中没有待履行的风险记录。</p>
      </template>
      <p v-else role="status">尚无与当前版本和持仓一致的评估，旧信号与风险状态需重新核对。</p>
      <button type="button" :disabled="busy" @click="emit('refresh')">重新读取换版对比</button>
    </template>
  </section>
</template>

<style scoped>
.replacement { border: var(--border-technical); padding: var(--space-4); }
.replacement :is(h2, h3, p, ul) { margin: 0; }
.replacement ul { padding-inline-start: 1.25rem; }
.replacement li + li { margin-top: var(--space-2); }
.replacement-columns { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 18rem), 1fr)); gap: var(--space-3); }
.replacement-rules { display: grid; gap: var(--space-2); align-content: start; background: var(--color-surface-ink); padding: var(--space-3); }
.replacement button { min-height: 2.75rem; justify-self: start; }
</style>
