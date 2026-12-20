"""Probe a wheel in an isolated interpreter, with no source tree on its path."""

import asyncio
import os
import shutil
import subprocess
import sys
import sysconfig
from hashlib import sha256
from pathlib import Path


async def open_plans(db, config):
    from trade_plan_monitor.web.plan_service import PersistentPlanWebLifecycle

    plans = PersistentPlanWebLifecycle(database_path=db, config_path=config)
    await plans.start()
    await plans.stop()


async def open_both(db, config):
    """Exercise each database-opening path without starting remote consumers."""
    from trade_plan_monitor.config import load_application_config
    from trade_plan_monitor.web.monitor_composition import create_monitor_composition

    settings = load_application_config(config)
    await open_plans(db, config)
    monitor = create_monitor_composition(config_path=config, database_path=db)
    owner = monitor._runtime._liveness_owner
    await owner.validate_configuration()
    assert monitor.cache_configuration == settings.cache
    if hasattr(monitor, "chart_configuration"):
        assert monitor.chart_configuration == settings.charts
    assert monitor.research_configuration == settings.research
    assert owner._configuration.notifications == settings.notifications
    await owner.open_database()
    await owner.close_database()
    return settings


def _pip(root, *args):
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "pip",
            "--isolated",
            "--disable-pip-version-check",
            "--no-cache-dir",
            *args,
        ],
        cwd=root,
        check=True,
        timeout=120,
    )


def _build_current(root):
    """Default to a clean install of the complete current release without VCS access."""
    import trade_plan_monitor

    project = root / "build"
    shutil.copytree(
        Path(trade_plan_monitor.__file__).parent,
        project / "src" / "trade_plan_monitor",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    shutil.copyfile(Path(__file__).parents[2] / "pyproject.toml", project / "pyproject.toml")
    _pip(root, "wheel", "--no-deps", "--no-index", "--no-build-isolation", str(project))
    (wheel,) = root.glob("trade_plan_monitor-*.whl")
    return wheel


def probe_wheel(db, config, revision):
    """Use a supplied historical artifact or build a standalone current compatibility wheel."""
    batch = revision[:4]
    root = db.parent / ("compat-" + batch)
    root.mkdir()
    path = os.environ.get(f"TPM_COMPAT_{batch}_WHEEL")
    if path:
        wheel = Path(path).resolve(strict=True)
        digest = sha256(wheel.read_bytes()).hexdigest()
        assert digest == os.environ[f"TPM_COMPAT_{batch}_SHA256"]
        print(f"{revision}: archived wheel SHA256 {digest}", flush=True)
    else:
        print(f"{revision}: rebuilding current package for development only", flush=True)
        wheel = _build_current(root)
    install = root / "install"
    _pip(
        root,
        "install",
        "--no-deps",
        "--no-index",
        "--no-compile",
        "--target",
        str(install),
        str(wheel),
    )
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-B",
            str(Path(__file__).resolve()),
            str(install),
            sysconfig.get_path("purelib"),
            str(db),
            str(config),
            revision,
        ],
        cwd=root,
        check=True,
        timeout=90,
    )


def check_migration_chain(directory, revision):
    """Reject a 0031-only wheel or an incomplete chain before touching application data."""
    from alembic.script import ScriptDirectory

    scripts = ScriptDirectory(str(directory))
    expected = ["0031_official_close_revocation", "0032_research"]
    if revision == "0033_external_delivery":
        expected.append(revision)
    assert scripts.get_heads() == [revision], "incompatible wheel migration head"
    assert [r.revision for r in scripts.walk_revisions()][: len(expected)] == expected[::-1]


def _main():
    installation, dependencies, database, config, revision = sys.argv[1:]
    sys.path.insert(0, installation)
    sys.path.append(dependencies)

    import trade_plan_monitor
    from trade_plan_monitor.web.app import installed_web_assets

    package = Path(trade_plan_monitor.__file__).parent
    assert package.is_relative_to(installation)
    # Refuse an incompatible binary before opening any database handle.
    check_migration_chain(package / "state" / "migrations", revision)
    with installed_web_assets() as web:
        assert (web / "index.html").is_file()
    settings = asyncio.run(open_both(Path(database), Path(config)))
    assert not settings.research.enabled and not settings.research.proposal_enabled
    assert not settings.research.ordinary_rules_enabled and not settings.cache.enabled
    assert not settings.charts.enhanced_enabled and not settings.notifications.external_enabled
    assert not settings.research.auto_fetch_company_data
    print(f"{revision}: both compatible startup paths passed")


if __name__ == "__main__":
    _main()
