"""Owner-loop checks for a single monitoring read. No storage or scheduler mutations."""

import asyncio
from time import monotonic

from trade_plan_monitor.runtime.status_authority import RuntimeReadAuthority

_AUTHORITY_FIELDS = (
    "token", "generation", "configuration_revision", "lifecycle", "block_reason",
    "standby_reason", "owner_absent", "plans", "dependencies",
)
# Leave most of the original lease for the second full read, even near timeout.
_MAX_TURN_WAIT = 1.5


def authority_changes(before, after, identity, identity_after):
    """Compare every read fence and expose only fixed field names to diagnostics."""
    if type(after) is not RuntimeReadAuthority:
        return ("authority",)
    changed = [
        name for name in _AUTHORITY_FIELDS if getattr(after, name) != getattr(before, name)
    ]
    previous, current = before.progress, after.progress
    if (previous and previous.state) != (current and current.state):
        changed.append("progress_state")
    if "token" in changed and previous and current and (
        previous.monotonic_bounds != current.monotonic_bounds
        or previous.last_progress_at != current.last_progress_at
    ):
        changed.append("progress")
    if identity != identity_after:
        changed.append("activation")
    return tuple(changed)


def _same_due_turn(progress, current):
    """A delayed scheduled step inherits its original deadline as it begins work."""
    if not (progress and current and progress.state == "SCHEDULED" and current.state == "STALLED"):
        return False
    if (current.runtime_generation != progress.runtime_generation
            or current.last_progress_at != progress.last_progress_at):
        return False
    original, bounds = progress.monotonic_bounds, current.monotonic_bounds
    return bool(original and original[0] is not None and bounds
                and bounds[0] == original[0] and bounds[1] in (original[1], None))


def due_progress_retry(previous, current, changes):
    """Concurrent readers may first see either the overdue step or its due successor."""
    if not (previous and current and previous.state == "SCHEDULED"
            and previous.runtime_generation == current.runtime_generation):
        return False
    if not set(changes) <= {"token", "progress_state", "progress"}:
        return False
    if _same_due_turn(previous, current):
        return True
    return ("progress" in changes and current.state in {"SCHEDULED", "STALLED"}
            and current.next_wake_at is not None and current.next_wake_at <= current.observed_at)


def _pending_turn(previous, current, remaining):
    """A probe only decides when to recapture, never which result to return."""
    if not current or current.runtime_generation != previous.runtime_generation:
        return False
    if current.state not in {"SCHEDULED", "STALLED"}:
        return False
    if _same_due_turn(previous, current):
        return True
    bounds = current.monotonic_bounds
    if not bounds or bounds[1] is None:
        return False
    # The observation can cross the projected deadline before the owner's
    # monotonic clock. Seeing the very same scheduled record is not a wake.
    if (bounds == previous.monotonic_bounds
            and current.last_progress_at == previous.last_progress_at):
        return True
    # A completion may immediately arm another due step. Do not spend the
    # last attempt in the gap between those two steps.
    return (current.next_wake_at is not None
            and (current.next_wake_at - current.observed_at).total_seconds() <= remaining)


async def yield_to_due_progress(progress, probe, lease):
    """Wait within the original lease. A real stall still gets a full read-only capture."""
    start = monotonic()
    budget = _MAX_TURN_WAIT
    if lease:
        lease.check()
        budget = min(budget, (lease.deadline - start) / 3)
    limit = start + budget
    # A zero-delay yield can run ahead of the timer which wakes the coordinator.
    delay = 0.001
    while True:
        if lease:
            lease.check()
        remaining = limit - monotonic()
        if remaining <= 0:
            return "limit"
        await asyncio.sleep(min(delay, remaining))
        if probe is None or progress.state != "SCHEDULED":
            return "yield"
        if lease:
            lease.check()
        if not _pending_turn(progress, probe(), limit - monotonic()):
            return "changed"
        delay = min(delay * 2, 0.02)
