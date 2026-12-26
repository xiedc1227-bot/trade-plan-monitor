"""Run from a project root using python -m scripts.delegation."""

import argparse
import hashlib
import json
import re
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from . import ledger, meter, runner, workspace


def arguments():
    parser = argparse.ArgumentParser(description="Local task delegation and token accounting")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("start", "run", "diff", "apply", "check", "finish", "report", "publish"):
        p = sub.add_parser(name)
        if name == "report":
            p.add_argument("id", nargs="?")
            continue
        p.add_argument("id")
        if name == "publish":
            p.add_argument("--subject", required=True)
            p.add_argument("--bullet", action="append", required=True)
            p.add_argument("--push", action="store_true")
        if name == "start":
            p.add_argument("--risk", choices=("low", "normal", "high"), default="normal")
            p.add_argument("--direct", action="store_true", help="Codex only")
            p.add_argument("--edit", nargs="+", default=[])
            p.add_argument("--read", nargs="+", default=[])
        if name == "run":
            p.description = "Read a focused assignment or corrective feedback from stdin."
            p.add_argument("--endpoint", default=runner.HOST)
            p.add_argument("--fresh", action="store_true", help="Start a different CLI session")
            p.add_argument("--timeout", type=int, default=900)
        if name == "diff":
            p.add_argument("--patch", action="store_true")
        if name == "apply":
            p.add_argument("--review", required=True, help="Digest returned by diff")
        if name == "check":
            p.add_argument(
                "command", nargs=argparse.REMAINDER, help="Trusted local test argv after --"
            )
        if name == "finish":
            p.add_argument("--reviewed", action="store_true")
            p.add_argument("--independent", action="store_true")
            p.add_argument("--blocked", action="store_true")
    return parser


def validate_id(name):
    if name and (
        not re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,63}", name) or workspace.RESERVED.match(name)
    ):
        raise ValueError("Invalid task ID")


def delegate(db, root, task, args):
    work = Path(task["scope"]["work"])
    workspace.inspect(root, task["scope"])
    if args.timeout < 1:
        raise ValueError("Timeout must be positive")
    brief = sys.stdin.read().strip()
    if not brief or len(brief) > 8000:
        raise ValueError("Provide 1 to 8000 characters of instructions via stdin")
    runner.environment(args.endpoint, work.parent / "session")
    if args.fresh or not task.get("session"):
        task["session"] = str(uuid4())
        task["endpoint"] = args.endpoint
        resume = False
    else:
        if task["endpoint"] != args.endpoint:
            raise ValueError("Cannot resume with another provider")
        resume = True
    prompt = (
        "Apply feedback to the current files. "
        if resume
        else "Implement the task and its regression tests in this isolated directory. "
        "Read only the supplied files. No shell, git, network or secret access. "
        "Do not weaken tests. Keep the response under 120 words. "
    )
    scope = task["scope"]
    if not resume:
        prompt += (
            "Read-only references: "
            + json.dumps(sorted(set(scope["base"]) - set(scope["edit"])))
            + ". "
        )
    prompt += "Edit only " + json.dumps(scope["edit"]) + ".\n" + brief
    attempt = {"started": ledger.now(), "resume": resume, "usage": None, "ok": False}
    task["attempts"].append(attempt)
    task["status"] = "running"
    ledger.save(db, task)
    attempt.update(
        runner.invoke(work, prompt, task["session"], resume, args.endpoint, args.timeout)
    )
    task["status"] = "candidate" if attempt["ok"] else "failed"
    ledger.save(db, task)
    if not attempt["ok"]:
        return attempt, 1
    return dict(attempt=attempt, **workspace.inspect(root, task["scope"])), 0


def fingerprint(root, task):
    return {
        name: workspace.digest(workspace.read(workspace.checked(root, name)))
        for name in task["scope"]["base"]
    }


def check(db, root, task, command):
    if not task["direct"] and task["status"] != "applied":
        raise ValueError("Review and apply the candidate before testing")
    if not command:
        raise ValueError("Provide an explicit test command")
    before = fingerprint(root, task)
    index = len(task["checks"])
    key = hashlib.sha256(json.dumps(command).encode()).hexdigest()
    task["checks"].append(dict(exit=None, files=before, command=key))
    ledger.save(db, task)
    # Commands come only from the reviewer, never from a task file or a model result.
    rc = 1
    try:
        outcome = subprocess.run(
            command,
            cwd=root,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            shell=False,
        )
        if before == fingerprint(root, task):
            rc = outcome.returncode
    finally:
        # A second check may have finished while the subprocess was running.
        db.execute("BEGIN IMMEDIATE")
        updated = next(t for t in ledger.tasks(db) if t["id"] == task["id"])
        updated["checks"][index]["exit"] = rc
        ledger.save(db, updated)
    lines = outcome.stdout.decode("utf-8", "replace").splitlines()
    return dict(exit=rc, tail="\n".join(lines[-(12 if rc else 3) :])[-1200:]), int(rc != 0)


def finish(db, root, task, args):
    if not args.blocked:
        if task["status"] not in ("applied", "active") or not args.reviewed:
            raise ValueError("Manual review required")
        if task["risk"] == "high" and not args.independent:
            raise ValueError("High risk requires independent checks")
        checks = task["checks"]
        current = fingerprint(root, task)
        latest = {item["command"]: item for item in checks}
        if not latest or any(c["exit"] != 0 or c["files"] != current for c in latest.values()):
            raise ValueError("Pass every recorded command on the current files")
    task.update(
        status="blocked" if args.blocked else "accepted",
        finished=ledger.now(),
        reviewed=args.reviewed,
        independent=args.independent,
    )
    ledger.sample(task)
    ledger.save(db, task)
    return ledger.report(task), 0


def execute(db, root, folder, args):
    tasks = ledger.tasks(db)
    task = next((x for x in tasks if x["id"] == args.id), None)
    if args.action == "start":
        if any(t["id"].lower() == args.id.lower() for t in tasks):
            raise ValueError("Use a unique task ID")
        workspace.plain(folder / args.id)
        if args.direct:
            for name in args.edit:
                workspace.checked(root, name)
            scope = dict(base=dict.fromkeys(args.edit))
        else:
            scope = workspace.prepare(root, folder / args.id, args.edit, args.read)
        scope["edit"] = args.edit
        task = dict(
            id=args.id,
            risk=args.risk,
            direct=args.direct,
            scope=scope,
            revision=workspace.git(root, "rev-parse", "HEAD"),
            branch=workspace.git(root, "branch", "--show-current"),
            clean=bool(args.edit)
            and not workspace.git(root, "status", "--porcelain", "--", *args.edit),
        )
        ledger.start(db, task)
        return dict(id=args.id, status="active", codex_baseline=bool(task.get("before"))), 0
    if args.id and not task:
        raise ValueError("Unknown task ID")
    if args.action == "report":
        rows = []
        for item in tasks:
            if not item.get("fixed") and item.get("thread") == meter.thread_id():
                ledger.sample(item)
                ledger.save(db, item)
            rows.append(ledger.report(item))
        return (ledger.report(task) if task else rows), 0
    if args.action == "publish":
        return publish(db, root, task, args)
    if "finished" in task:
        raise ValueError("Task is already closed")
    if any(c["exit"] is None for c in task["checks"]) and (
        args.action in ("apply", "run") or (args.action == "finish" and not args.blocked)
    ):
        raise ValueError("Wait for pending checks")
    if args.action == "finish":
        return finish(db, root, task, args)
    if args.action == "check":
        return check(db, root, task, args.command)
    if task["direct"]:
        raise ValueError("This task is Codex only")
    if task["status"] == "running":
        raise ValueError("Unresolved invocation. Inspect before closing as blocked.")
    if args.action == "run":
        return delegate(db, root, task, args)
    if args.action == "diff":
        return workspace.inspect(root, task["scope"], args.patch), 0
    if task["status"] != "candidate":
        raise ValueError("No successful candidate to integrate")
    files = workspace.apply(root, task["scope"], args.review)
    task["scope"]["base"].update(files)
    task["status"] = "applied"
    ledger.save(db, task)
    return dict(applied=list(files)), 0


def publish(db, root, task, args):
    """Only a reviewed task on its original branch may create a scoped commit."""
    git = workspace.git
    if (
        task["status"] != "accepted"
        or not task.get("clean")
        or task.get("pushed")
        or task["checks"][-1]["files"] != fingerprint(root, task)
    ):
        raise ValueError("Publish requires a clean initial scope and unchanged accepted files")
    branch = task["branch"]
    if (
        not branch
        or git(root, "branch", "--show-current") != branch
        or git(root, "rev-parse", "HEAD") != task.get("commit", task["revision"])
    ):
        raise ValueError("Branch or HEAD changed")
    ref = "refs/heads/" + branch
    if args.push:
        remote = git(root, "ls-remote", "--heads", "origin", ref)
        if remote != task["revision"] + "\t" + ref:
            raise ValueError("Remote must point to the exact task base")
    if not task.get("commit"):
        if not re.fullmatch(r"[a-z]+: [^\r\n]*[\u3400-\u9fff][^\r\n]*", args.subject) or any(
            not re.fullmatch(r"[^\r\n]*[\u3400-\u9fff][^\r\n]*", b) for b in args.bullet
        ):
            raise ValueError("Provide a Chinese conventional subject and Chinese bullets")
        paths = task["scope"]["edit"]
        if git(root, "diff", "--cached", "--name-only", "--", *paths):
            raise ValueError("Existing staged changes in the selected paths")
        git(root, "add", "--", *paths)
        git(root, "diff", "--cached", "--check", "--", *paths)
        body = "\n".join("- " + b for b in args.bullet)
        git(root, "commit", "--only", "-m", args.subject, "-m", body, "--", *paths)
        task["commit"] = git(root, "rev-parse", "HEAD")
        ledger.save(db, task)
    elif not args.push:
        raise ValueError("Task was already committed")
    if args.push:
        git(root, "push", "origin", task["commit"] + ":" + ref)
        if git(root, "ls-remote", "--heads", "origin", ref) != task["commit"] + "\t" + ref:
            raise ValueError("Remote verification failed")
        task["pushed"] = True
        ledger.save(db, task)
    return dict(commit=task["commit"], pushed=bool(task.get("pushed"))), 0


def main(argv=None):
    args = arguments().parse_args(argv)
    try:
        validate_id(args.id)
        root = args.repo.resolve(strict=True)
        if Path(workspace.git(root, "rev-parse", "--show-toplevel")).resolve() != root:
            raise ValueError("Run from the Git project root")
        folder = workspace.plain(root / ".delegation")
        folder.mkdir(exist_ok=True)
        ignore = workspace.plain(folder / ".gitignore")
        if not ignore.exists():
            ignore.write_text("*\n", encoding="utf-8")
        workspace.plain(folder / "ledger.sqlite3")
        with closing(ledger.connect(folder)) as db:
            result, rc = execute(db, root, folder, args)
            if args.action in ("finish", "report"):
                rows = [ledger.report(t) for t in ledger.tasks(db)]
                for suffix, zh in (("", False), (".zh-CN", True)):
                    file = workspace.plain(folder / f"usage{suffix}.md")
                    file.write_text(ledger.markdown(rows, zh), encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False))
        return rc
    except (ValueError, OSError, sqlite3.Error, subprocess.SubprocessError) as exc:
        print(str(exc) if type(exc) is ValueError else type(exc).__name__, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
