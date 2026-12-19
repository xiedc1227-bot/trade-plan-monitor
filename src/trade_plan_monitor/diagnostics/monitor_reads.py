"""Small, payload-free failure records independent of optional full read tracing."""

import logging
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic, time_ns

_LOG = logging.getLogger(__name__)
_SOURCE = ContextVar("monitor_read_source", default=("internal", "-"))
_HTTP_READ = ContextVar("monitor_http_read", default=None)
_ROUTES = {"/api/v1/dashboard": "dashboard", "/api/v1/health": "health"}


@contextmanager
def read_origin(path=None, *, request_id="-"):
    """Only accept the server-issued request ID. Never log a path or query string."""
    source = "heartbeat" if path is None else _ROUTES.get(path, "other")
    observation = MonitorReadObservation() if path in _ROUTES else None
    if observation:
        observation.enter("http_dispatch")
    token = _SOURCE.set((source, request_id))
    read_token = _HTTP_READ.set(observation)
    try:
        yield observation
    finally:
        _HTTP_READ.reset(read_token)
        _SOURCE.reset(token)


class MonitorReadObservation:
    def __init__(self):
        self.started = self.stage_started = monotonic()
        self.attempt = 0
        self.stage = "admission"
        self.rejections = []
        self.transitions = []
        self.turn_wait = "-"
        self.reported = False

    @classmethod
    def start_read(cls):
        """Share the request record with the HTTP boundary, never across observers."""
        read = _HTTP_READ.get() or cls()
        read.enter("admission")
        return read

    def waited(self, outcome):
        self.turn_wait = f"{outcome}:{round((monotonic() - self.stage_started) * 1000)}ms"

    def rejected(self, fields, before=None, after=None):
        """Record categories only, including a prior attempt lost before a timeout."""
        self.rejections.append(f"{self.attempt}:{','.join(fields)}")
        states = {"STARTING", "SCHEDULED", "WORKING", "STALLED", "STOPPED"}
        pair = [getattr(item, "state", None) for item in (before, after)]
        self.transitions.append(">".join(
            s if type(s) is str and s in states else "-" for s in pair
        ))
        try:
            _LOG.debug("monitor_read_rejected source=%s changes=%s",
                       _SOURCE.get()[0], self.rejections[-1])
        except Exception:
            pass

    def enter(self, stage):
        self.stage = stage
        self.stage_started = monotonic()

    def failure(self, reason, verifier, outstanding):
        # A broken diagnostic sink must never mask the original read error.
        if self.reported:
            return
        try:
            now = monotonic()
            source, request_id = _SOURCE.get()
            stats = verifier.snapshot() if verifier is not None else {}
            _LOG.warning(
                "monitor_read_failed source=%s request_id=%s stage=%s reason=%s "
                "at_epoch_ms=%d attempt=%d elapsed_ms=%d stage_ms=%d outstanding=%s "
                "index_reads=%d queued=%d retained_bytes=%d budget_fallbacks_total=%d "
                "changes=%s states=%s turn_wait=%s",
                source, request_id, self.stage, reason, time_ns() // 1_000_000, self.attempt,
                round((now - self.started) * 1000), round((now - self.stage_started) * 1000),
                outstanding if outstanding is not None else "-", stats.get("active_calls", 0),
                stats.get("queued_owners", 0),
                stats.get("retained_bytes", 0), stats.get("budget_fallbacks", 0),
                "|".join(self.rejections) or "-", "|".join(self.transitions) or "-", self.turn_wait,
            )
            self.reported = True
        except Exception:
            pass
