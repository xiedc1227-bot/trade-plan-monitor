<script setup lang="ts">
import { computed, onScopeDispose, shallowRef, watch } from "vue";
import type { InventoryReviewCommand, InventoryReviewView } from "../../api/generated";
import { ApiClientError } from "../../api/transport";
import type { TradeRequest } from "../../composables/useTradeConfirmation";

const props = defineProps<{
  expanded: boolean; versionId: string; inventoryRevision: number; busy: boolean; request: TradeRequest;
}>();
const emit = defineEmits<{ refresh: [] }>();
const endpoint = "/api/v1/inventory-reviews";
const current = shallowRef<InventoryReviewView | null>(null);
const reason = shallowRef("");
const reconciled = shallowRef(false);
const failure = shallowRef("");
const processing = shallowRef(false);
const pending = shallowRef<{ command: InventoryReviewCommand; key: string } | null>(null);
const canSubmit = computed(() => current.value && current.value.inventoryRevision === props.inventoryRevision &&
  !props.busy && !processing.value && !pending.value && !!reason.value.trim() && reason.value.length <= 300 &&
  (!current.value.paused || reconciled.value));
let generation = 0;
onScopeDispose(() => { generation++; pending.value = null; });
watch(() => [props.expanded, props.inventoryRevision] as const, () => {
  if (pending.value) return;
  generation++;
  processing.value = false; current.value = null;
  if (props.expanded) void load();
}, { immediate: true, flush: "sync" });

function display(state: InventoryReviewView) {
  reason.value = ""; reconciled.value = false;
  if (state.inventoryRevision !== props.inventoryRevision) {
    current.value = null; failure.value = "持仓已变化，请刷新计划的当前状态后重新核对。";
    return;
  }
  current.value = state;
}
async function load() {
  if (processing.value || pending.value) return;
  const sequence = ++generation;
  processing.value = true; failure.value = "";
  try {
    const state = await props.request<InventoryReviewView>(endpoint + "/" + encodeURIComponent(props.versionId));
    if (generation === sequence) display(state);
  } catch {
    if (generation === sequence) failure.value = "暂时无法核实暂停状态，请重新读取。";
  } finally {
    if (generation === sequence) processing.value = false;
  }
}
async function submit() {
  if (props.busy || processing.value || !props.expanded) return;
  if (!pending.value) {
    if (!canSubmit.value || !current.value) return;
    pending.value = { key: crypto.randomUUID(), command: {
      planVersionId: props.versionId, expectedRevision: current.value.revision,
      expectedInventoryRevision: current.value.inventoryRevision, paused: !current.value.paused, reason: reason.value.trim(),
    } };
  }
  const attempt = pending.value;
  processing.value = true; failure.value = "";
  try {
    const { command } = attempt;
    const result = await props.request<InventoryReviewView>(endpoint, command, attempt.key);
    if (pending.value !== attempt) return;
    if (result.paused !== command.paused || result.revision !== command.expectedRevision + 1 ||
        result.inventoryRevision !== command.expectedInventoryRevision || result.reason !== command.reason) {
      throw new Error("receipt mismatch");
    }
    pending.value = null;
    display(result);
    emit("refresh");
  } catch (cause) {
    if (pending.value !== attempt) return;
    if (cause instanceof ApiClientError && cause.status >= 400 && cause.status < 500) {
      pending.value = null; current.value = null;
      failure.value = "计划、持仓或核对状态可能已变化，请刷新后再核对。";
      emit("refresh");
    } else {
      failure.value = "尚未取得有效回执，请使用原请求重试，避免重复操作。";
    }
  } finally {
    processing.value = false;
  }
}
</script>

<template>
  <section class="inventory-review" aria-label="核对期间暂停普通买卖">
    <h3>持仓与交易软件不一致时</h3>
    <p>可暂停本证券的普通买卖提醒和成交确认。风险与观察提醒保留，暂停和恢复都不会改变持仓。</p>
    <p v-if="failure" role="alert">{{ failure }}</p>
    <p v-if="processing" role="status">正在核实暂停状态…</p>
    <button v-else-if="pending" type="button" :disabled="busy" @click="submit">使用原请求重试{{ pending.command.paused ? "暂停" : "恢复" }}</button>
    <template v-else-if="current">
      <p role="status">{{ current.paused ? "普通买卖提醒与确认已暂停" : "普通买卖提醒与确认未因持仓核对暂停" }}</p>
      <p v-if="current.reason">上次操作原因：{{ current.reason }}</p>
      <label>{{ current.paused ? "核对完成及恢复原因" : "暂停原因" }}
        <textarea v-model="reason" rows="2" required maxlength="300" :disabled="busy"></textarea>
      </label>
      <label v-if="current.paused"><input v-model="reconciled" type="checkbox" :disabled="busy" />
        我已与交易软件核对，确认当前持仓一致。
      </label>
      <button type="button" :disabled="!canSubmit" @click="submit">{{ current.paused ? "恢复" : "暂停" }}普通买卖提醒与确认</button>
    </template>
    <button v-else type="button" :disabled="busy" @click="load">重新读取暂停状态</button>
  </section>
</template>

<style scoped>
.inventory-review { display: grid; gap: var(--space-2); margin-top: var(--space-4); border-top: var(--border-technical); }
.inventory-review p { margin: 0; }
.inventory-review textarea { display: block; width: 100%; max-width: 36rem; box-sizing: border-box; }
.inventory-review button { justify-self: start; min-height: 2.75rem; }
</style>
