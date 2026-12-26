<script setup lang="ts">
import { computed, onBeforeUnmount, shallowRef, watch } from "vue";
import { resolveApiFetch } from "../api/context";
import type { InterruptionReviewCommand, InterruptionReviewResponse, InterruptionReviewResult } from "../api/generated-runtime-status";
import { isShanghaiDateTime } from "../api/shanghaiTime";
import { invalidResponse, requestJson } from "../api/transport";
import { displayTime } from "./presentation";
import { useRuntimeRead } from "./useRuntimeRead";
import { exact, hash, integer, isRecord, symbol, text } from "./values";

const props = defineProps<{ live: boolean }>();
const api = resolveApiFetch();
const path = "/api/v1/system/interruption-review";

function isReview(body: unknown): body is InterruptionReviewResponse {
  if (!isRecord(body) || !exact(body, ["lastAliveAt", "fingerprint", "confirmed", "plans"]) ||
    !isShanghaiDateTime(body.lastAliveAt) || !hash(body.fingerprint) || typeof body.confirmed !== "boolean" ||
    !Array.isArray(body.plans) || !body.plans.length || body.plans.length > 10) return false;
  const seen = new Set<string>();
  return body.plans.every(plan => {
    if (!isRecord(plan) || !exact(plan, ["symbol", "planVersionId", "revision"]) ||
      !symbol(plan.symbol) || seen.has(plan.symbol) || !text(plan.planVersionId) || !plan.planVersionId.trim() ||
      !integer(plan.revision)) return false;
    seen.add(plan.symbol);
    return true;
  });
}
function isConfirmation(body: unknown): body is InterruptionReviewResult {
  return isRecord(body) && exact(body, ["restartRequired"]) && body.restartRequired === true;
}

const { value: review, loading, refresh } = useRuntimeRead(async signal => {
  const { body, status } = await requestJson(api, path, {
    method: "GET", headers: { Accept: "application/json" }, cache: "no-store", signal,
  });
  if (!isReview(body)) throw invalidResponse(status);
  return body;
}, []);
const checked = shallowRef(false);
const failed = shallowRef(false);
const pending = shallowRef<AbortController | null>(null);
const canSubmit = computed(() => props.live && checked.value && !pending.value && review.value?.confirmed === false);
watch(() => props.live, () => { checked.value = false; });
onBeforeUnmount(() => {
  pending.value?.abort();
  pending.value = null;
});

async function submit() {
  const snapshot = review.value;
  if (!canSubmit.value || !snapshot) return;
  checked.value = false;
  failed.value = false;
  const controller = new AbortController();
  pending.value = controller;
  function reconcile() {
    if (pending.value !== controller) return;
    // A lost response can follow a committed confirmation. Never retry the write.
    pending.value = null;
    failed.value = true;
    void refresh();
  }
  const timeout = setTimeout(() => {
    controller.abort();
    reconcile();
  }, 20_000);
  controller.signal.addEventListener("abort", () => clearTimeout(timeout), { once: true });
  try {
    const { body, status } = await requestJson(api, path, {
      method: "POST", signal: controller.signal,
      headers: { Accept: "application/json", "Content-Type": "application/json" },
      body: JSON.stringify({
        fingerprint: snapshot.fingerprint, confirmation: "CONFIRM_INTERRUPTION_REVIEW",
      } satisfies InterruptionReviewCommand),
    });
    if (pending.value !== controller) return;
    if (!isConfirmation(body)) throw invalidResponse(status);
    review.value = { ...snapshot, confirmed: true };
    pending.value = null;
  } catch {
    reconcile();
  } finally {
    clearTimeout(timeout);
  }
}
</script>

<template>
  <section class="runtime-panel interruption-review" aria-label="中断后人工复核">
    <h2>中断后人工复核</h2>
    <p>请逐项核对保留的计划、交易软件中的真实持仓和历史漏判日期，检查有无过期买卖指令。资料不全时请先保持暂停。</p>
    <p>确认只写入复核记录，不会自动启动监控或自动成交。请在确认当天（上海时间）安全重启服务，系统将重新核验启动条件。跨日或心跳、计划、持仓记录变化后需重新确认。</p>
    <p v-if="!live" role="status">当前连接待核验，暂不能提交确认。</p>
    <p v-if="loading" role="status">正在读取中断记录。</p>
    <template v-else-if="review">
      <p>上次心跳（上海时间）{{ displayTime(review.lastAliveAt) }}</p>
      <ul class="runtime-scopes" aria-label="保留的计划">
        <li v-for="plan in review.plans" :key="plan.symbol">
          <strong>{{ plan.symbol }}</strong> · 修订 {{ plan.revision }}<br>计划版本 {{ plan.planVersionId }}
        </li>
      </ul>
      <p v-if="review.confirmed" role="status">已记录人工复核，监控仍暂停。请在当天安全重启后核对监控是否就绪。</p>
      <template v-else>
        <p v-if="failed" role="alert">本次提交未获确认。已重新读取记录，请再次核对后勾选。</p>
        <label class="review-check">
          <input v-model="checked" type="checkbox" :disabled="!!pending">
          我已逐项核对计划、真实持仓、漏判日期和过期指令
        </label>
        <button type="button" :disabled="!canSubmit" @click="submit">{{ pending ? "正在提交…" : "确认已复核" }}</button>
      </template>
    </template>
    <template v-else>
      <p role="alert">中断复核状态待核验，请重新读取后再操作。</p>
      <button type="button" @click="refresh">重新读取中断记录</button>
    </template>
  </section>
</template>

<style scoped>
.interruption-review { border-block-start: 2px solid var(--color-signal-watch-amber); }
.review-check { display: flex; align-items: baseline; gap: var(--space-2); margin-block: var(--space-4); }
.interruption-review button:disabled { cursor: not-allowed; color: var(--color-text-muted); }
</style>
