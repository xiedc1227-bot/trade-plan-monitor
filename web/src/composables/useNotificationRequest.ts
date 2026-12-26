import { onScopeDispose, shallowRef } from "vue";
import { resolveApiFetch } from "../api/context";
import { createNotificationApi } from "../api/notificationTargets";
import { ApiClientError } from "../api/transport";

// The settings and history panels own separate request lifetimes.
export function useNotificationRequest() {
  const api = createNotificationApi(resolveApiFetch());
  const busy = shallowRef(false);
  const error = shallowRef("");
  const message = shallowRef("");
  let controller: AbortController | null = null;

  function reset() {
    controller?.abort();
    controller = null;
    busy.value = false;
    error.value = "";
    message.value = "";
  }
  onScopeDispose(reset);

  async function run<T>(work: (signal: AbortSignal) => Promise<T>, fallback: string) {
    if (busy.value) return;
    reset();
    busy.value = true;
    controller = new AbortController();
    const { signal } = controller;
    try {
      const result = await work(signal);
      if (!signal.aborted) return result;
    } catch (cause) {
      if (!signal.aborted) {
        error.value = cause instanceof ApiClientError && cause.status === 409
          ? "目标、收件范围或投递状态已变更。请刷新后重新核对。"
          : fallback;
      }
    } finally {
      if (!signal.aborted) busy.value = false;
    }
  }
  return { api, busy, error, message, reset, run };
}
