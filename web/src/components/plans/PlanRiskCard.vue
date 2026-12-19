<script setup lang="ts">
import { computed } from "vue";
import type { DailyEvaluationApiView, DailyObsoleteRiskApiView, DailyRiskApiView } from "../../api/generated";
import { isDailyInputBlocker, planBlockerLabel } from "../../formatters/planBlocker";

const props = defineProps<{
  risk: DailyRiskApiView | DailyObsoleteRiskApiView;
  snapshot?: DailyEvaluationApiView;
  current?: boolean;
  hasRecord?: boolean;
  previousNotTriggered?: boolean;
}>();
const statusLabels = {
  PENDING: "等待下一收盘确认", OBSERVATION: "继续观察，停止新增",
  CONFIRMED: "已确认", FULFILLED: "风险退出已完成",
};
const expiredCode = "SEVERE_RISK_WINDOW_EXPIRED";
const details = computed(() => "blockers" in props.risk ? props.risk : null);
const expired = computed(() => props.risk.status === "CLEAR" && details.value?.blockers.includes(expiredCode));
const blockers = computed(() => details.value?.blockers.filter(code => code !== expiredCode).map(planBlockerLabel) ?? []);

// CLEAR describes an obligation. It can also survive a missing close or an expired execution window.
const evaluatedClose = computed(() => {
  const { snapshot } = props;
  if ((!props.current && !props.hasRecord) || snapshot?.riskInputKnown !== true || !snapshot.officialTradeDate
    || details.value?.blockers.length !== 0 || snapshot.dataBlockers.some(isDailyInputBlocker)) return null;
  const bar = snapshot.dailyEvidence?.bars.at(-1);
  return bar?.official === true && bar.trade_date === snapshot.officialTradeDate ? bar.trade_date : null;
});
const status = computed(() => {
  if (props.risk.status !== "CLEAR") return statusLabels[props.risk.status];
  if (!details.value) return "历史判断依据不足";
  if (expired.value) return "已触发，执行期已过";
  if (!evaluatedClose.value) return "等待评估";
  if (props.current) return "未触发";
  return props.previousNotTriggered ? "上次收盘未触发" : "结果待核验";
});
</script>

<template>
  <article class="daily-risk">
    <h4>{{ risk.kind === 'ORDINARY_TECHNICAL' ? '普通技术风险' : '严重技术风险' }} · {{ snapshot && !current ? '历史记录 · ' : '' }}{{ status }}</h4>
    <template v-if="details">
      <template v-if="expired">
        <p v-if="details.confirmedTradeDate || details.causeCutoverDate">确认日期：{{ details.confirmedTradeDate ?? details.causeCutoverDate }}</p>
        <p>仅在{{ details.earliestExecutionDate ?? '确认后的下一交易日' }}收盘前有效。未成交，不顺延。</p>
      </template>
      <p v-else-if="risk.status === 'CLEAR' && evaluatedClose && !current">{{ evaluatedClose }} 的收盘依据仅供历史核对。<span v-if="previousNotTriggered">休市期间本轮尚未判断。</span></p>
      <p v-else-if="risk.status === 'CLEAR'">{{ evaluatedClose ? `${evaluatedClose} 正式收盘条件未成立。` : '当前判断依据不足，等待核验正式收盘数据及风险条件。' }}</p>
      <p v-else-if="risk.status !== 'FULFILLED'">最早执行日期：{{ details.earliestExecutionDate ?? '等待风险确认或交易日历' }}</p>
      <p>保留目标：CORE {{ details.targetCoreQty }}股 / TACTICAL {{ details.targetTacticalQty }}股；{{ details.involvesCore ? '涉及CORE' : '保护CORE' }}。</p>
      <p v-if="blockers.length">{{ blockers.join('；') }}</p>
    </template>
    <p v-else>历史确认日期：{{ risk.confirmedTradeDate ?? '尚未确认' }}</p>
    <p v-if="risk.scopeEvidence">计划依据：{{ risk.scopeEvidence }}</p>
  </article>
</template>
