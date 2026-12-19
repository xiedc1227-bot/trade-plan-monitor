import { onScopeDispose } from "vue";

/** Share only an invalidation hint. Every recipient must reread its own server state. */
export function useTradeInvalidation(invalidate: (symbol: string | null) => void) {
  if (typeof window === "undefined") return () => {};
  let channel: BroadcastChannel | undefined;
  const resume = () => invalidate(null);
  const restore = (event: PageTransitionEvent) => { if (event.persisted) resume(); };
  try {
    channel = new window.BroadcastChannel("trade-plan-monitor:trade-confirmed:v1");
    channel.onmessage = ({ origin, data }) => {
      if (origin === window.location.origin && typeof data === "string" && /^\d{6}\.(SH|SZ|BJ)$/.test(data))
        invalidate(data);
    };
  } catch {
    window.addEventListener("focus", resume);
  }
  window.addEventListener("pageshow", restore);
  onScopeDispose(() => {
    channel?.close();
    window.removeEventListener("focus", resume);
    window.removeEventListener("pageshow", restore);
  });
  return (symbol: string) => {
    try { channel?.postMessage(symbol); }
    catch { /* A closed channel cannot change an already verified receipt. */ }
  };
}
