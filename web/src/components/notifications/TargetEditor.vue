<script setup lang="ts">
import { computed, shallowRef } from "vue";
import type { NotificationDestinationView, NotificationTargetCreate, NotificationTargetView } from "../../api/generated";
import { categoryLabels, channelLabels, sameDestination, symbolPattern } from "../../api/notificationTargets";

const props = defineProps<{
  destinations: NotificationDestinationView[];
  original: NotificationTargetView | null;
  busy: boolean;
}>();
const emit = defineEmits<{ save: [command: NotificationTargetCreate]; cancel: [] }>();
const current = props.original;
const alias = shallowRef(current && props.destinations.some(d => sameDestination(d, current)) ? current.alias : "");
const enabled = shallowRef(current?.enabled ?? false);
const categories = shallowRef<NotificationTargetCreate["categories"]>(current?.categories.slice() ?? []);
const symbolsText = shallowRef(current?.symbols.join("，") ?? "");
const chosen = computed(() => props.destinations.find(d => d.alias === alias.value));
const symbols = computed(() => [...new Set(symbolsText.value.toUpperCase().split(/[\s,，]+/).filter(Boolean))]);
const validSymbols = computed(() => symbols.value.length <= 500 && symbols.value.every(s => symbolPattern.test(s)));
const canSave = computed(() => chosen.value && validSymbols.value && categories.value.length > 0 && !props.busy);

function save() {
  if (!canSave.value || !chosen.value) return;
  emit("save", { ...chosen.value, enabled: enabled.value, categories: categories.value, symbols: symbols.value });
}
</script>

<template>
  <form class="editor" @submit.prevent="save">
    <h3>{{ current ? "编辑目标 · " + current.alias : "新增目标" }}</h3>
    <label class="field">本机收件别名
      <select v-model="alias" required :disabled="busy">
        <option value="" disabled>请选择已配置的别名</option>
        <option v-for="d in destinations" :key="d.alias" :value="d.alias">{{ d.alias }} · {{ channelLabels[d.channel] }}</option>
      </select>
    </label>
    <fieldset :disabled="busy">
      <legend>订阅类型（至少一项）</legend>
      <label v-for="(label, key) in categoryLabels" :key="key">
        <input v-model="categories" type="checkbox" :value="key" /> {{ label }}
      </label>
    </fieldset>
    <label class="field">股票代码（留空订阅全部标的）
      <input v-model="symbolsText" :disabled="busy" :aria-invalid="!validSymbols"
        placeholder="例如 600000.SH，000001.SZ" autocomplete="off" />
    </label>
    <p v-if="symbols.length > 500" role="alert">每个目标最多订阅 500 个标的。</p>
    <p v-else-if="!validSymbols" role="alert">请输入六位代码和 .SH、.SZ 或 .BJ 后缀，多个标的用逗号或空格分隔。</p>
    <label><input v-model="enabled" type="checkbox" :disabled="busy" /> 启用此目标</label>
    <p class="muted">新增、改订阅、换收件人或重新启用后，只接收之后的新提醒。保存不会发送测试消息。</p>
    <div class="actions">
      <button class="primary" type="submit" :disabled="!canSave">保存目标</button>
      <button type="button" :disabled="busy" @click="emit('cancel')">取消编辑</button>
    </div>
  </form>
</template>

<style scoped>
.editor, .field { display: grid; min-width: 0; gap: var(--space-3); }
.editor { padding: var(--space-4); border: var(--border-technical); border-radius: var(--radius-panel); }
.field { gap: var(--space-2); }
.field input, .field select { box-sizing: border-box; min-width: 0; min-height: 2.75rem; width: 100%; }
fieldset { min-width: 0; margin: 0; padding: var(--space-2); border: var(--border-technical); }
fieldset label { display: inline-flex; align-items: center; min-height: 2.75rem; margin-inline-end: var(--space-4); gap: var(--space-1); }
</style>
