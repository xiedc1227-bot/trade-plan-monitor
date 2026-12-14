<script setup lang="ts">
import { inject } from "vue";
import { desktopAlertsKey } from "../../composables/useDesktopAlerts";

const desktop = inject(desktopAlertsKey, null);
interface Props {
  busy: boolean;
  liveUpdateCount: number;
}

defineProps<Props>();
</script>

<template>
  <aside class="alert-rail" aria-labelledby="alert-live-title">
    <h2 id="alert-live-title">实时提醒同步</h2>
    <p class="alert-rail__status" aria-live="polite" aria-atomic="true">
      <template v-if="busy">正在同步权威提醒分页…</template>
      <template v-else-if="liveUpdateCount > 0">
        已同步 {{ liveUpdateCount }} 条实时提醒更新
      </template>
      <template v-else>尚无新的实时提醒更新</template>
    </p>
    <p class="alert-rail__boundary">实时事件仅触发权威提醒刷新，不作为提醒正文。</p>
    <section v-if="desktop" class="alert-rail__desktop" aria-label="桌面通知">
      <button type="button" data-desktop-alerts :aria-pressed="desktop.enabled.value"
        :disabled="desktop.requesting.value" @click="desktop.toggle">
        {{ desktop.enabled.value ? '关闭桌面通知' : '开启桌面通知' }}
      </button>
      <small>只提示开启后的新提醒。请保持本标签页打开，重新加载后需再次开启。</small>
      <small v-if="desktop.notice.value" role="status">{{ desktop.notice.value }}</small>
    </section>
  </aside>
</template>

<style scoped>
.alert-rail {
  padding: var(--space-4);
  background: var(--color-surface-graphite);
  border: var(--border-technical);
  border-radius: var(--radius-panel);
}

.alert-rail h2 {
  margin-block-start: 0;
}

.alert-rail__status {
  color: var(--color-signal-info-cyan);
  font-weight: 700;
}

.alert-rail__boundary {
  margin-block-end: 0;
  color: var(--color-text-muted);
}
.alert-rail__desktop {
  display: grid;
  gap: var(--space-2);
  margin-block-start: var(--space-4);
}
</style>
