"""Extract only counters from the active Codex thread and Claude CLI results."""

import json
import os
from pathlib import Path
from uuid import UUID

CODEX = ("input_tokens", "cached_input_tokens", "output_tokens", "total_tokens")
CLAUDE = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens")


def valid(data, keys):
    return isinstance(data, dict) and all(type(data.get(k)) is int and data[k] >= 0 for k in keys)


def codex(before, after):
    if not all(valid(s, CODEX) for s in (before, after)):
        return None
    vs = {k: after[k] - before[k] for k in CODEX}
    if min(vs.values()) < 0 or vs["cached_input_tokens"] > vs["input_tokens"]:
        return None
    if vs["total_tokens"] != vs["input_tokens"] + vs["output_tokens"]:
        return None
    return dict(
        input=vs["input_tokens"] - vs["cached_input_tokens"],
        cache_read=vs["cached_input_tokens"],
        output=vs["output_tokens"],
        total=vs["total_tokens"],
    )


def claude(result):
    usage = result.get("usage")
    if not valid(usage, CLAUDE):
        return None
    return dict(
        input=usage["input_tokens"],
        cache_read=usage["cache_read_input_tokens"],
        cache_write=usage["cache_creation_input_tokens"],
        output=usage["output_tokens"],
        total=sum(usage[k] for k in CLAUDE),
    )


def aggregate(rows):
    known = sum(r["total"] for r in rows if r is not None)
    missing = rows.count(None)
    return dict(known=known, missing=missing, total=None if missing else known)


def window(lines, turn=None):
    """Last active turn or the requested turn. Ignore tool messages and model text."""
    last = current = None
    for line in lines:
        if isinstance(line, bytes) and b'"event_msg"' not in line:
            continue
        try:
            obj = json.loads(line)
        except ValueError, UnicodeError:
            continue
        if not isinstance(obj, dict) or obj.get("type") != "event_msg":
            continue
        data = obj.get("payload")
        if not isinstance(data, dict):
            continue
        kind = data.get("type")
        if kind == "task_started":
            if turn and current:
                break
            current = None
            if data.get("turn_id") and (not turn or turn == data["turn_id"]):
                current = dict(turn=data["turn_id"], before=last, after=None, closed=False)
        elif kind == "token_count":
            info = data.get("info")
            raw = info.get("total_token_usage") if isinstance(info, dict) else None
            if not valid(raw, CODEX):
                continue
            # A matching first request proves a zero baseline on a new thread.
            first = info.get("last_token_usage")
            if (
                last is None
                and current
                and current["before"] is None
                and valid(first, CODEX)
                and all(first[k] == raw[k] for k in CODEX)
            ):
                current["before"] = dict.fromkeys(CODEX, 0)
            last = {
                k: raw[k] for k in (*CODEX, "reasoning_output_tokens") if type(raw.get(k)) is int
            }
            if current and not current["closed"]:
                current["after"] = last
        elif kind in ("task_complete", "turn_aborted") and current:
            if data.get("turn_id") == current["turn"]:
                current["closed"] = True
                if turn:
                    break
    return current


def thread_id():
    return os.getenv("CODEX_THREAD_ID")


def snapshot(turn=None):
    """Read only this process's thread. The session contents never enter a task prompt."""
    thread = thread_id()
    if not thread:
        return None
    try:
        thread = str(UUID(thread))
        sessions = Path(os.getenv("CODEX_HOME", Path.home() / ".codex")) / "sessions"
        files = list(sessions.glob(f"*/*/*/rollout-*-{thread}.jsonl"))
        if len(files) != 1 or files[0].is_symlink():
            return None
        with files[0].open("rb") as stream:
            item = window(stream, turn)
        if item and (turn or not item["closed"]):
            return dict(thread=thread, **item)
    except ValueError, OSError:
        pass
    return None
