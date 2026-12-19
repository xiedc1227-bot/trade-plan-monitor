<script setup lang="ts">
import { computed, inject, nextTick, onMounted, shallowRef, useTemplateRef, watch } from "vue";
import type { DailyStateView, DailyInventoryResource, PlanVersionView, DailyRuleReminderState } from "../../api/generated";
import { ApiClientError } from "../../api/transport";
import { readTradeState, sameOffer, shanghaiDay as day, tradeOffer, useTradeConfirmation, type TradeOffer } from "../../composables/useTradeConfirmation";
import TradeConfirmation from "./TradeConfirmation.vue";
import PlanInventorySummary from "./PlanInventorySummary.vue";
import { planBlockerLabel } from "../../formatters/planBlocker";
import { runtimeContextKey } from "../../runtime-status/context";
import { closeJudgment, currentEvaluation, evaluationTime, evaluationWait, monitorWait, reasonLabel } from "../../runtime-status/presentation";
import { closedPlanSession } from "../../runtime-status/closedRisk";
import PlanOperationForm from "./PlanOperationForm.vue";
import PlanCalendarPreparation from "./PlanCalendarPreparation.vue";
import TradeReconciliationPanel from "./TradeReconciliationPanel.vue";
import ReviewedFactSelection from "./ReviewedFactSelection.vue";
import { reviewedFactChoices } from "./reviewedFactSelection";
import P2RuntimeEvidence from "./P2RuntimeEvidence.vue";
import MarketLinkageEvidence from "./MarketLinkageEvidence.vue";
import PlanExceptionApproval from "./PlanExceptionApproval.vue";
import P3CapitalOpening from "./P3CapitalOpening.vue";
import P3CapitalAssessment from "./P3CapitalAssessment.vue";
import P3CapitalRuntime from "./P3CapitalRuntime.vue";
import PlanRiskCard from "./PlanRiskCard.vue";
import { type Json, type Schema } from "./planSchema";
const props = defineProps<{
  version: PlanVersionView;
  operationSchemas?: Record<string, Schema>;
  request: <T>(url: string, body?: object, key?: string) => Promise<T>;
}>();
const inventory = shallowRef<DailyInventoryResource | null>(null);
const runtime = shallowRef<DailyStateView | null>(null);
const authorityRevision = shallowRef(0);
const standaloneSchemas = shallowRef<Record<string, Schema>>({});
const schemas = computed(() => props.operationSchemas ?? standaloneSchemas.value);
const selected = shallowRef("FACT");
const riskKind = shallowRef("SEVERE_TECHNICAL");
const factSignalId = shallowRef("");
const factSelectionKey = shallowRef("");
const factChoices = computed(() => reviewedFactChoices(props.version));
const selectedFact = computed(() => factChoices.value.find(choice => choice.key === factSelectionKey.value) ?? null);
const editing = shallowRef(false);
const { submitting, pending, completed, message, failure, submit: confirmTrade, reset } =
  useTradeConfirmation(props.request, refresh, invalidateTradeState);
const preparingCalendar = shallowRef(false);
const busy = computed(() => editing.value || submitting.value || preparingCalendar.value);
const error = shallowRef("");
const notice = shallowRef("");
const missingCalendar = "缺少交易日历，请先点击“准备交易日历”，核对日期后再单独登记期初仓位。";
function calendarPending(pending: boolean) {
  preparingCalendar.value = pending;
  if (pending && error.value === missingCalendar) error.value = "";
}
const commandNonce = shallowRef(crypto.randomUUID());
const panel = useTemplateRef<HTMLElement>("panel");
const versionKey = () => JSON.stringify([props.version.id, props.version.contentHash, props.version.planJson]);
let refreshSequence = 0, mounted = false;
watch(versionKey, () => {
  reset();
  factSelectionKey.value = ""; factSignalId.value = ""; commandNonce.value = crypto.randomUUID();
  inventory.value = null; runtime.value = null; error.value = ""; notice.value = "";
  if (mounted) reloadTradeState();
}, { flush: "sync" });
watch(factSelectionKey, () => { commandNonce.value = crypto.randomUUID(); }, { flush: "sync" });
watch(factSignalId, () => { factSelectionKey.value = ""; commandNonce.value = crypto.randomUUID(); }, { flush: "sync" });
watch(selected, () => { factSelectionKey.value = ""; commandNonce.value = crypto.randomUUID(); }, { flush: "sync" });
const actions = [
  { kind: "FACT", title: "人工核验证据", path: "/plan-facts", description: "逐日技术条件、严重技术结构及量价恶化、当前可交易或全日停牌。可交易与停牌的官方资料需发布时间、核验时间和具体事实；提交后立即重新评估，各规则遵循已审核的确认方式与执行窗口。" },
  { kind: "POSITION", title: "期初模拟仓位", path: "/simulation-position-confirmations", description: "分别填写期初CORE与TACTICAL，均为0或100股的整数倍。期初库存按已结算处理，后续模拟买入由系统按下一交易日计算可卖数量。已有模拟交易后不能覆盖期初库存。" },
  { kind: "REASSESSMENT", title: "独立风险重评", path: "/plan-risk-reassessments", description: "保留原风险审计，核验移除风险的官方证据。目标和涉及CORE范围必须与新审核版本一致。一般已阅或提醒确认不能解除风险。" },
] as const;
const current = computed(() => actions.find(a => a.kind === selected.value) ?? actions[0]);
const reminderOnly = computed(() => {
  try {
    const plan: unknown = JSON.parse(props.version.planJson);
    return plan !== null && typeof plan === "object"
      && "schema_version" in plan && plan.schema_version === 5
      && "ordinary_rules" in plan && Array.isArray(plan.ordinary_rules) && plan.ordinary_rules.length === 0
      && "risk_branches" in plan && Array.isArray(plan.risk_branches) && plan.risk_branches.length === 0
      && "alert_rules" in plan && Array.isArray(plan.alert_rules) && plan.alert_rules.length > 0;
  } catch { return false; }
});
const reminderDraftState = computed(() => reminderOnly.value && props.version.status === "DRAFT"
  ? props.version.reviewId ? "仅提醒草稿：已审核，尚未启用" : "仅提醒草稿：待审核，尚未启用"
  : null);
const reassessedRisk = computed(() => runtime.value?.snapshot?.risks.find(r => r.kind === riskKind.value));
const hiddenFields = computed(() => selected.value === "POSITION" ? ["symbol", "expectedRevision"] : selected.value === "REASSESSMENT" ? ["symbol", "riskId", "planVersionId", "contentHash", "expectedRevision"] : ["planVersionId", "contentHash", "expectedRevision", "factId", "signalId", "conditionSelection", ...(selectedFact.value ? ["kind"] : [])]);
const stateLabels: Record<string, string> = { CURRENT: "当前评估", AWAITING_EVALUATION: "等待首次评估", INACTIVE: "未启用", UNSUPPORTED: "历史数据不支持模拟", CONFIRMED: "已确认", READY: "可以模拟交易", SIMULATED: "已完成模拟", EXPIRED: "本次权限已过期", INVALIDATED: "信号已失效" };
const openingBlockerLabels = new Map([
  ["A1_OPEN_PRICE_UNVERIFIED", "等待核验执行日正式开盘价"],
  ["A1_OPEN_PRICE_ABOVE_LIMIT", "执行日正式开盘价高于计划上限，今天不买入"],
]);
const binding = computed<Record<string, Json>>(() => selected.value === "FACT" ? {
  planVersionId: props.version.id, contentHash: props.version.contentHash ?? null, expectedRevision: 0,
  factId: `fact-${commandNonce.value}`, signalId: factSignalId.value || null,
  ...(selectedFact.value ? { kind: selectedFact.value.kind, conditionSelection: { ...selectedFact.value.selection } } : {}),
} : selected.value === "POSITION" ? { symbol: props.version.symbol,
  expectedRevision: inventory.value?.snapshot?.revision ?? 0,
} : { symbol: props.version.symbol, planVersionId: props.version.id, contentHash: props.version.contentHash ?? null,
  riskId: reassessedRisk.value?.riskId ?? null, expectedRevision: reassessedRisk.value?.revision ?? 0 });
const formBlocked = computed(() => runtime.value?.status === "UNSUPPORTED" || inventory.value === null ||
  (selected.value === "FACT" && (!!factSelectionKey.value && !selectedFact.value || !!selectedFact.value && !!factSignalId.value)) ||
  (selected.value === "REASSESSMENT" && !reassessedRisk.value));
const riskAction = computed(() => runtime.value?.snapshot?.riskAction);
const reminders = computed<readonly DailyRuleReminderState[]>(() => runtime.value?.snapshot?.alerts ?? []);
const currentVersion = computed(() => runtime.value?.status === "CURRENT" && runtime.value.snapshot?.planVersionId === props.version.id);
const monitor = inject(runtimeContextKey, null);
const monitoredPlan = computed(() => monitor?.store.snapshot?.symbols.find(row =>
  row.planFamily === "CONDITION_PLAN" && row.symbol === props.version.symbol &&
  row.planVersionId === props.version.id && row.planHash === props.version.planHash));
const closed = computed(() => {
  const row = monitoredPlan.value, detail = runtime.value?.snapshot;
  return monitor && row && detail && currentVersion.value && props.version.status === "ACTIVE"
    ? closedPlanSession(monitor.store, row, props.version, detail) : null;
});
const previousRiskIds = computed(() => new Set(closed.value?.riskHistory?.map(item => item.riskId)));
const previousInventory = computed(() => closed.value && runtime.value?.snapshot?.inventory
  ? { date: closed.value.date, inventory: runtime.value.snapshot.inventory } : null);
// Reload only on a Shanghai date change. A heartbeat is not an inventory update.
watch(() => monitor?.store.observedAt?.slice(0, 10), (date, oldDate) => {
  if (!mounted || !date || !oldDate || date === oldDate) return;
  inventory.value = null;
  runtime.value = null;
  reloadTradeState();
});
// The dashboard verifies display freshness only. Trade commands still use the dedicated runtime and inventory checks.
const verified = computed(() => {
  if (!currentVersion.value || !runtime.value?.snapshot) return false;
  if (!monitor) return true;
  return props.version.status === "ACTIVE" && !!monitoredPlan.value &&
    currentEvaluation(monitor.store, monitoredPlan.value, runtime.value.snapshot);
});
const wait = computed(() => {
  if (!monitor || props.version.status !== "ACTIVE") return "";
  const row = monitoredPlan.value;
  return row && currentVersion.value && runtime.value?.snapshot
    ? evaluationWait(monitor.store, row, runtime.value.snapshot) : monitorWait(monitor.store);
});
const evaluationLabel = computed(() => {
  const state = runtime.value;
  if (!state) return "";
  if (state.status === "UNSUPPORTED") return stateLabels.UNSUPPORTED;
  if (props.version.status === "DRAFT") return "未启用";
  if (props.version.status === "SUPERSEDED") return "已被替换";
  if (!monitor) return stateLabels[state.status];
  const row = monitoredPlan.value;
  if (!row || monitor.store.transport !== "LIVE" || monitor.store.error) return "监控结果待核验";
  if (verified.value) return closeJudgment(row.scope) ?? stateLabels.CURRENT;
  if (closed.value) return closed.value.label;
  if (row.availability === "CURRENT") return "评估记录待核验，请刷新当前状态";
  if (row.availability === "UNAVAILABLE" && row.reasonCode === "AWAITING_FIRST_EVALUATION") return stateLabels.AWAITING_EVALUATION;
  return closeJudgment(row.scope, false) ?? (row.scope.reasonCode ? reasonLabel(row.scope.reasonCode) : "监控结果待核验");
});
const capitalPolicy = computed(() => {
  try {
    const value = JSON.parse(props.version.planJson);
    return value.schema_version === 9 ? value.position?.limit?.capital_policy : null;
  } catch { return null; }
});
function offerFor(causeId: string | null | undefined, risk = false) {
  const offer = tradeOffer(runtime.value, inventory.value, props.version, causeId, risk);
  return offer && !sameOffer(offer, completed.value) ? offer : null;
}
const signals = computed(() => (runtime.value?.snapshot?.signals ?? []).map(signal => ({
  signal,
  key: JSON.stringify([props.version.id, signal.signalId, signal.revision, inventory.value?.snapshot?.revision]),
  offer: offerFor(signal.signalId),
  openingBlocked: signal.blockers.some(code => openingBlockerLabels.has(code)),
  blockerText: signal.blockers.map(code => openingBlockerLabels.get(code) ?? planBlockerLabel(code)).join("；"),
})));
const riskOffer = computed(() => offerFor(riskAction.value?.causeId, true));
function submitTrade(offer: TradeOffer) {
  if (busy.value || !sameOffer(offer, offerFor(offer.command.causeId, offer.risk))) return;
  notice.value = ""; error.value = "";
  void confirmTrade(offer);
}
async function refresh() {
  const expected = versionKey(), sequence = ++refreshSequence;
  const state = await readTradeState(props.request, props.version.symbol);
  if (expected !== versionKey() || sequence !== refreshSequence) return;
  inventory.value = state.inventory; runtime.value = state.runtime;
  authorityRevision.value++;
}
function reloadTradeState() {
  const expected = versionKey(), pending = refresh(), sequence = refreshSequence;
  void pending.catch(() => {
    if (expected === versionKey() && sequence === refreshSequence) error.value = "当前状态不可用，请重新读取。";
  });
}
function invalidateTradeState(symbol: string | null) {
  if (symbol && symbol !== props.version.symbol) return;
  if (!symbol && !riskOffer.value && !signals.value.some(row => row.offer)) return;
  inventory.value = null;
  runtime.value = null;
  reloadTradeState();
}
async function refreshCurrent() {
  if (busy.value) return;
  editing.value = true; error.value = "";
  try { await refresh(); }
  catch (cause) { error.value = cause instanceof Error ? cause.message : "当前状态不可用"; }
  finally { editing.value = false; }
}
async function submit(value: Json) {
  if (value === null || typeof value !== "object" || Array.isArray(value) || busy.value || formBlocked.value) return;
  const expected = versionKey(), nonce = commandNonce.value, operation = current.value;
  if (selected.value === "FACT") {
    const expectedSelection = selectedFact.value?.selection;
    if (value.planVersionId !== props.version.id || value.contentHash !== props.version.contentHash ||
        value.factId !== `fact-${nonce}` || (expectedSelection
          ? JSON.stringify(value.conditionSelection) !== JSON.stringify(expectedSelection) || value.kind !== selectedFact.value?.kind
          : value.conditionSelection !== undefined)) {
      error.value = "核验证据与当前条件绑定不一致，请重新选择并填写。"; return;
    }
  }
  editing.value = true; error.value = ""; notice.value = "";
  try {
    await props.request(`/api/v1${operation.path}`, value, `daily-${selected.value}-${nonce}`);
    if (expected !== versionKey() || nonce !== commandNonce.value) return;
    await refresh();
    if (expected !== versionKey() || nonce !== commandNonce.value) return;
    commandNonce.value = crypto.randomUUID(); notice.value = "已记录并更新当前状态。";
  }
  catch (cause) {
    if (expected !== versionKey() || nonce !== commandNonce.value) return;
    if (operation.kind === "POSITION" && cause instanceof ApiClientError &&
        cause.details.some(item => item.code === "TRADING_CALENDAR_MISSING")) {
      error.value = props.version.status === "DRAFT" && props.version.contentHash
        ? missingCalendar : "缺少交易日历，请核对日历后再登记期初仓位。";
    } else error.value = cause instanceof Error ? cause.message : "登记失败";
  }
  finally { editing.value = false; }
}
onMounted(async () => {
  mounted = true;
  try {
    if (!props.operationSchemas) {
      const contract = await props.request<{ operationSchemas: Record<string, Schema> }>("/api/v1/plan-editor-schema");
      standaloneSchemas.value = contract.operationSchemas;
    }
    await refresh();
  }
  catch (cause) { error.value = cause instanceof Error ? cause.message : "当前状态不可用"; }
  await nextTick();
  if (window.location.hash === "#daily-operations") panel.value?.scrollIntoView?.();
});
</script>
<template>
  <section id="daily-operations" ref="panel" class="daily-operations" aria-labelledby="daily-operations-title">
    <h2 id="daily-operations-title">模拟仓位与技术核验</h2>
    <p>提醒不会改变模拟仓位。请在交易软件完成整笔成交后同步持仓，成交价可选填。</p>
    <p v-if="failure" role="alert">{{ failure }}</p>
    <p v-if="message" role="status">{{ message }}</p>
    <button v-if="pending && !submitting" type="button" :disabled="busy" @click="confirmTrade(pending.offer)">使用原请求重试同步 {{ pending.offer.command.quantity }} 股</button>
    <p v-if="error" role="alert">{{ error }}</p><p v-if="notice" role="status">{{ notice }}</p>
    <button type="button" :disabled="busy" @click="refreshCurrent">刷新当前状态</button>
    <P3CapitalOpening v-if="capitalPolicy" :plan-version-id="version.id" :symbol="version.symbol"
      :cost-required="capitalPolicy.mode === 'OPEN_COST_CAP'" :current="currentVersion && !busy"
      :authority-revision="authorityRevision" :request="request" @refresh="refreshCurrent" />
    <PlanInventorySummary v-if="inventory?.snapshot" :inventory="inventory" :previous="previousInventory" />
    <div v-if="runtime" class="daily-runtime"><h3>{{ reminderDraftState ?? `计划当前状态：${evaluationLabel}` }}</h3>
      <p v-if="closed">上一交易日 {{ closed.date }}<span v-if="closed.next"> · 下次判断 {{ closed.next }}</span></p>
      <p v-if="wait" role="status">{{ wait }}</p>
      <p v-if="reminderOnly && inventory?.status === 'UNSUPPORTED'" role="status">模拟库存受历史记录或存储结构兼容性限制。仅提醒规则不依赖模拟库存；是否监测仍取决于本版本的人工审核和启用状态。</p>
      <template v-if="runtime.snapshot">
        <p v-if="runtime.snapshot.evaluatedAt">{{ evaluationTime(verified, runtime.snapshot.evaluatedAt) }}</p>
        <p v-if="!verified" role="status">以下为历史评估，仅供只读核对，不能据此判断当前条件是否满足。</p>
        <MarketLinkageEvidence v-for="decision in runtime.snapshot.marketLinkage ?? []" :key="decision.rule_id" :decision="decision" :stale="!verified || runtime.reason === 'MARKET_LINKAGE_SOURCE_CHANGED'" />
        <P2RuntimeEvidence v-for="entry in runtime.snapshot.pretrade ?? []" :key="entry.rule_id" :evidence="entry"
          :plan-version-id="version.id" :current="currentVersion" :request="request"
          :occurrence-id="runtime.snapshot.exceptionCandidates?.find(c => c.candidate.binding.rule_id === entry.rule_id)?.candidate.candidate_id"
          :manual-quantity="runtime.snapshot.exceptionCandidates?.some(c => c.candidate.binding.rule_id === entry.rule_id && c.candidate.binding.route === 'BROKEN_STRONG') ?? false" />
        <template v-if="capitalPolicy"><P3CapitalRuntime v-for="entry in runtime.snapshot.pretrade ?? []" :key="entry.rule_id"
          :evidence="entry" :plan-version-id="version.id" :current="currentVersion && !busy"
          :authority-revision="authorityRevision" :request="request"
          :occurrence-id="runtime.snapshot.exceptionCandidates?.find(c => c.candidate.binding.rule_id === entry.rule_id)?.candidate.candidate_id"
          :manual-quantity="runtime.snapshot.exceptionCandidates?.some(c => c.candidate.binding.rule_id === entry.rule_id && c.candidate.binding.route === 'BROKEN_STRONG') ?? false" /></template>
        <PlanExceptionApproval v-for="resource in runtime.snapshot.exceptionCandidates ?? []" :key="resource.candidate.candidate_id"
          :resource="resource" :current="currentVersion && !busy" :authority-revision="authorityRevision" :request="request" @refresh="refreshCurrent" />
        <ul v-if="runtime.snapshot.dataBlockers.length"><li v-for="blocker in runtime.snapshot.dataBlockers" :key="blocker">{{ planBlockerLabel(blocker) }}</li></ul>
        <article v-for="{ signal, key, offer, openingBlocked, blockerText } in signals" :key="key" class="daily-signal">
          <h4>{{ verified ? '' : '历史记录 · ' }}{{ signal.side === 'BUY' ? '计划买入' : '计划卖出' }} · {{ stateLabels[signal.state] ?? signal.state }}</h4>
          <dl class="daily-operations__inventory"><dt>条件确认日期</dt><dd>{{ signal.confirmedTradeDate }}</dd>
            <dt>执行交易日</dt><dd>{{ signal.executionDate ?? '日历待核验' }}（当天收盘过期）</dd>
            <dt>计划数量 / 已模拟</dt><dd>{{ signal.plannedQty }} / {{ signal.simulatedQty }}股</dd>
            <dt>{{ verified ? '当前' : '记录时' }}可执行数量</dt><dd>{{ signal.executableQty }}股</dd></dl>
          <P2RuntimeEvidence v-if="signal.pretrade" :evidence="signal.pretrade" :execution="signal.pretradeExecution" />
          <P3CapitalAssessment v-if="signal.capitalExecution" :assessment="signal.capitalExecution" :historical="!currentVersion || signal.state === 'SIMULATED'" />
          <p v-if="signal.state === 'SIMULATED'">本笔模拟已完成，同一信号不会因刷新或重启再次增加仓位。</p>
          <p v-else-if="blockerText">模拟限制：{{ blockerText }}</p>
          <TradeConfirmation v-if="offer" :offer="offer" :busy="busy || !!pending && !sameOffer(offer, pending.offer)"
            :retry="!!pending" @submit="submitTrade" />
          <button v-else-if="!openingBlocked && signal.state !== 'SIMULATED' && signal.state !== 'EXPIRED' && signal.state !== 'INVALIDATED' && completed?.command.causeId !== signal.signalId"
            type="button" disabled>已在交易软件{{ signal.side === 'BUY' ? '买入' : '卖出' }}，同步 {{ signal.plannedQty }} 股</button>
          <details><summary>查看逐组条件证据</summary><pre class="daily-operations__evidence">{{ JSON.stringify(signal.evidence, null, 2) }}</pre></details>
        </article>
        <PlanRiskCard v-for="risk in runtime.snapshot.risks" :key="risk.riskId ?? risk.ruleId ?? risk.kind"
          :risk="risk" :snapshot="runtime.snapshot" :current="verified" :has-record="currentVersion"
          :previous-not-triggered="!!risk.riskId && previousRiskIds.has(risk.riskId)" />
        <section v-if="reminders.length" aria-label="仅提醒的独立条件" class="daily-reminders">
          <h4>独立提醒条件{{ verified ? '' : '（历史记录）' }}</h4>
          <p>这些规则只产生提醒，不创建模拟交易，也不改变模拟仓位。</p>
          <article v-for="reminder in reminders" :key="reminder.rule_id" class="daily-reminder">
            <h5>{{ reminder.alert_kind === 'RISK_ALERT' ? '风险提醒' : '条件提醒' }} {{ reminder.rule_id }} · {{ verified ? '' : '上次评估' }}{{ reminder.outcome === 'SATISFIED' ? '已满足' : reminder.outcome === 'MISSING_INPUT' ? '缺少输入' : '未满足' }}</h5>
            <p>{{ reminder.confirmation_kind === 'COMPLETED_BAR_CLOSE' ? '5分钟完整K线收盘确认' : '官方日线收盘确认' }} · {{ reminder.confirmed_at ?? reminder.confirmed_trade_date ?? '待确认' }}</p>
            <details><summary>查看提醒证据</summary><pre class="daily-operations__evidence">{{ JSON.stringify(reminder.evidence, null, 2) }}</pre></details>
          </article>
        </section>
        <template v-if="riskAction?.status === 'RISK_EXIT'">
          <p>{{ verified ? '当前' : '记录时' }}可模拟风险减仓：CORE {{ riskAction.coreQty }}股 / TACTICAL {{ riskAction.tacticalQty }}股。</p>
          <p>暂不可模拟减仓：CORE {{ riskAction.unavailableCoreQty }}股 / TACTICAL {{ riskAction.unavailableTacticalQty }}股。买入当日不可卖，等待下一交易日结算与可交易核验。</p>
          <TradeConfirmation v-if="riskOffer" :key="JSON.stringify(riskOffer.command)" :offer="riskOffer"
            :busy="busy || !!pending && !sameOffer(riskOffer, pending.offer)" :retry="!!pending" @submit="submitTrade" />
        </template>
      </template><p v-else-if="reminderDraftState">该版本尚未启用，暂不执行技术提醒监测。</p>
      <p v-else-if="runtime.status === 'UNSUPPORTED'">此历史记录保留用于查看，不能转换为模拟交易。</p>
      <section v-if="runtime.status === 'UNSUPPORTED' && runtime.risks?.length" aria-label="保留的技术风险历史">
        <PlanRiskCard v-for="risk in runtime.risks" :key="risk.riskId ?? risk.kind" :risk="risk" />
      </section>
    </div>
    <label for="daily-operation-kind">选择独立操作</label><select id="daily-operation-kind" v-model="selected" :disabled="preparingCalendar">
      <option v-for="action in actions" :key="action.kind" :value="action.kind">{{ action.title }}</option></select>
    <template v-if="selected === 'FACT' && runtime?.snapshot?.signals.length">
      <label for="daily-fact-signal">关联现有提醒（新独立结构或信号失效核验）</label><select id="daily-fact-signal" v-model="factSignalId">
        <option value="">技术核验，不关联单笔提醒</option>
        <option v-for="signal in runtime.snapshot.signals" :key="signal.signalId" :value="signal.signalId">{{ signal.side === 'BUY' ? '计划买入' : '计划卖出' }} · {{ signal.confirmedTradeDate }}确认 · {{ stateLabels[signal.state] ?? signal.state }}</option>
      </select>
    </template>
    <ReviewedFactSelection v-if="selected === 'FACT'" v-model="factSelectionKey" :choices="factChoices" :disabled="busy || !!factSignalId" />
    <PlanCalendarPreparation v-if="version.status === 'DRAFT' && version.id && version.contentHash" :visible="selected === 'POSITION'"
      :key="`${version.id}:${version.contentHash}:${version.symbol}`" :plan-version-id="version.id"
      :content-hash="version.contentHash" :symbol="version.symbol" :request="request" :busy="busy" @pending="calendarPending" />
    <template v-if="selected === 'REASSESSMENT'">
      <label for="daily-reassessment-risk">重评技术风险</label><select id="daily-reassessment-risk" v-model="riskKind">
        <option v-for="risk in runtime?.snapshot?.risks ?? []" :key="risk.kind" :value="risk.kind">{{ risk.kind === 'ORDINARY_TECHNICAL' ? '普通技术风险' : '严重技术风险' }}</option>
      </select>
    </template>
    <PlanOperationForm v-if="schemas[selected]" :key="selected === 'FACT' ? `${selected}:${commandNonce}` : selected" :schema="schemas[selected] ?? {}" :binding="binding"
      :title="current.title" :description="current.description" :busy="busy" :operation="selected"
      :initial-values="selected === 'FACT' ? { tradeDate: day() } : {}" :hidden-fields="hiddenFields" :blocked="formBlocked" @submit="submit" />
    <TradeReconciliationPanel v-if="version.status === 'ACTIVE'" :version="version" :request="request" :busy="busy || !!pending" :inventory="inventory" @refresh="refreshCurrent" />
  </section>
</template>
<style scoped>
.daily-operations { display: grid; gap: var(--space-4); }
.daily-operations__inventory { display: grid; grid-template-columns: minmax(10rem, 1fr) 1fr; gap: var(--space-2); }
.daily-operations__evidence { overflow: auto; max-height: 30rem; }
@media (max-width: 48rem) { .daily-operations__inventory { grid-template-columns: 1fr; } }
</style>
