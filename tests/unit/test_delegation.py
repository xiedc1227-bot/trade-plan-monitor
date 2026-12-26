"""Offline regression tests for the delegation CLI and its usage ledger."""

import json
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from scripts.delegation import meter


def counters(n):
    return dict(
        input_tokens=8 * n,
        cached_input_tokens=5 * n,
        output_tokens=2 * n,
        reasoning_output_tokens=n,
        total_tokens=10 * n,
    )


def event(kind, **extra):
    return json.dumps(dict(type="event_msg", payload=dict(type=kind, **extra))) + "\n"


def count(n):
    return event("token_count", info={"total_token_usage": counters(n)})


def test_same_turn_tasks_use_disjoint_intervals_without_adding_cached_or_reasoning_tokens():
    trace = count(4) + event("task_started", turn_id="t") + count(5) + count(7)
    first = meter.window(trace.splitlines())
    assert first["before"] == counters(4)
    assert meter.codex(first["before"], first["after"])["total"] == 30
    trace += count(9) + event("task_complete", turn_id="t") + count(12)
    final = meter.window(trace.splitlines(), "t")
    assert final["closed"] and final["after"] == counters(9)
    assert meter.codex(first["after"], final["after"])["total"] == 20


def test_missing_counter_reset_and_wrong_session_are_not_free():
    assert meter.codex(None, counters(1)) is None
    assert meter.codex(counters(10), counters(1)) is None
    assert meter.window([event("task_started", turn_id="a"), count(2)], "b") is None
    assert meter.window([event("task_started", turn_id="a"), count(2)])["before"] is None
    assert meter.window([count(4), event("task_started", turn_id="t"), '{"bad"'])["after"] is None


def test_claude_totals_include_cache_once_even_on_error():
    result = {
        "is_error": True,
        "usage": dict(
            input_tokens=3,
            output_tokens=4,
            cache_read_input_tokens=10,
            cache_creation_input_tokens=5,
            cache_creation={"ephemeral_5m_input_tokens": 5},
        ),
        "modelUsage": {"other": {}},
    }
    assert meter.claude(result)["total"] == 22
    for bad in (None, {}, {"input_tokens": -1}, {"input_tokens": True}):
        assert meter.claude({"usage": bad}) is None
    del result["usage"]["cache_read_input_tokens"]
    assert meter.claude(result) is None


def test_aggregate_unknown_is_not_zero_or_double_counted():
    u = meter.codex(counters(2), counters(5))
    assert meter.aggregate([])["total"] == 0
    assert meter.aggregate([u, u])["total"] == 60
    partial = meter.aggregate([u, None])
    assert partial["known"] == 30 and partial["total"] is None and partial["missing"] == 1


@pytest.fixture
def repo(tmp_path, monkeypatch):
    for key in ("CODEX_THREAD_ID", "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(key, raising=False)
    folder = tmp_path / "repo"
    folder.mkdir()
    (folder / "src").mkdir()
    (folder / "src/a.py").write_text("n = 1\n")
    (folder / "src/b.py").write_text("other = 1\n")
    (folder / ".env").write_text("LOCAL_ONLY=secret\n")
    for args in (
        ["init", "-q"],
        ["add", "src"],
        [
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "-qm",
            "fixture",
        ],
    ):
        subprocess.run(["git", *args], cwd=folder, check=True)
    return folder


def test_candidate_is_allowlisted_and_cannot_clobber_local_edits(repo):
    from scripts.delegation import workspace

    info = workspace.prepare(
        repo, repo / ".delegation" / "A", ["src/a.py", "src/new.py"], ["src/b.py"]
    )
    work = Path(info["work"])
    assert not (work / ".env").exists() and not (work / ".git").exists()
    (work / "src/a.py").write_text("n = 2\n")
    (work / "src/new.py").write_text("n = 3\n")
    change = workspace.inspect(repo, info)
    assert set(change["files"]) == {"src/a.py", "src/new.py"}
    (work / "src/b.py").write_text("changed")
    with pytest.raises(ValueError):
        workspace.inspect(repo, info)
    (work / "src/b.py").write_bytes((repo / "src/b.py").read_bytes())
    with pytest.raises(ValueError):
        workspace.apply(repo, info, "wrong")
    (repo / "src/a.py").write_text("local")
    with pytest.raises(ValueError):
        workspace.apply(repo, info, change["review"])
    assert (repo / "src/a.py").read_text() == "local" and not (repo / "src/new.py").exists()


@pytest.mark.parametrize(
    "path",
    [
        "../x.py",
        "/x.py",
        "C:/x.py",
        "src/.env",
        "src/../x.py",
        ".git/config",
        "src\\a.py",
        "config/app.yaml",
        "src/password.key",
        "src/file.py:output.py",
        "src/CON.py",
        ".claude/settings.json",
    ],
)
def test_reject_sensitive_and_escaping_paths(repo, path):
    from scripts.delegation import workspace

    with pytest.raises(ValueError):
        workspace.prepare(repo, repo / ".delegation" / "A", [path], [])


def test_no_untracked_or_dirty_sources_are_sent(repo):
    from scripts.delegation import workspace

    for p in ("src/a.py", "src/new.py"):
        (repo / p).write_text("private change")
        with pytest.raises(ValueError):
            workspace.prepare(repo, repo / ".delegation" / "A", [p], [])


def test_restricted_cli_rejects_changed_endpoint_and_resumes(monkeypatch, tmp_path):
    from scripts.delegation import runner

    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://relay.example.test")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "local-only")
    monkeypatch.setenv("UNRELATED_KEY", "private")
    seen = []
    sid = str(uuid4())

    def fake(argv, **opts):
        seen.append(argv)
        assert "local-only" not in repr(argv)
        assert "UNRELATED_KEY" not in opts["env"]
        assert "--restricted" in argv and "--strict-mcp-config" in argv
        assert "Bash" not in repr(argv)
        data = dict(
            type="result",
            session_id=sid,
            num_turns=2,
            is_error=False,
            usage=dict(
                input_tokens=5,
                output_tokens=4,
                cache_read_input_tokens=3,
                cache_creation_input_tokens=2,
            ),
            result="not persisted",
        )
        return subprocess.CompletedProcess(argv, 0, json.dumps(data).encode(), b"")

    monkeypatch.setattr(subprocess, "run", fake)
    with pytest.raises(ValueError):
        runner.invoke(tmp_path, "goal", sid, False, "https://other.example.test", 60)
    for resume in (False, True):
        res = runner.invoke(tmp_path, "goal", sid, resume, "https://relay.example.test", 60)
        assert res["ok"] and res["usage"]["total"] == 14 and "not persisted" not in repr(res)
    assert len(seen) == 2 and "--session-id" in seen[0] and "--resume" in seen[1]


def test_missing_or_unsuccessful_result_is_a_separate_attempt(tmp_path, monkeypatch):
    from scripts.delegation import runner

    monkeypatch.setattr(runner, "environment", lambda *_: {})
    for output in (b"bad", b"{}", b"null"):
        monkeypatch.setattr(
            subprocess,
            "run",
            lambda *a, out=output, **k: subprocess.CompletedProcess([], 1, out, b""),
        )
        result = runner.invoke(tmp_path, "goal", str(uuid4()), False, runner.HOST, 1)
        assert not result["ok"] and result["usage"] is None


def test_task_requires_tests_and_review_then_records_one_retry(repo, monkeypatch, capsys):
    from scripts.delegation import runner
    from scripts.delegation.__main__ import main

    calls = []

    def fake(work, prompt, session, resume, endpoint, timeout):
        calls.append((session, resume))
        (work / "src/a.py").write_text(f"n = {len(calls) + 1}\n")
        return dict(ok=True, usage=dict(input=1, cache_read=2, cache_write=3, output=4, total=10))

    monkeypatch.setattr(runner, "invoke", fake)
    monkeypatch.setattr(runner, "environment", lambda *_: {})

    def cli(*args, ok=True):
        import io

        monkeypatch.setattr(sys, "stdin", io.StringIO("private prompt"))
        code = main(["--repo", str(repo), *args])
        output = capsys.readouterr()
        assert (code == 0) == ok, output
        if ok:
            return json.loads(output.out)

    cli("start", "TEST", "--risk", "high", "--edit", "src/a.py")
    cli("start", "TEST", "--direct", ok=False)
    cli("run", "TEST")
    token = cli("diff", "TEST")["review"]
    cli("run", "TEST")
    assert calls == [(calls[0][0], False), (calls[0][0], True)]
    cli("apply", "TEST", "--review", token, ok=False)
    cli("apply", "TEST", "--review", cli("diff", "TEST")["review"])
    assert (repo / "src/a.py").read_text().strip() == "n = 3"
    cli("finish", "TEST", "--reviewed", "--independent", ok=False)
    test = [sys.executable, "-c", "from pathlib import Path;assert Path('ready').exists()"]
    cli("check", "TEST", "--", *test, ok=False)
    cli("finish", "TEST", "--reviewed", "--independent", ok=False)
    cli("check", "TEST", "--", sys.executable, "-c", "assert True")
    cli("finish", "TEST", "--reviewed", "--independent", ok=False)
    (repo / "ready").touch()
    cli("check", "TEST", "--", *test)
    cli("finish", "TEST", "--reviewed", ok=False)
    cli("finish", "TEST", "--reviewed", "--independent")
    row = cli("report", "TEST")
    assert row["status"] == "accepted" and row["claude"]["total"] == 20
    assert row["codex"] is None and row["total"] is None and row["known"] == 20
    assert "private prompt" not in repr(row)
    cli("run", "TEST", ok=False)


def test_direct_tasks_settle_without_cross_charging(repo, monkeypatch, capsys, tmp_path):
    from scripts.delegation.__main__ import main

    thread = str(uuid4())
    session = tmp_path / "sessions" / "2026" / "12" / "20" / f"rollout-test-{thread}.jsonl"
    session.parent.mkdir(parents=True)
    monkeypatch.setenv("CODEX_THREAD_ID", thread)
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))

    def add(text):
        with session.open("a") as f:
            f.write(text)

    def cli(*args, ok=True):
        result = main(["--repo", str(repo), *args])
        io = capsys.readouterr()
        assert (result == 0) == ok, io
        if ok:
            return json.loads(io.out)

    add(count(1) + event("task_started", turn_id="a") + count(2))
    cli("start", "a", "--direct")
    cli("start", "b", "--direct", ok=False)
    cli("check", "a", "--", sys.executable, "-V")
    add(count(3))
    cli("finish", "a", "--reviewed")
    cli("start", "b", "--direct")
    add(count(4))
    cli("finish", "b", "--blocked")
    add(
        count(6)
        + event("task_complete", turn_id="a")
        + event("task_started", turn_id="c")
        + count(9)
    )
    rows = cli("report")
    assert [row["total"] for row in rows] == [20, 30]
    assert rows[0]["claude"]["total"] == 0 and rows[1]["status"] == "blocked"
    assert cli("report", "b")["total"] == 30


def test_first_turn_zero_baseline_requires_a_matching_last_measurement():
    first = event(
        "token_count", info=dict(total_token_usage=counters(1), last_token_usage=counters(1))
    )
    entry = meter.window([event("task_started", turn_id="a"), first])
    assert meter.codex(entry["before"], entry["after"])["total"] == 10


def test_reject_unexpected_files_and_links(repo):
    from scripts.delegation import workspace

    info = workspace.prepare(repo, repo / ".delegation" / "ISO", ["src/a.py"], [])
    work = Path(info["work"])
    (work / "unexpected.py").touch()
    with pytest.raises(ValueError):
        workspace.inspect(repo, info)
    (work / "unexpected.py").unlink()
    (work / "src/a.py").unlink()
    (work / "src/a.py").hardlink_to(repo / "src/a.py")
    with pytest.raises(ValueError):
        workspace.inspect(repo, info)


def test_changed_direct_file_invalidates_check(repo):
    from scripts.delegation.__main__ import main

    def cli(*args):
        return main(["--repo", str(repo), *args])

    assert cli("start", "S", "--direct", "--edit", "src/a.py") == 0
    assert cli("check", "S", "--", sys.executable, "-V") == 0
    (repo / "src/a.py").write_text("n = 2")
    assert cli("finish", "S", "--reviewed") != 0
    assert cli("check", "S", "--", sys.executable, "-V") == 0
    assert cli("finish", "S", "--reviewed") == 0
    assert not subprocess.check_output(
        ["git", "ls-files", "--others", "--exclude-standard", "--", ".delegation"], cwd=repo
    )
    for name in ("usage.md", "usage.zh-CN.md"):
        assert "cache_read" in (repo / ".delegation" / name).read_text(encoding="utf-8")


def test_publish_only_reviewed_paths_and_verify_local_remote(repo, tmp_path, monkeypatch):
    from scripts.delegation.__main__ import main

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=repo, encoding="utf8").strip()

    def cli(*args):
        return main(["--repo", str(repo), *args])

    # Local bare fixture only. No network or real repository writes.
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "no-global"))
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    git("config", "commit.gpgSign", "false")
    remote = tmp_path / "remote.git"
    git("init", "--bare", "-q", str(remote))
    git("remote", "add", "origin", remote.as_uri())
    git("push", "-qu", "origin", "HEAD")
    assert cli("start", "SHIP", "--direct", "--edit", "src/a.py") == 0
    (repo / "src/a.py").write_text("n = 2\n")
    (repo / "src/b.py").write_text("unrelated\n")
    publish = [
        "publish",
        "SHIP",
        "--subject",
        "fix: 更新测试样例",
        "--bullet",
        "独立验证",
        "--push",
    ]
    assert cli(*publish) != 0
    assert cli("check", "SHIP", "--", sys.executable, "-V") == 0
    assert cli("finish", "SHIP", "--reviewed") == 0
    (repo / "src/a.py").write_text("stale")
    assert cli(*publish) != 0
    (repo / "src/a.py").write_text("n = 2\n")
    assert cli(*publish) == 0
    assert git("diff", "--name-only") == "src/b.py"
    assert git("rev-parse", "HEAD") == git("rev-parse", "@{upstream}")
    assert git("show", "--format=%B", "-s") == "fix: 更新测试样例\n\n- 独立验证"
    assert cli(*publish) != 0


def test_shadow_files_and_disallowed_directories_stay_local(repo):
    from scripts.delegation import workspace

    (repo / ".gitignore").write_text("generated/\n")
    with pytest.raises(ValueError):
        workspace.prepare(repo, repo / ".delegation" / "A", ["generated/example.py"], [])
    (repo / "src/secret.py").write_text("local")
    with pytest.raises(ValueError):
        workspace.prepare(repo, repo / ".delegation" / "B", ["src/a.py"], ["src/secret.py"])


def test_overlapping_checks_release_writer_and_keep_both_results(repo, monkeypatch, capsys):
    import sqlite3

    from scripts.delegation import ledger
    from scripts.delegation.__main__ import main

    def cli(*args):
        return main(["--repo", str(repo), *args])

    assert cli("start", "PAR", "--direct", "--edit", "src/a.py") == 0
    actual = subprocess.run

    def simultaneous(argv, **kwargs):
        if argv[0] == "first-check":
            with sqlite3.connect(repo / ".delegation" / "ledger.sqlite3", timeout=0.1) as db:
                db.execute("BEGIN IMMEDIATE")
                assert ledger.tasks(db)[0]["checks"][0]["exit"] is None
            assert cli("check", "PAR", "--", sys.executable, "-V") == 0
            assert cli("finish", "PAR", "--reviewed") != 0
            return subprocess.CompletedProcess(argv, 0, b"success", b"")
        return actual(argv, **kwargs)

    monkeypatch.setattr(subprocess, "run", simultaneous)
    assert cli("check", "PAR", "--", "first-check") == 0
    capsys.readouterr()
    assert cli("finish", "PAR", "--reviewed") == 0
    assert json.loads(capsys.readouterr().out)["checks"] == [0, 0]
