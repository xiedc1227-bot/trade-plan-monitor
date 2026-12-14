<script setup lang="ts">
import { computed, shallowRef } from "vue";
import type { TradeReconciliationOption } from "../../api/generated";
import { isShanghaiDateTime } from "../../api/shanghaiTime";
import { parseTradePrice } from "../../composables/useTradeConfirmation";

const props = defineProps<{ entry: TradeReconciliationOption; before: number; after: number; busy: boolean }>();
const emit = defineEmits<{ confirm: [reason: string, fill: { actualPriceFen: number; executedAt: string } | null] }>();
const reason = shallowRef("");
const paid = shallowRef("");
const at = shallowRef("");
const verified = shallowRef(false);
const reverse = computed(() => props.entry.action === "REVERSE");
const price = computed(() => parseTradePrice(paid.value));
const time = computed(() => {
  const stamp = (at.value.length === 16 ? at.value + ":00" : at.value) + "+08:00";
  if (!isShanghaiDateTime(stamp) || stamp.slice(0, 10) !== props.entry.executionDate) return null;
  const clock = stamp.slice(11, 16);
  return (clock >= "09:30" && clock < "11:30" || clock >= "13:00" && clock < "15:00") ? stamp : null;
});
const ready = computed(() => !props.busy && !props.entry.blocker && verified.value &&
  !!reason.value.trim() && reason.value.length <= 300 && (reverse.value || !!price.value && !!time.value));
function submit() {
  if (!ready.value) return;
  if (reverse.value) emit("confirm", reason.value.trim(), null);
  else if (price.value && time.value) emit("confirm", reason.value.trim(), { actualPriceFen: price.value, executedAt: time.value });
}
</script>

<template>
  <form class="reconciliation-form" @submit.prevent="submit">
    <p>预计总持仓 {{ before }} 股 → {{ after }} 股，可卖数量和后续条件将重新核对。</p>
    <template v-if="!reverse">
      <label>实际成交价（元）<input v-model="paid" required type="text" inputmode="decimal" :disabled="busy" /></label>
      <span v-if="paid && !price" role="alert">请填写正数，最多保留两位小数。</span>
      <label>实际成交时间（上海时间）<input v-model="at" required type="datetime-local" step="1"
        :min="entry.executionDate + 'T09:30'" :max="entry.executionDate + 'T14:59:59'" :disabled="busy" /></label>
      <span v-if="at && !time" role="alert">请填写原执行日交易时段内的实际成交时间。</span>
    </template>
    <label>{{ reverse ? "整笔冲正原因" : "漏记原因" }}
      <input v-model="reason" required type="text" maxlength="300" :disabled="busy" />
    </label>
    <label class="verification"><input v-model="verified" required type="checkbox" :disabled="busy" />
      {{ reverse ? "我已核对原成交记录，确认该笔误记，需要整笔冲正并保留原凭证。" : "我已核对交易软件，这笔交易在原执行窗口内整笔成交并且尚未登记。" }}
    </label>
    <button type="submit" :disabled="!ready">{{ reverse ? "确认整笔冲正" : "确认补记" }} {{ entry.quantity }} 股</button>
  </form>
</template>

<style scoped>
.reconciliation-form, .reconciliation-form label { display: grid; gap: var(--space-2); }
.reconciliation-form input { box-sizing: border-box; min-width: 0; max-width: 100%; padding: var(--space-2); }
.reconciliation-form .verification { display: flex; align-items: center; }
.verification input { width: auto; }
.reconciliation-form button { justify-self: start; min-height: 2.75rem; }
</style>
