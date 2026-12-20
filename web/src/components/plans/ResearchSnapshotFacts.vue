<script setup lang="ts">
import { computed } from "vue";
import type { FrozenSnapshot } from "../../api/research";
import { formatDisplayDateTime } from "../../formatters/dateTime";
import { describeReasons } from "./researchLabels";

const props = defineProps<{ snapshot: FrozenSnapshot }>();
const sources = computed(() => [...new Set(props.snapshot.evidence.observations.map(item => item.source))]);
const newsLabels: Record<string, string> = {
  not_configured: "未接入", no_matches: "无匹配记录", headline_only: "仅有标题",
  available: "有可用摘要", fetch_failed: "获取失败，可改用导入资料",
};
const issues: Record<string, string> = {
  SUPPLEMENT_MISSING: "暂无本地资料", SUPPLEMENT_EXPIRED: "已过期，未联网更新",
  SUPPLEMENT_DENIED: "无权限，可改用导入资料", SUPPLEMENT_FETCH_FAILED: "获取失败，可改用导入资料",
};
const supplementGaps = computed(() => (props.snapshot.diagnostics ?? [])
  .filter(item => item.code && Object.hasOwn(issues, item.code))
  .map(item => `${item.field} · ${issues[item.code!]}`));
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const rate = (value: unknown) => typeof value === "number" ? percent.format(value) : "—";
</script>

<template>
  <div class="facts">
    <div class="identity">
      <strong>{{ snapshot.symbol }} · {{ snapshot.identity.name || "名称待核验" }}</strong>
      <span>{{ snapshot.identity.exchange === "SSE" ? "上交所" : "深交所" }} · {{ snapshot.identity.board || "板块待核验" }}</span>
      <span>正式收盘 {{ formatDisplayDateTime(snapshot.asOf) }}</span>
      <span>采集 {{ formatDisplayDateTime(snapshot.retrievedAt) }}（上海）</span>
    </div>
    <div class="quality">
      <span>覆盖率 <b>{{ rate(snapshot.quality.coverageRatio) }}</b></span>
      <span>新鲜度 <b>{{ rate(snapshot.quality.freshnessRatio) }}</b></span>
      <span>冲突率 <b>{{ rate(snapshot.quality.conflictRatio) }}</b></span>
      <span>来源 {{ sources.join("、") || "无有效证据" }}</span>
    </div>
    <div>新闻与公告 · {{ newsLabels[snapshot.newsStatus] ?? "未核对" }}</div>
    <div v-for="gap of supplementGaps" :key="gap" class="gaps">{{ gap }}</div>
    <div v-if="snapshot.gaps.length" class="gaps">缺项 · {{ describeReasons(snapshot.gaps) }}</div>
    <div v-if="!snapshot.quality.directionalConclusionAllowed" class="gaps">本次证据只支持观察，不能得出方向性结论。</div>
  </div>
</template>

<style scoped>
.facts { display: grid; gap: var(--space-2); font-size: .875rem; color: var(--color-text-muted); }
.identity, .quality { display: flex; flex-wrap: wrap; gap: var(--space-1) var(--space-4); }
.identity strong, .quality b { color: var(--color-text-mineral); }
.quality b { font-family: var(--font-numeric); font-weight: 500; }
.gaps { color: var(--color-signal-watch-amber); }
</style>
