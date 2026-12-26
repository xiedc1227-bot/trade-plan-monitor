"""One local ledger per project. Persist attempts before invoking external tools."""

import json
import sqlite3
from datetime import UTC, datetime

from . import meter


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def connect(folder):
    db = sqlite3.connect(folder / "ledger.sqlite3")
    db.execute("CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY COLLATE NOCASE, data TEXT)")
    db.execute("BEGIN IMMEDIATE")
    return db


def tasks(db):
    return [json.loads(row[0]) for row in db.execute("SELECT data FROM tasks ORDER BY rowid")]


def save(db, task):
    db.execute(
        "INSERT INTO tasks VALUES (?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
        (task["id"], json.dumps(task, ensure_ascii=False)),
    )
    db.commit()


def start(db, task):
    snap = meter.snapshot()
    if snap:
        for other in reversed(tasks(db)):
            if other.get("thread") != snap["thread"]:
                continue
            if "finished" not in other:
                raise ValueError("Finish the active task in this Codex thread first")
            if other.get("turn") == snap["turn"]:
                # The next task now owns the tail of the turn.
                other["fixed"] = True
                snap["before"] = other.get("after")
            elif not other.get("fixed"):
                sample(other)
            db.execute("UPDATE tasks SET data=? WHERE id=?", (json.dumps(other), other["id"]))
            break
        task.update(thread=snap["thread"], turn=snap["turn"], before=snap["before"])
    task.update(status="active", started=now(), attempts=[], checks=[])
    save(db, task)


def sample(task):
    if not task.get("thread") or task.get("fixed"):
        return
    snap = meter.snapshot(task["turn"])
    if snap and snap["thread"] == task["thread"]:
        task["after"] = snap["after"]
        task["fixed"] = snap["closed"]


def report(task):
    calls = task["attempts"]
    usage = [r.get("usage") for r in calls]
    codex = meter.codex(task.get("before"), task.get("after"))
    return dict(
        id=task["id"],
        risk=task["risk"],
        direct=task["direct"],
        status=task["status"],
        started=task["started"],
        finished=task.get("finished"),
        commit=task.get("commit"),
        pushed=bool(task.get("pushed")),
        checks=[r["exit"] for r in task["checks"]],
        attempts=calls,
        claude=meter.aggregate(usage),
        codex=codex,
        settled=bool(task.get("fixed")),
        **meter.aggregate([codex, *usage]),
    )


def markdown(rows, zh):
    def number(value):
        return str(value) if value is not None else ("未知" if zh else "unknown")

    title = "开发任务用量" if zh else "Development task usage"
    header = (
        "任务 | 状态 | Claude 调用 | Claude | Codex | 已知小计 | 合计 | 采样结束"
        if zh
        else "Task | Status | Claude calls | Claude | Codex | Known | Total | Settled"
    )
    lines = ["# " + title, "", "| " + header + " |", "|" + "---|" * 8]
    for row in rows:
        fields = [
            row["id"],
            row["status"],
            len(row["attempts"]),
            row["claude"]["total"],
            (row["codex"] or {}).get("total"),
            row["known"],
            row["total"],
            row["settled"],
        ]
        lines.append("| " + " | ".join(map(number, fields)) + " |")
    lines.extend(
        [
            "",
            "## 分项用量" if zh else "## Usage details",
            "",
            "| ID | Agent | input | cache_read | cache_write | output | total |",
            "|---|---|---|---|---|---|---|",
        ]
    )
    for row in rows:
        entries = [("Codex", row["codex"])]
        entries.extend((f"Claude {i}", r.get("usage")) for i, r in enumerate(row["attempts"], 1))
        for label, entry in entries:
            values = [
                (entry or {}).get(k)
                for k in ("input", "cache_read", "cache_write", "output", "total")
            ]
            if label == "Codex":
                values[2] = "—"
            lines.append("| " + " | ".join(map(number, [row["id"], label, *values])) + " |")
    return "\n".join(lines) + "\n"
