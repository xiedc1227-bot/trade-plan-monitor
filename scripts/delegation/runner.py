"""Narrow, non-interactive Claude Code transport. Never persist the raw result."""

import json
import os
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

from . import meter

HOST = "https://api.anthropic.com"


def environment(endpoint, home):
    settings = Path.home() / ".claude" / "settings.json"
    configured = {}
    if settings.is_file():
        configured = json.loads(settings.read_text(encoding="utf-8-sig")).get("env", {})
    allowed = {
        "PATH",
        "USERPROFILE",
        "HOME",
        "SYSTEMROOT",
        "WINDIR",
        "TEMP",
        "TMP",
        "APPDATA",
        "LOCALAPPDATA",
        "COMSPEC",
        "PATHEXT",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "LANG",
        "LC_ALL",
        "TMPDIR",
    }
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    for key in ("ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL"):
        value = os.environ.get(key) or configured.get(key)
        if value:
            env[key] = value
    actual = env.get("ANTHROPIC_BASE_URL", HOST).rstrip("/")
    parsed = urlsplit(actual)
    if (
        not parsed.hostname
        or parsed.scheme != "https"
        or parsed.username is not None
        or parsed.query
        or parsed.fragment
        or actual != endpoint.rstrip("/")
    ):
        raise ValueError("Configured endpoint differs from the approved HTTPS endpoint")
    if not (env.get("ANTHROPIC_AUTH_TOKEN") or env.get("ANTHROPIC_API_KEY")):
        raise ValueError("Missing Claude API credentials in environment or user settings")
    return dict(
        env,
        CLAUDE_CONFIG_DIR=str(home),
        CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
        CLAUDE_CODE_MAX_RETRIES="2",
    )


def invoke(work, prompt, session, resume, endpoint, timeout):
    env = environment(endpoint, work.parent / "session")
    tools = "Read,Edit,Write"
    command = [
        "claude",
        "-p",
        "--output-format",
        "json",
        "--restricted",
        "--safe-mode",
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--permission-mode",
        "dontAsk",
        "--tools",
        tools,
        "--allowedTools",
        tools,
        "--resume" if resume else "--session-id",
        session,
    ]
    try:
        job = subprocess.run(
            command, cwd=work, env=env, input=prompt.encode(), capture_output=True, timeout=timeout
        )
    except subprocess.TimeoutExpired:
        return dict(ok=False, error="timeout", usage=None)
    except OSError:
        return dict(ok=False, error="launch_failed", usage=None)
    try:
        result = json.loads(job.stdout)
        if not isinstance(result, dict) or result.get("type") != "result":
            raise ValueError
    except ValueError, UnicodeError:
        return dict(ok=False, error="invalid_result", exit=job.returncode, usage=None)
    ok = (
        job.returncode == 0
        and result.get("is_error") is False
        and result.get("session_id") == session
        and not result.get("permission_denials")
    )
    return dict(
        ok=ok,
        exit=job.returncode,
        turns=result.get("num_turns"),
        error=None if ok else "cli_error_or_denied",
        usage=meter.claude(result),
    )
