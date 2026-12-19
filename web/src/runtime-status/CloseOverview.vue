<script setup lang="ts">
import { computed } from "vue";
import type { CloseOverviewView } from "../api/generated-runtime-status";
import { displayTime } from "./presentation";
import { notLater } from "./values";

const props = defineProps<{ overview: CloseOverviewView; observedAt: string }>();
const quote = computed(() => props.overview.latestClose);
const schedule = computed(() => props.overview.nextJudgment);
const yuan = (fen: number) => (fen / 100).toFixed(2);
const differences = computed(() => {
  const close = quote.value?.closeFen;
  if (close === undefined) return [];
  return props.overview.priceLevelsFen.map(level => {
    const delta = close - level;
    const relation = delta === 0 ? "持平" : (delta > 0 ? "高 " : "低 ") + yuan(Math.abs(delta)) + " 元";
    return yuan(level) + " 元 " + relation;
  });
});
</script>

<template>
  <section class="close-overview" aria-label="收盘行情与判断安排">
    <dl class="runtime-facts">
      <div>
        <dt>最近正式收盘 · 未复权</dt>
        <dd v-if="quote">
          <strong>{{ yuan(quote.closeFen) }} 元</strong>
          <time :datetime="quote.tradeDate">{{ quote.tradeDate }}</time>
        </dd>
        <dd v-else>暂无已确认收盘价</dd>
      </div>
      <div v-if="quote">
        <dt>当日成交量</dt>
        <dd>{{ quote.volumeShares.toLocaleString('zh-CN') }} 股</dd>
      </div>
      <div>
        <dt>预计下次判断 · 北京时间</dt>
        <dd v-if="!schedule">暂无可确认的安排</dd>
        <dd v-else-if="!notLater(observedAt, schedule.attemptAt)">等待更新判断安排</dd>
        <dd v-else>
          <time :datetime="schedule.attemptAt">{{ displayTime(schedule.attemptAt).slice(0, 16) }}</time>
          <small>按 {{ schedule.closeAt.slice(11, 16) }} 正式收盘确认</small>
          <small v-if="schedule.retryTimes.length">如需重试 {{ schedule.retryTimes.map(t => t.slice(11, 16)).join('、') }}</small>
        </dd>
      </div>
    </dl>
    <p v-if="overview.lastSession && quote?.tradeDate !== overview.lastSession">
      {{ overview.lastSession }} 的正式收盘行情尚未取得
    </p>
    <p v-if="differences.length">收盘价相对计划价位的差额 · {{ differences.join('　/　') }}</p>
    <p class="close-note">历史行情仅供核对。提醒以计划启用后的正式判断结果为准。</p>
  </section>
</template>

<style scoped>
.close-overview { padding-block: var(--space-3); border-block: var(--border-technical); }
.runtime-facts { margin: 0; }
.runtime-facts dd { display: grid; gap: var(--space-1); font-variant-numeric: tabular-nums; }
.runtime-facts strong { font-size: 1.25rem; }
.close-overview p { margin: var(--space-2) 0 0; }
.close-note, .runtime-facts small { color: var(--color-text-muted); font-size: 0.875rem; }
</style>
