<script setup lang="ts">
import { computed, shallowRef } from "vue";
import { parseTradePrice, type TradeOffer } from "../../composables/useTradeConfirmation";

const props = defineProps<{ offer: TradeOffer; busy: boolean; fromAlert?: boolean; retry?: boolean }>();
const emit = defineEmits<{ submit: [offer: TradeOffer] }>();
const price = shallowRef("");
const priceFen = computed(() => parseTradePrice(price.value));
const priceError = computed(() => {
  const fen = priceFen.value, quote = props.offer.quoteFen;
  if (fen === null) return "请填写正数，最多保留两位小数。";
  if (fen !== undefined && quote != null && (10 * fen < 7 * quote || 10 * fen > 13 * quote))
    return "成交价与当前行情价偏差超过 30%，请核对。";
  return "";
});
const label = computed(() => {
  const { command, side, risk } = props.offer;
  const direction = side === "BUY" ? "买入" : "卖出";
  if (props.fromAlert) return (risk ? "已风险减仓 " : "已" + direction + " ") + command.quantity + " 股";
  if (risk) return "确认一次模拟风险减仓" + command.quantity + "股";
  return "已在交易软件" + direction + "，同步 " + command.quantity + " 股";
});
function confirm() {
  if (props.busy || priceError.value || priceFen.value === null) return;
  const command = { ...props.offer.command };
  if (priceFen.value !== undefined) command.actualPriceFen = priceFen.value;
  emit("submit", { ...props.offer, command });
}
</script>

<template>
  <div class="trade-confirmation">
    <strong>{{ offer.risk ? '风险退出卖出' : offer.side === 'BUY' ? '买入' : '卖出' }} · 整笔 {{ offer.command.quantity }} 股</strong>
    <label>实际成交价（元）<input v-model="price" type="text" inputmode="decimal"
      :disabled="busy || retry" :aria-invalid="!!priceError" placeholder="留空使用当前行情价" /></label>
    <small>选填，留空采用当前行情价{{ offer.quoteFen == null ? '' : '（参考 ' + (offer.quoteFen / 100).toFixed(2) + ' 元）' }}。请在交易软件整笔成交后确认。</small>
    <span v-if="priceError" role="alert">{{ priceError }}</span>
    <button type="button" :disabled="busy || !!priceError" @click="confirm">{{ label }}</button>
  </div>
</template>

<style scoped>
.trade-confirmation { display: grid; gap: var(--space-2); margin-block: var(--space-2); }
.trade-confirmation label { display: grid; gap: var(--space-1); }
.trade-confirmation input { min-width: 0; max-width: 100%; }
.trade-confirmation [role="alert"] { color: var(--color-signal-risk-vermilion); }
</style>
