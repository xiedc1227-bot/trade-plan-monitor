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
  BOARD_UNVERIFIED: "板块名称无法识别，未采用",
};
// Mirrors market_index.identity board-index-map-v1 for SH/SZ stock codes.
function expectedBoard(symbol: string): string | null {
  const match = /^([0-9]{6})\.(SH|SZ)$/.exec(symbol);
  if (!match) return null;
  const code = match[1]!;
  if (match[2] === "SH") return /^68[89]/.test(code) ? "科创板" : "沪市主板";
  return /^30[01]/.test(code) ? "创业板" : "深市主板";
}
const exchangeLabel = computed(() => {
  const expected = props.snapshot.symbol.endsWith(".SH") ? "SSE" : "SZSE";
  const actual = props.snapshot.identity.exchange;
  if (actual && actual !== expected) return "交易所与代码不符";
  return expected === "SSE" ? "上交所" : "深交所";
});
const boardLabel = computed(() => {
  const board = props.snapshot.identity.board;
  if (!board) return "板块待核验";
  return board === expectedBoard(props.snapshot.symbol) ? board : "板块与代码不符，待核验";
});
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
      <span>{{ exchangeLabel }} · {{ boardLabel }}</span>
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
