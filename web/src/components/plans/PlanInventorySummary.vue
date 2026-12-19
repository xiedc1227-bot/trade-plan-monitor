<script setup lang="ts">
import { computed } from "vue";
import type { DailyInventoryApiView, DailyInventoryResource } from "../../api/generated";
import { isCalendarDate } from "../../api/shanghaiTime";
import { integer } from "../../runtime-status/values";

const props = defineProps<{
  inventory: DailyInventoryResource;
  previous?: { date: string; inventory: DailyInventoryApiView } | null;
}>();
const position = computed(() => props.inventory.snapshot);

// A previous session is display-only. Never populate today's sellable fields with it.
const previousLabel = computed(() => {
  const current = position.value, previous = props.previous;
  if (!current?.known || props.inventory.reason !== "SESSION_CLOSED" || !previous ||
      !isCalendarDate(previous.date) || previous.date >= props.inventory.evaluatedAt.slice(0, 10)) return "";
  const prior = previous.inventory;
  if (!prior.known || prior.symbol !== current.symbol || current.symbol !== props.inventory.symbol ||
      prior.revision !== current.revision || prior.totalQty !== current.totalQty ||
      prior.coreQty !== current.coreQty || prior.tacticalQty !== current.tacticalQty ||
      !integer(prior.coreQty) || !integer(prior.tacticalQty) || prior.coreQty + prior.tacticalQty !== prior.totalQty ||
      !integer(prior.sellableCore) || prior.sellableCore > prior.coreQty ||
      !integer(prior.sellableTactical) || prior.sellableTactical > prior.tacticalQty) return "";
  return `上一交易日可卖 ${prior.sellableCore + prior.sellableTactical} 股（${previous.date}，仅供核对）`;
});

const sellable = computed(() => {
  const current = position.value;
  if (!current?.known) return "尚未登记期初仓位";
  if (props.inventory.reason === "CALENDAR_UNKNOWN") return "交易日历待核验";
  if (props.inventory.reason === "SESSION_CLOSED") return "休市中";
  if (!integer(current.sellableCore) || !integer(current.sellableTactical)) return "可卖数量待核验";
  return `${current.sellableCore} / ${current.sellableTactical}股`;
});
</script>

<template>
  <dl v-if="position" class="daily-operations__inventory">
    <dt>模拟总持仓</dt><dd>{{ !position.known ? '未登记' : integer(position.totalQty) ? position.totalQty + '股' : '待核验' }}</dd>
    <dt>模拟CORE / TACTICAL</dt>
    <dd v-if="!position.known">未登记</dd>
    <dd v-else-if="integer(position.coreQty) && integer(position.tacticalQty)">{{ position.coreQty }} / {{ position.tacticalQty }}股</dd>
    <dd v-else>待核验</dd>
    <dt>可卖CORE / TACTICAL（系统计算T+1）</dt>
    <dd>{{ sellable }}<span v-if="previousLabel"> · {{ previousLabel }}</span></dd>
  </dl>
</template>
