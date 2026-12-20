# QuantDinger option 2 · M4 workbench transfer and inactive draft verification

2026-12-20 (UTC+8) · `feat/quantdinger-m0-infrastructure` · `afed704256fc` → `0d2bb0bb4b51`

**M4-01 through M4-06 passed offline verification.** Users initiate the report, proposal and extraction separately. When an unchanged source passes verification, the workbench automatically saves an inactive draft. After an edit, users must extract again, inspect the differences and confirm before saving manually. Review and activation remain separate actions.

Tests used temporary SQLite, synthetic quotes, an offline SDK, `httpx.MockTransport` and browser interception. They accessed no user business database, live model, external feed or real recipient. Ordinary execution tests used a separate simulation ledger and explicitly reviewed and activated test versions. Workbench acceptance stopped at inactive drafts.

## 1. Results by task

| Task | Verification evidence |
| --- | --- |
| M4-01 | Verified registered zero, unknown and unsupported holdings and a complete candidate partition. Selection, model, symbol or holdings changes require reconfirmation. Refresh restores results without restoring send authorization. |
| M4-02 | Cancelling replacement preserved the source. Only A transferred. Checked the selected model and full `requiredInputChars`. Missing `plan-extract-v14`, disabled clauses, insufficient capacity or a mismatched binding blocked import. |
| M4-03 | Compared the source, extraction and preview. Inclusive boundaries, a 100-fold quantity increase, missing rules and changed windows were located and blocked. Edits retain both digests and the differences and require fresh extraction, explicit review and manual save. |
| M4-04 | All 22 checks in `test_research_import.py` passed. Revalidated the model, source, registration, inventory revision and active version. Concurrent replays extracted once. Save failures rolled back both rows. Restart did not resend requests. |
| M4-05 | One simulated call each for report, proposal and extraction. Equality at `11.25` and `15.88` did not trigger. Transfer and manual paste each produced one separate `DRAFT`. No activation, inventory change or external delivery. |
| M4-06 | All 14 checks in `test_research_ordinary_flow.py` passed. With a cap of 1800 shares and 600 core shares, both 600-share entries retained their opening ceilings. Verified full simulated first-fill dependency, expiry without carryover, risk priority and lockout after exit. Reused `research.ordinary_rules_enabled`, off by default. |

## 2. Scope and limits

- **V01, V07**　Started the v2 runtime with no active plan. Disallowing fetch resulted in 0 SDK calls. Allowing it issued one call each to `trade_cal`, `daily` and `adj_factor`. No more quotes were requested through save. Verified a separate v1 manual paste with independent provenance. Cost and section B stayed out of extraction.
- **V03, V04**　Verified `official-close-v1` with 3 rules, 4 share quantities, 1.5 times the previous 5 sessions’ mean volume and strict comparisons. Inclusive comparisons in the browser exposed both mismatches and stopped saving. The server rejected another symbol, changed holdings, appended commentary and substituted extraction, draft or mapping.
- **V05, V06, V08**　Checked concurrent identical keys, lost receipts, late responses, timeout, restart, configuration and activation changes. A new key can recover the latest successful extraction for the same transfer and text. Interruptions never auto-retry. New registration and selling then buying back the same quantity both invalidated the previous proposal. Manual paste worked with research off. Both manual commands can omit `researchImportId`.
- **V09**　`research.ordinary_rules_enabled` depends on `research.proposal_enabled`. Ordinary rules use field declarations on standard `plan-extract-v14`. A single verified prior low supplies both the buy price and opening ceiling. The daily low must reach that price and the close must equal it. A separate risk threshold needs independent level evidence. The second buy requires a confirmed first simulated fill. Registered half positions require first-fill evidence. Full positions allow only reductions or protection. Ordinary risk retains the core position. Severe risk takes priority.
- **V09, V17**　Only `.reference.value` and `.execution_open_max_fen` are editable in ordinary declarations. Related prices and opening ceilings must stay consistent. The final source digest determines the plan identifier. Prompt capacity is checked per model. Tests used `max_input_chars=100000`. Smaller budgets may block ordinary rules. Live model output length, accuracy and latency remain unverified.
- **V12, V14, V15, V17**　Reran cache, quote revision, notification recovery, feature-off, migration and rollback checks. No new migration. Both generated profiles, type checks, both builds and Ruff checks on changed Python files passed. M5 supplemental integrations, joint fault drills and live pilots remain separate acceptance work.

## 3. Rerun results

| Scope | Passed |
| --- | ---: |
| M4 source checks, 22 transfer and 14 ordinary cases | 36 |
| Isolated wheel rerun of the same cases, listed separately | 36 |
| Related backend regression across 53 files | 927 |
| Dual-profile projections and OpenAPI snapshots | 121 |
| Vitest across 118 files | 2181 |
| Chromium across 8 files, including 4 M4 workbench cases | 32 |

Windows · Python `3.14.7` · Node.js `24.13.1` · npm `11.8.0`

Installed `trade_plan_monitor-0.1.0-py3-none-any.whl` into a clean directory and ran `python -I -S`. Verified imports from the installed package, the web entry point and independence from upstream projects. Template SHA-256 was `eb42ae1a84cedb141389a522d07a8d1835b7f600dffbfeaecb2d537a29af2371`. `StarletteDeprecationWarning`, `PytestAssertRewriteWarning` and Vue Router warnings for unmatched test paths did not affect assertions.

## 4. Rerun commands

Activate the project environment in `trade-plan-monitor/`. Certification fixtures create hard links in isolated temporary directories.

```powershell
$cases = @(
    "tests/integration/test_research_import.py"
    "tests/integration/test_research_ordinary_flow.py"
    "tests/integration/test_research_recovery.py"
    "tests/integration/test_research_reports.py"
    "tests/integration/test_configured_ai_web.py"
    "tests/integration/test_official_close_extraction_flow.py"
    "tests/unit/test_official_close_extraction.py"
    "tests/integration/test_m10_buy_rehearsal.py"
    "tests/integration/test_research_storage.py"
    "tests/integration/test_research_snapshots.py"
    "tests/integration/test_research_cold_start.py"
    "tests/integration/test_research_source_authority.py"
    "tests/integration/test_research_market_access.py"
    "tests/integration/test_option2_migration.py"
    "tests/integration/test_cache_equivalence.py"
    "tests/integration/test_ai_provider_contract.py"
    "tests/integration/test_ai_browser_contract.py"
    "tests/integration/test_cache_revision.py"
    "tests/integration/test_current_plan_api.py"
    "tests/unit/research/test_plan_inputs.py"
    "tests/unit/research/test_candidates.py"
    "tests/unit/research/test_proposal.py"
    "tests/unit/research/test_render.py"
    "tests/unit/research/test_ordinary_rules.py"
    "tests/integration/test_research_confirmation.py"
    "tests/integration/test_research_proposals.py"
    "tests/integration/test_research_position_revision.py"
    "tests/unit/research/test_cn_prompt.py"
    "tests/unit/research/test_evidence.py"
    "tests/unit/research/test_provider.py"
    "tests/unit/research/test_qd_port.py"
    "tests/unit/research/test_report.py"
    "tests/unit/research/test_series_store.py"
    "tests/unit/research/test_supplements.py"
    "tests/unit/research/test_verified_history.py"
    "tests/unit/test_option2_config.py"
    "tests/unit/test_config.py"
    "tests/integration/test_packaging.py"
    "tests/integration/test_runtime_lifecycle.py"
    "tests/integration/test_cache_lifecycle.py"
    "tests/integration/test_cache_sqlite.py"
    "tests/integration/test_chart_series.py"
    "tests/integration/test_workbench_plan_selection.py"
    "tests/integration/test_unified_simulation_transactions.py"
    "tests/integration/test_notification_targets.py"
    "tests/integration/test_external_admission.py"
    "tests/integration/test_external_recovery.py"
    "tests/integration/test_external_scan.py"
    "tests/unit/test_source_tranches.py"
    "tests/unit/test_a1_execution_open_contract.py"
    "tests/integration/test_a1_execution_session_open.py"
    "tests/integration/test_a1_alternate_route_lifecycle.py"
    "tests/integration/test_filled_route_stop.py"
    "tests/unit/test_buy_lifecycle_contract.py"
    "tests/unit/test_plan_buy_suspension_enforcement.py"
)
$base = ".pytest_cache/m4-run-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases
$projections = Get-ChildItem tests/contract -Filter 'test_*projection.py' -File | Select-Object -ExpandProperty FullName
python scripts/generate_frontend_types.py --check
if ($LASTEXITCODE) { exit $LASTEXITCODE }
python -m pytest -p no:cacheprovider -m "not live" -q --tb=short @projections tests/integration/test_openapi_snapshot.py
Set-Location web
npm run type-check
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run build:legacy-test
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run build
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm test -- --run --reporter=dot
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run test:e2e -- research-report.spec.ts condition-plan.spec.ts chart-series.spec.ts symbol-detail.spec.ts legacy-maintenance.spec.ts notification-targets.spec.ts accessibility.spec.ts research-import.spec.ts
Set-Location ..
if (-not (Test-Path .tmp)) { New-Item -ItemType Directory .tmp | Out-Null }
$script = @'
from pathlib import Path
import tempfile,shutil,sys,sysconfig,subprocess,os
root = Path.cwd()
target = Path(tempfile.mkdtemp(prefix="m4-check-", dir=root/".tmp"))
project = target / 'project'
shutil.copytree(root/"src"/"trade_plan_monitor",project/"src"/"trade_plan_monitor",ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
shutil.copy2("pyproject.toml",project/"pyproject.toml")
def pip(*args):
    subprocess.run([sys.executable,"-B","-m","pip","--disable-pip-version-check",*args],cwd=target,check=True)
pip("wheel","--no-deps","--no-index","--no-build-isolation",str(project))
wheel=next(target.glob("*.whl"))
pip("install","--no-deps","--no-index","--target",str(target/'install'),str(wheel))
for name in ["tests","scripts"]:
    shutil.copytree(root/name,target/name,ignore=shutil.ignore_patterns("__pycache__", "*.pyc",".pytest_cache"))
code = """
from pathlib import Path
from importlib.util import find_spec
import sys
sys.path[:0]=[str(Path.cwd()/"install"),str(Path.cwd())]
sys.path.append(sys.argv[1])
assert not any(find_spec(n) for n in ("QuantDinger","flask","app"))
import pytest
assert not any("trade_plan_monitor" in k for k in sys.modules)
import trade_plan_monitor
assert Path(trade_plan_monitor.__file__).is_relative_to(Path.cwd()/"install")
from trade_plan_monitor.research.candidates import TEMPLATE_HASH
print("Installed template",TEMPLATE_HASH,flush=True)
from trade_plan_monitor.web.app import installed_web_assets
with installed_web_assets() as web:
    assert (web/'index.html').is_file()
raise SystemExit(pytest.main(["-q","-m","not live","-p","no:cacheprovider","--tb=short","--basetemp=checkdb",*sys.argv[2:]]))
"""
raise SystemExit(subprocess.call([sys.executable,"-I","-S","-B","-c",code,sysconfig.get_path("purelib"),*"tests/integration/test_research_import.py tests/integration/test_research_ordinary_flow.py".split()],cwd=target))
'@
python -c $script
```
