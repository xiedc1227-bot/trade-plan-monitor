"""Expose selected files to the CLI and integrate only the reviewed bytes."""

import difflib
import hashlib
import json
import re
import subprocess
from pathlib import Path

SUFFIXES = {
    ".py",
    ".ts",
    ".js",
    ".vue",
    ".tsx",
    ".css",
    ".html",
    ".md",
    ".rs",
    ".go",
    ".java",
    ".mjs",
    ".cjs",
    ".jsx",
    ".toml",
    ".sql",
    ".txt",
}
RESERVED = re.compile(r"(?i)^(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$)")


def git(root, *args):
    return (
        subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.DEVNULL)
        .decode()
        .strip()
    )


def plain(path):
    if path.is_symlink() or path.is_junction() or (path.is_file() and path.stat().st_nlink > 1):
        raise ValueError("Links are not allowed in the task scope")
    return path


def checked(root, name):
    path = plain(root)
    for part in name.split("/"):
        if (
            not re.fullmatch(r"[\w@+-][\w .@+-]*", part)
            or part.endswith((".", " "))
            or RESERVED.match(part)
            or part.lower()
            in {"config", "private-data", "node_modules", "backups", "data", "secrets"}
        ):
            raise ValueError("Unsafe path or private directory")
        path = plain(path / part)
    if (
        path.suffix.lower() not in SUFFIXES
        or path.is_dir()
        or re.search(r"(?i)^(?:credentials?|secrets?|passwords?|id_rsa|tokens?)\.", path.name)
    ):
        raise ValueError("Select ordinary source, documentation or test files")
    return path


def read(path):
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_size > 1_048_576:
        raise ValueError("Only regular text files up to 1 MiB are supported")
    raw = path.read_bytes()
    raw.decode("utf-8")
    if b"\x00" in raw:
        raise ValueError("Binary file")
    return raw


def digest(raw):
    return None if raw is None else hashlib.sha256(raw).hexdigest()


def prepare(root, folder, edit, context):
    names = edit + context
    if not edit or len(set(n.casefold() for n in names)) != len(names):
        raise ValueError("Specify distinct files and at least one edit target")
    work = plain(folder) / "work"
    data = {}
    for name in names:
        src = checked(root, name)
        content = read(src)
        tracked = git(root, "ls-files", "--", name)
        if content is None:
            ignored = subprocess.run(["git", "check-ignore", "-q", "--", name], cwd=root)
            if tracked or name in context or ignored.returncode != 1:
                raise ValueError(f"Missing source or ignored path: {name}")
        elif not tracked or git(root, "status", "--porcelain", "--", name):
            raise ValueError(f"Untracked or dirty source: {name}")
        data[name] = content
    work.mkdir(parents=True, exist_ok=False)
    for name, raw in data.items():
        if raw is not None:
            path = work / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
    return dict(work=str(work), edit=edit, base={n: digest(v) for n, v in data.items()})


def inspect(root, info, patch=False):
    work = plain(Path(info["work"]))
    if not work.is_dir():
        raise ValueError("Missing candidate")
    for item in work.rglob("*"):
        if not plain(item).is_dir() and item.relative_to(work).as_posix() not in info["base"]:
            raise ValueError("Unexpected candidate file outside agreed scope")
    files = {}
    for name, expected in info["base"].items():
        before = read(checked(root, name))
        if digest(before) != expected:
            raise ValueError(f"Local changes conflict with {name}")
        after = read(checked(work, name))
        if digest(after) == expected:
            continue
        if name not in info["edit"] or not after:
            raise ValueError(f"Read-only, deleted or empty candidate: {name}")
        files[name] = digest(after)
        if patch:
            print(
                "".join(
                    difflib.unified_diff(
                        (before or b"").decode().splitlines(True),
                        after.decode().splitlines(True),
                        "a/" + name,
                        "b/" + name,
                    )
                )
            )
    return dict(files=files, review=digest(json.dumps(files, sort_keys=True).encode()))


def apply(root, info, review):
    diff = inspect(root, info)
    if not diff["files"] or review != diff["review"]:
        raise ValueError("Review the current nonempty diff first")
    backups = {}
    try:
        for name, expected in diff["files"].items():
            target = checked(root, name)
            previous = read(target)
            content = read(checked(Path(info["work"]), name))
            if digest(previous) != info["base"][name] or digest(content) != expected:
                raise ValueError("Files changed during review")
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb" if previous is None else "r+b") as out:
                backups[target] = previous
                out.write(content)
                out.truncate()
    except ValueError, OSError:
        for path, old in backups.items():
            if old is None:
                path.unlink()
            else:
                path.write_bytes(old)
        raise
    return diff["files"]
