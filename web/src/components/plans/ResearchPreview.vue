<script setup lang="ts">
import type { ResearchReportPreview } from "../../api/generated";
const props = defineProps<{ preview: ResearchReportPreview; canSubmit: boolean; busy: boolean }>();
const confirmed = defineModel<boolean>("confirmed", { required: true });
const emit = defineEmits<{ submit: [] }>();
</script>

<template>
  <section aria-label="出站内容核对" class="outbound">
    <h3>核对发送内容 · {{ props.preview.symbol }}</h3>
    <p>预览使用本地快照。确认后才会将下方请求发送给所选模型，可能产生模型费用。</p>
    <p class="excluded">已省略 · {{ preview.omissions.join("、") || "无" }}</p>
    <pre tabindex="0" role="region" aria-label="完整模型请求" data-testid="request-body">{{ JSON.stringify(preview.requestBody, null, 2) }}</pre>
    <div class="actions">
      <label>
        <input v-model="confirmed" type="checkbox" :disabled="busy" />
        已核对模型和内容，同意发送本次请求
      </label>
      <button type="button" :disabled="!canSubmit || busy" @click="emit('submit')">确认生成报告</button>
    </div>
  </section>
</template>

<style scoped>
.outbound { display: grid; min-width: 0; grid-template-columns: minmax(0, 1fr); gap: var(--space-2); }
.outbound h3, .outbound p, .outbound pre { margin: 0; }
.outbound p { color: var(--color-text-muted); font-size: .875rem; }
.outbound .excluded { color: var(--color-signal-watch-amber); }
.outbound pre { background: var(--color-surface-ink); white-space: pre-wrap; max-height: 22rem; overflow: auto;
  padding: var(--space-3); border: var(--border-technical); border-radius: var(--radius-control); font: .8125rem/1.6 var(--font-numeric); }
.actions { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-3); justify-content: space-between; }
.actions button:enabled { background: var(--color-signal-watch-amber); color: var(--color-surface-ink); font-weight: 600; }
</style>
