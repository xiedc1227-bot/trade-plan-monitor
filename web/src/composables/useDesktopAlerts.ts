import { onScopeDispose, shallowRef, watch, type InjectionKey } from "vue";
import type { AlertApi, PublicAlertView } from "../api/alerts";

export const desktopAlertsKey: InjectionKey<ReturnType<typeof useDesktopAlerts>> = Symbol("desktop-alerts");

type DesktopOptions = {
  sequence: () => number | null;
  list: AlertApi["listAlerts"];
  open: (offset: number) => void;
};

/** Only an explicit click in this tab can enable notifications. Start at the current snapshot. */
export function useDesktopAlerts({ sequence, list, open }: DesktopOptions) {
  const enabled = shallowRef(false);
  const requesting = shallowRef(false);
  const notice = shallowRef("");
  const shown = new Set<Notification>();
  let cursor: number | null = null;
  let disposed = false;
  let pending: AbortController | null = null;

  function disable(reason = "") {
    enabled.value = false;
    notice.value = reason;
    cursor = null;
    pending?.abort();
    for (const notification of shown) notification.close();
    shown.clear();
  }
  onScopeDispose(() => { disposed = true; disable(); });

  async function toggle() {
    if (requesting.value) return;
    if (enabled.value) { disable(); return; }
    requesting.value = true;
    try {
      if (typeof Notification === "undefined") {
        disable("浏览器不支持桌面通知，请继续查看应用内提醒。");
        return;
      }
      const permission = Notification.permission === "default"
        ? await Notification.requestPermission() : Notification.permission;
      if (disposed) return;
      if (permission !== "granted") {
        disable("未获得桌面通知权限，请继续查看应用内提醒。");
        return;
      }
      cursor = sequence();
      enabled.value = true;
      notice.value = "";
    } catch { disable("无法开启桌面通知，请继续查看应用内提醒。"); }
    finally { requesting.value = false; }
  }

  function announce(item: PublicAlertView, offset: number) {
    if (!item.currentActionable || item.acknowledgedAt != null) return;
    try {
      const notification = new Notification("交易计划监控", {
        body: "有新提醒，请打开提醒中心核对当前状态。", tag: item.eventId,
      });
      shown.add(notification);
      notification.onclose = () => shown.delete(notification);
      notification.onerror = () => disable("桌面通知未能送达，请继续查看应用内提醒。");
      notification.onclick = () => {
        if (!enabled.value || !shown.has(notification)) return;
        notification.close();
        open(offset);
      };
    } catch { disable("无法发送桌面通知，请继续查看应用内提醒。"); }
  }

  watch(sequence, async (latest, _, onCleanup) => {
    if (!enabled.value || latest == null) return;
    if (cursor == null) { cursor = latest; return; }
    if (latest <= cursor) return;
    const after = cursor;
    const controller = new AbortController();
    pending = controller;
    onCleanup(() => controller.abort());
    const read = (offset: number, limit: number) => list({
      offset, limit, startAt: null, endAt: null, acknowledged: null, signalType: null, symbol: null,
    }, { signal: controller.signal });
    try {
      // The outbox and monitor share an ascending sequence. Walk back until the last
      // processed event so concurrent arrivals cannot shift earlier rows out of view.
      const first = await read(0, 1);
      if (controller.signal.aborted) return;
      const matches: { item: PublicAlertView; offset: number }[] = [];
      let end = first.total;
      while (end > 0) {
        const limit = Math.min(100, end);
        const offset = end - limit;
        const page = end === 1 ? first : await read(offset, limit);
        if (controller.signal.aborted) return;
        const rows = page.items ?? [];
        if (rows.length !== limit) throw new Error("Alert page changed");
        for (let index = rows.length - 1; index >= 0; index--) {
          const item = rows[index]!;
          if (item.sequence > after && item.sequence <= latest) matches.push({ item, offset: offset + index });
        }
        if (rows[0]!.sequence <= after) break;
        end = offset;
      }
      for (const { item, offset } of matches.reverse()) {
        if (item.sequence <= cursor) continue;
        cursor = item.sequence;
        announce(item, offset);
        if (!enabled.value) return;
      }
      cursor = latest;
      notice.value = "";
    } catch {
      if (!controller.signal.aborted) notice.value = "桌面通知同步暂不可用，请查看应用内提醒。";
    }
  });
  return { enabled, requesting, notice, toggle };
}
