<script setup lang="ts">
import { computed } from "vue";

interface CloseHistoryRow {
  symbol: string;
  dueCount: number;
  missing: ReadonlyArray<string>;
  incomplete: ReadonlyArray<string>;
  late: ReadonlyArray<string>;
  unknownCalendar: ReadonlyArray<string>;
}

const props = defineProps<{ rows: ReadonlyArray<CloseHistoryRow>; observedAt: string }>();

const categories = [
  { key: "missing", label: "收盘漏判" },
  { key: "incomplete", label: "判断依据不完整" },
  { key: "late", label: "判断完成过晚" },
  { key: "unknownCalendar", label: "无法确认是否为交易日" },
] as const;

const reviewed = computed(() => props.rows.map(row => ({
  symbol: row.symbol,
  dueCount: row.dueCount,
  groups: categories
    .map(({ key, label }) => ({ key, label, dates: row[key] }))
    .filter(group => group.dates.length > 0),
})));
const needsReview = computed(() => reviewed.value.some(row => row.groups.length > 0));
</script>

<template>
  <section class="runtime-panel close-history" aria-labelledby="close-history-title">
    <h2 id="close-history-title">历史收盘核对</h2>
    <p>仅核对已启用、只在收盘后判断的计划，最多回看 32 个自然日。当日 17:05 后纳入核对。历史记录不代表当前监控状态。</p>
    <p>核对时间：{{ observedAt }}</p>
    <p v-if="rows.length === 0" data-testid="close-history-empty">当前没有适用的计划，未进行历史收盘核对。</p>
    <template v-else>
      <ul class="close-history-rows" aria-label="各标的历史收盘核对结果">
        <li v-for="row in reviewed" :key="row.symbol" data-testid="close-history-row">
          <h3>{{ row.symbol }}</h3>
          <p>应判断 {{ row.dueCount }} 天</p>
          <p v-if="!row.groups.length && !row.dueCount">暂无到期的收盘判断。</p>
          <p v-else-if="row.groups.length === 0" data-testid="close-history-clean">已核对的日期中未发现缺漏。</p>
          <dl v-else>
            <div v-for="group in row.groups" :key="group.key" :data-category="group.key">
              <dt>{{ group.label }}（{{ group.dates.length }} 天）</dt>
              <dd>
                <time v-for="date in group.dates" :key="date" :datetime="date">{{ date }}</time>
              </dd>
            </div>
          </dl>
        </li>
      </ul>
      <p v-if="needsReview" data-testid="close-history-review">
        <strong>请人工复核上述日期。</strong>对照官方日线价格、成交量、计划规则和实际持仓。请勿据此补下过去的订单。系统不会自动调整持仓。
      </p>
    </template>
  </section>
</template>

<style scoped>
.close-history-rows { display: grid; gap: 12px; margin: 12px 0; padding: 0; list-style: none; }
.close-history-rows li { min-width: 0; }
.close-history-rows h3 { margin: 0 0 4px; font-size: 1rem; overflow-wrap: anywhere; }
.close-history-rows p, .close-history-rows dl { margin: 0; }
.close-history-rows dl { display: grid; gap: 6px; }
.close-history-rows dt { font-weight: 600; }
.close-history-rows dd { display: flex; flex-wrap: wrap; gap: 2px 12px; margin: 0; }
.close-history-rows time { white-space: nowrap; font-variant-numeric: tabular-nums; }
</style>
