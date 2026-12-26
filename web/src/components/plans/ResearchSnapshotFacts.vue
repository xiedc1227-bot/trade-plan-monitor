<script setup lang="ts">
import { computed } from "vue";
import type { FrozenSnapshot } from "../../api/research";
import { formatDisplayDateTime } from "../../formatters/dateTime";
import { describeReasons } from "./researchLabels";

// `importDisabled` carries the explanation shown instead of the import offer when the switch is off.
const props = defineProps<{ snapshot: FrozenSnapshot; importable?: boolean; importDisabled?: string | undefined }>();
const emit = defineEmits<{ import: [] }>();
const sources = computed(() => [...new Set(props.snapshot.evidence.observations.map(item => item.source))]);
const offer = "，可改用导入资料";
const newsLabels: Record<string, string> = {
  not_configured: "未接入", no_matches: "无匹配记录", headline_only: "仅有标题",
  available: "有可用摘要", fetch_failed: "获取失败" + offer,
};
const issues: Record<string, string> = {
  SUPPLEMENT_MISSING: "暂无本地资料", SUPPLEMENT_EXPIRED: "已过期，未联网更新",
  SUPPLEMENT_DENIED: "无权限" + offer, SUPPLEMENT_FETCH_FAILED: "获取失败" + offer,
  BOARD_UNVERIFIED: "板块名称无法识别，未采用",
};
// Do not promise an import the server will refuse.
const label = (text: string) => props.importDisabled ? text.replace(offer, "") : text;
const admission: Record<string, string> = {
  MISSING_TIMESTAMP: "缺少日期，未采用", DEFER_DATE_ONLY: "仅有收盘当日日期，次日起采用",
  FUTURE_OBSERVATION: "晚于收盘时间，未采用", CONFLICTING_DATES: "日期互相矛盾，未采用",
  UNIT_MISMATCH: "单位不符，未采用", MISSING_OR_INVALID_VALUE: "数值缺失或无效，未采用",
  INVALID_PERIOD: "报告期无效，未采用", CONFLICTING_VALUES: "同期数值冲突，未采用", DUPLICATE: "重复，已忽略",
  AMBIGUOUS_PERIOD: "报告期不明确，未采用", FOREIGN_SYMBOL: "标的不符，未采用", UNRELATED_NEWS: "相关性不足，未采用",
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
  .map(item => `${item.field} · ${label(issues[item.code!]!)}`));
const admissionNotes = computed(() => (props.snapshot.diagnostics ?? [])
  .filter(item => item.code && Object.hasOwn(admission, item.code))
  .map(item => `导入诊断 · ${item.field} · ${admission[item.code!]}`));
const suggestImport = computed(() => props.snapshot.newsStatus === "fetch_failed"
  || (props.snapshot.diagnostics ?? []).some(item => item.code === "SUPPLEMENT_DENIED" || item.code === "SUPPLEMENT_FETCH_FAILED"));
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
    <div>新闻与公告 · {{ newsLabels[snapshot.newsStatus] ? label(newsLabels[snapshot.newsStatus]!) : "未核对" }}</div>
    <div v-for="gap of supplementGaps" :key="gap" class="gaps">{{ gap }}</div>
    <div v-for="note of admissionNotes" :key="note" class="gaps">{{ note }}</div>
    <div v-if="suggestImport && importable && !importDisabled">
      <button type="button" data-testid="suggest-import" @click="emit('import')">改用导入资料</button>
    </div>
    <div v-else-if="suggestImport && importDisabled" class="gaps" data-testid="import-unavailable">{{ importDisabled }}</div>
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
