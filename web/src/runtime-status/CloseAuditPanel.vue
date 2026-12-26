<script setup lang="ts">
import { computed, watch } from "vue";
import { resolveApiFetch } from "../api/context";
import type { CloseHistoryResponse } from "../api/generated-runtime-status";
import { isCalendarDate, isShanghaiDateTime } from "../api/shanghaiTime";
import { invalidResponse, requestJson } from "../api/transport";
import CloseHistory from "./CloseHistory.vue";
import { displayTime } from "./presentation";
import { useRuntimeRead } from "./useRuntimeRead";
import { exact, integer, isRecord, symbol } from "./values";

const props = defineProps<{ observedAt?: string | null; binding?: string | null }>();
const api = resolveApiFetch();
// The server supplies Shanghai time. Ordinary heartbeats keep a stable key.
const auditKey = computed(() => {
  const at = props.observedAt;
  return at && props.binding ? JSON.stringify([
    props.binding, at.slice(0, 10), at.slice(11, 16) >= "17:05",
  ]) : null;
});
const dateKeys = ["missing", "incomplete", "late", "unknownCalendar"] as const;
function valid(body: unknown): body is CloseHistoryResponse {
  if (!isRecord(body) || !exact(body, ["observedAt", "rows"]) || !isShanghaiDateTime(body.observedAt)
    || !Array.isArray(body.rows) || body.rows.length > 10) return false;
  const seen = new Set<string>();
  return body.rows.every(row => {
    if (!isRecord(row) || !exact(row, ["symbol", "dueCount", ...dateKeys])
      || !symbol(row.symbol) || seen.has(row.symbol) || !integer(row.dueCount) || row.dueCount > 32) return false;
    seen.add(row.symbol);
    const dates = new Set<string>();
    for (const key of dateKeys) {
      const group = row[key];
      if (!Array.isArray(group) || group.length > 32 || (key === "unknownCalendar" && dates.size > row.dueCount)) return false;
      for (const day of group) {
        if (!isCalendarDate(day) || dates.has(day)) return false;
        dates.add(day);
      }
    }
    return dates.size <= 32;
  });
}
const { value, loading, refresh } = useRuntimeRead(async signal => {
  const { body, status } = await requestJson(api, "/api/v1/system/close-history", {
    method: "GET", signal, cache: "no-store", headers: { Accept: "application/json" },
  });
  if (!valid(body)) throw invalidResponse(status);
  return body;
}, []);
// A first snapshot may arrive after the immediate read.
let lastKey = auditKey.value;
watch(auditKey, key => {
  if (key === null) return;
  if (lastKey !== null && key !== lastKey) void refresh();
  lastKey = key;
});
</script>

<template>
  <div>
    <CloseHistory v-if="value" :rows="value.rows" :observed-at="displayTime(value.observedAt)" />
    <p v-else role="status">{{ loading ? "正在核对历史收盘判断。" : "历史收盘记录待核验，请重新读取或人工核对。" }}</p>
    <button type="button" :disabled="loading" @click="refresh">重新核对历史收盘</button>
  </div>
</template>
