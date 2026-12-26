<script setup lang="ts">
import { computed } from "vue";
import { segmentReportText, type ValueFact } from "./reportValues";

const props = defineProps<{ text: string; facts: ValueFact[]; indices: Map<string, number> }>();
const emit = defineEmits<{ reveal: [id: string] }>();
const segments = computed(() => segmentReportText(props.text, props.facts));
function describe(fact: ValueFact) {
  return `${fact.label} ${fact.value} · ${fact.date} · 证据 ${(props.indices.get(fact.evidenceId) ?? 0) + 1}`;
}
</script>

<template>
  <span class="report-text">
    <template v-for="(part, i) in segments" :key="i">
      <button v-if="part.fact" type="button" class="fact" data-testid="report-fact" :title="describe(part.fact)"
        :aria-label="describe(part.fact)" @click="emit('reveal', part.fact.evidenceId)">{{ part.text }}</button>
      <span v-else-if="part.masked" class="masked" data-testid="report-masked">{{ part.text }}</span>
      <template v-else>{{ part.text }}</template>
    </template>
  </span>
</template>

<style scoped>
.fact { display: inline; padding: 0 var(--space-1); font: inherit; font-family: var(--font-numeric);
  color: var(--color-signal-info-cyan); background: none; border: 0; text-decoration: underline dotted; cursor: pointer; }
.masked { color: var(--color-signal-watch-amber); }
</style>
