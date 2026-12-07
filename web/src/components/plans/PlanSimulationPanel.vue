<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, shallowRef, useTemplateRef, watch } from "vue";
import type { DailyStateView, DailyInventoryResource, PlanVersionView, DailySimulationCommand, DailySimulationReceipt, DailyRuleReminderState } from "../../api/generated";
import { planBlockerLabel } from "../../formatters/planBlocker";
import PlanOperationForm from "./PlanOperationForm.vue";
import ReviewedFactSelection from "./ReviewedFactSelection.vue";
import { reviewedFactChoices } from "./reviewedFactSelection";
import P2RuntimeEvidence from "./P2RuntimeEvidence.vue";
import MarketLinkageEvidence from "./MarketLinkageEvidence.vue";
import PlanExceptionApproval from "./PlanExceptionApproval.vue";
import P3CapitalOpening from "./P3CapitalOpening.vue";
import P3CapitalAssessment from "./P3CapitalAssessment.vue";
import P3CapitalRuntime from "./P3CapitalRuntime.vue";
import { type Json, type Schema } from "./planSchema";
const props = defineProps<{ version: PlanVersionView; request: <T>(url: string, body?: object, key?: string) => Promise<T> }>();
const inventory = shallowRef<DailyInventoryResource | null>(null);
const runtime = shallowRef<DailyStateView | null>(null);
const authorityRevision = shallowRef(0);
const schemas = shallowRef<Record<string, Schema>>({});
const selected = shallowRef("FACT");
const riskKind = shallowRef("SEVERE_TECHNICAL");
const factSignalId = shallowRef("");
const factSelectionKey = shallowRef("");
const factChoices = computed(() => reviewedFactChoices(props.version));
const selectedFact = computed(() => factChoices.value.find(choice => choice.key === factSelectionKey.value) ?? null);
const busy = shallowRef(false);
const error = shallowRef("");
const notice = shallowRef("");
const commandNonce = shallowRef(crypto.randomUUID());
const simulationKeys = new Map<string, string>();
const panel = useTemplateRef<HTMLElement>("panel");
type FillInputs = { price?: string; quantity?: string };
const fillInputs = reactive(new Map<string, FillInputs>());
const versionKey = () => JSON.stringify([props.version.id, props.version.contentHash, props.version.planJson]);
let refreshSequence = 0, mounted = false;
watch(versionKey, () => {
  fillInputs.clear();
  factSelectionKey.value = ""; factSignalId.value = ""; commandNonce.value = crypto.randomUUID();
  inventory.value = null; runtime.value = null; error.value = ""; notice.value = "";
  if (mounted) {
    const expected = versionKey(), pending = refresh(), sequence = refreshSequence;
    void pending.catch(() => {
      if (expected === versionKey() && sequence === refreshSequence) error.value = "当前状态不可用，请重新读取。";
    });
  }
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
const stateLabels: Record<string, string> = { CURRENT: "当前评估", AWAITING_EVALUATION: "等待首次评估", INACTIVE: "未启用", UNSUPPORTED: "历史数据不支持模拟", CONFIRMED: "已确认", READY: "可以模拟交易", SIMULATED: "已完成模拟", EXPIRED: "本次权限已过期", INVALIDATED: "信号已失效", CLEAR: "未触发", PENDING: "等待下一收盘确认", OBSERVATION: "继续观察，停止新增", FULFILLED: "风险退出已完成" };
const openingBlockerLabels = new Map([
  ["A1_OPEN_PRICE_UNVERIFIED", "等待核验执行日正式开盘价"],
  ["A1_OPEN_PRICE_ABOVE_LIMIT", "执行日正式开盘价高于计划上限，今天不买入"],
]);
const day = () => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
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
const riskQuantity = computed(() => (riskAction.value?.coreQty ?? 0) + (riskAction.value?.tacticalQty ?? 0));
const currentVersion = computed(() => runtime.value?.status === "CURRENT" && runtime.value.snapshot?.planVersionId === props.version.id);
const ordinaryPlan = computed(() => {
  try {
    return [4, 5, 10].includes(JSON.parse(props.version.planJson).schema_version);
  } catch { return false; }
});
const capitalPolicy = computed(() => {
  try {
    const value = JSON.parse(props.version.planJson);
    return value.schema_version === 9 ? value.position?.limit?.capital_policy : null;
  } catch { return null; }
});
function wholeQuantity(quantity: number) { return Number.isSafeInteger(quantity) && quantity > 0 && quantity % 100 === 0; }
function priceInFen(input: string) {
  if (!input) return undefined;
  if (!/^(?:\d+(?:\.\d{1,2})?|\.\d{1,2})$/.test(input)) return null;
  const fen = Math.round(Number(input) * 100);
  return Number.isSafeInteger(fen) && fen > 0 ? fen : null;
}
function updateFill(key: string, field: keyof FillInputs, event: Event) {
  const input = event.target;
  if (input instanceof HTMLInputElement && !input.readOnly && !input.disabled)
    fillInputs.set(key, { ...fillInputs.get(key), [field]: input.value });
}
function simulationCommand(causeId: string | null | undefined, revision: number | null | undefined,
                           quantity: number, actualPriceFen?: number): DailySimulationCommand | null {
  const stock = inventory.value?.snapshot;
  if (!currentVersion.value || !stock?.known || !causeId || revision == null || !wholeQuantity(quantity)) return null;
  return { planVersionId: props.version.id, causeId, expectedCauseRevision: revision,
    expectedInventoryRevision: stock.revision, quantity, ...(actualPriceFen === undefined ? {} : { actualPriceFen }) };
}
const signals = computed(() => (runtime.value?.snapshot?.signals ?? []).map(signal => {
  const key = JSON.stringify([props.version.id, signal.signalId, signal.revision, inventory.value?.snapshot?.revision]);
  const editable = ordinaryPlan.value && signal.marketLinkage == null && signal.pretrade == null
    && signal.pretradeExecution == null && signal.capitalExecution == null;
  const inputs = fillInputs.get(key);
  const price = inputs?.price ?? "";
  const quantity = editable ? inputs?.quantity ?? String(signal.plannedQty)
    : String(signal.state === "READY" ? signal.executableQty : signal.plannedQty);
  const shares = Number(quantity);
  const fen = priceInFen(price);
  const openingBlocked = signal.blockers.some(code => openingBlockerLabels.has(code));
  const blockerText = signal.blockers.map(code => openingBlockerLabels.get(code) ?? planBlockerLabel(code)).join("；");
  const command = !openingBlocked && signal.state === "READY" && fen !== null && /^\d+$/.test(quantity)
    && shares <= signal.executableQty && (editable || shares === signal.plannedQty)
    ? simulationCommand(signal.signalId, signal.revision, shares, fen) : null;
  return { signal, key, editable, price, quantity, command, openingBlocked, blockerText };
}));
const riskCommand = computed(() => riskAction.value?.status === "RISK_EXIT"
  ? simulationCommand(riskAction.value.causeId, riskAction.value.causeRevision, riskQuantity.value) : null);
async function refresh() {
  const expected = versionKey(), sequence = ++refreshSequence, symbol = props.version.symbol;
  const [actual, state] = await Promise.all([
    props.request<DailyInventoryResource>(`/api/v1/simulation-position-inventory?symbol=${symbol}&asOfTradeDate=${day()}`),
    props.request<DailyStateView>(`/api/v1/plan-runtime/${symbol}`),
  ]);
  if (expected !== versionKey() || sequence !== refreshSequence) return;
  inventory.value = actual; runtime.value = state;
  authorityRevision.value++;
}
async function refreshCurrent() {
  if (busy.value) return;
  busy.value = true; error.value = "";
  try { await refresh(); }
  catch (cause) { error.value = cause instanceof Error ? cause.message : "当前状态不可用"; }
  finally { busy.value = false; }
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
  busy.value = true; error.value = ""; notice.value = "";
  try {
    await props.request(`/api/v1${operation.path}`, value, `daily-${selected.value}-${nonce}`);
    if (expected !== versionKey() || nonce !== commandNonce.value) return;
    await refresh();
    if (expected !== versionKey() || nonce !== commandNonce.value) return;
    commandNonce.value = crypto.randomUUID(); notice.value = "已记录并更新当前状态。";
  }
  catch (cause) { if (expected === versionKey() && nonce === commandNonce.value) error.value = cause instanceof Error ? cause.message : "登记失败"; }
  finally { busy.value = false; }
}
async function simulate(command: DailySimulationCommand | null) {
  if (!command || busy.value || (command !== riskCommand.value && !signals.value.some(row => row.command === command))) return;
  const expected = versionKey();
  const identity = JSON.stringify(command);
  const key = simulationKeys.get(identity) ?? crypto.randomUUID();
  simulationKeys.set(identity, key);
  busy.value = true; error.value = ""; notice.value = "";
  try {
    const receipt = await props.request<DailySimulationReceipt>("/api/v1/simulated-trades", command, key);
    if (expected !== versionKey()) return;
    await refresh();
    if (expected !== versionKey()) return;
    notice.value = `已一次完成模拟${receipt.side === "BUY" ? "买入" : "卖出"}${receipt.quantity}股，模拟价格${(receipt.priceFen / 100).toFixed(2)}元。`;
  } catch (cause) { if (expected === versionKey()) error.value = cause instanceof Error ? cause.message : "同步失败，请刷新当前状态后重试"; }
  finally { busy.value = false; }
}
onMounted(async () => {
  mounted = true;
  try { const contract = await props.request<{ operationSchemas: Record<string, Schema> }>("/api/v1/plan-editor-schema"); schemas.value = contract.operationSchemas; await refresh(); }
  catch (cause) { error.value = cause instanceof Error ? cause.message : "当前状态不可用"; }
  await nextTick();
  if (window.location.hash === "#daily-operations") panel.value?.scrollIntoView?.();
});
</script>
<template>
  <section id="daily-operations" ref="panel" class="daily-operations" aria-labelledby="daily-operations-title">
    <h2 id="daily-operations-title">模拟仓位与技术核验</h2>
    <p>提醒不会改变模拟仓位。在交易软件成交后，填写实际价量并同步持仓。</p>
    <p v-if="error" role="alert">{{ error }}</p><p v-if="notice" role="status">{{ notice }}</p>
    <button type="button" :disabled="busy" @click="refreshCurrent">刷新当前状态</button>
    <P3CapitalOpening v-if="capitalPolicy" :plan-version-id="version.id" :symbol="version.symbol"
      :cost-required="capitalPolicy.mode === 'OPEN_COST_CAP'" :current="currentVersion && !busy"
      :authority-revision="authorityRevision" :request="request" @refresh="refreshCurrent" />
    <dl v-if="inventory?.snapshot" class="daily-operations__inventory"><dt>模拟总持仓</dt><dd>{{ inventory.snapshot.totalQty ?? '待初始化' }}股</dd><dt>模拟CORE / TACTICAL</dt>
      <dd>{{ inventory.snapshot.coreQty ?? '待初始化' }} / {{ inventory.snapshot.tacticalQty ?? '待初始化' }}股</dd>
      <dt>可卖CORE / TACTICAL（系统计算T+1）</dt><dd>{{ inventory.snapshot.sellableCore ?? '待初始化' }} / {{ inventory.snapshot.sellableTactical ?? '待初始化' }}股</dd></dl>
    <div v-if="runtime" class="daily-runtime"><h3>{{ reminderDraftState ?? `计划当前状态：${stateLabels[runtime.status] ?? runtime.status}` }}</h3>
      <p v-if="reminderOnly && inventory?.status === 'UNSUPPORTED'" role="status">模拟库存受历史记录或存储结构兼容性限制。仅提醒规则不依赖模拟库存；是否监测仍取决于本版本的人工审核和启用状态。</p>
      <template v-if="runtime.snapshot">
        <MarketLinkageEvidence v-for="decision in runtime.snapshot.marketLinkage ?? []" :key="decision.rule_id" :decision="decision" :stale="!currentVersion || runtime.reason === 'MARKET_LINKAGE_SOURCE_CHANGED'" />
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
        <article v-for="{ signal, key, editable, price, quantity, command, openingBlocked, blockerText } in signals" :key="key" class="daily-signal">
          <h4>{{ signal.side === 'BUY' ? '计划买入' : '计划卖出' }} · {{ stateLabels[signal.state] ?? signal.state }}</h4>
          <dl class="daily-operations__inventory"><dt>条件确认日期</dt><dd>{{ signal.confirmedTradeDate }}</dd>
            <dt>执行交易日</dt><dd>{{ signal.executionDate ?? '日历待核验' }}（当天收盘过期）</dd>
            <dt>计划数量 / 已模拟</dt><dd>{{ signal.plannedQty }} / {{ signal.simulatedQty }}股</dd>
            <dt>当前可执行数量</dt><dd>{{ signal.executableQty }}股</dd></dl>
          <P2RuntimeEvidence v-if="signal.pretrade" :evidence="signal.pretrade" :execution="signal.pretradeExecution" />
          <P3CapitalAssessment v-if="signal.capitalExecution" :assessment="signal.capitalExecution" :historical="!currentVersion || signal.state === 'SIMULATED'" />
          <p v-if="signal.state === 'SIMULATED'">本笔模拟已完成，同一信号不会因刷新或重启再次增加仓位。</p>
          <p v-else-if="blockerText">模拟限制：{{ blockerText }}</p>
          <div v-if="!openingBlocked && signal.state === 'READY'" class="daily-operations__fill">
            <label>实际成交价（元）<input type="text" inputmode="decimal" placeholder="留空使用当前行情价"
              :value="price" :disabled="busy" @input="updateFill(key, 'price', $event)" /></label>
            <label>实际成交数量（股）<input type="number" min="100" step="100" :max="signal.executableQty"
              :value="quantity" :readonly="!editable" :disabled="busy" @input="updateFill(key, 'quantity', $event)" /></label>
          </div>
          <button v-if="!openingBlocked && signal.state !== 'SIMULATED'" type="button" :disabled="busy || !command"
            @click="simulate(command)">已在交易软件{{ signal.side === 'BUY' ? '买入' : '卖出' }}，同步 {{ quantity }} 股</button>
          <details><summary>查看逐组条件证据</summary><pre class="daily-operations__evidence">{{ JSON.stringify(signal.evidence, null, 2) }}</pre></details>
        </article>
        <article v-for="risk in runtime.snapshot.risks" :key="risk.kind" class="daily-risk">
          <h4>{{ risk.kind === 'ORDINARY_TECHNICAL' ? '普通技术风险' : '严重技术风险' }} · {{ stateLabels[risk.status] ?? risk.status }}</h4>
          <p>保留目标：CORE {{ risk.targetCoreQty }}股 / TACTICAL {{ risk.targetTacticalQty }}股；{{ risk.involvesCore ? '涉及CORE' : '保护CORE' }}。</p>
          <p>最早执行日期：{{ risk.earliestExecutionDate ?? '等待风险确认或交易日历' }}</p>
          <p>{{ risk.scopeEvidence }}</p><p v-if="risk.blockers.length">{{ risk.blockers.join('；') }}</p>
        </article>
        <section v-if="reminders.length" aria-label="仅提醒的独立条件" class="daily-reminders">
          <h4>独立提醒条件</h4>
          <p>这些规则只产生提醒，不创建模拟交易，也不改变模拟仓位。</p>
          <article v-for="reminder in reminders" :key="reminder.rule_id" class="daily-reminder">
            <h5>{{ reminder.alert_kind === 'RISK_ALERT' ? '风险提醒' : '条件提醒' }} {{ reminder.rule_id }} · {{ reminder.outcome === 'SATISFIED' ? '已满足' : reminder.outcome === 'MISSING_INPUT' ? '缺少输入' : '未满足' }}</h5>
            <p>{{ reminder.confirmation_kind === 'COMPLETED_BAR_CLOSE' ? '5分钟完整K线收盘确认' : '官方日线收盘确认' }} · {{ reminder.confirmed_at ?? reminder.confirmed_trade_date ?? '待确认' }}</p>
            <details><summary>查看提醒证据</summary><pre class="daily-operations__evidence">{{ JSON.stringify(reminder.evidence, null, 2) }}</pre></details>
          </article>
        </section>
        <template v-if="riskAction?.status === 'RISK_EXIT'">
          <p>当前可模拟风险减仓：CORE {{ riskAction.coreQty }}股 / TACTICAL {{ riskAction.tacticalQty }}股。</p>
          <p>暂不可模拟减仓：CORE {{ riskAction.unavailableCoreQty }}股 / TACTICAL {{ riskAction.unavailableTacticalQty }}股。买入当日不可卖，等待下一交易日结算与可交易核验。</p>
          <button type="button" :disabled="busy || !riskCommand" @click="simulate(riskCommand)">确认一次模拟风险减仓{{ riskQuantity }}股</button>
        </template>
      </template><p v-else-if="reminderDraftState">该版本尚未启用，暂不执行技术提醒监测。</p>
      <p v-else>{{ runtime.status === 'UNSUPPORTED' ? '此历史记录保留用于查看，不能转换为模拟交易。' : '等待首次完整评估' }}</p>
      <section v-if="runtime.status === 'UNSUPPORTED' && runtime.risks?.length" aria-label="保留的技术风险历史">
        <article v-for="risk in runtime.risks" :key="String(risk.kind)" class="daily-risk">
          <h4>{{ risk.kind === 'ORDINARY_TECHNICAL' ? '普通技术风险' : '严重技术风险' }} · {{ stateLabels[String(risk.status)] ?? risk.status }}</h4>
          <p>历史确认日期：{{ risk.confirmedTradeDate ?? '尚未确认' }}</p>
          <p>{{ risk.scopeEvidence }}</p>
        </article>
      </section>
    </div>
    <label for="daily-operation-kind">选择独立操作</label><select id="daily-operation-kind" v-model="selected">
      <option v-for="action in actions" :key="action.kind" :value="action.kind">{{ action.title }}</option></select>
    <template v-if="selected === 'FACT' && runtime?.snapshot?.signals.length">
      <label for="daily-fact-signal">关联现有提醒（新独立结构或信号失效核验）</label><select id="daily-fact-signal" v-model="factSignalId">
        <option value="">技术核验，不关联单笔提醒</option>
        <option v-for="signal in runtime.snapshot.signals" :key="signal.signalId" :value="signal.signalId">{{ signal.side === 'BUY' ? '计划买入' : '计划卖出' }} · {{ signal.confirmedTradeDate }}确认 · {{ stateLabels[signal.state] ?? signal.state }}</option>
      </select>
    </template>
    <ReviewedFactSelection v-if="selected === 'FACT'" v-model="factSelectionKey" :choices="factChoices" :disabled="busy || !!factSignalId" />
    <template v-if="selected === 'REASSESSMENT'">
      <label for="daily-reassessment-risk">重评技术风险</label><select id="daily-reassessment-risk" v-model="riskKind">
        <option v-for="risk in runtime?.snapshot?.risks ?? []" :key="risk.kind" :value="risk.kind">{{ risk.kind === 'ORDINARY_TECHNICAL' ? '普通技术风险' : '严重技术风险' }}</option>
      </select>
    </template>
    <PlanOperationForm v-if="schemas[selected]" :key="selected === 'FACT' ? `${selected}:${commandNonce}` : selected" :schema="schemas[selected] ?? {}" :binding="binding"
      :title="current.title" :description="current.description" :busy="busy" :operation="selected"
      :initial-values="selected === 'FACT' ? { tradeDate: day() } : {}" :hidden-fields="hiddenFields" :blocked="formBlocked" @submit="submit" />
  </section>
</template>
<style scoped>
.daily-operations { display: grid; gap: var(--space-4); }
.daily-operations__fill { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 12rem), 1fr)); gap: var(--space-2); margin-block: var(--space-2); }
.daily-operations__fill label { display: grid; gap: var(--space-1); }
.daily-operations__fill input { min-width: 0; }
.daily-operations__inventory { display: grid; grid-template-columns: minmax(10rem, 1fr) 1fr; gap: var(--space-2); }
.daily-operations__evidence { overflow: auto; max-height: 30rem; }
@media (max-width: 48rem) { .daily-operations__inventory { grid-template-columns: 1fr; } }
</style>
