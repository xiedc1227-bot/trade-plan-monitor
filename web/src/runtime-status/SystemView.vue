<script setup lang="ts">
import { computed } from "vue";
import LegacyPlanInvalidationPanel from "../components/health/LegacyPlanInvalidationPanel.vue";
import PageIntro from "../components/common/PageIntro.vue";
import TargetSettings from "../components/notifications/TargetSettings.vue";
import { useRuntimeContext } from "./context";
import { closedSession, closeEvidenceKey, currentEvaluation, displayTime, evaluationTime, evaluationWait, monitorWait, type ClosedSession } from "./presentation";
import StatusBoard from "./StatusBoard.vue";
import CloseAuditPanel from "./CloseAuditPanel.vue";
import InterruptionReviewPanel from "./InterruptionReviewPanel.vue";
import { useHealthResources } from "./useHealthResources";
const context = useRuntimeContext();
const { store } = context;
const { health, loading, error, historical } = useHealthResources(context);
const reviewKey = computed(() => JSON.stringify([
  store.snapshot?.runtimeGeneration, store.snapshot?.sequence, store.observedAt?.slice(0, 10),
]));
const historyBinding = computed(() => store.snapshot && JSON.stringify([
  store.snapshot.runtimeGeneration,
  store.snapshot.symbols.map(row => [row.symbol, row.planVersionId, row.activationRevision]),
]));
const closeTimes = computed(() => {
  const times = new Map<string, { verified: boolean; label: string; closed: ClosedSession | null }>();
  for (const row of store.snapshot?.symbols ?? []) {
    if (row.planFamily === "CONDITION_PLAN" && row.availability !== "UNAVAILABLE" && row.scope.requiredTarget?.kind === "OFFICIAL_CLOSE") {
      const verified = currentEvaluation(store, row);
      const time = evaluationTime(verified, row.planRuntime.evaluatedAt);
      const wait = evaluationWait(store, row);
      times.set(closeEvidenceKey(row.scope), { verified, label: wait ? `${time} · ${wait}` : time, closed: closedSession(store, row) });
    }
  }
  return times;
});
</script>

<template>
  <section class="runtime-page">
    <PageIntro title="系统健康" description="运行是否就绪，数据是否完整。逐项核对每个监控环节。" />
    <StatusBoard v-if="store.runtimeStatus" :status="store.runtimeStatus" :close-times="closeTimes"
      :historical="!!monitorWait(store)" expanded />
    <CloseAuditPanel :observed-at="store.observedAt" :binding="historyBinding" />
    <InterruptionReviewPanel
      v-if="store.runtimeStatus?.mode === 'BLOCKED' && store.runtimeStatus.reasonCode === 'INTERRUPTION_REVIEW_REQUIRED'"
      :key="reviewKey" :live="!monitorWait(store)" />
    <section class="runtime-panel" aria-label="资源状态">
      <h2>资源状态</h2>
      <p v-if="loading" role="status">正在核验系统资源。</p>
      <p v-else-if="error" role="status">{{ error }}</p>
      <p v-else-if="!health" role="status">系统资源待核验。</p>
      <template v-if="health">
        <p v-if="historical">上次资源核验：{{ displayTime(health.observedAt) }}，仅供历史核对。</p>
        <p v-else>资源核验时间：{{ displayTime(health.observedAt) }}</p>
        <dl class="runtime-facts">
          <div><dt>进程启动</dt><dd>{{ displayTime(health.startedAt) }}</dd></div>
          <div><dt>最近完成分钟</dt><dd>{{ displayTime(health.lastCompletedMinute) }}</dd></div>
          <div><dt>最近求值（系统汇总）</dt><dd>{{ !health.latestEvaluationAt && closeTimes.size ? '未提供汇总时间，请查看各计划的评估时间' : displayTime(health.latestEvaluationAt) }}</dd></div>
          <div><dt>数据库</dt><dd>{{ health.database.status }} · {{ health.database.walStatus }}</dd></div>
          <div><dt>通知渠道</dt><dd>{{ health.delivery.status }}；等待 {{ health.delivery.pendingCount }}；失败 {{ health.delivery.failedCount }}</dd></div>
          <div><dt>执行器</dt><dd>{{ health.executor.activeCount }} / {{ health.executor.maxWorkers }}；等待 {{ health.executor.waitingCount }}</dd></div>
        </dl>
        <p>通知渠道状态和队列数量反映服务运行情况。单条提醒是否送达，请在计划的逐规则记录中核对。</p>
        <p v-if="health.providers.some(provider => provider.status === 'UNVERIFIED')">
          UNVERIFIED 表示尚未核验该项服务能力。判断当日评估是否完成，请核对上方计划的目标交易日和完成进度。
        </p>
        <ul aria-label="提供方资源"><li v-for="provider in health.providers" :key="provider.capability">{{ provider.capability }} · {{ provider.status }} · {{ provider.errorCode ?? '—' }}</li></ul>
      </template>
    </section>
    <LegacyPlanInvalidationPanel v-if="store.runtimeStatus?.reasonCode === 'LEGACY_PLANS_REQUIRE_REVIEW'" />
    <TargetSettings />
  </section>
</template>
