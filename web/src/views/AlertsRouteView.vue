<script setup lang="ts">
import { computed, inject, shallowRef, watch } from "vue";
import { routeLocationKey } from "vue-router";
import { runtimeContextKey } from "../runtime-status/context";

import type { AlertPage } from "../api/generated";
import { createAlertApi, type AlertApi, type AlertListRequest } from "../api/alerts";
import { useMonitorStore, type MonitorEventEnvelope } from "../stores/monitor";
import AlertsView from "./AlertsView.vue";
import type { AlertOperations, AlertQuery } from "./AlertsView.vue";

interface Props {
  readonly api?: AlertApi;
}

const props = defineProps<Props>();
const api = props.api ?? createAlertApi();
const monitor = useMonitorStore();
const runtime = inject(runtimeContextKey, null);
const route = inject(routeLocationKey, null);
const alertOffset = computed(() => {
  const raw = route?.query.alertOffset;
  const offset = typeof raw === "string" ? Number(raw) : 0;
  return Number.isSafeInteger(offset) && offset >= 0 && offset < 10_000 ? offset : 0;
});
const initialPage = shallowRef<AlertPage | null>(null);
const initialLoading = shallowRef(true);
const emptyLiveEvents = Object.freeze([]) as readonly MonitorEventEnvelope[];
const defaultQuery: AlertQuery = Object.freeze({
  acknowledged: null,
  endAt: null,
  limit: 20,
  offset: 0,
  signalType: null,
  startAt: null,
  symbol: null,
});
const operations: AlertOperations = Object.freeze({
  acknowledgeAlert: (
    { command, idempotencyKey }: Parameters<AlertOperations["acknowledgeAlert"]>[0],
  ) => api.acknowledgeAlert(command, idempotencyKey),
  listAlerts: (query: AlertQuery) => api.listAlerts(query as AlertListRequest),
});
const liveEvents = computed<readonly MonitorEventEnvelope[]>(() => {
  const latest = monitor.lastEvent as MonitorEventEnvelope | null;
  return latest === null ? emptyLiveEvents : Object.freeze([latest]);
});

watch(alertOffset, async (offset, _, onCleanup) => {
  const controller = new AbortController();
  onCleanup(() => controller.abort());
  initialLoading.value = true;
  try {
    const page = await api.listAlerts({ ...defaultQuery, offset }, {
      signal: controller.signal,
    });
    if (!controller.signal.aborted) initialPage.value = page;
  } catch {
    if (!controller.signal.aborted) initialPage.value = null;
  } finally {
    if (!controller.signal.aborted) initialLoading.value = false;
  }
}, { immediate: true });

</script>

<template>
  <AlertsView
    :initial-loading="initialLoading"
    :initial-page="initialPage"
    :alert-refresh-revision="runtime ? 0 : monitor.alertRefreshRevision"
    :snapshot-sequence="runtime?.store.snapshot?.sequence ?? null"
    :live-events="runtime ? emptyLiveEvents : liveEvents"
    :operations="operations"
  />
</template>
