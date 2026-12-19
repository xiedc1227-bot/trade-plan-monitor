import { computed, onBeforeUnmount, shallowRef, watch } from "vue";
import type { RuntimeHealthV2Response, RuntimeStatusView } from "../api/generated-runtime-status";
import { shanghaiDateTimeKey } from "../api/shanghaiTime";
import type { RuntimeContext } from "./context";

const REFRESH_MS = 60_000;
const TIMEOUT_MS = 20_000;

// Progress timestamps change on ordinary heartbeats and do not invalidate the resource sample.
function resourceState(status: RuntimeStatusView | null) {
  return status && JSON.stringify([
    status.lifecycle, status.mode, status.reasonCode, status.coordinator.state === "STALLED",
    status.scopes.map(scope => [scope.scopeKey, scope.status, scope.reasonCode]),
  ]);
}

/** Display-only resource checks never update the monitor store or satisfy command preflights. */
export function useHealthResources({ api, store }: RuntimeContext) {
  const health = shallowRef<RuntimeHealthV2Response | null>(null);
  const error = shallowRef<string | null>(null);
  const loading = shallowRef(false);
  const historical = computed(() => loading.value || !!error.value || !!store.error || store.transport !== "LIVE");
  let pending: AbortController | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;

  function cancel() {
    clearTimeout(timer);
    pending?.abort();
    pending = undefined;
    loading.value = false;
  }

  async function refresh() {
    cancel();
    const controller = new AbortController();
    pending = controller;
    loading.value = true;
    error.value = null;
    timer = setTimeout(() => {
      cancel();
      error.value = "系统资源读取超时，将在下次收到监控状态时重试。";
    }, TIMEOUT_MS);
    try {
      const sample = await api.getHealth(controller.signal);
      if (controller.signal.aborted) return;
      if ((store.snapshot && sample.runtimeGeneration !== store.snapshot.runtimeGeneration) ||
          (health.value && shanghaiDateTimeKey(sample.observedAt) < shanghaiDateTimeKey(health.value.observedAt))) {
        error.value = "系统资源与监控进程或上次核验时间不符，资源状态待核验。";
        return;
      }
      health.value = sample;
    } catch {
      if (!controller.signal.aborted) error.value = "系统资源暂不可用，将在下次收到监控状态时重试。";
    } finally {
      if (!controller.signal.aborted) {
        clearTimeout(timer);
        pending = undefined;
        loading.value = false;
        if (!error.value) timer = setTimeout(refresh, REFRESH_MS);
      }
    }
  }

  watch([() => store.snapshot, () => resourceState(store.runtimeStatus), () => store.transport, () => store.observedAt],
    ([snapshot, state, transport, at], [previous, previousState, from, previousAt]) => {
      const replaced = snapshot && ((previous && previous.runtimeGeneration !== snapshot.runtimeGeneration) ||
        (health.value && health.value.runtimeGeneration !== snapshot.runtimeGeneration));
      if (replaced) health.value = null;
      if (transport === "RELOAD_REQUIRED" || (previous && (transport === "RECONNECTING" || transport === "DISCONNECTED"))) {
        cancel();
        return;
      }
      // The initial dashboard and first heartbeat share the mount read, in flight or complete.
      const reconnected = previous && (from === "RECONNECTING" || from === "DISCONNECTED");
      const changed = previous && (previous.sequence !== snapshot?.sequence || previousState !== state);
      const retry = error.value && (snapshot !== previous || at !== previousAt);
      if (!from || replaced || reconnected || changed || retry) void refresh();
    }, { immediate: true });
  onBeforeUnmount(cancel);
  return { health, loading, error, historical };
}
