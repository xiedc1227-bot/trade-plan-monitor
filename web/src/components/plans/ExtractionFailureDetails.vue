<script setup lang="ts">
import { computed, shallowRef, watch } from "vue";
import type { ValidationIssue } from "../../api/generated";

const props = defineProps<{ source: string; issues: readonly ValidationIssue[] }>();
const excerpts = shallowRef(new Map<string, string>());
const quantityCode = "AI_POSITION_QTY_MISMATCH";
const quantityFields = new Map(Object.entries({
  "position.max_qty": "持仓上限", "position.current_qty": "当前持仓",
  "position.core_qty": "核心仓", "position.tactical_qty": "机动仓",
}));

// Only show server-formatted comparisons for the matching field, never raw model output.
function quantityMessage(issue: ValidationIssue) {
  const match = /^(持仓上限|当前持仓|核心仓|机动仓)不一致。原文 (0|[1-9]\d{0,15}) 股，AI 提取 (0|[1-9]\d{0,15}) 股。$/.exec(issue.message);
  if (!match || match[1] !== quantityFields.get(issue.path)
    || !Number.isSafeInteger(Number(match[2])) || !Number.isSafeInteger(Number(match[3]))) {
    return "持仓股数不一致，请核对原文。";
  }
  return issue.message;
}

const quantities = computed(() => [...new Set(props.issues
  .filter(issue => issue.code === quantityCode).map(quantityMessage))]);
const otherIssues = computed(() => props.issues.filter(issue => issue.code !== quantityCode));

const reasons = new Map(Object.entries({
  AI_TRADE_TOUCH_UNAVAILABLE: "原文要求逐笔触达提醒。当前缺少可验证的逐笔成交数据，无法用日线或 5 分钟收盘代替。请保留这项要求，或确认接受收盘判断后修改原文。",
  AI_FIELD_EVIDENCE_INVALID: "字段与原文依据不匹配。请核对买卖方向、股数、价格和确认周期，补齐缺失条件后重新提取。",
  AI_FULL_EXIT_TARGET_MISMATCH: "原文要求卖出全部持仓，模型返回了保留股数。清仓后核心仓和机动仓都应为 0 股。系统已阻止本次提取，未生成草稿。",
  AI_INPUT_TOO_LARGE: "原文超过提取上限，请精简背景材料并保留完整的交易条件。",
  AI_OUTPUT_TRUNCATED: "模型未返回完整结果，请精简原文或检查输出上限。",
  AI_OUTPUT_INVALID: "模型返回的计划格式不完整或不符合要求，请检查原文后重新提取。",
}));

// Failed requests do not echo the source. Recheck the server's clause ID before quoting user text.
watch(() => [props.source, props.issues] as const, async ([source, issues], _, onCleanup) => {
  let cancelled = false;
  onCleanup(() => { cancelled = true; });
  excerpts.value = new Map();
  const points = Array.from(source);
  const verified = new Map<string, string>();
  for (const issue of issues) {
    if (issue.code !== "AI_TRADE_TOUCH_UNAVAILABLE") continue;
    const match = /^source\.clause-([0-9a-f]{16})\[(\d+)-(\d+)\]$/.exec(issue.path);
    if (!match) continue;
    const start = Number(match[2]), end = Number(match[3]);
    if (end <= start || end > points.length || end - start > 512) continue;
    const excerpt = points.slice(start, end).join("");
    const bytes = new TextEncoder().encode(`plan-source-clause-v1\0${start}\0${end}\0${excerpt}`);
    try {
      const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
      if (cancelled) return;
      if (Array.from(hash.slice(0, 8), byte => byte.toString(16).padStart(2, "0")).join("") === match[1])
        verified.set(issue.path, excerpt);
    } catch { return; }
  }
  if (!cancelled) excerpts.value = verified;
}, { immediate: true, flush: "sync" });
</script>

<template>
  <template v-if="quantities.length">
    <p>本次提取已拦截，未生成草稿，未变更持仓。</p>
    <ul class="extraction-failures">
      <li v-for="message in quantities" :key="message">{{ message }}</li>
    </ul>
    <code>{{ quantityCode }}</code>
  </template>
  <p v-else>提取结果未通过校验，未保存为可执行规则。</p>
  <ul v-if="otherIssues.length" class="extraction-failures">
    <li v-for="(issue, index) in otherIssues" :key="index">
      <blockquote v-if="excerpts.has(issue.path)">{{ excerpts.get(issue.path) }}</blockquote>
      <p>{{ reasons.get(issue.code) ?? issue.message }}</p>
      <code>{{ issue.code }} · {{ issue.path }}</code>
    </li>
  </ul>
</template>

<style scoped>
.extraction-failures { padding-inline-start: 1.25rem; overflow-wrap: anywhere; }
.extraction-failures blockquote { margin: 0; white-space: pre-wrap; }
</style>
