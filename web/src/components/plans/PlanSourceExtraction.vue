<script setup lang="ts">
import { computed, shallowRef, watch } from "vue";

import type {
  ConfiguredAIRuntimeView,
  DraftReviewIssue,
  PlanExtractionCommand,
  PlanExtractionView,
} from "../../api/generated";
import AIProviderSelector from "../ai/AIProviderSelector.vue";
import ExtractionEvidence from "./ExtractionEvidence.vue";
import SourceTextEditor from "./SourceTextEditor.vue";

interface Props {
  extraction?: PlanExtractionView | null;
  initialProviderId?: string | null;
  initialSourceText?: string;
  researchSource?: { symbol: string; edited: boolean; stale: boolean } | null;
  providers: readonly ConfiguredAIRuntimeView[];
  runtimeLoading?: boolean;
  submitting?: boolean;
}

interface Emits {
  resolveIssue: [issue: DraftReviewIssue];
  stopWaiting: [operationId: string];
  submitExtraction: [command: PlanExtractionCommand];
  sourceChange: [sourceText: string];
  providerChange: [providerId: string];
  discardSource: [];
}

const props = withDefaults(defineProps<Props>(), {
  extraction: null,
  initialProviderId: null,
  initialSourceText: "",
  runtimeLoading: false,
  submitting: false,
});
const emit = defineEmits<Emits>();
defineSlots<{
  extractedDraft?(props: {
    extraction: PlanExtractionView;
    resolvedIssueKeys: readonly string[];
    sourceText: string;
  }): unknown;
}>();

const selectedProviderId = shallowRef<string | null>(
  initialProviderId(props.providers, props.initialProviderId),
);
const sourceText = shallowRef(props.initialSourceText);
watch(() => props.initialSourceText, value => { if (sourceText.value !== value) sourceText.value = value; });
watch(sourceText, value => emit("sourceChange", value), { flush: "sync" });
const resolvedIssueKeys = shallowRef<readonly string[]>([]);
const reviewedSourceText = shallowRef<string | null>(
  props.extraction === null ? null : props.initialSourceText,
);
const submittedSourceText = shallowRef<string | null>(null);
const awaitingNewExtraction = shallowRef(false);
const extractionIdAtSubmit = shallowRef<string | null>(null);
const selectedProvider = computed(() =>
  props.providers.find((provider) => provider.providerId === selectedProviderId.value),
);
const providerEnabled = computed(
  () =>
    selectedProvider.value !== undefined &&
    selectedProvider.value.enabled &&
    selectedProvider.value.configured,
);
const providerInputLimit = computed(() => selectedProvider.value?.maxInputChars ?? 200_000);

const extractionBusy = computed(
  () =>
    awaitingNewExtraction.value ||
    props.submitting ||
    props.extraction?.status === "QUEUED" ||
    props.extraction?.status === "RUNNING",
);
const reviewStale = computed(
  () =>
    (props.extraction?.status === "SUCCEEDED" || props.extraction?.status === "INVALID_OUTPUT") &&
    (awaitingNewExtraction.value ||
      (reviewedSourceText.value !== null && sourceText.value !== reviewedSourceText.value)),
);

watch(
  () => [props.providers, props.initialProviderId] as const,
  ([providers, preferred]) => {
    if (
      (preferred === null || selectedProviderId.value === preferred) &&
      selectedProviderId.value !== null &&
      providers.some(
        (provider) =>
          provider.providerId === selectedProviderId.value &&
          provider.enabled &&
          provider.configured,
      )
    ) {
      return;
    }
    selectedProviderId.value = initialProviderId(providers, preferred);
  },
);

watch(
  () => props.extraction?.id,
  (operationId) => {
    resolvedIssueKeys.value = [];
    if (
      awaitingNewExtraction.value &&
      operationId !== undefined &&
      operationId !== extractionIdAtSubmit.value
    ) {
      reviewedSourceText.value = submittedSourceText.value;
      awaitingNewExtraction.value = false;
      submittedSourceText.value = null;
    } else if (!awaitingNewExtraction.value && operationId !== undefined) {
      reviewedSourceText.value = sourceText.value;
    }
  },
);

watch(
  () => props.submitting,
  (submitting, wasSubmitting) => {
    if (
      wasSubmitting &&
      !submitting &&
      awaitingNewExtraction.value
    ) {
      awaitingNewExtraction.value = false;
      submittedSourceText.value = null;
    }
  },
);

function initialProviderId(
  providers: readonly ConfiguredAIRuntimeView[],
  preferred: string | null,
): string | null {
  if (
    preferred !== null &&
    providers.some(
      (provider) =>
        provider.providerId === preferred && provider.enabled && provider.configured,
    )
  ) {
    return preferred;
  }
  return (
    providers.find((provider) => provider.enabled && provider.configured)?.providerId ?? null
  );
}

function submitExtraction(): void {
  const provider = selectedProvider.value;
  if (
    props.runtimeLoading ||
    props.researchSource?.stale ||
    extractionBusy.value ||
    provider === undefined ||
    !provider.enabled ||
    !provider.configured ||
    exceedsUnicodeCharacterLimit(sourceText.value, provider.maxInputChars) ||
    sourceText.value.trim().length === 0
  ) {
    return;
  }
  const submittedSource = sourceText.value;
  awaitingNewExtraction.value = true;
  extractionIdAtSubmit.value = props.extraction?.id ?? null;
  submittedSourceText.value = submittedSource;
  emit("submitExtraction", {
    expectedRevision: provider.revision ?? 0,
    providerId: provider.providerId,
    sourceText: submittedSource,
  });
}

function exceedsUnicodeCharacterLimit(value: string, maximum: number): boolean {
  let count = 0;
  for (const _character of value) {
    count += 1;
    if (count > maximum) {
      return true;
    }
  }
  return false;
}

function stopWaiting(): void {
  if (props.extraction?.status === "QUEUED" || props.extraction?.status === "RUNNING") {
    emit("stopWaiting", props.extraction.id);
  }
}

function resolveIssue(issue: DraftReviewIssue): void {
  const key = `${issue.kind}:${issue.path}`;
  if (!resolvedIssueKeys.value.includes(key)) {
    resolvedIssueKeys.value = Object.freeze([...resolvedIssueKeys.value, key]);
  }
  emit("resolveIssue", issue);
}
</script>

<template>
  <section class="plan-workbench" aria-labelledby="plan-workbench-title">
    <header class="plan-workbench__header">
      <div>
        <h2 id="plan-workbench-title" class="plan-workbench__title">粘贴原文并提取候选</h2>
      </div>
      <p class="plan-workbench__boundary">草稿隔离 · 不自动启用</p>
    </header>

    <p class="plan-workbench__intro">
      选择已配置供应商，粘贴计划原文，并逐项核对证据、不确定项和遗漏。后端计划契约与确定性校验始终是权威来源。
    </p>

    <div v-if="researchSource" class="plan-workbench__import" data-testid="research-source">
      <p role="status">
        {{ researchSource.symbol }} · {{ researchSource.edited ? "人工编辑" : "投研建议 A 段" }}。
        <template v-if="researchSource.stale">本次带入已保存或模型已变化。如需再次提取，请重新带入。</template>
        <template v-else-if="researchSource.edited">请重新提取，核对原文与规则差异后手动保存。</template>
        <template v-else>提取与预览一致后自动保存未启用草稿。</template>
      </p>
      <button type="button" :disabled="extractionBusy" @click="emit('discardSource')">清空并改为手工粘贴</button>
    </div>
    <div class="plan-workbench__grid">
      <AIProviderSelector
        :disabled="extractionBusy || runtimeLoading"
        :loading="runtimeLoading"
        :providers="providers"
        :selected-provider-id="selectedProviderId"
        @select="selectedProviderId = $event; emit('providerChange', $event)"
      />

      <SourceTextEditor
        v-model="sourceText"
        :busy="extractionBusy"
        :cancellable="extraction?.status === 'QUEUED' || extraction?.status === 'RUNNING'"
        :disabled="extractionBusy || !!researchSource?.stale || (!providerEnabled && !runtimeLoading)"
        :submit-disabled="!providerEnabled || runtimeLoading || !!researchSource?.stale"
        :max-chars="providerInputLimit"
        @cancel="stopWaiting"
        @submit="submitExtraction"
      />
    </div>

    <ExtractionEvidence
      v-if="extraction && !reviewStale"
      :extraction="extraction"
      :source-text="sourceText"
      :retry-disabled="extractionBusy || !!researchSource?.stale"
      :resolved-issue-keys="resolvedIssueKeys"
      @resolve-issue="resolveIssue"
      @retry="submitExtraction"
    />

    <slot
      v-if="extraction?.status === 'SUCCEEDED' && !reviewStale"
      name="extractedDraft"
      :extraction="extraction"
      :resolved-issue-keys="resolvedIssueKeys"
      :source-text="sourceText"
    />

    <p
      v-else-if="reviewStale"
      class="plan-workbench__stale-review"
      data-testid="stale-extraction-review"
      role="alert"
    >
      原文已在提取后修改，旧证据已停止展示；请重新提交提取后再继续审核。
    </p>

    <p v-else-if="!extraction" class="plan-workbench__empty">
      尚未提交提取任务。AI 只生成待审核草稿，不会创建启用命令。
    </p>
  </section>
</template>

<style scoped>
.plan-workbench {
  display: grid;
  gap: var(--space-6);
  max-width: 90rem;
  margin: 0 auto;
}

.plan-workbench__header {
  display: flex;
  gap: var(--space-4);
  align-items: flex-end;
  justify-content: space-between;
  padding-block-end: var(--space-4);
  border-block-end: var(--border-technical);
}

.plan-workbench__title,
.plan-workbench__boundary,
.plan-workbench__intro,
.plan-workbench__empty,
.plan-workbench__stale-review {
  margin: 0;
}

.plan-workbench__title {
  font-size: 1.125rem;
  line-height: 1.4;
}

.plan-workbench__boundary {
  padding: var(--space-2) var(--space-3);
  color: var(--color-signal-risk-vermilion);
  font-family: var(--font-numeric);
  border: 0.0625rem solid var(--color-signal-risk-vermilion);
  border-radius: var(--radius-control);
  font-size: .6875rem;
}

.plan-workbench__intro,
.plan-workbench__empty {
  color: var(--color-text-muted);
  font-size: .8125rem;
}

.plan-workbench__grid {
  display: grid;
  grid-template-columns: minmax(18rem, 0.8fr) minmax(22rem, 1.2fr);
  gap: var(--space-6);
  align-items: start;
}

.plan-workbench__import {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--space-3);
  padding: var(--space-3);
  border: var(--border-technical);
}
.plan-workbench__import p { margin: 0; }

.plan-workbench__empty,
.plan-workbench__stale-review {
  padding: var(--space-6);
  background: var(--color-surface-graphite);
  border: var(--border-technical);
  border-inline-start: 0.25rem solid var(--color-border-quiet);
}

.plan-workbench__stale-review {
  color: var(--color-text-mineral);
  border-inline-start-color: var(--color-signal-risk-vermilion);
}

@media (max-width: 63.999rem) {
  .plan-workbench__grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 47.999rem) {
  .plan-workbench__header {
    align-items: flex-start;
    flex-direction: column;
  }
}
</style>
