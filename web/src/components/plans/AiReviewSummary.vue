<script setup lang="ts">
import { useId } from "vue";
import type { AiReviewSummaryData } from "./aiReviewSummary";
import ReviewRuleList from "./ReviewRuleList.vue";

defineProps<{ summary: AiReviewSummaryData | null; canApprove: boolean; readError: string | null; busy: boolean }>();
const emit = defineEmits<{ approve: []; retry: [] }>();
const title = useId();

function displayValue(value: unknown): string {
  return typeof value === "string" ? value : JSON.stringify(value) ?? "";
}
</script>

<template>
  <section class="ai-review-summary" :aria-labelledby="title" :aria-busy="summary === null && !readError">
    <h2 :id="title">AI 审核摘要</h2>
    <template v-if="summary">
      <ReviewRuleList v-if="summary.rules.length" :rules="summary.rules" />
      <div>
        <h3>AI 判为不需监控</h3>
        <ul v-if="summary.notMonitored.length">
          <li v-for="(item, index) in summary.notMonitored" :key="index">{{ item.excerpt }} <span>{{ item.reason }}</span></li>
        </ul>
        <p v-else>无</p>
      </div>
      <div>
        <h3>AI 补充的参数</h3>
        <dl v-if="summary.aiSupplements.length">
          <div v-for="item in summary.aiSupplements" :key="item.path">
            <dt><code>{{ item.path }}</code></dt>
            <dd>{{ displayValue(item.value) }} <span>{{ item.reason }}</span></dd>
          </div>
        </dl>
        <p v-else>无</p>
      </div>
      <div>
        <h3>剩余阻断</h3>
        <template v-if="summary.blockers.length">
          <p role="status">仍有 {{ summary.blockers.length }} 处需处理</p>
          <ul>
            <li v-for="(item, index) in summary.blockers" :key="index">
              {{ item.excerpt }} · {{ item.reason }} <code>{{ item.code }}</code>
            </li>
          </ul>
        </template>
        <p v-else>无</p>
      </div>
    </template>
    <template v-else-if="readError">
      <p role="alert">{{ readError }}</p>
      <button type="button" :disabled="busy" @click="emit('retry')">重新读取审核摘要</button>
    </template>
    <p v-else role="status">正在读取完整审核摘要…</p>
    <button type="button" :disabled="busy || !canApprove || !summary || summary.blockers.length > 0"
      @click="emit('approve')">批准并启用</button>
  </section>
</template>

<style scoped>
.ai-review-summary { border: var(--border-technical); border-radius: var(--radius-panel); padding: var(--space-4); overflow-wrap: anywhere; }
.ai-review-summary h2, .ai-review-summary h3, .ai-review-summary p, .ai-review-summary dl { margin: 0; }
.ai-review-summary ul { margin: 0; padding-inline-start: 1.5em; }
.ai-review-summary dd { margin-inline-start: 0; }
.ai-review-summary span { color: var(--color-text-muted); }
.ai-review-summary button { min-block-size: 2.75rem; justify-self: start; }
</style>
