"""Fresh frontend builds, frozen for the lifetime of one PBS test scope."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
import tempfile
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

WEB = Path(__file__).resolve().parents[2] / "web"
REQUIRED_SOURCES = ("src", "index.html", "vite.config.ts", "vite.pbs-test.config.ts",
    "package.json", "tsconfig.json")
OPTIONAL_SOURCES = ("public", "package-lock.json", "npm-shrinkwrap.json",
    "pnpm-lock.yaml", "yarn.lock")
# Allow-list: credentials, NODE_OPTIONS and VITE_* values must not reach the build.
BUILD_ENVIRONMENT = ("PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC",
    "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE")
BUILD_SCRIPT = """
import { build } from "vite";
await build({
  configFile: "./vite.pbs-test.config.ts",
  envFile: false,
  mode: "production",
  logLevel: "warn",
});
"""


@dataclass(frozen=True)
class _FrozenDistribution:
    directory: Path
    sources: Mapping[str, str]
    assets: Mapping[str, str]


_active: ContextVar[_FrozenDistribution | None] = ContextVar(
    "pbs_distribution", default=None)


def _hash_tree(path: Path, name: str) -> dict[str, str]:
    """Hash files and record directories, refusing symlinks and Windows junctions."""
    info = path.lstat()
    attributes = getattr(info, "st_file_attributes", 0)
    if stat.S_ISLNK(info.st_mode) or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"PBS requires an exact isolated tree without links: {name}")
    if stat.S_ISREG(info.st_mode):
        return {name: hashlib.sha256(path.read_bytes()).hexdigest()}
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"PBS tree contains a special file: {name}")
    hashes = {name: "directory"}
    for child in sorted(path.iterdir()):
        hashes.update(_hash_tree(child, f"{name}/{child.name}"))
    return hashes


def _source_hashes() -> Mapping[str, str]:
    hashes: dict[str, str] = {}
    for name in REQUIRED_SOURCES + OPTIONAL_SOURCES:
        path = WEB / name
        if name in OPTIONAL_SOURCES and not os.path.lexists(path):
            continue
        hashes.update(_hash_tree(path, name))
    return MappingProxyType(hashes)


def _asset_hashes(directory: Path) -> Mapping[str, str]:
    hashes = _hash_tree(directory, "dist")
    if hashes.get("dist/index.html", "directory") == "directory":
        raise ValueError("PBS distribution has no index.html")
    try:
        contract = json.loads((directory / "monitor-contract.json").read_bytes())
    except (OSError, ValueError) as error:
        raise ValueError("PBS distribution has no valid monitor contract") from error
    if contract != {"monitorContractVersion": 2}:
        raise ValueError("PBS distribution must use monitor contract v2")
    return MappingProxyType(hashes)


def _build(directory: Path) -> None:
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("PBS build requires a local node executable")
    environment = {key: os.environ[key] for key in BUILD_ENVIRONMENT if key in os.environ}
    environment |= {"NODE_ENV": "production", "PBS_TEST_OUT_DIR": str(directory)}
    result = subprocess.run([node, "--input-type=module", "-e", BUILD_SCRIPT],
        cwd=WEB, env=environment, stdin=subprocess.DEVNULL, capture_output=True,
        encoding="utf-8", errors="replace", timeout=300, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"PBS build failed:\n{(result.stdout + result.stderr)[-4000:]}")


@contextmanager
def isolated_pbs_distribution() -> Iterator[Path]:
    """Build the current worktree and allow only that output until the scope exits."""
    with tempfile.TemporaryDirectory(prefix="pbs-dist-") as temporary:
        directory = Path(temporary).resolve(strict=True) / "dist"
        directory.mkdir()
        sources = _source_hashes()
        _build(directory)
        if _source_hashes() != sources:
            raise ValueError("PBS sources changed during the build")
        frozen = _FrozenDistribution(directory, sources, _asset_hashes(directory))
        token = _active.set(frozen)
        try:
            validate_static(directory)
            yield directory
        finally:
            _active.reset(token)


def validate_static(directory: Path | str | None) -> None:
    """Accept only the active distribution, with unchanged sources and assets."""
    frozen = _active.get()
    if frozen is None or directory is None or Path(directory) != frozen.directory:
        raise ValueError("PBS requires the exact isolated distribution of the active scope")
    try:
        redirected = frozen.directory.resolve(strict=True) != frozen.directory
    except OSError as error:
        raise ValueError("PBS exact isolated distribution is unavailable") from error
    if redirected:
        raise ValueError("PBS exact isolated distribution must not be redirected")
    try:
        sources, assets = _source_hashes(), _asset_hashes(frozen.directory)
    except OSError as error:
        raise ValueError("PBS frozen inputs are unreadable") from error
    if sources != frozen.sources:
        raise ValueError("PBS sources changed after the build")
    if assets != frozen.assets:
        raise ValueError("PBS assets changed after the build")
