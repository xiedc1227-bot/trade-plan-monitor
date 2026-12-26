<script setup lang="ts">
import { computed, shallowRef, useId } from "vue";
import type { SupplementIn } from "../../api/generated";
import { checkSupplement, readTextFile, supplementMaxChars, supplementVersion } from "./researchSupplement";

// `disabled` means the server switch is off (no import possible); `blocked` alone means busy for now.
const props = defineProps<{ symbol: string; blocked?: string | undefined; disabled?: boolean | undefined }>();
const emit = defineEmits<{ submit: [supplement: SupplementIn] }>();

const id = useId();
const text = shallowRef("");
const fileName = shallowRef("");
const fileError = shallowRef("");
const check = computed(() => checkSupplement(text.value, props.symbol));
const reason = computed(() => props.blocked || fileError.value || (check.value.ok ? "" : check.value.reason));
const state = computed(() => props.disabled ? "disabled" : props.blocked ? "busy" : "ready");
const prefix = computed(() => state.value === "disabled" ? "导入不可用" : state.value === "busy" ? "请稍候" : "无法导入");

async function choose(event: Event) {
  const target = event.target as HTMLInputElement;
  const file = target.files?.[0];
  target.value = "";
  text.value = "";
  fileName.value = "";
  fileError.value = "";
  if (!file) return;
  if (file.size > supplementMaxChars) {
    fileError.value = "文件超过 256 KB，请精简后再导入。";
    return;
  }
  try {
    const content = await readTextFile(file);
    text.value = content;
    fileName.value = file.name;
  } catch {
    fileError.value = "无法读取所选文件，请改为粘贴 JSON。";
  }
}

function edit() {
  fileName.value = "";
  fileError.value = "";
}

function submit() {
  const result = check.value;
  if (props.disabled || reason.value || !result.ok) return;
  emit("submit", result.supplement);
}
</script>

<template>
  <div class="import" data-testid="research-supplement-import" :data-state="state">
    <p class="hint">导入本机整理的公司、财务和公告资料（{{ supplementVersion }}，标的须为 {{ symbol }}）。导入时不会向供应商补取任何资料。</p>
    <label class="field">选择 JSON 文件
      <input type="file" accept="application/json,.json" :disabled="!!blocked || disabled" data-testid="supplement-file" @change="choose" />
    </label>
    <label class="field stack">或粘贴 JSON
      <textarea v-model="text" rows="6" spellcheck="false" :disabled="!!blocked || disabled" data-testid="supplement-text"
        :aria-describedby="id + '-check'" @input="edit" />
    </label>
    <div :id="id + '-check'" class="check" aria-live="polite">
      <span v-if="fileName" class="hint">已读取 {{ fileName }}</span>
      <span v-if="reason" class="gaps" data-testid="supplement-reason">{{ prefix }} · {{ reason }}</span>
      <template v-else-if="check.ok">
        <span data-testid="supplement-summary">已核对 · {{ symbol }} · {{ supplementVersion }} · {{ check.summary }}</span>
        <span v-for="note of check.notes" :key="note" class="gaps">{{ note }}</span>
      </template>
    </div>
    <button type="button" :disabled="!!reason || disabled" :aria-describedby="id + '-check'" @click="submit">导入并准备资料</button>
  </div>
</template>

<style scoped>
.import, .check { display: grid; min-width: 0; gap: var(--space-2); }
.field { display: flex; flex-wrap: wrap; min-width: 0; gap: var(--space-2); align-items: center; }
.stack { display: grid; }
.stack textarea { width: 100%; min-width: 0; box-sizing: border-box; font-family: var(--font-numeric); }
.import > button { justify-self: start; }
.hint { margin: 0; color: var(--color-text-muted); font-size: .875rem; }
.check { font-size: .875rem; }
.gaps { color: var(--color-signal-watch-amber); }
</style>
