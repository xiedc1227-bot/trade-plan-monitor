<script setup lang="ts">
import { computed } from "vue";
import type { PlanCandidate } from "../../api/research";

const props = defineProps<{ candidate: PlanCandidate }>();
const purposes: Record<string, string> = {
  A1: "首笔买入", A2: "第二笔买入", REDUCE: "减仓", ORDINARY_EXIT: "普通风险退出",
  SEVERE_EXIT: "严重风险退出", REMINDER: "价格提醒",
};
const operators: Record<string, string> = { LT: "低于", GT: "高于", GTE: "达到或高于", LTE: "达到或低于" };
const purpose = computed(() => purposes[props.candidate.purpose] ?? props.candidate.purpose);
</script>

<template>
  <span class="facts">
    <strong>{{ purpose }} · 正式收盘{{ candidate.openingMaxFen != null ? "等于" : (operators[candidate.direction] ?? candidate.direction) }}
      {{ candidate.priceFen }} 分{{ candidate.quantity ? " · " + candidate.quantity + " 股" : "" }}</strong>
    <span v-if="candidate.openingMaxFen != null">当日最低价不高于 {{ candidate.priceFen }} 分 · 下一交易日开盘上限 {{ candidate.openingMaxFen }} 分</span>
    <span v-if="candidate.requiresFirstFill">{{ candidate.priorFillConfirmed ? "首笔模拟成交已确认" : "需同时保留首笔买入，待首笔模拟成交后适用" }}</span>
    <span v-if="candidate.purpose === 'SEVERE_EXIT'">下一交易日卖出全部持仓，含核心仓。</span>
    <span v-if="candidate.purpose === 'REDUCE'">下一交易日仅卖出机动仓，保留核心仓。</span>
    <span v-if="candidate.purpose === 'ORDINARY_EXIT'">连续两个正式收盘跌破守线，下一交易日仅卖出机动仓。</span>
    <span v-if="candidate.volumeMultiple">同时要求成交量 ≥ 前 5 日均量 × {{ candidate.volumeMultiple }}</span>
    <span>结构价 {{ candidate.rawPriceFen }} 分 · 取整差 {{ candidate.roundingDeltaFen }} 分
      <template v-if="candidate.tradeDate"> · {{ candidate.tradeDate }}</template>
    </span>
    <span>第二类证据 {{ candidate.support.name }} {{ candidate.support.valueYuan }} 元
      <template v-if="candidate.support.evidenceClass && candidate.support.evidenceClass !== candidate.support.name">
        （{{ candidate.support.evidenceClass }}）
      </template>
      · {{ candidate.rationale }}</span>
    <small>价位 {{ candidate.levelId }} · 证据 {{ candidate.evidenceRefs.join("、") }}</small>
  </span>
</template>

<style scoped>
.facts { min-width: 0; display: grid; gap: var(--space-1); overflow-wrap: anywhere; }
.facts span, .facts small { color: var(--color-text-muted); font-size: .875rem; }
.facts strong { font-variant-numeric: tabular-nums; }
</style>
