<script setup lang="ts">
import { computed, onScopeDispose, shallowRef, watch } from "vue";
import type {
  DailyInventoryResource, PlanVersionView, TradeReconciliationCommand,
  TradeReconciliationOption, TradeReconciliationReceipt,
} from "../../api/generated";
import { ApiClientError } from "../../api/transport";
import { normalizeShanghaiDateTime } from "../../api/shanghaiTime";
import type { TradeRequest } from "../../composables/useTradeConfirmation";
import { formatDisplayDateTime } from "../../formatters/dateTime";
import TradeReconciliationForm from "./TradeReconciliationForm.vue";
import InventoryReviewControl from "./InventoryReviewControl.vue";

const props = defineProps<{
  version: PlanVersionView; request: TradeRequest; busy: boolean; inventory: DailyInventoryResource | null;
}>();
const emit = defineEmits<{ refresh: [] }>();
const endpoint = "/api/v1/trade-reconciliations";
const reasons = new Map(Object.entries({
  INVENTORY_REVIEW_PENDING: "持仓正在核对，普通买卖提醒和确认已暂停。",
  RECONCILIATION_POLICY_REVIEW_REQUIRED: "该规则有额外交易约束，需核对计划授权。",
  RECONCILIATION_DEPENDENCY_CHANGED: "原凭证不完整或后续持仓、信号、风险状态已变化，无法安全重算。",
  RECONCILIATION_EXECUTION_UNVERIFIED: "无法核实原交易时段内的信号、价格或行情依据。",
  RECONCILIATION_STALE: "原信号或持仓版本已发生变化。",
}));
const expanded = shallowRef(false);
const loading = shallowRef(false);
const writing = shallowRef(false);
const entries = shallowRef<TradeReconciliationOption[]>([]);
const error = shallowRef("");
const notice = shallowRef("");
const versionKey = computed(() => JSON.stringify([props.version.id, props.version.contentHash,
  props.version.symbol, props.version.status]));
const stock = computed(() => {
  const snapshot = props.inventory?.snapshot;
  if (props.version.status !== "ACTIVE" || props.inventory?.status !== "CURRENT" ||
      props.inventory.symbol !== props.version.symbol || !snapshot?.known ||
      snapshot.symbol !== props.version.symbol || snapshot.totalQty == null) return null;
  return { total: snapshot.totalQty, revision: snapshot.revision };
});
const rows = computed(() => entries.value.map(entry => {
  const change = entry.side === "BUY" ? entry.quantity : -entry.quantity;
  const after = (stock.value?.total ?? 0) + (entry.action === "REGISTER" ? change : -change);
  const blocker = !stock.value || entry.inventoryRevision !== stock.value.revision ? "持仓版本已变化，请刷新当前状态。"
    : entry.blocker ? "需核对。" + (reasons.get(entry.blocker) ?? entry.blocker)
    : after < 0 || !Number.isSafeInteger(after) ? "无法核实冲正后的持仓，需核对。" : null;
  return { entry, after, blocker };
}));
type Attempt = { command: TradeReconciliationCommand; entry: TradeReconciliationOption; key: string; before: number; after: number };
const pending = shallowRef<Attempt | null>(null);
let generation = 0;
onScopeDispose(() => { generation++; pending.value = null; });
watch(versionKey, () => {
  generation++;
  pending.value = null; writing.value = false; notice.value = ""; error.value = "";
}, { flush: "sync" });
watch([versionKey, expanded, () => stock.value?.revision], () => {
  generation++;
  entries.value = []; loading.value = false;
  if (expanded.value && stock.value && !pending.value && !error.value) void load();
}, { flush: "sync" });

async function load() {
  if (!stock.value || !expanded.value || pending.value || loading.value) return;
  const current = ++generation;
  loading.value = true;
  error.value = ""; entries.value = [];
  try {
    const options = await props.request<TradeReconciliationOption[]>(endpoint + "/" + encodeURIComponent(props.version.id));
    if (current === generation) entries.value = options;
  } catch {
    if (current === generation) error.value = "无法读取可核对的原始记录，请重新读取后再操作。";
  } finally {
    if (current === generation) loading.value = false;
  }
}

function confirm(entry: TradeReconciliationOption, reason: string, fill: { actualPriceFen: number; executedAt: string } | null) {
  const row = rows.value.find(row => row.entry === entry);
  if (!row || row.blocker || !stock.value || !expanded.value || props.busy || pending.value || loading.value ||
      !reason.trim() || (entry.action === "REGISTER") !== !!fill) return;
  const command: TradeReconciliationCommand = {
    planVersionId: props.version.id, action: entry.action, causeId: entry.causeId,
    expectedCauseRevision: entry.causeRevision, expectedInventoryRevision: entry.inventoryRevision,
    quantity: entry.quantity, reason, ...(fill ?? { simulationId: entry.simulationId }),
  };
  pending.value = { command, entry, key: crypto.randomUUID(), before: stock.value.total, after: row.after };
  void send();
}

async function send() {
  const attempt = pending.value;
  if (!attempt || props.busy || writing.value || attempt.command.planVersionId !== props.version.id) return;
  const { command, entry, key, before, after } = attempt;
  writing.value = true; error.value = ""; notice.value = "";
  try {
    const result = await props.request<TradeReconciliationReceipt>(endpoint, command, key);
    if (pending.value !== attempt) return;
    if (result.action !== entry.action || result.side !== entry.side || result.quantity !== entry.quantity ||
        result.inventory.symbol !== props.version.symbol || result.inventory.totalQty !== after ||
        result.inventory.revision <= entry.inventoryRevision ||
        (command.simulationId && result.simulationId !== command.simulationId) ||
        result.executedAt.slice(0, 10) !== entry.executionDate ||
        result.priceFen !== (command.actualPriceFen ?? entry.priceFen) ||
        (command.executedAt && normalizeShanghaiDateTime(result.executedAt) !== normalizeShanghaiDateTime(command.executedAt))) {
      throw new Error("receipt mismatch");
    }
    pending.value = null; entries.value = [];
    notice.value = `${result.action === "REGISTER" ? "已补记" : "已整笔冲正"} ${result.quantity} 股，` +
      `总持仓 ${before} 股 → ${after} 股。成交时间 ${formatDisplayDateTime(result.executedAt)}，` +
      `登记时间 ${formatDisplayDateTime(result.recordedAt)}。原成交编号 ${result.simulationId}`;
    emit("refresh");
  } catch (cause) {
    if (pending.value !== attempt) return;
    if (cause instanceof ApiClientError && cause.status >= 400 && cause.status < 500) {
      pending.value = null; entries.value = [];
      const detail = reasons.get(cause.details[0]?.code ?? "") ?? "请核对成交时间、价格和持仓。";
      error.value = `信号 ${entry.causeId} 未写入。${detail}请重新读取原始记录。`;
      emit("refresh");
    } else {
      error.value = `无法确认信号 ${entry.causeId} 的处理结果，请使用原请求重试并核对回执。`;
    }
  } finally {
    if (!pending.value || pending.value === attempt) writing.value = false;
  }
}
</script>

<template>
  <details class="trade-reconciliation" @toggle="expanded = ($event.target as HTMLDetailsElement).open">
    <summary>核对持仓 · 暂停普通买卖提醒、漏记补录与整笔冲正</summary>
    <p>{{ version.symbol }} · 计划 v{{ version.version }}。仅处理有原始依据的普通信号，不拆分数量，不重开过期信号。</p>
    <p v-if="notice" role="status">{{ notice }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="loading || writing" role="status">{{ writing ? "正在核对并登记…" : "正在读取原始记录…" }}</p>
    <button v-else-if="pending" type="button" :disabled="busy" @click="send">
      使用原请求重试{{ pending.entry.action === "REGISTER" ? "补记" : "冲正" }} {{ pending.entry.quantity }} 股
    </button>
    <p v-else-if="!stock">当前计划或持仓依据不完整，需核对后再操作。</p>
    <template v-else>
      <button type="button" :disabled="busy" @click="load">重新读取原始记录</button>
      <p v-if="!entries.length && !error && !notice">没有可核实的补记或冲正记录。如与交易软件不一致，请核对原信号和历史成交。</p>
      <article v-for="{ entry, after, blocker } in rows" :key="entry.causeId" class="reconciliation-entry">
        <h3>{{ entry.action === "REGISTER" ? "补记" : "冲正" }} · {{ entry.executionDate }} ·
          {{ entry.side === "BUY" ? "买入" : "卖出" }} {{ entry.quantity }} 股</h3>
        <p>原规则 {{ entry.ruleId }} · 原信号 {{ entry.causeId }}</p>
        <p v-if="entry.simulationId && entry.priceFen != null">原成交编号 {{ entry.simulationId }} · 原价 {{ (entry.priceFen / 100).toFixed(2) }} 元</p>
        <p v-if="blocker" role="status">{{ blocker }}</p>
        <TradeReconciliationForm v-else :entry="entry" :before="stock.total" :after="after" :busy="busy"
          @confirm="(reason, fill) => confirm(entry, reason, fill)" />
      </article>
    </template>
    <InventoryReviewControl v-if="stock" :key="versionKey" :expanded="expanded" :version-id="version.id"
      :inventory-revision="stock.revision" :busy="busy || writing || !!pending" :request="request" @refresh="emit('refresh')" />
  </details>
</template>

<style scoped>
.trade-reconciliation { border: var(--border-technical); padding: var(--space-3); overflow-wrap: anywhere; }
.trade-reconciliation summary { cursor: pointer; }
.trade-reconciliation button { min-height: 2.75rem; }
.reconciliation-entry { margin-top: var(--space-3); border-top: var(--border-technical); }
</style>
