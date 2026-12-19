<script setup lang="ts">
import type { NotificationTargetPage, NotificationTargetView } from "../../api/generated";
import { categoryLabels, channelLabels, sameDestination } from "../../api/notificationTargets";

const props = defineProps<{ page: NotificationTargetPage; busy: boolean; testing: NotificationTargetView | null }>();
const emit = defineEmits<{
  edit: [target: NotificationTargetView];
  disable: [target: NotificationTargetView];
  prepareTest: [target: NotificationTargetView | null];
  confirmTest: [target: NotificationTargetView];
}>();

function available(row: NotificationTargetView) {
  return row.available && props.page.destinations.some(d => sameDestination(row, d));
}
function canTest(row: NotificationTargetView) {
  return props.page.externalEnabled && row.enabled && available(row) && !props.busy;
}
function categoryLabel(key: string) {
  return categoryLabels[key as keyof typeof categoryLabels];
}
</script>

<template>
  <p v-if="!page.items.length" class="muted">尚未保存外发目标。</p>
  <ul v-else class="targets" aria-label="已保存的外发目标">
    <li v-for="t in page.items" :key="t.targetId">
      <div class="summary">
        <h3>{{ t.alias }}</h3>
        <span>{{ channelLabels[t.channel] }}</span>
        <span class="state" :data-enabled="t.enabled && available(t)">{{ t.enabled ? "已启用" : "已停用" }}</span>
      </div>
      <p v-if="!available(t)" class="muted">本机收件配置不可用或已变更，请核对后重新选择别名。</p>
      <p>{{ t.categories.map(categoryLabel).join("、") }} · {{ t.symbols.join("、") || "全部标的" }}</p>
      <p class="muted">目标版本 {{ t.revision }} · 收件配置版本 {{ t.destinationRevision }}</p>
      <div v-if="testing?.targetId === t.targetId" class="confirm">
        <strong>仅向 {{ t.alias }}（{{ channelLabels[t.channel] }}）发送 1 条合成测试消息？</strong>
        <p>测试不创建交易提醒。请核对别名和收件配置版本。</p>
        <p class="muted">外部通知测试 · 合成消息<br />模拟交易 · 仅提醒，不会自动下单</p>
        <div class="actions">
          <button class="primary" type="button" :disabled="!canTest(t)" @click="emit('confirmTest', t)">确认发送一次</button>
          <button type="button" :disabled="busy" @click="emit('prepareTest', null)">取消测试</button>
        </div>
      </div>
      <div v-else class="actions">
        <button type="button" :disabled="busy" @click="emit('edit', t)">编辑</button>
        <button v-if="t.enabled" type="button" :disabled="busy" @click="emit('disable', t)">停用</button>
        <button type="button" :disabled="!canTest(t)" @click="emit('prepareTest', t)">发送测试</button>
      </div>
    </li>
  </ul>
</template>

<style scoped>
.targets { display: grid; gap: var(--space-4); padding: 0; margin: 0; list-style: none; }
.targets li { display: grid; min-width: 0; gap: var(--space-2); border-top: var(--border-technical); padding-top: var(--space-4); }
.summary { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-3); }
.state { color: var(--color-text-muted); }
.state[data-enabled="true"] { color: var(--color-signal-info-cyan); }
.confirm { display: grid; gap: var(--space-2); padding-inline-start: var(--space-3); border-inline-start: .25rem solid var(--color-signal-watch-amber); }
@media (min-width: 60rem) {
  .targets li { grid-template-columns: minmax(0, 1fr) minmax(18rem, 42%); align-items: center; }
  .targets li > p, .summary { grid-column: 1; }
  .targets li > .actions, .confirm { grid-column: 2; grid-row: 1 / span 3; justify-self: end; }
}
</style>
