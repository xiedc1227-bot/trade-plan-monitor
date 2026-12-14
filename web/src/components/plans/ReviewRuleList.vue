<script setup lang="ts">
import { computed } from "vue";
import type { ReviewRule } from "./reviewRules";

const props = defineProps<{ rules: readonly ReviewRule[] }>();
const planValidity = computed(() => props.rules[0]?.planValidity);
</script>

<template>
  <div class="review-rules">
    <h3>监控条件与触发时机</h3>
    <p v-if="planValidity"><strong>计划有效期</strong>　{{ planValidity }}</p>
    <p>按各规则的确认周期判断。例如 10:02 触价，10:05 已离开区间，按 5 分钟收盘判断就可能不提醒。分钟高低价跨过区间，无法证明区间内有逐笔成交。</p>
    <article v-for="rule in rules" :key="rule.path" class="review-rule">
      <h4>{{ rule.side }} · {{ rule.shares }}</h4>
      <p>{{ rule.condition }}</p>
      <dl class="review-timing">
        <dt>确认方式</dt><dd>{{ rule.confirmation }}</dd>
        <dt>执行窗口</dt><dd>{{ rule.window }}</dd>
      </dl>
      <p class="review-source">原文</p>
      <blockquote v-if="rule.sources.length" class="review-excerpt">{{ rule.sources.join("\n") }}</blockquote>
      <p v-else>未找到可准确定位的原句，请核对字段来源和人工补充。</p>
    </article>
  </div>
</template>

<style scoped>
.review-rules, .review-rule { display: grid; gap: var(--space-2); }
.review-rule { background: var(--color-surface-ink); padding: var(--space-3); border: var(--border-technical); }
.review-rules :is(h3, h4, p, dl, dd, blockquote) { margin: 0; }
.review-timing { display: grid; grid-template-columns: auto 1fr; gap: var(--space-1) var(--space-3); }
.review-timing dt, .review-source { color: var(--color-text-muted); }
.review-excerpt { border-inline-start: 0.1875rem solid var(--color-border-quiet); padding-inline-start: var(--space-3); white-space: pre-wrap; }
</style>
