<script setup lang="ts">
import { shallowRef, useId } from "vue";
import type { NotificationTargetCreate, NotificationTargetPage, NotificationTargetView } from "../../api/generated";
import { sameDestination } from "../../api/notificationTargets";
import { useNotificationRequest } from "../../composables/useNotificationRequest";
import TargetEditor from "./TargetEditor.vue";
import TargetList from "./TargetList.vue";
import { outcome } from "./outcomes";

const id = useId();
const { api, busy, error, message, reset, run } = useNotificationRequest();
const expanded = shallowRef(false);
const page = shallowRef<NotificationTargetPage | null>(null);
const editor = shallowRef<NotificationTargetView | null>();
const testing = shallowRef<NotificationTargetView | null>(null);

function clearActions() {
  testing.value = null;
  editor.value = undefined;
  message.value = "";
}
async function refresh(receipt = "") {
  if (busy.value) return;
  clearActions();
  page.value = null;
  page.value = await run(api.targets, "无法读取外发目标，请稍后刷新。") ?? null;
  if (expanded.value) message.value = receipt;
}
function toggle() {
  expanded.value = !expanded.value;
  if (expanded.value) void refresh();
  else {
    reset();
    clearActions();
    page.value = null;
  }
}
function edit(row: NotificationTargetView | null) {
  clearActions();
  editor.value = row;
}
async function save(command: NotificationTargetCreate, original: NotificationTargetView | null) {
  if (busy.value || error.value) return;
  const saved = await run(signal => api.save(command, original, signal), "保存结果尚未确认，请先刷新目标。");
  if (saved) await refresh("已保存 " + saved.alias + "，" + (saved.enabled ? "目标已启用。" : "目标已停用。"));
}
function disable(t: NotificationTargetView) {
  testing.value = null;
  const { alias, channel, destinationId, destinationRevision, categories, symbols } = t;
  void save({ alias, channel, destinationId, destinationRevision, categories, symbols, enabled: false }, t);
}
async function confirmTest(t: NotificationTargetView) {
  if (t !== testing.value || !page.value?.externalEnabled || !t.enabled || !t.available
    || !page.value.destinations.some(d => sameDestination(d, t)) || busy.value || error.value) return;
  testing.value = null;
  const receipt = await run(signal => api.test(t, signal), "测试结果尚未确认。请先核对收件端，避免重复发送。");
  if (receipt) {
    message.value = t.alias + " 测试" + outcome(receipt);
    if (receipt.status === "SENT") message.value += "。收件端送达状态未验证，请到对应渠道核对。";
    if (receipt.status === "UNKNOWN") message.value += "。请先核对收件端，避免重复发送。";
  }
}
</script>

<template>
  <section class="notification-settings" :aria-labelledby="id + '-title'">
    <header>
      <div>
        <h2 :id="id + '-title'">多渠道消息通知</h2>
        <p class="muted">按标的订阅买卖、风险和提醒。站内与桌面提醒独立运行。</p>
      </div>
      <button type="button" :aria-expanded="expanded" :aria-controls="id" :disabled="busy" @click="toggle">
        {{ expanded ? "收起外发设置" : "管理外发目标" }}
      </button>
    </header>
    <div v-show="expanded" :id="id" class="body">
      <p v-if="busy" role="status">正在处理外发设置…</p>
      <p v-if="message" role="status">{{ message }}</p>
      <p v-if="error" role="alert">{{ error }}</p>
      <div class="actions">
        <button v-if="page && editor === undefined" type="button" :disabled="busy || !!error || !page.destinations.length"
          @click="edit(null)">新增目标</button>
        <button v-if="editor === undefined || error" type="button" :disabled="busy" @click="refresh()">刷新目标</button>
      </div>
      <template v-if="page">
        <p v-if="!page.externalEnabled" class="notice">外发已关闭。可管理订阅，当前不会发送提醒或测试消息。</p>
        <p v-if="!page.destinations.length" class="muted">暂无可用别名，请在本机配置收件目标和凭据后刷新。</p>
        <TargetEditor v-if="editor !== undefined" :original="editor" :destinations="page.destinations"
          :busy="busy || !!error" @save="save($event, editor ?? null)" @cancel="clearActions" />
        <TargetList v-else :page="page" :busy="busy || !!error" :testing="testing" @edit="edit" @disable="disable"
          @prepare-test="testing = $event; message = ''" @confirm-test="confirmTest" />
      </template>
    </div>
  </section>
</template>

<style scoped>
.notification-settings, .body { display: grid; min-width: 0; gap: var(--space-4); overflow-wrap: anywhere; }
.notification-settings {
  padding: clamp(1rem, 3vw, 1.5rem);
  border-radius: var(--radius-panel);
  border: var(--border-technical);
  background: var(--color-surface-graphite);
}
.notification-settings header, .notification-settings :deep(.actions) {
  display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-3);
}
.notification-settings header { justify-content: space-between; }
.notification-settings :deep(:is(h2,h3,p)) { margin: 0; line-height: 1.6; }
.notification-settings :deep(.muted) { color: var(--color-text-muted); }
.notification-settings :deep(button) { min-height: 2.75rem; padding: var(--space-2) var(--space-3); }
.notification-settings :deep(button.primary:not(:disabled)) {
  background: var(--color-signal-info-cyan); color: var(--color-surface-ink);
}
.notification-settings :deep(button:disabled) { color: var(--color-text-muted); cursor: not-allowed; }
.notification-settings :deep([role="alert"]), .notice { color: var(--color-signal-watch-amber); }
</style>
