<script setup lang="ts">
import { computed } from "vue";
import type { PlanVersionSummary } from "../../api/generated";
import { formatDisplayDateTime } from "../../formatters/dateTime";

const props = defineProps<{
  versions: readonly PlanVersionSummary[];
  currentId: string | null;
  busy: boolean;
  loadError: boolean;
}>();
const emit = defineEmits<{ open: [id: string] }>();
const hasDraft = computed(() => props.versions.some(version => version.status === "DRAFT"));

function effectiveDate(activation: PlanVersionSummary["activation"]): string {
  switch (activation?.mode) {
    case "FROM_TRADING_DAY": return `自 ${activation.trading_day} 起持续有效`;
    case "TRADING_DAY": return `仅 ${activation.trading_day} 当日有效`;
    case "DATE_RANGE": return `${activation.start_date} 至 ${activation.end_date}`;
    case "MANUAL": return "人工启用或停用";
    default: return "未提供";
  }
}

const rows = computed(() => {
  // The API validates +08:00 timestamps. Preserve their wall time on any client.
  const groups = new Map<string, string[]>();
  const entries = props.versions.map(version => {
    const created = formatDisplayDateTime(version.createdAt);
    const key = `${version.symbol}/${version.version}/${created}`;
    const ids = groups.get(key) ?? [];
    ids.push(version.id);
    groups.set(key, ids);
    return { version, created, period: effectiveDate(version.activation), ids };
  });
  return entries.map(({ version, created, period, ids }) => {
    // Most timestamps distinguish repeated v1 drafts. Only label same-second ties.
    const suffix = version.id.slice(-8);
    const collision = ids.some(id => id !== version.id && id.endsWith(suffix));
    const label = ids.length === 1 ? null : collision ? version.id : suffix;
    return { version, created, period, label };
  });
});
</script>

<template>
  <nav aria-label="计划版本" class="plan-versions">
    <template v-if="rows.length">
      <p class="versions-note">创建时间按上海时间显示。生效日期取自计划设定。<span v-if="hasDraft">草稿尚未启用。</span></p>
      <div class="versions-grid">
        <button v-for="{ version, created, period, label } in rows" :key="version.id"
          type="button" class="version" :disabled="busy"
          :aria-current="currentId === version.id ? 'page' : undefined" @click="emit('open', version.id)">
          <span>v{{ version.version }} · {{ version.symbol }} · {{ version.status }} · {{ version.canActivate ? '来源已审核' : '待审核或不兼容' }}</span>
          <span class="version-meta">
            <span class="version-label">创建时间</span>
            <span><time :datetime="version.createdAt">{{ created }}</time><span v-if="label"> · #{{ label }}</span></span>
            <span class="version-label">生效日期</span>
            <span>{{ period }}</span>
          </span>
        </button>
      </div>
    </template>
    <p v-else-if="!busy && !loadError" class="versions-note">暂无已保存的计划版本</p>
  </nav>
</template>

<style scoped>
.plan-versions, .versions-grid { display: grid; gap: var(--space-2); min-width: 0; }
.versions-grid { grid-template-columns: repeat(auto-fill, minmax(min(100%, 22rem), 1fr)); }
.versions-note { margin: 0; font-size: .875rem; color: var(--color-text-muted); }
.version {
  display: grid;
  align-content: start;
  gap: var(--space-1);
  min-width: 0;
  padding: var(--space-3);
  text-align: start;
  overflow-wrap: anywhere;
}
.version[aria-current="page"] { border-color: var(--color-signal-watch-amber); }
.version-meta {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 0 var(--space-3);
  font-size: .875rem;
  font-variant-numeric: tabular-nums;
}
.version-label { color: var(--color-text-muted); }
</style>
