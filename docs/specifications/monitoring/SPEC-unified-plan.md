# Specification: One Trade Plan Workflow

Current extension (2026-10-24): the approved [market-linkage P0](SPEC-market-linkage-p0.md) adds the opt-in Schema 6 / `condition-plan-v2` branch to the same workflow. References below to Schema 5 describe its unchanged fixed-quantity contract. No saved plan is auto-upgraded.

The approved [market-linkage P1](SPEC-market-linkage-p1.md) additionally provides opt-in Schema 7 / `condition-plan-v3` with explicit per-occurrence human exception approval. See U-MLP1 for the final API approval record; Schema 6 retains its exception blocks.

> Canonical English contract. The matching review copy is `SPEC-unified-plan.zh-CN.md`.

## U01. Authority and boundary

The user's correction on 2026-10-02 restores the original single plan capability: paste source → AI draft → edit and review → explicitly activate → monitor conditions → reminders and explicitly requested simulated trades. This contract supersedes the separate daily-plan product and the live legacy/explicit family selection. A condition's period is a data requirement, never a separate plan business type. Existing board-index research and backtesting are independent; this change adds no index judgment.

Fundamentals are reviewed by the user when generating the plan. They are not monitored facts, runtime blockers, or simulation gates. Exact source exclusions remain visible and review-bound. No broker orders, execution tracking, partial fills, unknown orders, reservations, or client allocation are introduced.

## U02. Current model

The only new executable contract is Schema 5, `CONDITION_PLAN`, `condition-plan-v1`. Frozen Schema 1–4 bytes, hashes and audit records retain their original interpretation; the format number is internal history information, not a product selector. New extraction uses one server-owned prompt and review path. Old drafts require a newly extracted, edited and reviewed version; they are never silently converted or rehashed.

Each ordinary rule contains one explicit condition tree, quantity, validity, independent-signal policy, confirmation and execution window. Source-defined ALL/ANY composition is preserved. Conditions may combine existing completed daily leaves and completed five-minute leaves. Optional `alert_rules` preserve source-defined reminder-only technical conditions, with explicit confirmation and no trading quantity, liquidation target or inventory effect; they cannot authorize simulation. Optional levels, zones and technical exit branches are included only when supported by the source or an explicit reviewed human supplement. Missing meaning stays unresolved; no strategy threshold, branch, quantity, date or grouping is invented. Only `position.max_qty` is mandatory; optional CORE/TACTICAL allocation metadata is policy, never initialized inventory.

## U03. Time and evidence

`OFFICIAL_DAILY_CLOSE` confirms from official completed daily evidence and uses `NEXT_EXCHANGE_SESSION_ONLY` for ordinary simulation. `COMPLETED_BAR_CLOSE` with `timeframe_minutes=5` confirms from a complete five-minute bar and uses `CURRENT_SESSION`. These values must be explicit and consistent. Mixed trees use one evaluation cutoff: daily leaves cannot consume provisional intraday closes or future official bars; minute leaves cannot consume incomplete, gapped or later-received minutes. Fixed and dynamic references, adjustments, formula version and warm-up retain their existing proven semantics.

Data acquisition freezes plan version, hash and activation revision before I/O and rechecks them in the commit transaction. Recovery obtains only the required evidence and a valid minute quote; a daily-only plan must not require legacy `ta-v1` five-minute indicators. Missing data blocks the dependent condition rather than inventing a pass. Technical risk latches retain official-close confirmation, T+1, priority and reviewed removal. Nonquantified technical judgments require the explicitly scoped human evidence named by the plan; technical removal evidence does not require an announcement institution, title or HTTPS URL.

Scoped technical review facts explicitly record `satisfied=true` or `satisfied=false`; an absent fact remains unknown. The latest eligible review at the cutoff applies, while contradictory assertions at the same cutoff block evaluation. Negative technical facts cannot negate tradability, full-session suspension, independent-event or signal-invalidation control evidence. Composite risk conditions retain every consumed leaf evidence ID so a later risk review cannot replay already consumed evidence.

Minute replay can reuse a decision only while its persisted source bucket, plan/review/activation, scoped facts, risks and relevant inventory remain current. A later source correction requires reevaluation. Send-time reminder admission rechecks those scoped facts and the current source evidence; a previously queued positive reminder cannot remain eligible after its evidence becomes stale or false.

Current runtime status requires a committed completion proof bound to runtime generation, configuration revision, active plan identity, the latest applicable completed target, calendar and consumed source/state evidence. A read must revalidate that proof; missing or changed authority leaves the preserved evaluation cached and read-only. Reading status never acquires data or changes business records. A rule's explicit confirmation period also determines its target when its condition contains only reviewed technical facts.

## U04. One operation path

`/plans` is the sole current workspace. It shows source, structured candidate, omissions, bindings, review, saved versions, activation and simulation state. Save creates an inactive draft. Review binds source/content/evidence/revision. Activation is a separate command. Changing source or content invalidates earlier approval. Neither extraction, alerts, acknowledgement, review nor refresh changes holdings.

Current formal API operations use `/api/v1/plan-extractions`, `/api/v1/plan-drafts`, `/api/v1/plan-review-previews`, `/api/v1/plan-review-supplements`, `/api/v1/plan-review-confirmations`, `/api/v1/plan-activations`, `/api/v1/plan-deactivations`, `/api/v1/plan-facts`, `/api/v1/simulation-position-confirmations`, `/api/v1/simulation-position-inventory`, `/api/v1/plan-risk-reassessments`, `/api/v1/simulated-trades` and `/api/v1/plan-runtime/{symbol}`. No current route uses a separate `/daily-*` operation family. AI provider configuration is read-only in the API and loaded once from the project file. Old `dailyMapping` wire fields and internal `Daily*` names remain shared review/accounting compatibility details, never a second current workflow.

Historical reviewed OpenAPI snapshot SHA-256: `8da41a7d8d06f6a4e114570b52e88c894d0f817de365dc062bee08b28989e833`. Reviewed on 2026-10-07, Asia/Shanghai, for the existing unified research extension committed in `7a92f75`, under [SPEC-unified-replay](../backtesting/SPEC-unified-replay.md) UR01/UR03/UR04/UR05/UR06/UR08. The review covers additive `researchInput`, typed research decision/operation details, metrics/equity projections and their bounded supporting schemas. Routes, operation parameters/responses and all other existing monitor/error/job schemas are unchanged; generated artifacts match actual routes. [MV12](../../verification/monitor-loop-backtest.md#mv12-isolation-wrap-up-and-contract-review) records all 37 schema differences and executed checks. The former approval `4d1ff1d58e37b764aa057415cee1418298bc05bedbd360fbec60202f1f7cd255` remains a historical identity from `a0915f7`, not current approval. This correction approved only the then-existing unified research contract and retains that historical scope; U09 records the final review and approval of the implemented monitoring-loop preparation/service APIs.

Simulation is explicit, isolated from registered real positions and offline research fills, and applies exactly one complete positive multiple of 100 shares. Initial simulated inventory, held/sellable shares and plan targets also use multiples of 100. The server revalidates active identity, review, signal/risk authority, inventory revision, quote, calendar, T+1, CORE protection, maximum position and idempotency under one symbol transaction. No partial substitute is applied when the full authorized quantity is unavailable.

A reminder-only current plan requires current plan identity, its own activation window and condition evidence, without simulation inventory authority. Existing incompatible accounting records do not prevent a reminder, and evaluation must not mutate earlier position, signal, risk or simulation records. Historical risk cannot extend the reminder plan's activation window; simulation remains blocked without compatible accounting authority.

The notification center displays current reminder-only events and includes them under the `RISK_ALERT` filter. Their retained `REMINDER` payload marker and `alertKind=RISK_ALERT` identify review-only evidence; quantity, execution date, risk scope and simulation authority remain absent. Acknowledgement remains an independent idempotent read marker.

## U05. Removal and retention

Remove the separate daily route, page and extraction workspace, current target-contract selector and unused AI configuration write/test methods. Remove ordinary real-fill and ongoing fundamental/event-risk controls from the current plan flow. Retain frozen model codecs and historical review readers solely to interpret existing bytes; retain legacy decision logic where isolated historical backtest replay depends on it. Retain certified minute normalization, daily indicators, risk timing, simulation accounting and recovery where the one current evaluator needs them. Retained dependencies must be listed in the verification report. Historical daily acceptance cannot certify this change.

## U06. Acceptance

1. One real browser path extracts, edits, reviews, saves and explicitly activates through formal API services.
2. A current plan contains daily and minute conditions; production evaluation proves cutoff separation and activation-race protection.
3. Reminders/acknowledgement/review/refresh leave holdings unchanged. Explicit full-lot simulation preserves T+1, CORE, limits and idempotency; incompatible or partial quantities are rejected.
4. There is no second extraction workspace or live family selector. Historical bytes and hashes remain unchanged; old formats cannot bypass the current fundamental boundary.
5. Appropriate Python, frontend, formal API, production-composition and browser checks pass. Reports distinguish deterministic local evidence, unavailable external provider certification and unresolved failures.

## U07. Documentation parity

Both language versions preserve U01–U12, field names, format numbers, API paths, timing, boundaries and acceptance criteria. Current indexes point here. Keep useful frozen compatibility constraints and necessary acceptance evidence; remove superseded specifications and completed process records from the maintained tree. Historical Git evidence never authorizes current behavior.

## U08. Persistent ordinary rules (2026-10-03 scoped design)

**Decision and field contract.** A newly authored ordinary rule normally uses explicit `validity: {"mode":"PLAN_ACTIVE"}`. It follows its plan until manual deactivation or explicit activation of a reviewed replacement. There are no rule start/end fields in this mode. This is an additive Schema 5 contract, not another plan family: `CONDITION_PLAN` and `condition-plan-v1` remain. `UnifiedRule` and `UnifiedDraftRule` accept this value alongside the existing `DailyValidity` `DATE_RANGE` representation. Missing/null validity remains incomplete; only new extraction/authoring selects the explicit product default. No loader, import, save or migration fills this default into old data.

**Plan activation and source limits.** New extraction defaults to `activation.mode=MANUAL` when the source imposes no plan activation window. Existing `TRADING_DAY` and `DATE_RANGE` plan activation remain valid and bound ordinary authority. An explicit source rule deadline remains a visible `DATE_RANGE` compatibility exception with its original dates, or unresolved when it cannot be faithfully represented; it is never discarded or automatically promoted to a whole-plan deadline. The editor labels this exception as a retained source/historical restriction. Persistent conversion requires a visible source/candidate change, new evidence binding, human review and explicit activation. The rule `validity.mode` `HUMAN_SUPPLEMENT` reason must quote each complete conflicting clause and explicitly state `改为持续有效` or `convert to PLAN_ACTIVE`; deadlines without that scoped supplement continue to block review. Product-default bindings are limited to the exact new mode/default, and cannot resolve a contradictory deadline clause. Date-limit detection is a conservative guard alongside full clause review, not a general natural-language parser. Report/evidence dates and single-signal windows are not ordinary-rule deadlines.

**Lifecycle and compatibility.** `PLAN_ACTIVE` removes only the per-rule date filter when confirming a new signal. Daily signals still expire at the close of the next exchange session; five-minute signals retain `CURRENT_SESSION`. One signal authorizes one full planned quantity; a later date alone is not an independent signal. Existing identity, review, revision and send-time checks reject old ordinary authority after deactivation/replacement. Saving a draft does not replace the active version. Risk records remain latched across these operations and keep their existing explicit reassessment/removal rules; no new risk lifecycle is introduced. Shared Schema 4 `DailyValidity`, historical source/JSON/hash/review/audit bytes, and existing dated authorization remain unchanged. Historical review reconstruction must not acquire new issues merely because a rule is dated.

**Implementation scope and sequence.** (1) Extend `domain/unified_plan_models.py` and `domain/unified_plan_validation.py`; cover old canonical bytes and new explicit validity. (2) Update `ai/plan_extraction.py`, its prompt-version declarations/consumers, and `ai/daily_review.py` for exact default bindings and visible source deadlines. (3) Branch the rule validity check in `decision/unified_lifecycle.py`; change runtime/service paths only if a direct date dependency requires it. (4) Update `web/src/components/plans/planSchema.ts` and the current schema-driven editor/help as needed, regenerate affected API snapshots/types, and update current prompt references. (5) Make narrowly scoped wording edits in `../docs/TradingAgents/reports/新提示词.txt` from the repository's parent workspace. (6) Extend focused domain, extraction/review, API, production-runtime/status and browser tests; record actual results in the existing bilingual verification report, then perform independent review.

**Acceptance.** A source without rule dates yields a reviewable candidate with no invented date and activates when all other parameters/evidence are complete. New independent signals can occur on later trading days while old signals expire and cannot be duplicated. Deactivation/replacement blocks old rules/signals/queued ordinary reminders; saving alone has no effect; changed content needs fresh review. Latched risk and explicit removal, T+1, CORE, maximum quantity, whole positive 100-share simulation and idempotency remain covered. Old dated canonical bytes/hashes and authorization bounds remain identical. Explicit and ambiguous deadlines remain visible and cannot be hidden behind the new default. The formal API and one `/plans` browser flow agree with the contract. The Chinese generation template no longer treats a missing cutoff as an omission, while retaining single-signal windows and other missing-parameter semantics.

**Verification and exclusions.** Use deterministic temporary databases/fake providers only: `.venv/Scripts/python.exe -m pytest <affected tests> -q -m 'not live'`, `.venv/Scripts/python.exe scripts/generate_frontend_types.py --check`, affected Ruff checks, `npm run test -- --run`, `npm run type-check`, `npm run build`, and the current Playwright workflow. Reuse unaffected acceptance rather than repeating expensive backtest capacity runs. No other strategies, indicators, providers, recovery architecture, index features, fundamentals boundaries, accounting design, broker execution, production configuration/database, commits, pushes or deployments are in scope.


## U09. Final single-plan monitoring-loop API review (2026-10-09)

OpenAPI snapshot SHA-256: `dde2866b81a9710a51bf7817eeeb30513cfb4e844437adba7a2ef202fd52caa0`. This final scoped approval follows the implemented [monitoring-loop proposal](../backtesting/PROPOSAL-monitor-loop-backtest.md), [operations](../../operations/monitor-loop-backtest.md) and MV46 evidence. The user authorized completion and individual GitHub pushes of all remaining 20 tasks; approval here records the concrete reviewed implementation after its gates, rather than treating that authorization as verification.

Canonical monitor v2 snapshot SHA-256: `d34ffd622021a50127a6f92cbf81be8323884f1f5b2dc36e529a7ca2c0b9c807`. The approval identity above is compatibility monitor v1; both profiles have the same reviewed backtest differences, with their respective original monitoring surfaces exact.

Compared with the previously reviewed unified-research snapshot in `7a92f75`, the mounted contract has 62 paths: all 52 original paths remain, with the following 10 additions. Seven preparation paths cover create/read/source/extract/review/cancel/explicit recovery; three service paths cover inert status and explicit repair/resume/stop. No second plan family, daily successor, bulk run, simultaneous task, monitor-control or native export route is added.

| Added path | Reviewed operations |
|---|---|
| `/api/v1/backtest-preparations` | POST: 201 durable one-source preparation |
| `/api/v1/backtest-preparations/{preparation_id}` | GET: 200 durable progress |
| `/api/v1/backtest-preparations/{preparation_id}/source` | PUT: 200 revision-bound edit |
| `/api/v1/backtest-preparations/{preparation_id}/extractions` | POST: 202 explicit owned extraction |
| `/api/v1/backtest-preparations/{preparation_id}/reviews` | POST: 200 reviewed immutable manifest |
| `/api/v1/backtest-preparations/{preparation_id}/cancellations` | POST: 200 / 202 terminal or drain-pending cancellation |
| `/api/v1/backtest-preparations/{preparation_id}/recoveries` | POST: 200 explicit confirmed-ended recovery |
| `/api/v1/backtest-service` | GET: 200 inert state/capabilities |
| `/api/v1/backtest-service/recovery-requests` | POST: 202 scoped repair or exactly one selected resume |
| `/api/v1/backtest-service/stop-requests` | POST: 202 accepted owned stop |

Existing operation differences are confined to `POST /api/v1/backtest-runs` accepting the additive `PreparedBacktestRunCommand`, and GET/PATCH of `/api/v1/backtest-runs/{run_id}` accepting the additive `BacktestLoopRunView` response. Existing request parameters, receipt/status/error shapes, PATCH command and legacy branches remain exact. The three modified existing schemas are `BacktestDetailView`, `BacktestFillPage` and `BacktestRunPage`, adding the native event/fill/summary branches only; other properties and 100-item bounds remain exact. There are 108 additive reachable schemas, covering bounded preparation/source-review, shared Schema 5 conditions, opening-account/known-unknown facts, native causal reports and closed service commands. No original schema is removed or otherwise modified. Both generated profiles are checked against mounted routes.

Preparation mutations preserve local-origin/idempotency guards, strict revision bindings, single-source input, 3 attempts, closed candidate variants and unknown/cancelled-call drain fences. Submission freezes one reviewed plan/account with one resolved cutoff; replay consumes copied evidence and adds no provider/AI work. Native results preserve exact money, provenance, causal receipt identities and ordered paging. Internal stored fill keys bind the run while public receipt identifiers and exact legacy verification remain stable. Native loop exports continue returning 409 before streaming; frozen supported exports remain compatible.

Service status is inert and controls bind boot `epoch`, `expectedRevision`, original body/key and at most one selected `resumeJobIds` entry. Accepted 202 control receipts are not cleanup completion. READ_READY/READY never authorize backlog automatically. One unfinished task blocks new and mutually exclusive operations until terminal state or explicit evidence-backed recovery. Cancellation-in-progress and unknown work keep the slot; owned late work blocks replacement until physical drain. Real bounded SQLite BUSY/LOCKED metadata conflicts use the existing 503/Retry-After envelope, preserve original request retry and do not change other SQL faults. Service/thread limits and the five-experiments-per-ten-minutes measured-load boundary remain those documented in ML15–ML17/ML-O08/ML-O09.

U04/MV12 retain the historical `a0915f7` approval mismatch and the separately reviewed correction for `7a92f75`. This U09 approval supersedes the current contract identity only after the final interface checks recorded in MV46; it does not erase earlier failures, certify live AI/market providers, approve production migration/deployment or extend the accepted shared-process limits.

## U10. Authorized index overview contract extension (2026-10-09)

OpenAPI snapshot SHA-256: `76a63344e2ff29ed50c44d4ff7a5fa1e5f5f2faf938274991f8b0b6edd194c29`. Canonical monitor v2 snapshot SHA-256: `a2d99ac2c89cca1dd031cf2045251be24524550da80f1012df1e36cb0a4d595f`. The user authorized implementation and acceptance of [SPEC-index-close-display-repair](SPEC-index-close-display-repair.md) ICDR01–ICDR10 on 2026-10-09. U09 retains its historical monitoring-loop approval and scope.

The scoped comparison against the U09 snapshots proves that both profiles retain every existing path and schema unchanged. Each profile now has 63 paths: the sole added operation is readonly `GET /api/v1/market-indexes/overview`, with five supporting schemas: `MarketIndexLatestAcquisition`, `MarketIndexOverviewData`, `MarketIndexOverviewItem`, `MarketIndexOverviewResponse`, and `MarketSessionView`. It introduces no plan, accounting, provider or execution operation. Generated snapshots/types match the actual route. Executed acceptance and rollout results are recorded in the [paired verification report](../../verification/2026-10-09-index-close-display-repair.md).

## U11. Daily continuity concrete API review (2026-10-11)

OpenAPI snapshot SHA-256: `7fc0340a8b2a07414f09dc09f2fd894f4be6aeb3aa4401323cea8c0c691f4a43`. Canonical monitor v2 snapshot SHA-256: `b9d8b1e79b3c0b4637c91095ad34cff671b96c3d6cc39150eefd05218cacbf65`. Generated TypeScript SHA-256: compatibility `5dccf9683a0def43a65dcee44fcbeddb6b0b212c70b7b0139a0cd5d18461b047`; canonical `80d3a8e49f490a26f3daee1ed5411caf0f1eae27d281c548a21c7e21a03bb477`.

Under RP05-A03 standing authorization, this approval records independent review of both actual generated diffs against U10, based on implementation through `05cad3e` plus the public create-discriminator correction. Authorization is distinct from verification. U09/U10 historical identities remain. Each profile now has 64 paths: only readonly `GET /api/v1/backtest-preparations/{preparation_id}/items` is added. The seven existing preparation operations and run POST/GET/PATCH gain explicit v2 branches (10 existing operations total); their operation IDs and error responses remain exact. No paths or old schemas are removed. Only `PreparationCreateCommand`, `BacktestRunPage`, and `BacktestDetailView` change by additive unions; the other 397/410 old schemas and all monitoring operations are unchanged.

The 36 new schemas cover bounded collection creation/progress/pages, item correction/whole-chain review, source-bound candidate evidence, version transitions and continuous results. Creation requires `schema_version: backtest-preparation-v2`; other collection mutations require `schemaVersion: backtest-preparation-v2`; scheduled run submission requires `schemaVersion: prepared-loop-plan-v2`. Sources/versions remain at most 256, item pages at most 100 with exact expectedRevision and adaptive complete-item nextOffset. Revisions remain JavaScript-safe integers. The existing 4 MiB request/result and 2 MiB preparation projection bounds apply; generated array types cannot enforce runtime length limits.

`monitor-loop-result-v2` exposes ordered versions/provenance and a typed `backtest-report-v5` header through `report_schema_version`. The public header excludes the private complete schedule and raw sources, and is not independently hash-recomputable as a full private report. Backend immutable report/input verification remains mandatory. Legacy v1 preparation, v4 report bytes/hashes, supported exports, one unfinished operation, cancellation/unknown drain exclusion, one same-process worker and latest-30 retention remain. Loop exports still return 409. No new global resource, quota, live monitoring control, production migration or deployment is approved.

Independent review reproduced the optional-create-discriminator mismatch in both profiles before repair; the public subclass now matches actual HTTP dispatch while the private default remains exact. Both generated TypeScript files match their renderers. Actual contract gates and remaining UI acceptance are recorded under RP-V14; this API approval does not claim completion of RP-T15–RP-T20.

## U12. Daily continuity operational closure (2026-10-11)

RP-T01–RP-T20 and RP-C01–RP-C07 are complete under RP05-A03. The original ML-A07, ML-A11, ML-A13 and ML-A16–ML-A18 remain active acceptance and pass the recorded offline checks. One ordered source collection is extracted sequentially, reviewed as a chain and submitted once; daily replacement/continuation uses one continuous account and one result. Later account assertions cannot overwrite the ledger. Exact literal-source review and first-day opening-time repairs preserve the reviewed evidence boundaries and original server authority.

The [operations guide](../../operations/monitor-loop-backtest.md) and [verification report](../../verification/monitor-loop-backtest.md) RP-V19/RP-V20 record real Chrome business/retry/edit/exclusion coverage, complete equity, compatibility/fault tests and unchanged 600/600-second load gates. They distinguish synthetic AI/market inputs and measured shared-process limits from live-provider or maximum-capacity certification. U09/U10/U11 retain their historical scope; U11's four approved hashes remain exact and both generated profiles pass. This closure changes no public API shape or approval identity, performs no production migration/deployment and does not authorize new platform scope. Changes are local commits; no push occurs in this run.

## U13. Authorized single-plan library contract (2026-10-16)

The user's explicit single-source preparation / reviewed composition request authorizes these concrete paths in both monitor profiles: `GET /api/v1/backtest-plan-library`, `POST /api/v1/backtest-plan-library/preparations`, and `POST /api/v1/backtest-plan-library/compositions`. Preserve the exact path allowlist and existing public error envelopes. No monitoring activation contract changes.

The create body is `SingleSourcePreparationInput` (`preparation_id`, one `source`, optional exact `reviewed_base`). Composition accepts `PreparedPlanCompositionInput` (`preparation_id`, 1–256 unique `plans` references). Both writes require origin/idempotency guards and return 201. Library reads use `offset` and `limit` (1–100) and `no-store`, returning reviewed identities, hashes, source IDs, effective dates, symbol/name, predecessor reference and review time. Collection progress adds `workflow`, `editableSourceId`, and optional `baseAccount`. Existing source dates remain optional on save; effective-date preflight applies before extraction. Review and run routes retain existing versioned contracts.

The server owns chronology, immutable predecessor evidence, review, composition and continuous-account authority. Exact original write receipts remain replayable. See ML21 and SP01–SP05 for approved behavior, bounds and verification. English and Chinese copies describe the same fields and paths.

OpenAPI snapshot SHA-256: `dfdf2e1a1d33cc1f7023720c814b03ce8e8b982f6bb42ec8faeb79abfb2957be`

Canonical monitor v2 OpenAPI snapshot SHA-256: `c436a671a1734240fce9c4c758d366afb50e4e0f16e4b218117ff288a9ce41fb`

## U14. Source-confirmation contract (2026-10-16)

The user authorized source-backed repair and consolidated confirmation. Added optional `confirmationSummary` projections (`automaticFacts`, `questions`, `processingIssues`), `CONTEXT` classification, reviewable `SOURCE_INTERPRETATION`, nullable inactive zones/fixed-price reference dates, and ordered tranche signal modes. Legacy schemas retain their codecs; no review or execution approval is inferred. See [SC-01–SC-03](../../../tasks/source-confirmations.md) and the verification report.

OpenAPI snapshot SHA-256: `2d1a16ef1d13d3112abc4c3635f033ee8377c782c0c3679b97f8330b3f0a94e3`

Canonical monitor v2 OpenAPI snapshot SHA-256: `34d509fab8aa647e3404f74060d721c2cf0a2267bd6fc70738e3fa6e29b9bded`

## U15. Unified preparation and rule changes (2026-10-16)

The user authorized removal of the complete/update UI choice. Preparation defaults to the just-reviewed predecessor, with a unique latest single-asset fallback on a fresh page; ambiguous libraries require selection. Explicit new-chain selection remains available. The existing optional `reviewed_base` pins the exact immutable predecessor; API paths and schemas do not change.

Review presents `RETAIN`, `MODIFY`, `ADD` and `REVOKE` with values and evidence. Source-backed restatements can establish changes without internal rule IDs. Every unmentioned policy leaf must either have explicit retention scope, be restated unchanged with validated current evidence, or be an identical fixed product constant; otherwise inheritance remains unresolved. Cancellation must identify a unique prior rule and cannot be inferred from silence. Repeated identical compact-wire operations merge their evidence; conflicting actions remain errors. An empty account context is null only when it contains no facts, dependencies or extra keys. Represented unverified conditions remain unverified; warnings describing those conditions or inactive zones do not independently prohibit review.

Cash-only unknowns do not invalidate a previously reviewed policy for successor extraction. Source/candidate hashes, origin evidence, whole-plan review and continuous-account rules remain authoritative. See [UP01–UP03](../../../tasks/unified-preparation.md) and [verification](../../verification/2026-10-16-unified-preparation.md).

## U16. Position-only research funding and daily evidence (2026-10-17)

OpenAPI snapshot SHA-256: `de10c595c26c0ae375e3d895f28ba2b2cab8e929dba412de4aa005d1efd0f7fa`

Canonical monitor v2 OpenAPI snapshot SHA-256: `07d2b38c4eda309f402fa7540b944aaf7c92e08e2953ea082089efcb9e20763d`

The user explicitly requested removing initial-cash requirements. New source reviews use `PositionLimitFunding` with `kind: POSITION_LIMIT_ONLY` in the existing cash discriminator. No new endpoint or funding UI selector is added. Historical `KNOWN` and `UNKNOWN` inputs and their source-evidence validation remain readable with their original semantics. New buys still enforce plan authority, position limits, T+1 and quantity rules. Fees/costs and trade PnL persist; capital return/equity drawdown remain unavailable. Frozen loop datasets optionally embed bounded adjustment-factor evidence; omission preserves legacy hashes. See [operations ML-O14](../../operations/monitor-loop-backtest.md) and [verification](../../verification/2026-10-17-daily-basis.md).

## U17. Source-backed prior-close prerequisite (2026-10-17)

The user's request to diagnose zero fills and automatically handle explicit source conditions authorizes the additive Schema 5 `DailyPriorClose` condition (`type: DAILY_PRIOR_CLOSE`, `since_date`, `price_fen`, `comparator: GT | GTE`). No endpoint changes. Only complete earlier-session closes in the inclusive `since_date` window can satisfy this prerequisite; the latest daily bar is the subsequent evaluation session and cannot establish both stages. Certified price-basis/history evidence is mandatory. Missing or truncated history stays `MISSING_INPUT`; a covered window without a qualifying earlier close is `UNSATISFIED` with `PRIOR_CLOSE_NOT_SATISFIED`.

Source normalization requires an explicit, unique recovery threshold, explicit recovery-before-retest order, a statement that recovery has not occurred, and a confirmed effective date. That date bounds the new recovery window as preparation metadata. Unchanged inherited rules keep their existing window. The original recovery clause and retest clause remain evidence-bound; retest, candle, volume and relative-index wording is not assigned invented thresholds. Unknown children remain visible even when a known false prerequisite determines the `ALL` result. Review presents the known prerequisite as an automatic fact, keeping only unresolved criteria in the business question. Existing reviewed versions/results remain immutable and need a new extraction/review/run to adopt this representation.

Prompt compaction removes redundant schema titles/discriminator annotations while preserving union constraints, source text, literal values and server validation. Both generated profiles and their TypeScript types include the new condition. Verification is recorded separately in [ZF-V01–ZF-V04](../../verification/2026-10-17-zero-fill-audit.md).

OpenAPI snapshot SHA-256: `fb3f08ff3826ae1d07be99c994565bea70d1667344280b966afe5579b9845df5`

Canonical monitor v2 OpenAPI snapshot SHA-256: `172d21503bca7283c5a6eea6d0279770187c0c16e43317854e0ed0ba828e41ba`

## U18. Per-plan result diagnostics (2026-10-17)

The user's result-page request authorizes optional `planDiagnostics: LoopDiagnostics | null` on existing `BacktestLoopRunView` and `BacktestScheduledRunView`; endpoint paths, frozen report codecs, report hashes and execution behavior remain unchanged. Nested diagnostic fields use the native snake_case convention. `availability` is `AVAILABLE | EXPIRED | UNAVAILABLE`; `plans` contains 1–256 identities in frozen order. Each item includes source/version/effective date, buy-rule and fill/evaluation counts, root-outcome counts, `review_status: PASSED`, categories, examples and a sampling marker. Per-plan fills are null if the retained audit is unavailable; they are never fabricated as zero.

Examples bind an audit sequence/time and root outcome to a requirement, actual evidence and reason. Categories distinguish `MARKET_UNMET`, `QUALITATIVE_UNRESOLVED`, `PROCESSING_ERROR`, `DATA_UNAVAILABLE`, `EXECUTION_BLOCKED`, `NO_BUY_RULE`, `NO_EVALUATION` and `CONDITION_MET`. Bound examples to eight per plan and 256 total; aggregate every retained evaluation, merge repeated daily criteria and exclude stale daily repetitions from examples. Exact decimal prices retain fractional-fen precision. A current quote alongside a prior-close requirement is explicitly labelled and cannot be presented as a qualifying prior close. Satisfied `ANY` alternatives do not expose unused unknown branches as blockers.

Read from the result-owned immutable input and retained audit in one read transaction. Verify row/event identities and the exact published stream digest before returning the bounded projection; publication's semantic validation remains authoritative. Failed/unreviewed preparations are absent from completed results, so their absence cannot be diagnosed as a current extraction failure. Missing detail produces an explicit availability state. Reading diagnostics triggers no AI call, strategy mutation, manual confirmation or new run. Native view validators bind versions, source dates and fill totals; frontend validation also accepts the legitimate `POSITION_LIMIT_ONLY` mode and null `baseHash` for independently reviewed library members while retaining non-null predecessor checks. See [RD01–RD03](../../../tasks/result-plan-diagnostics.md).

OpenAPI snapshot SHA-256: `4875f2c9c4404909ea78e285bccb0d92896675e0ad5dc7554acfdf3931f016d2`

Canonical monitor v2 OpenAPI snapshot SHA-256: `1a38659bbb064a60c9c604089d2b8479d0f51bda1eff8bed36da11662a67786d`

## U19. Generic predecessor inheritance and bounded correction (2026-10-17)

The user's generic-flow request authorizes a versioned `PREDECESSOR_PATCH` interpretation: the exact reviewed predecessor supplies all unmentioned rules and fields by default. This supersedes U15's explicit-retention requirement only for new patch candidates; legacy frozen inputs keep their original interpretation. Source-cited semantic changes identify `RETAIN`, `MODIFY`, `ADD` and `REVOKE` by stable identity. No new endpoint or automatic review authority is introduced.

Additive optional metadata includes operation `intent`/`rationale`, clause `semantic_role`, `SOURCE_SEMANTIC` bindings and the preparation interpretation contract. Each failed preparation attempt may retain up to 64 `repair_feedback` entries of at most 512 characters and `repair_context_json` of at most 32000 characters. At most two automatic corrections share the existing three-attempt limit; each remains bound to the source, predecessor and worker ownership. Feedback describes processing failures. Genuine source ambiguity remains a business question, while an omitted unchanged rule needs no confirmation. Previous unapproved candidates remain untrusted correction context and cannot approve themselves.

Private AI transport now requests `monitor-loop-delta-wire-v3`, including execution-authority and temporal-order checks. These fields do not add public endpoints. Candidate storage uses lossless `source-clause-pool-v2` evidence/path deduplication with bounded expansion and backward readers; public schemas and the hashes below are unchanged. Explicitly revoked rules are removed before final collection limits and evidence-index resolution.

Both generated profiles and frontend contracts reflect these additions. This records contract scope, not successful live-model acceptance or deployment. See [GI-01–GI-02](../../../tasks/generic-plan-inheritance.md) and the [verification record](../../verification/2026-10-17-generic-inheritance.md).

OpenAPI snapshot SHA-256: `f0a049aaacea9bf5d9371bc6402c5954cd8bb4c83097cf9aa18d55e63432d0c8`

Canonical monitor v2 OpenAPI snapshot SHA-256: `bfeab749334df8adbd2324be09ab2b3e1153d3b8d6928c53928f06a49e9f44b1`


## U20 — Frozen result rule comparison

A completed continuous run exposes `GET /api/v1/backtest-runs/{run_id}/rule-changes/{source_id}` as a read-only, one-source response. `BacktestRuleChangesView` binds `runId`, `manifestHash`, `sourceId`, `versionId`, `previousSourceId`, and `previousVersionId`; `relationship` is `INITIAL`, `INHERITED`, or `INDEPENDENT`. `changes` contains at most 64 `PlanChange` values with complete `before`/`after` values and `RETAIN`/`MODIFY`/`ADD`/`REVOKE` actions. Compare final frozen policy sections and stable rule identities (risk branches use kind); ignore plan identity fields and list reordering. Do not interpret new source text or trust stale pre-correction change lists. Independent legacy versions compare adjacent policies without claiming inherited review lineage. Missing runs, sources or unsupported single-plan runs return 404.

The result UI loads one source at a time, validates run/manifest/version/predecessor identity, rejects stale responses and offers explicit retry. Show all groups and full fields, distinguish unchanged fields within modified rules, and convert integer fen values and fixed FEN references to yuan. Existing result summary limits and frozen report identities remain unchanged. No AI, replay, database migration or new trading authority is involved. Acceptance and bilingual verification follow `tasks/result-rule-comparisons.md`.

OpenAPI snapshot SHA-256: `cbc73be169c2f0a9b2758f8f93655813a6b8d17279a1340457ac30a4a320ae38`

Canonical monitor v2 OpenAPI snapshot SHA-256: `6dd7e9edf672b427782a9714e86e5bf364d50381a85b1963301914639a2b5f2c`


## U21 — Risk withdrawal applicability

The source recheck authorizes an optional `scope_assessment` on `PlanUpdateOperation`: `ENTIRE_RULE | PARTIAL_RULE | CONTEXT_ONLY | UNCLEAR`. Omitted values remain omitted in legacy serialization. New private `monitor-loop-delta-wire-v4` requires applicability assessment of every predecessor risk branch; missing assessment is a bounded AI correction, not a missing-source question. Scope-bearing retention must survive context normalization. Whole-rule withdrawal requires entire-rule authority; a new-position exclusion cannot delete protection for all holdings. Preserve prior risk/price evidence in a non-executable candidate when partial applicability cannot be represented. `UPDATE_PARTIAL_SCOPE_UNSUPPORTED` describes a system execution limitation, not manual source facts or permission to apply an unrestricted inherited exit.

Historical frozen reads retain original hashes. New library predecessor/composition use is revalidated; outdated scope returns `REVIEWED_RISK_SCOPE_RECHECK_REQUIRED`. Only already reviewed records may request historical validation. No endpoint or scoped holding-execution engine is added. See [RW-01–RW-03](../../../tasks/risk-withdrawal-scope.md) and the [source audit](../../verification/2026-10-17-risk-scope-audit.md).

OpenAPI snapshot SHA-256: `ddeb1af3aec464d7ac62410df7b3fba991994626555c12b8eb104897d474fe28`

Canonical monitor v2 OpenAPI snapshot SHA-256: `dff005b984e4c76406c7529306f7fbb88f3bd75a17036cbf2966dc1f6725c891`

## U22. Risk execution by holding cohort (2026-10-18)

The user authorized completing the scope execution boundary recorded in U21. Schema 5 risk branches add optional `holding_scope` (`mode: BEFORE_TRADE_DATE | FROM_TRADE_DATE`, `trade_date`, optional exclusive `end_trade_date`), stable `rule_id`, and paired ordinary-risk `risk_line_fen` / `risk_comparison`. At most 64 distinct risk identities are supported. Schema 4 contracts remain unchanged; absent optional fields retain historical serialization. Exact lot windows intersect later restrictions and cannot silently widen inherited protection.

An explicit exclusion of new positions becomes a source-bound scope modification, retaining the prior price, target, confirmation and suspension policy. Omitted old-position instructions inherit the reviewed predecessor. `scope_change: EXISTING_POSITIONS_ONLY | NEW_POSITIONS_ONLY` is optional operation metadata. Private `monitor-loop-delta-wire-v5` and bounded focused scope correction distinguish existing/new applicability from whole-rule revocation. A missing direction is an automatic processing correction; genuine source ambiguity stays distinct. No manual confirmation is required to compensate for engine limitations. No new stop is invented for new entries.

Risk evaluation, entry blocking and fulfillment use eligible holdings. Initial holdings can be classified by their earlier opening observation without inventing an acquisition date. New simulation batches and loop lots optionally record `plan_version_id`. Risk actions, simulation state and receipts optionally retain `lot_allocations` (`id`, `bucket`, `quantity`), bounded by the existing 500-lot limit. Execution atomically recomputes authorized allocations, enforces T+1 and known sellability, debits exact batches and releases their actual costs. Excluded lots cannot substitute for unavailable old lots. Confirmation remains latched across plan switches; clearing the eligible cohort fulfills its obligation while other holdings remain.

Existing API paths expose these additive fields; no new endpoint or trading approval is introduced. Results display applicability and lot-specific exits beside full rule comparisons. The complete comparison bound is 192 entries, accommodating disjoint old/new identities and policy sections within the 64-risk limit; operation proposals remain bounded to 64. Prior frozen runs remain historical; revised reviewed policy produces a new input/run identity. See [CR-01–CR-03](../../../tasks/cohort-risk-execution.md) and [actual verification](../../verification/2026-10-18-cohort-risk-execution.md).

OpenAPI snapshot SHA-256: `5d6dff24961ae06dafe422211775851ff1fc55cbb91267e9d5b79f8a58261404`

Canonical monitor v2 OpenAPI snapshot SHA-256: `4c033709abf001c88e6a1ae9ee667b90359b51a3f34b6d34ad63edc9ef3b73d9`

## U23. Run-list coverage-date filters (2026-10-18)

The user authorized simplifying run-list filters and separating replay cutoff from actual execution completion. Common dates mean the inclusive coverage end date `eventEnd` for every result kind. `GET /api/v1/backtest-runs` adds optional `eventEndFrom` / `eventEndTo`, each a valid `YYYY-MM-DD`; reversed ranges, invalid dates, duplicate keys and unknown query keys remain rejected. They combine with existing filters using AND and participate in the signed cursor context before SQL pagination. The store compares the canonical summary's `event_end`, not `completed_at`, job completion or today's date.

The existing filter response adds optional nullable date fields, omitted when unused so old unfiltered payloads and cursor contexts remain unchanged. The frontend validates both the echoed date filters and every returned item's coverage. Existing `completedFrom` / `completedTo` retain their original result-timestamp meaning for old API clients/links; they are not redefined as actual task completion. Historical loop `completedAt` is the evidence cutoff. Frozen reports, hashes, stored timestamps, retention and the fixed `completedAt:desc,runId:desc` order do not change. The table labels that value as result time, and static text explains the sort; actual task completion remains a separate job fact.

The UI contains stock, coverage-end dates and retention status. Result actions use “保留” / “取消保留”; retained details are exempt from routine expiry cleanup. This is UI wording only; `pinned` and storage semantics remain unchanged. Following the user's further simplification, dataset hash and single-version ID have no filter controls or disclosure entrances. Page URLs drop `datasetHash` / `planVersionId` and their cursor before the first list read, returning to page 1 while retaining other conditions; internal API filters and stored identifiers remain unchanged. Old timestamp link conditions are shown only when present as explicitly labelled old-link time conditions; they are never silently converted to coverage dates. See [RF-01–RF-03](../../../tasks/run-record-filters.md) and [verification](../../verification/2026-10-18-run-record-filters.md).

OpenAPI snapshot SHA-256: `a94974a7d4b7ec26239b72574d87b4a97fd3dbda353833b5a7eb7056e398d67b`

Canonical monitor v2 OpenAPI snapshot SHA-256: `a3833f1fac7735528866dd2ab3a6989ce519657c45c9e044871a626d51784e7d`

## U24. Reliable history reads and preparation progress (2026-10-18)

Read-only metadata calls may wait for the existing owned thread: at most 8 waiting reads, each with a 5-second admission deadline. There is still at most one physical call per metadata owner. Mutations retain immediate occupied-slot rejection; heavy-job admission, thread counts, control acknowledgement, initialization watchdog and physical-drain rules are unchanged. Waiting cancellation/timeout never submits later work, and cancelling an active HTTP waiter does not release its physical thread. Completion/cleanup observes admitted readers before acquiring the metadata slot. SQL BUSY/LOCKED, overload and stopped services retain their existing 503 contracts.

Backtest history and library GET transport retries only a classified `SERVICE_UNAVAILABLE` / 503, at most 3 total attempts separated by 1 second, with abortable waits. It never retries POST/PUT, other errors or invalid success payloads. Preparation polling stays separate: every 2 seconds during existing work; initial or incomplete terminal-detail reads get at most 3 additional refreshes for transient 503/revision 409. Only a complete successful summary/detail read resets that recovery count. Navigation/unmount aborts timers and stale reads. No GET repeats extraction, review, cancellation or execution.

Frontend preparation validation accepts the existing optional `confirmationSummary`, `repair_feedback` and `repair_context_json`, preserving closed keys, source/revision binding and diagnostic bounds (64 feedback strings, 512 characters each; context 32000 characters). Preparation projections also enforce the frontend's existing 50000-node/32-depth budget alongside 2 MiB; adaptive detail pages return remaining complete items through `nextOffset` without truncating source evidence or raising limits. It does not create new source facts or bypass semantic review. A legacy candidate's required supplement controls remain visible even with a confirmation summary; a display-only summary cannot hide an outstanding review requirement. Preparation initialization logs distinguish watchdog expiry from failure class without recording source bodies or credentials.

Public schemas, OpenAPI snapshots, hashes, stored candidates and frozen reports remain unchanged. See [BR-01–BR-03](../../../tasks/backtest-read-reliability.md) and [verification](../../verification/2026-10-18-backtest-read-reliability.md).

## U25. Automatic data preparation at start (2026-10-18)

The user authorized removing the four manual preparation controls. A reviewed-source start now checks local evidence, fills missing closed historical data, verifies again and submits the frozen-plan run command. Start authorizes this bounded data preparation; a page visit/URL read never downloads data or authorizes AI. Existing sync/verification APIs remain compatible. Legacy version/dataset replay retains its already-frozen dataset.

The additive read-only contract is `GET /api/v1/backtest-run-data?preparationId=...&manifestHash=...&endDate=YYYY-MM-DD`. Optional `endDate` keeps the existing Shanghai submission-date default. `PreparedBacktestDataView` returns `preparationId`, `manifestHash`, `endDate`, `ready`, `syncScope` and `blockers`, with `Cache-Control: no-store`. The exact reviewed manifest is required; invalid, duplicate, unknown queries and stale bindings fail. Stock, start, warm-up and closed sync end come from server rules/calendar. Final submission rechecks authority, boundary and evidence before copying input. No worker, task kind, database migration or AI call is added.

Only an explicit start with missing data sequences an existing durable `DATA_SYNC`, using `allowNetwork: true` and `refresh: false`. Authoritative progress uses the existing serialized 2-second poll. Verification failure blocks `BACKTEST_RUN`. Lost mutation receipts retain the original body/key; no new intent can replace an uncertain one. Explicit failure retry rechecks cache and preserves completed downloads. Cancellation blocks continuation even after late sync success. Unmount aborts reads and prevents later commands; an already accepted server job remains inspectable/cancellable through its record. Reload never silently continues the sequence or resumes history.

If mutable cache is missing, preparation may reuse verified result-owned facts. Lookup checks at most 20 matching first-plan inputs. Schedule/reviewed authority, opening account, data requirements, stock/date/profile and exact evidence cutoff must match; preserved warm-up may be longer, never shorter. Each day/artifact hash is verified. A new submission binds its own boundary/input/dataset identities and copies the same fact bytes without rewriting old inputs/days/reports. Different cutoffs/authority or damaged evidence cannot be reused. Existing retention/maintenance remains unchanged.

Historical data management becomes read-only: remove `应用到当前 URL`, `同步历史数据`, `本地验证数据集` and `刷新已缓存表面`; keep filters, paging and task inspection/cancellation. See [AD-01–AD-03](../../../tasks/automatic-backtest-data.md). The user approved this concrete behavior; the hashes below identify the additive data-check contract, not a change to trading rules or historical reports.

OpenAPI snapshot SHA-256: `6de1b8500f2b6bb217e419c191861579bb27cdaa8ee40078c1b6e566ddee2228`

Canonical monitor v2 OpenAPI snapshot SHA-256: `6a49893bef934394a1034eed225711cc152fb47684322878b2c84b6e08f9ad95`

## U26. Isolated verified result reads (2026-10-18)

The remaining completed-result 503 is a measured metadata head-of-line timeout. Summary projection must read and verify copied input, native report and diagnostics once in one retention-consistent snapshot. Preserve copied-day canonical/hash checks, report/input/summary binding, typed retained events and their complete published digest, diagnostic budgets and expiry states. No evidence, rule, historical input, report or SQL projection is rewritten.

Unlike U24's short metadata-overlap repair, this follow-up adds one lazy owned result-reading thread, not a heavy execution worker. Summary, rule-comparison and equity projections use it. It permits one physical call, at most 8 observers and 8 distinct in-flight keys, with a 60-second admission wait for different queued work. Metadata retains 8 waiting reads and 5 seconds; mutation admission and the heavy-job slot remain unchanged. Concurrent identical result reads share active work keyed by operation/run/source; summary keys also include pin state. Remove shared work on completion; a later request verifies current stored evidence again. No persistent response cache may hide retention or corruption changes.

Observer cancellation never cancels another observer or releases physical work. Include the new owner in stop/drain accounting and preserve sanitized SQL BUSY/LOCKED, stopping and overload 503/Retry-After behavior. Public routes/schemas, OpenAPI, dependencies, database schema and AI/network authority are unchanged. Actual verification compares both complete old/new report responses and all 50 snapshotted owned files; [RR-01–RR-03](../../../tasks/result-read-isolation.md) and [verification](../../verification/2026-10-18-result-read-isolation.md) record the scoped result, not a never-503/load guarantee.

## U27. Unified reviewed-plan reuse, 2026-10-19

OpenAPI snapshot SHA-256: `2b5963fcb0b5445fac66a4e701b608b22f0a441949da81956345a2c33a1c3985`. Canonical monitor v2 snapshot SHA-256: `ed664052450bd40c9978571c855ee4ed704d369d4853a667877277bbc8ed262f`. The user approved the bounded PRU01–PRU11 implementation and explicitly authorized deletion of the JSON/YAML import API. See [SPEC-plan-reuse-unification](../backtesting/SPEC-plan-reuse-unification.md) and [verification](../../verification/2026-10-19-plan-reuse-unification.md).

Add `POST /api/v1/backtest-plan-selections` and `GET /api/v1/backtest-plan-selections/{selection_id}`; extend the existing data-check/run command and result unions with selection-bound workbench alternatives. Freeze original reviewed plan identity and separately confirmed historical context, without re-extraction or live activation. New copied inputs use `monitor-loop-stored-input-v3` and `workbench-loop-input-v1`; old codecs, hashes, result bytes and prepared multi-plan execution remain authoritative. Only the tagged preparation store gains one immutable selection table (schema 1 → 2); older binaries reject that upgrade.

Delete `POST /api/v1/plan-imports`, `PlanImportCommand`, `PlanDocumentFormat` and the direct frontend client/form. Removed endpoints return the existing 404 envelope. Internal JSON/YAML codecs, original-text preparation, existing plans and results remain available. All other API paths and monitoring/provider/error/security semantics are unchanged. Generated artifacts match both mounted profiles; approval is limited to this addition/removal, not live-provider or deployment certification.


## U28. Reviewed plan library identity, 2026-10-19

OpenAPI snapshot SHA-256: `282b181606f85de400008eaf1ca44d396567f6348572d27f7f5807109be8260f`. Canonical monitor v2 snapshot SHA-256: `8d1bdf473c23f89d6c15635d1e60cd3cf713a92e62c2bef50c4054c0cf684591`. The user authorized clearer chain/predecessor/version display for eight existing records. Add only optional nullable `ReviewedPlanLibraryItem.identity` with `sourceHash`, `planHash`, `planVersionId` and `reviewedVersionHash`, projected from existing immutable reviewed inputs. No route, mutation, stored format/hash, composition rule or historical result changes. See [verification and read-only audit](../../verification/2026-10-19-plan-library-versions.md).

## U-MLP — Approved daily market linkage extension (2026-10-24)

The user approved MLP-D01–MLP-D06 and authorized all P0 tasks. The implementation extends the existing workflow as recorded in [the contract inventory](CONTRACT-market-linkage-p0.md), without adding or removing routes. Both generated profiles add 26 reachable models and modify 15 existing models solely through explicit linked draft/executable variants, optional decision/index evidence and editor capability fields. Existing Schema 5 model definitions and route signatures remain exact; `test_market_linkage_api.py` compares the projected legacy contract to `c7378a4` in both profiles. The existing review-context route is already authorized by [BR02](../backtesting/SPEC-backtest-review.md#br02-read-contract); its missing old test allowlist entry is corrected without route changes.

OpenAPI snapshot SHA-256: `e0ebc4c27b89f22159afcdd912b6d24007722cdf07ea9c32d734551c6e50ac19`

Canonical monitor v2 OpenAPI snapshot SHA-256: `e839b080b322445052fa34e135a777d8b29244e9ad519959b730e222ccaaac0b`

Generated TypeScript SHA-256: compatibility `6ae388bd5d528ea240793f43433f614c996c818f1e14c65a965c64518170e36c`; canonical `9c3b26bfbdf4e07cf15f9181d6abe78264fb64681d81ccff94b392722b87a7e0`.

## U-MLP1 — Approved per-occurrence exceptions (2026-10-24)

The user approved all six MLP1 decisions and authorized implementation and staged acceptance. The existing workflow gains `POST /api/v1/plan-exception-previews`, `POST /api/v1/plan-exception-decisions` and `POST /api/v1/plan-exception-revocations`, exactly as approved in [MLP1-09](SPEC-market-linkage-p1.md#mlp1-09--api-and-diagnostics). Schema 7 permissions never grant approval by themselves. Exact quantity, current evidence, revisions and the original next-session window remain server-owned; approval and revocation never change inventory. Explicit simulation remains separate.

Additive draft/runtime/editor/command/report unions carry candidate/approval evidence and the required event `actor_kind`; frozen research uses explicit v8 inputs and source events with separate execution scripts and provenance. [MLC1-02–MLC1-07](CONTRACT-market-linkage-p1.md) records the exact encodings. Existing Schema 1–6 semantics, old component projections and public error contracts remain covered by tests; no route is removed and no legacy plan is silently upgraded. This record reconciles the final artifacts with the already approved P1 scope, without extending live-provider or deployment authorization.

OpenAPI snapshot SHA-256: `8d0a3bf2cad7272b41cb6d0e644b12593f4a422b738f0b7492c521e8742a6d82`

Canonical monitor v2 OpenAPI snapshot SHA-256: `5ee3f6311aa13d37e615438d25d741a8568811eb609eca3caa830659236ba9b0`

Generated TypeScript SHA-256: compatibility `0db9c542dc72d30f0fccb29902c8a7670a3c9cee3bf0da47b23cc41df3f3f468`; canonical `5a95e2d2311fa6fc505f962c8f5c0ddbf1dc4c807a7d1895293261ced343fc5a`.

## U-MLP2 — Approved pretrade policies (2026-10-26)

The user approved MLP2-D01–MLP2-D06 and implementation. Add only `POST /api/v1/plan-economics-previews` as specified in [MLP2-S06](SPEC-market-linkage-p2.md). It reads server-owned current evidence, validates exact ordinary/exception quantity and returns estimates with literal `authorityGranted=false`; it creates no candidate, approval, simulation or inventory mutation. Existing same-origin admission and public error contracts apply.

Schema 8 / condition-plan-v4 / plan-extract-v11 adds strict policies, nullable review candidates, optional frozen sizing/economics and editor capabilities. Backtest-run-v9 and reference-checked reports retain frozen policies and separate exception event/operation authority. New optional fields are omitted from historical records. Both profiles preserve the prior route/model projection after removing only enumerated approved additions; no route is removed. [MLP2-K01–MLP2-K05](CONTRACT-market-linkage-p2.md) define the wire details. This records the approved scope and generated artifacts, not live-data or deployment approval.

OpenAPI snapshot SHA-256: `e1f840fbf03fcc868753b98e78185a6060e31ff9c46270a7d1e66b13c969c749`

Canonical monitor v2 OpenAPI snapshot SHA-256: `4149e96e4ce54f76bab84d0f36d6e9465040e3c9801732a413023015e3e87f80`

Generated TypeScript SHA-256: compatibility `931d2db0738738e47254afa858f26115fb531ba80f8cd3bf10bc9043e2d2f97a`; canonical `6f485c92d4470f4521b68d51a85f9be8af670ac4153ebf9a6ee9087abf7a7b0c`.

## U-MLP3 — Approved current monetary policies (2026-10-26)

The user approved MLP3-D01–MLP3-D06 and implementation. Add only the three capital routes in [MLP3-K05/K08](CONTRACT-market-linkage-p3.md): bounded current simulation book reading, explicit reviewed opening/reconciliation, and read-only capital previews. Preview and opening receipts carry literal authorityGranted=false; opening also carries inventoryChanged=false. Existing same-origin/idempotency/admission controls and public errors remain. Schema9 current review/runtime/exception unions add explicit capital policy/capacity evidence; no fake max_qty, clipping or implicit approval. Frozen9 uses backtest-run-v10 and explicit unified-research-input-v3/capital programs. Availability-ordered source events, exact lot references and verified report evidence preserve isolated accounts; no current live-book lookup is allowed. Both profiles retain the historical projection after only enumerated P3 additions.

OpenAPI snapshot SHA-256: `4bd255a77fe39fb647a0475df4368bf5c32ff04c8da2ad8416f45fafdb32d148`

Canonical monitor v2 OpenAPI snapshot SHA-256: `076ca6e32306c7cbe1fc3b2b2788ded8a36d823fe93d901fdefaa479b9e78c46`

Generated TypeScript SHA-256: compatibility `d76bca93615eb6c82c479228404916b5f70e26303cb11eef764f511e303c5ad6`; canonical `24d090d32d7ed32b15c98c7b4efc695f017364b724022acccaad0922f0a49829`.

## U-PMA — Approved source coverage API extension (2026-10-28)

The user approved PMA-D01–D06 and implementation of [plan-monitor-assurance](SPEC-plan-monitor-assurance.md), [source-condition-coverage](SPEC-source-condition-coverage.md) and the [current contract](CONTRACT-plan-monitor-assurance.md). This owner records the implemented T10a/T10b API scope: add only `GET /api/v1/plan-versions/{version_id}/source-coverage`. Its page and summary carry literal `authorityGranted=false`. Reading validates actual source/candidate/mapping and applicable review evidence without provider calls, business writes, heartbeat updates, migration, activation or delivery.

The ordered `OBLIGATION`, `ISSUE` and `NORMALIZATION_CHANGE` stream preserves exact source spans, global blockers, saved mapping proposals separately from `serverState`, exact registered human supplement links and current versus retained historical normalization changes. `HUMAN` origin alone does not confirm a row. Unproven forward conditions remain blocking regardless of proposed background/context labels; treatment uses finite supported server registries. Private provider raw/context/derivation carriers remain private. Pagination defaults to 50 rows, permits at most 100, limits the complete UTF-8 page to 1MiB and uses a signed cursor of at most 512 characters bound to the complete current evidence/revision. A whole row is never truncated; an individually oversized row is a 422 `SOURCE_COVERAGE_LIMIT_EXCEEDED`. Malformed/signature-invalid cursors are 422; an authenticated stale binding is 409 `SOURCE_COVERAGE_STALE`. Creating a new lifecycle instance resets its in-memory-key cursor scope and requires reloading the first page. The 150000-code-point analysis limit remains unchanged: a native-valid saved source beyond it retains the full source/mapping as `BLOCKED` with a global `SOURCE_COVERAGE_LIMIT_EXCEEDED`, no partial obligation ledger and no automatic-fidelity claim.

Both profiles add only optional nullable `sourceCoverage` to `PlanVersionSummary`, `PlanVersionView` and `PlanExtractionView`, and optional nullable `coverageEvidenceHash` / `coverageRulesVersion` to `PlanReviewConfirmationCommand`. The existing required field arrays remain unchanged. For a first confirmation with otherwise matching native evidence, missing/null coverage fields or blocked coverage return 409 `SOURCE_COVERAGE_REQUIRED`; well-formed stale source/content/review/coverage hashes or rules return 409 `SOURCE_COVERAGE_STALE`; malformed bodies remain 422 and damaged stored evidence remains a sanitized 500. A transport `SUCCEEDED` may have blocked coverage. `coverageComplete`, `currentReviewBound`, `canConfirmReview` and `canActivate` remain distinct; a historically sound `ACTIVE` version may be noncurrent with `canActivate=false`. Old save receipts omit absent `sourceCoverage`; source reads do not upgrade a historical receipt or manufacture automatic fidelity.

The ten new components are exactly `SourceCoverageIssueView`, `SourceCoveragePage`, `SourceCoverageSummaryView`, `SourceHumanSupplementLinkView`, `SourceIssueRow`, `SourceMappingProposalView`, `SourceNormalizationChangeView`, `SourceNormalizationRow`, `SourceObligationRow` and `SourceObligationView`. `test_source_coverage_api_projection.py` removes only this component set, the single GET and the five named property additions, then reproduces the exact U-MLP3 OpenAPI and TypeScript hashes in both profiles. Earlier P0–P3 projection checks compose this source-only projection first. Existing routes, unrelated schemas, resource limits, frozen payloads and historical hashes retain their prior meaning; U-MLP3 and its hashes above remain historical approvals.

The four outputs are generated together by `.\.venv\Scripts\python.exe -X utf8 scripts/generate_frontend_types.py`; its default `--check` verifies canonical monitor v2 and compatibility monitor v1 without writing. This scoped API record does not complete the later UI, monitor-readiness, real-extraction acceptance or actual-installation readiness checkpoints, and grants no additional deployment or external-operation permission.

OpenAPI snapshot SHA-256: `c426102e7f9815b549a463a4fb4c38ec3c15c97213cd09864e65147a9a935cd7`

Canonical monitor v2 OpenAPI snapshot SHA-256: `0361f3b1b69a23399ee8e3ec89cce87ef832c04980e7bcc88aeba72b2c0fd1f9`

Generated TypeScript SHA-256: compatibility `7db80baf8b0a53b837795ac1a0ae0bb8362c390af491068d5bbfc2a201d45256`; canonical `8fdce46fec658cacfb7b782bcc91163c1ec0fa4b02d441c5d3c7356d114b5ddc`.

## U-H04 — Implemented accurate ordinary fact selection (2026-11-01)

This implementation-owner record follows the user's existing H04 implementation authorization within PMA; it is not a new human signature, strategy approval or replacement for the historical U-PMA/U-MLP3 approvals above. [PMA-K45](CONTRACT-plan-monitor-assurance.md) owns the narrow addition to existing `POST /api/v1/plan-facts`: optional, nonnullable `DailyFactCommand.conditionSelection`, containing only `ownerKind`, `ownerId`, `conditionPath`, plus the single closed `DailyFactConditionSelection` component. Only schema5 ORDINARY_RULE / ORDINARY_CONFIRMATION / TRADE_DATE official-daily or completed-minute facts are publicly admitted. Other owners, reset, SIGNAL scope and schema6–9 remain rejected; no catalog endpoint or UI is added.

Omission preserves old command model/JSON/request-hash bytes and existing null fields; explicit null, alias/name double writes and nested extras reject422. Changed selector under the same idempotency key retains existing FACT422 rejection; stale CAS remains409. Actual server-side native/SQL/source/review/observation validation derives the binding, protects immutable target/observation and rejects erase/upgrade/move. Existing contentHash remains required but grants no authority. Client target/source digests and observation objects are not trusted inputs. Completed matching old/new receipts replay without an additional FACT/FACT audit; existing reevaluation and separate action/send gates remain. The independently written old request preimage is397 UTF-8 bytes, SHA256 `aa1daa25a90755da03407c0de12d47ed23b506e12ad0ce9e58015097b44115af`.

Both profile artifacts match the C1 pre-rendered bytes. The narrow test projection first verifies the complete optional/nonnullable field and closed component's literal shape, then removes only that property/component to restore the exact four historical U-PMA hashes. The unchanged source-only projection then restores the exact U-MLP3 hashes, and earlier P0–P3/schema5 projection callers compose the same chain. No historical digest/assertion is replaced, no input document is mutated, and unrelated fields/components/routes/constraints still fail. This owner record does not close PMA, corpus extraction, original03/04, X09/X12/resource blockers, UI, monitor-readiness or actual installation, and authorizes no provider call, user-database change, acquisition or real send.

OpenAPI snapshot SHA-256: `8821fa8577e72eab4b607bf18306c0ccca4e30b00fa686616c9f84abcdc66563`

Canonical monitor v2 OpenAPI snapshot SHA-256: `27f111593d3d95d2df5722122f5ec914c068494c69ef0b0ed6986e6c59d72bba`

Generated TypeScript SHA-256: compatibility `0e160cf924a1376893b2b463d6aac4970ca22c33caf4d2f13798dad6a985efb8`; canonical `1780d5e3801ddeef0f7105bfcd70ecfc5bd134bc0859ce010a0d9b396f9621f7`.

### Retired case-specific minute entry (2026-12-09)

Both public schema profiles retire `MINUTE_FIRST_BUY_PULLBACK`, its nested board gate, and `board_known_at`. The plan and replay decoders still enforce their closed contracts. The daily entry routes, confirmation-day index gate, route-specific stop and persistent Schema 10 buy suspension remain supported. For the original bytes and records, use the [read-only archive inspection guide](../../operations/stock-specific-archives.md).

The generic signal cutoff remains `execution_expires_at` (`executionExpiresAt` in the Web contract). A signal with a stored intraday cutoff expires at that cutoff or at the execution session close, whichever comes first. The [Schema 10 MACD history exception](SPEC-market-linkage-workflow.md) still permits 501 completed observations for the prior-session `MACD_HIST(12,26,9)` comparison with a warmup of 500. Other leaves retain their 500-observation bound.

OpenAPI snapshot SHA-256: `73d2c2867cfb842d8d1d21762b099b316ffc991cc299c492f0deb1b82f87b7f7`

Canonical monitor v2 OpenAPI snapshot SHA-256: `6d1e2e7c9f482c1707733ee7d2fe08106551482c84dcde30fa5917baff1d84c1`

Generated TypeScript SHA-256: compatibility `9baf38b15e4720cee4a412312f669ce376f163cefc47b1600c29f8292fa01a15`, canonical `195e83d25b6f358b8c7bbf739ad2c82d7992ea8a05ccfee5907bad41c24b49bf`.

### Schema 10 pressure restriction review

The Schema 10 editor schema exposes the optional `pressure_no_chase` field for a `BUY` rule. Draft storage and source review accept the rule-owned field. Activation is blocked with `PRESSURE_NO_CHASE_TRADE_SOURCE_REQUIRED` while production has no trusted intraday traded-price source. The existing editor schema dictionary carries this change under both monitor profiles. [Pressure restriction contract](SPEC-pressure-no-chase.md)

### Schema 10 official-close withdrawal

The Schema 10 editor schema supplies the optional `official_close_revocation` and `revocation_recovery` fields for a `BUY` rule. Source review binds an exact formal close and rule owner. The runtime checks the nominal official price and permanently records a qualifying withdrawal. A new rule requires its own source review and exact predecessor withdrawal. Schema 10 public frozen replay remains unavailable. [Official-close withdrawal contract](SPEC-official-close-rule-revocation.md)

## U-PMA-readiness — Implemented monitor-readiness read contract (2026-11-14)

This implementation-owner record follows the existing PMA and [monitor-readiness](SPEC-monitor-readiness.md) MRD-S01–MRD-S10 authorization. It records the actual dual-profile owner/lifecycle bridge in `5b35edd` and shared public route in `0dbdd07`; the fixed implementation fingerprints below are regression fixtures, not a new human signature, strategy approval or replacement of U-H04/U-PMA/U-MLP3 historical approvals. Add only `GET /api/v1/plan-versions/{version_id}/monitor-readiness`, with one required UUID path parameter, no request body or new global header rule, and the existing public error envelope.

The closed `ReadinessAssessment` carries literal `contractVersion=plan-monitor-readiness-v1` and `authorityGranted=false`, actual admitted context, six axes, complete rule facts/states, summary and nullable original `freshUntil`. It preserves distinct source/review, runtime, data, inventory/capital and notification facts; approved quantity/consumption, current comparison, persisted risk obligation/origin/maintenance, channel configuration and exact historical delivery do not create trading or sending permission. Native risk/target fields retain snake_case; other readiness projections retain their existing camelCase aliases. Missing observations do not become FALSE or a future WAIT. MRD's narrow confirmation and notification subsets remain unchanged.

Both profiles reuse their selected composition's single retained physical `MonitorReadOwner`, real lifecycle progress and frozen proofs, bounded to8 reads/15s/2 attempts,10 active symbols,76 owners,50 total condition leaves and1MiB. Six axes and per-array bounds are represented in the schema; owner uniqueness, aggregate leaf count, temporal/context/source binding and byte limits also retain runtime validation. The v1 bridge delegates only readiness and its applicable lifetime hooks; older v1 direct-thread projections are not newly covered by this lease. No GET performs provider acquisition, evaluation, heartbeat renewal, business writes, migration, activation or notification. A missing/non-callable capability returns503; an exactly unknown version404; malformed UUID422; invalid or wrong-version service output is a sanitized500. A legitimate reader without current runtime facts remains UNKNOWN. Supported saved plans without assurance storage preserve UNKNOWN/UPGRADE_REQUIRED; unsupported historical plans retain existing503 rather than fabricated readiness rules. Storage pauses and stopped read admission reject503. Existing expiry and two-read revocation do not renew evidence.

Exactly27 additive components are admitted: `AxisReadiness`, `ChannelErrorCode`, `ConditionReadiness`, `DailyRiskBirth`, `DailyRiskEvaluation`, `DeliveryAttemptStatus`, `DeliveryChannel`, `ExpectedConfirmation`, `IntradayEvaluationTarget`, `InventoryRequirements`, `OfficialCloseEvaluationTarget`, `OrdinaryRiskCloseObservation`, `ReadinessAssessment`, `ReadinessContext`, `ReadinessDeliveryAttempt`, `ReadinessExecutionState`, `ReadinessMoneyFacts`, `ReadinessNotificationChannel`, `ReadinessNotificationFacts`, `ReadinessObservation`, `ReadinessRiskFacts`, `ReadinessRiskObligation`, `ReadinessRiskOrigin`, `ReadinessSnapshot`, `RecoveryDeliveryStatus`, `RuleReadiness`, `RuleReadinessFacts`. Their complete properties, required fields, references, closed enums, defaults, nullability and nested bounds were checked against MRD's existing models and frozen as explicit canonical JSON SHA-256 values in `test_plan_readiness_api_projection.py`. `DailyOrdinaryEvaluation` remains private and absent from public components; excluded ordinary evidence stays hidden in all old daily/monitor responses. The two target components are public through readiness's accurate target fields only.

The strict projection validates the entire unique GET and each of those27 complete component shapes before removing only that path/component set, reproducing all four fixed U-H04 OpenAPI/TypeScript hashes. It runs before `condition_selection_projection()`, including standalone prior-coverage callers. The unchanged H04 and source-only projections then reproduce U-PMA and U-MLP3 historical bytes; earlier P0–P3/schema5 callers retain the same chain. No input is mutated, no historical digest is replaced, and unrelated paths/components/fields/constraints are retained for fixed-hash rejection. Canonical JSON fingerprints distinguish bools from numbers instead of relying on Python's `false == 0` or `true == 1`. The additive integration check uses this exact projected baseline plus fixed H04 hashes, so updating generated outputs cannot turn it into a comparison with itself.

The following candidate bytes are rendered only to ignored verification evidence in T17a24; the four tracked U-H04 outputs are unchanged in this slice. The next generated-output companion must write exactly these bytes and pass actual artifact/generator checks. The old pre-projection path-list assertion in `test_openapi_snapshot.py::test_openapi_contains_only_approved_paths_and_public_error_schemas` also requires a narrow new-path registration before its unchanged projected old-path assertions; it remains an explicit pending gate. This owner does not claim completion of the generated/historical contract chain, full T17, UI, actual user installation, original03/04, C05 or real extraction acceptance. Real extraction remains0/48; no provider call, user-database change, real send, push or deployment is authorized.

Candidate compatibility OpenAPI snapshot SHA-256: `4b606849eb334bfb19888319ac40ba955d8eae61dd3a7e2204ac52ea76e5e301`

Candidate canonical monitor v2 OpenAPI snapshot SHA-256: `57985edb074683be169ea674a8b4c503402fad7a6b55917b839dff566c181464`

Candidate generated TypeScript SHA-256: compatibility `bc2d5f7e0315490d47d98593843110ce5fab62e4f0c815df6ab1bddeacee8f4b`; canonical `622ead01cea642615080d4e0df75e3567498d2b807fb82fa60ef706d4e1a88a2`.

T17a25 materialization update: `76031b3` writes all four candidate outputs above byte-for-byte and registers only the new pre-projection path. Both generator checks and35 unique actual-artifact/historical-contract checks pass (13 overlap with T17a24; do not sum as unique). The previously pending generated/path gate is closed. UI, joint scenarios, installation and corpus/final acceptance remain separate; the authority and capability limits above are unchanged.


## U-PBS-extraction — Current-only buy suspension extraction (2026-11-15)

[PBS section 6.1](SPEC-plan-buy-suspension.md#61-pbs-t01-frozen-engineering-contracts) owns the approved contract. Explicit configuration `ai.prompt_version: plan-extract-v13` selects `BuySuspensionPlanExtractionOutput` / `BuySuspensionPlanExtractionResult`, `contract_version="plan-buy-suspension-extraction-v1"`, with Schema10 / `condition-plan-v6` only. The existing `POST /api/v1/plan-extractions` and operation GET carry the review-only result through the configured service and existing extraction-record storage. No request field, new provider, second automatic extraction, page or family selector is added. The default remains `plan-extract-v12`; historical labels still use the existing v12 route. Existing v12 prompt bytes and Schema5–9 envelope admission are preserved. Wrong prompt/schema/envelope combinations reject rather than discard fields. Extraction success means a candidate was parsed, not that source review or activation passed.

The callable current continuation entry is `extract_buy_suspension_plan_update(request_id=..., source=..., context=..., config=..., provider=...)` in `ai/plan_update_extraction.py`. It requires explicit v13 configuration, one `PreparationSource`, and an exact `BuySuspensionPlanUpdateContext` built from the server-owned predecessor review with `context_from_review`. It performs one bounded provider call using `monitor-loop-update-extract-v2` / `monitor-loop-update-extraction-v2`. The existing `materialize_extraction` and source-change review owners deterministically preserve whole definitions, inherited field evidence and ordinary continuation start. Separate current-only review/materialization models keep the old v1 unions closed. Provider output cannot clear a ban: proposed guard changes or full replacement retain `BUY_SUSPENSION_REPLACEMENT_REVIEW_REQUIRED`. T04 owns source-hash-specific clarification/coverage; T08 owns exact reviewed replacement activation. This entry does not use the public frozen preparation worker. Its extraction, review and materialized candidates reject `to_preparation_candidate()` with `BUY_SUSPENSION_FROZEN_UNSUPPORTED`; historical materialization also rejects Schema10.

The prompt retains trigger, persistent all-plan BUY consequence, reviewed-replacement recovery and separate risk-line/buy-zone obligations. Missing source timeframe/predicate remains `buy_suspension.condition=null`; missing checking start remains `buy_suspension.effective_from=null`. Original 03/04 raw-source results remain blocked, including other unresolved obligations. Approved clarification is never fabricated by the model or written into the original source; T04 must bind it to the exact raw source hash and original obligation identity. A transient condition, SELL branch, generic reviewed fact or commentary cannot establish complete persistent-obligation coverage. Engineering fixtures are separately labeled; they do not constitute original-source positives or close F083/C05. T03 implements extraction only, not durable runtime state, BUY enforcement, activation, generated frontend completion or live readiness.

Offline verification uses `tests/unit/test_plan_buy_suspension_extraction.py`, `tests/unit/test_plan_buy_suspension_update_extraction.py`, `tests/integration/test_plan_buy_suspension_extraction_route.py` and `tests/integration/test_plan_buy_suspension_update_flow.py`. They exercise the real bounded parser and configured HTTP transport with offline substitutes, exact old/new admission, original source hashes and missing values, isolated extraction storage, inherited evidence, deterministic derivation and frozen rejection. Artifacts are under `build/pbs/t03/`; Python asynchronous-loop tests require the authorized localhost execution path. No user database, actual credentials, external provider call or user configuration mutation is required. Real extraction calls remain **0/48**.


## U-PBS-activation — Reviewed continuation and replacement (2026-11-15)

PBS-T08 uses the existing `POST /api/v1/plan-review-supplements`, `POST /api/v1/plan-review-previews`, `POST /api/v1/plan-drafts`, `POST /api/v1/plan-review-confirmations` and `POST /api/v1/plan-activations`. A finite complete replacement/retirement line and `strategy_effective_from = "<explicit +08:00 timestamp>"` are mandatory BUY relationships. Source coverage proves the proposal only. Registered intent must match source/content/span/start/retirement; unknown tails and other mandatory obligations remain blocking. Changed source text does not inherit another source's content-scoped registered intent.

The review writer resolves the actual activation predecessor, original guard owner and real guard state under the symbol transaction, then creates `BuySuspensionReplacementBinding` / `buy-suspension-replacement-v1` with the new review identity. Source proof does not require that future receipt. Activation rechecks source/review, activation revision, owner binding, definition and state revision/hash in its existing writer transaction. Approval alone never replaces the active plan. Copying IDs, dropping a guard, choosing Schema5–9 or deactivating cannot clear inherited authority. Recovery source hashes must differ from both the resolved owner and runtime predecessor sources. Truly unrelated contexts after explicit retirement and other symbols remain isolated.

Acknowledged absent state is revision0 with `predecessor_state_hash=null`; its start comes from the original definition and unresolved-through is present only when the actual calendar proves a target. Existing state uses its actual positive revision/hash. Old clear outcomes do not prove current coverage after target/generation changes or deactivation. Record appearance or changed bindings invalidates approval. Old absent/unverified/latched history is never rewritten to clear. A new guard requires its own bounded catch-up; explicit no-guard retirement requires no absent-guard interval, but `strategy_effective_from` still blocks early BUY. Accounting, consumed tranches, SELL and independent risk retain their rules.

`tests/integration/test_plan_buy_suspension_activation.py` tests real public registration/preview/save/review/activation, multi-version inheritance, stop/restart, stale approvals, new-guard catch-up, retirement, acknowledged unresolved/absent state, source/cache tampering, actual two-writer ordering and completed-trade idempotency. Evidence is under `build/pbs/t08/`. No new endpoint, worker, provider, generic lineage platform or public frozen support is added. T09–T12 remain separate; raw03/04 obligations, F083/C05 and actual monitoring readiness are not closed. Real provider calls remain **0/48**; no user database or real notification is used.

## U-PBS-enforcement — Current BUY admission (2026-11-15)

PBS-T07 reuses the signal lifecycle and `simulate_inventory` transaction. `confirm_signal` skips BUY before evaluating its condition when guard admission is missing or denied; `check_execution` sets executable quantity to zero, and a known latch invalidates pending BUY. SELL and independent risk retain their own prerequisites. Completed `SIMULATED` consumption, inventory, cost and tranche history are not reset or reversed. A missing `BUY_SUSPENSION` record for a guarded plan means unverified, not absence of the obligation. Schema10 without a guard field also requires owned runtime admission; field omission cannot supply replacement authority.

The existing runtime evaluation optionally retains `buy_suspension_owner_plan_version_id`, `buy_suspension_revision`, `buy_suspension_target`, `buy_suspension_blocker` and `buy_suspension_skipped_rules`. Blockers are `BUY_SUSPENSION_UNVERIFIED` or `BUY_SUSPENSION_LATCHED`. Owner identifies the original guard owner resolved from the actual activation history; absent records have no revision, and an unproved calendar target remains null. Skipped BUY rules have no invented condition evidence or truth value. Fields defaulting to null are omitted by native serialization, preserving old responses. These facts support later read-only readiness projection; they never authorize a trade. Guard admission and the actual current target join the runtime cache identity, alongside T06's captured revision fence.

`ProductionMonitorPipeline.buy_suspension_current(work, plan, expected_revision=...)` is a guard-only predicate over actual SQL/source, current clock target, generation, definition and review identity. Production injects it into the existing runtime service. The Web lifespan binds the plan service to the current composition, which resolves the presently owned runtime/pipeline on every call. `POST /api/v1/simulated-trades` passes that server callback to `simulate_inventory`; the public command gains no permission field. Direct participant callers also need the predicate for guarded BUY. Under the existing cause/symbol writer transaction, BUY checks both the current predicate and the evaluation's captured guard revision, then repeats the check beside accounting effects. Cached READY, stale requests and overlapping commands cannot bypass it. Idempotent replay returns a committed receipt without another fill. A stale post-command local reevaluation returns no new result; it does not undo the already committed command or replace the captured revision with a fresh permission.

T07 originally validated local engineering identity seeds. T08 now opens the existing Schema10 save/review/activation flow with actual inherited owner/retirement and `strategy_effective_from` resolution. Runtime metadata and the current predicate both use the original guard owner while separately checking the current active version/review. The T07 shared fixture now uses the real activation transaction and its event/audit chain. T09 owns readiness, T10 owns generated public contracts, and T12 owns final public-chain/browser acceptance. Schema5–9/v12/frozen meanings and original 03/04/PMA evidence remain unchanged; this does not close F083/C05.

Offline evidence is under `build/pbs/t07/`: `test_plan_buy_suspension_enforcement.py` and the integration files `test_plan_buy_suspension_runtime.py`, `test_plan_buy_suspension_authority_wiring.py`, `test_plan_buy_suspension_simulation.py`, `test_plan_buy_suspension_commit_races.py` and `test_plan_buy_suspension_risk_independence.py`. Tests use temporary SQLite, controlled clocks and offline SDK responses. They cover both tranches, pending signals, real corrections, cache/target changes, two-writer ordering, direct API/participant calls, idempotency, rollback and independent risk evaluation/notification/SELL. Provider calls remain **0/48**; no user database operation or real notification is performed.

## U-PBS-current — Exact public current-contract integration (2026-11-15)

PBS-T10 records the concrete current API delta under PBS-D01–PBS-D06 authorization. Both profiles retain every existing path and operation unchanged. The existing capability and editor owners add `buySuspensionExecutionVersion=condition-plan-v6` and optional `buySuspensionCandidateSchema`, and extend `supportedSchemaVersions` to include10. The original ordinary editor and base discriminator remain Schema5. The existing public save/read/preview/review/activation flow preserves Schema10 / `condition-plan-v6` canonical JSON, every guard/start field and the complete plan/content/source/review hashes. Parsing or reviewing a candidate grants no activation or BUY authority.

Exactly9 components are added: `BuySuspensionCoverage`, `BuySuspensionDefinition`, `BuySuspensionDraftDefinition`, `BuySuspensionPriceBasis`, `BuySuspensionReplacementBinding`, `BuySuspensionReplacementIntent`, `BuySuspensionTrigger`, `DailyBuySuspensionState`, `ReadinessBuySuspension`. Exactly10 existing components change: `AxisReadiness`, `ConditionReadiness`, `DailyEditorSchemaView`, `DailyEvaluationApiView`, `DailyReviewPreview`, `DailySupplement`, `DailySupplementCommand`, `ExplicitPlanCapabilityView`, `ReadinessSnapshot`, `RuleReadiness`. The first17 shapes are the frozen T09 handoff; the two additional capability/editor shapes complete the current public owner.

Source-bound supplement additions retain native names; the public command adds optional `sourceText` and `buySuspensionReplacementIntent`. Its former one-item supplement minimum is replaced by the runtime requirement for either supplements or an explicit registered replacement intent. Empty input still rejects; it never creates authority. Existing runtime metadata carries the exact five guard ownership/revision/target/blocker/skipped-rule fields. Readiness adds optional `snapshot.buySuspension`, per-rule `BUY_SUSPENDED` and reasons `BUY_SUSPENSION_LATCHED` / `STRATEGY_START_NOT_REACHED`. Native state/definition/replacement evidence keeps its original field names and validation. Absent guard projection is omitted; six axes,76 owners,50 leaves,1MiB, monitoring-health distinctions and literal `authorityGranted=false` remain. Readiness GET does not acquire, evaluate, repair or write.

The existing hand-written AI client now validates exact `plan-extract-v13` / Schema10 / `condition-plan-v6` pairing, including nullable unresolved guard inputs and the explicit five-minute start. It preserves the complete response and canonical draft JSON rather than coercing a legacy family. Old current prompts stay limited to Schema5–9; wrong tuples, guard fields on old families, mixed reference-market input and invented human/replacement authority reject. The public carrier uses `promptVersion` and `draftPlanJson`; `plan-buy-suspension-extraction-v1` remains the server extraction/storage envelope, not an invented public response field. The default remains `plan-extract-v12`; no configuration or credentials are changed. Current update-v2 stays separate from legacy update-v1 and public frozen preparation.

The exact PBS test projection validates complete literal shapes for all9 new and10 changed components, removes only the enumerated additions, restores the prior supplement minimum and capability defaults, then reproduces all four fixed pre-PBS MRD OpenAPI/TypeScript hashes. The unchanged historical MRD/H04/PMA/MLP3 chain follows. Unknown schemas, fields, paths, nested constraints and bool/number substitutions remain detectable; no historical fingerprint is replaced. Both generated files in each profile match the existing generator and preserve native names, fixed versions and false authority literals in positive/negative TypeScript compilation. This is regression evidence under existing authorization, not a new human signature or strategy approval.

Schema10 public frozen export/preparation/replay remains rejected with native `BUY_SUSPENSION_FROZEN_UNSUPPORTED` or the existing closed DTO validation. The real reviewed workbench reader and direct frozen runner reject before creating a compatible frozen selection or opening a dataset. Existing old-format manifests, engines, current-selection checks, payloads and hashes remain unchanged. No down-version conversion, frozen union expansion, provider or worker is added.

Reproducible evidence is under `build/pbs/t10/`, including original failures, isolated temporary databases, exact JSON/hash round trips, the actual server-generated frontend fixture, historical projections, both generated profiles and frontend AI/type checks. T11 workspace admission/display and T12 final browser/joint acceptance remain separate. Raw03/04 obligations, F083/C05 and remaining PMA gates remain open. Provider calls remain **0/48**; no user database, real acquisition/send, configuration change, commit or push is performed by T10.

OpenAPI snapshot SHA-256: `60e1d73b53f5adde383e8a2e17800f6e32fd8da60c4384af75136550d300daed`

Canonical monitor v2 OpenAPI snapshot SHA-256: `ddbeb849f1dcbb1af507818ea0b863ecc62ca991848d6497ac39df5e0170c41d`

Generated TypeScript SHA-256: compatibility `fff0e93d9ab25b8964143b2ab01fc4dd0a6b99b110a559fabaddedf6f6de55d1`; canonical `435fd1e0f297c0bfe997fb0baabc0e492bf1cbd8a79bfc904d70d56143a55376`.

## Minimal closed loop

AI judgments constitute coverage evidence after deterministic checks. Prices and share quantities must come from the cited source. The user's one-click approval is the sole authority for activation in this workflow.

### Extraction and coverage

One `plan-extract-v14` extraction task produces the candidate and its per-clause mapping. Web saves drafts under `source-coverage-rules-v2` when `ai.accept_ai_clause_treatments` is true. The default is false and uses `source-coverage-rules-v1`. Recompute stored evidence using the record's `rules_version`, including v1 records read after the switch is enabled. The v12 and v13 prompt bytes are preserved. Compared with v12, v14 changes two instruction passages and adds `AI_PROPOSED` to the embedded origin enum.

Under v2, a reasoned `CONTEXT` clause with a `HISTORICAL`, `ACCOUNT` or `COMMENTARY` role, no bound paths and no trading directive can become `AI_ACCEPTED_CONTEXT`. A matched policy binding unresolved solely because the server cannot recognize its wording can become `AI_ACCEPTED_BINDING` when the cited clause supports all price and share-quantity literals. Existing conflict, source-relation and upper-limit checks retain their blocking effect.

For a qualitative technical condition, `AI_PROPOSED` binds a proposed quantification to the exact clause. Its scope is the non-price, non-quantity leaves of `DAILY_VOLUME_RATIO`, `DAILY_CANDLE_RATIO`, `DAILY_CLOSE_SEQUENCE`, `MINUTE_VOLUME_TO_MEAN_GTE` and `DAILY_INDICATOR_COMPARE`, including the condition's own `type` leaf. The list of cited clause IDs must be nonempty, and every ID must exist. Price leaves (including a `.reference.value` with `unit == "FEN"`) and share quantities require literal source support. A qualifying policy clause can receive `AI_PROPOSED_QUANTIFICATION` under v2. Under v1 such bindings block with `AI_PROPOSED_REQUIRES_V2`. `SOURCE_INTERPRETATION` retains its independent derivation and interpretation checks. Model output cannot claim `HUMAN_SUPPLEMENT` or `HUMAN_SCOPE_SELECTION`.

### Approval and fill registration

The saved v2 summary shows accepted background, `AI_PROPOSED` parameters with their values and reasons, and remaining blockers. Approval requires complete current evidence bound to the saved version. On first approval, **批准并启用** sends `POST /api/v1/plan-review-confirmations` and, after successful confirmation, `POST /api/v1/plan-activations`. If activation fails after confirmation, a retry can reuse the still-valid review for that version. A coverage assessment grants no execution authority. The runtime evaluates the active plan and sends alerts. The user executes the order in the trading application.

`POST /api/v1/simulated-trades` records the fill for the bound cause and inventory revisions. Optional `actualPriceFen` is a positive integer in fen. For a supplied value the inclusive range is `0.7 * quote.price_fen <= actual_price_fen <= 1.3 * quote.price_fen`. An implausible price fails with `DAILY_SIMULATION_ACTUAL_PRICE_IMPLAUSIBLE`. Omission uses the current quote and preserves the historical request hash. A supplied price participates in the hash. Replaying the same key and request returns the same receipt.

**M01 · Whole-fill rule, 2026-12-13.** A new registration must use the entire authorized quantity for one occurrence. A 500-share BUY accepts only 500 shares. A later staged entry requires its own eligible signal. Ordinary and linked trades use the current positive `executableQty`, including any approved adjustment. Risk exits use the current authorized `coreQty + tacticalQty`, retaining obligations for shares that are unavailable. Keep T+1, CORE protection, whole lots, limits, source binding and session checks.

A reminder, acknowledgement or expiry leaves holdings unchanged. Only an explicit confirmation records the external fill. Check the exact cause and inventory revisions. Reject any quantity mismatch without writes. Atomically update inventory, issue a receipt and set the consumed ordinary signal to `state="SIMULATED"`, `simulated_qty = quantity`, `executable_qty = 0`. Preserve historic partial receipts and replay them for the same key and request without restoring any balance or signal. Reject key reuse with changed content.

### M07–M08 Reconciliation

`GET /api/v1/trade-reconciliations/{plan_version_id}` lists current ordinary candidates and blockers. `POST /api/v1/trade-reconciliations` requires `planVersionId`, `causeId`, `expectedCauseRevision`, `expectedInventoryRevision`, the entire `quantity`, `reason` and `action`. Both writes below are idempotent and recheck authority inside the SQLite writer.

- `REGISTER` requires `executedAt` in `Asia/Shanghai` and `actualPriceFen`. Validate the last stored evaluation at or before execution, active version, review, unchanged inventory, original READY quantity, execution window, quote and inclusive 30% price bound. Use the original trade date for T+1 and record entry time separately. No new execution permission arises.
- `REVERSE` requires the exact `simulationId`. Restore the original lots at a new inventory revision, invalidate the signal and preserve both the original receipt and the dated reversal reason in `WHOLE_TRADE`. Unsupported policy state, capital books, missing evidence, dependent signals or subsequent trades prevent an automatic reversal. Risk exits and off-plan trades are outside this correction flow.

`GET /api/v1/inventory-reviews/{plan_version_id}` returns the review status. `POST /api/v1/inventory-reviews` requires `planVersionId`, `expectedRevision`, `expectedInventoryRevision`, `paused` and `reason`. User-declared discrepancies pause ordinary actionable alerts, delivery and confirmations for the symbol with `INVENTORY_REVIEW_PENDING`. Observations and risk protection remain. Explicitly resume after checking holdings. Rejected writes do not change holdings or implicitly change the pause.

### M11–M13 Observation and notification boundaries

Only `alert_rules` accept `MINUTE_PRICE_THRESHOLD` with `timeframe_minutes=1`, `field=CLOSE|HIGH|LOW`, `operator=GTE|LTE`, an explicit `price_fen` and matching `COMPLETED_BAR_CLOSE` confirmation. Use the first verified matching minute per version, rule and exchange day. Recheck the persisted minute and active binding for delivery within 5 minutes. `delay_seconds` measures `received_at` minus `bar_end`. Missing minutes grant nothing. A `REMINDER` grants no trade permission. Existing five-minute and daily checks retain their periods. Explicit tick requirements need separate data evidence.

Optional per-tab desktop notifications default to off and only open the alert center. Replacement preview compares rules, holdings and risk obligations. Approval and activation remain explicit.

### Scope exclusions

Separate decisions cover off-plan transaction registration, Schema10 stop-buying, PMA corpus acceptance, original 03 compact v3, and truncated output for long source text. Live AI, market data and Webhook acceptance belongs to Task 7 after separate authorization. [Operating the minimal closed loop](../../operations/minimal-closed-loop.md)

OpenAPI snapshot SHA-256: `f14c421052c0c0fc1531987eb5917ce5662812f30abc5a3c66cc3e4001ce0916`

Canonical monitor v2 OpenAPI snapshot SHA-256: `d94df2d42d41c315c75570e4bebebcee2091bd00ca6f33e68aabf6d3d1496789`

Generated TypeScript SHA-256: compatibility `957c0482ac4f0df36a0dd37eb53b582d9f706e25ed62ef26ac5799c98da7e43c`, canonical `a051aa5f589e69ef64ecee9c53b9cc01c3d8afb0e98f71e44c47b254f4619c0c`.

### Ordinary technical stop selected by a filled entry

Schema 5–9 may declare one named ordinary branch with `evidence_mode=ONE_OFFICIAL_CLOSE` and a `route_stop`. Its `entry_rule_id` references the first once-only daily tactical BUY. `lines_fen[0]` and `lines_fen[1]` follow the two top-level `ANY` alternatives in source order. The confirmation evidence must identify exactly one satisfied alternative and one unsatisfied alternative. The synchronized BUY receipt and a surviving tactical lot bind that evidence to the plan version. An unfilled signal, an opening lot or an ambiguous entry cannot select a stop.

One official close strictly below the selected price confirms the exit. The next open exchange session is the only execution window. The protected CORE target stays in place and the entire authorized tactical exit remains subject to sellability and the existing fill gates. An optional `either_after_rule_id` references the explicit `AFTER_RULE_COMPLETED` successor. When both buys are held by the close, either price breach suffices. An expired exit stays visible for review. Ordinary branches without `route_stop` retain two-close confirmation and their existing suspension and execution behavior.

The v14 extraction prompt offers the additional structure when section A explicitly declares the route policy. Each route price and rule reference requires exact source binding. The v12, v13 and default v14 prompt contracts retain their prior schemas.

OpenAPI snapshot SHA-256: `d088173d3122f65209beefd2fcdc807148443dccaa3248f72da3bea88676f876`

Canonical monitor v2 OpenAPI snapshot SHA-256: `a1e35b37256b5aee8486731d2ffa3147c83121a5784f83e2d527a24fd70f3371`

Generated TypeScript SHA-256: compatibility `a8aae22134985ae5f69d68f84a8d5fe0f94b96154c404c4d70184935a0e47c1e`, canonical `9d4d834a84c766661f467a845bbeb537556aad236e900adc90b6cb48dc773e8e`.

### Daily confirmation of the first buy's two routes

An opted-in Schema 5–9 first tactical BUY with `ONCE_PER_RULE` and `OFFICIAL_DAILY_CLOSE` uses a top-level `ANY` in source order. The two children are `DAILY_PULLBACK_ROUTE` and `DAILY_BREAKOUT_RETEST_ROUTE`. The v14 provider contract includes these children when the source explicitly declares them in section A. Source binding is exact at each leaf field. A missing declaration, a background declaration or an AI proposal cannot supply a route parameter.

- The pullback checks an inclusive low-price ceiling and a close at or above the floor. The current full-day volume may be at most the stated ratio of the named date's certified full-day volume. The same daily bar must show a lower wick meeting or exceeding its share of a positive range, a close strictly above both the open and the previous exchange session's official close, or a low strictly below the floor followed by a close at or above it. A close below the floor from the observation start invalidates the route.
- The breakout is the first close strictly above the breakout price that meets or exceeds the specified volume multiple of the preceding exchange sessions' mean. From the next exchange session through the final session of the reviewed window, the retest must touch its inclusive low ceiling, close at or above its floor and remain at or below its ratio of that breakout day's full volume. A strictly later close within the same window must exceed the previous exchange session's high and meet the confirmation floor. A post-breakout close below the support floor or expiry ends the route for this plan version. A later breakout does not restart it.
- A verified suspension counts toward the window. A missing official bar cannot supply a comparison or volume baseline. Route confirmation uses certified bars available at the evaluation cutoff, and execution retains the next-session limit. Prior plan conditions retain their existing evaluation rules.

OpenAPI snapshot SHA-256: `2cb973d79117b8d969048fb262ab15cd4d75df11d0fcde55cc3f43b99ab49a2d`

Canonical monitor v2 OpenAPI snapshot SHA-256: `d86b83e91b04cdeedacd720b7a5bce6a46389222cde7c289f44a045be328394c`

Generated TypeScript SHA-256: compatibility `fe47ebd9e706b3be7fac071089cfade91eafe9d2cd608493c7e2fbc3ea3803fe`, canonical `c61ed5d50ac5403da7984c2b4fd53deb428910e97b42446564c4c34870e20257`.

### Official opening price on the A1 execution date

An explicit section-A declaration of `ordinary_rules[0].execution_open_max_fen` adds an inclusive opening-price ceiling to the first once-only daily tactical BUY with the two A1 routes. The value is a positive integer in fen. A1 still confirms at the official close and remains executable only on its assigned next exchange session.

During that session, a verified official opening price for the same symbol and session must be available at the evaluation cutoff. The price is compared in nominal fen. A price strictly above the ceiling blocks execution. A price at or below it satisfies this gate. A missing or unverified receipt leaves the buy blocked. The current quote, a resampled candlestick and a manually entered fill price cannot supply the opening price. Readiness, notification and fill authority check the same gate. Existing trading-day, tradability, quantity and risk checks also apply.

The v14 source review binds the ceiling to its exact section-A declaration. Plans without the field retain their previous execution behavior.

OpenAPI snapshot SHA-256: `65046c3816b6195de44b42da54411b5bdef8810ecda7024b4a74ea1a706a509b`

Canonical monitor v2 OpenAPI snapshot SHA-256: `5f8f8b8945ef30a14b63ec9c79980052a3da93bf4ea6b9954ef87af7a8ce217e`

Generated TypeScript SHA-256: compatibility `fb3aaee9fe1b197729b41968fc202f641d021a6d37e365373a81d77e14c59716`, canonical `e49a5f8fc3c0e1c5c2bfb7c3e129e2942c766032d720fec37062511cb8ebc723`.

### Index conditions on a buy's confirmation date

A fixed-quantity Schema 5 tactical BUY that confirms on the official daily close and executes on the next exchange session can opt in to `confirmation_index_gate`. Its section-A source declares the matching Tushare index code and the `EXCLUDE_WEAK_BROKEN` mode. A confirmed index state of `NORMAL_TRANSITION` satisfies this part of the gate. `WEAK`, `BROKEN`, `UNKNOWN` and missing or unverified official index data do not.

An optional `max_lag_bps` adds a five-session return comparison. For stock and index, use the same exchange sessions at confirmation and five sessions earlier, with certified closes and a consistent stock QFQ basis. The index return minus the stock return must be at most the declared number of basis points. For `399001.SZ`, Yuegui A1 uses only the regime check. A2 also limits underperformance to 300 basis points, including equality.

The gate checks the confirmation session and freezes the supporting evidence with the accepted buy. Next-session execution uses that evidence with the existing trading, quantity, risk and opening-price gates. It does not substitute a later index state or change the planned quantity. Plans without the opt-in keep their prior behavior, including the existing market-linked sizing and exception policies.

OpenAPI snapshot SHA-256: `4691c5ae243389fb1121c4dbe9085efc52a90598e332349b13605273dff4fd28`

Canonical monitor v2 OpenAPI snapshot SHA-256: `9d37b83ccd81321dfe85fbd35c27a73fbaf7c1ada908ee186cab4b3ab04b72ca`

Generated TypeScript SHA-256: compatibility `6026d6a4b7437b01891c617792699c2771a2934ca388638e28e57dc1d942c64e`, canonical `a2c54db9b2570aec96ef0e64f2f5749aec84f3cf71ebdeb4b9d769f7e64ef247`.

OpenAPI snapshot SHA-256: `a65e6c448d6d80aeb90be1b453fec62a38b93f130c6f5242fe46bbad8dffc58f`

Canonical monitor v2 OpenAPI snapshot SHA-256: `c1029559ef6c6d040e08f210a7a6d84ebb95e17e5c2914147c8a6d9a4688ea24`

Generated TypeScript SHA-256: compatibility `6ae9ba14d487972a0a820cbcd07dcb215b902b8af75a01a2bc376fc52e73cf9f`, canonical `3cc9340a88443f7aea1e6d4112a8c85c77ab15493d75661827269a22b1e9207e`.

Opening-gate OpenAPI snapshot SHA-256: `dafbeb25bc16a3ac60b8a76b4c7b2b963af78159721acfbf057af1c0d40993b0`

Canonical monitor v2 OpenAPI snapshot SHA-256: `0f614bdb222e3886bdc81d29c6d5ae6e0901059a0bb7df717500bd349779331b`

Opening-gate generated TypeScript SHA-256: compatibility `9c090d70173ebcd60a31146683b98fe318bd06245ce5fcd0d420fa5c94174025`, canonical `7865dfa80547c7702bd41b7313c72dc5d782f3a7308a9f351d7eaaa32d9940cc`.

OpenAPI snapshot SHA-256: `e65d106eeb46e7f205ea1546a471af6323f7b9b513e6fd8b9c5dbe9500b7d1d1`

Canonical monitor v2 OpenAPI snapshot SHA-256: `65ea0c1a4f25af5ac8999d4a81e79525516bc6d4e1ce198cce4f2b1d0a383a44`

Generated TypeScript SHA-256: compatibility `cd134444f476712b7176b81c46bdaf85876400d321b9262ce906946fb6267c13`, canonical `44f677d0c40331110ff6affa8d724103dfd6e88afff1dbe5fc3ac7d49249ce78`.

### A1 entry paths and the buy lock after a risk exit

A native fixed-quantity Schema 5 plan can opt in to `buy_lifecycle` by declaring `entry_rule_id = "A1"`, `entry_paths = "RESTORE_OTHER_ON_EXPIRY"` and `after_risk_exit = "LOCK_PLAN_VERSION"` in section A. A1 must have two official-close paths, execute on the next exchange session, and carry a filled-route stop. The v14 source review binds all three fields to their exact declarations. Plans without the policy keep their existing occurrence and risk rules.

One accepted A1 path holds the entry opportunity through its execution window. A cap or opening-price blocker does not release the other path early. If the signal expires with zero shares synchronized, only the other path may qualify using its own official close at or after the expired execution session's close. No earlier close from the pause counts, and the expired path has no further attempt in that version. Any actual synchronized fill retires the other path. A dependent A2 still requires completion of the approved A1 quantity.

A completed risk exit records the buy lock with its sale in the same transaction. In the enabled plan version the lock blocks new BUY confirmations, queued BUY reminders and BUY synchronization, including A2 that has never triggered. Re-evaluation and service restart preserve the lock. A newly enabled version has its own occurrences and lock state. Existing inventory and all risk, quantity and review checks still apply.

### A2 MA20 dates on the exchange calendar

For an official-close BUY that depends on completed A1 under `buy_lifecycle`, MA20 comparisons use the exchange calendar. Yuegui's three-day condition compares the close with that day's MA20 on the confirmation session and its two immediately preceding sessions. The slope compares the confirmation session's MA20 with the MA20 exactly five exchange sessions earlier. A required session with a suspension or no certified stock close prevents confirmation. The evaluator also requires the scheduled confirmation close itself, so a missing latest close does not start a signal from an earlier date.

The MA20 calculation remains `daily-ta-v2`. The index confirmation gate still checks its own independent evidence. Signal confirmation and both replay evidence paths use the same date selection. Plans without `buy_lifecycle` retain their earlier bar-based offsets.

Buy-lifecycle OpenAPI snapshot SHA-256: `be56ad658897b4a3aed267844dfb3d48029abd07b332aa5486300f4d157f18e0`

Canonical monitor v2 OpenAPI snapshot SHA-256: `de2399c76015dae0916af0923f08ea21f12d63d2ed3b8e664d9773fa74c9c273`

Buy-lifecycle generated TypeScript SHA-256: compatibility `6dc60494762f1d886ecef384ace265fea9142f2c50e1147f7af2dc668b09e966`, canonical `0f1476d901e949d9dac2b357f6fceba3036cbf312fd7b9628dc72db6463da2eb`.

### Current extraction input budget

The application, provider and API configuration command default to 100,000 Unicode characters
for the complete rendered extraction prompt. The limit still applies before a provider call. The
v14 Yuegui regression reserves 20% headroom under the default. The frozen X05 historical profile
keeps its own 50,000-character limit and exact response projection.

Input-budget OpenAPI snapshot SHA-256: `abb40e332abf21d6886d971af2322f93eeee76209139a75684dbef33ba915fb6`

Canonical monitor v2 OpenAPI snapshot SHA-256: `2396dfc98abecc2985649663ce31c1ed99a1f8a2bd101ac6120bdb87e7222d1f`

Input-budget generated TypeScript SHA-256: compatibility `6dc60494762f1d886ecef384ace265fea9142f2c50e1147f7af2dc668b09e966`, canonical `0f1476d901e949d9dac2b357f6fceba3036cbf312fd7b9628dc72db6463da2eb`.

### MTS contract snapshots · 2026-12-13

OpenAPI snapshot SHA-256: `3dd66a74901d29d3d8415b5eaa95b42002306e28e3047c80ba02bce50cc01771`

Canonical monitor v2 OpenAPI snapshot SHA-256: `6bb4225b3730bb43c0eac9f7c31485be557cde0f411da69913c38e91e4559fe8`

Generated TypeScript SHA-256: compatibility `12b44f24bf7d84a1ef3bed67c18fabe6795c40e30ad9c22462bd01ab45d4b6a1`, canonical `d9edc32cbfe65e7fdb8391177fab6aef9d2b11b33de33a91b63fd0dcbb73eebe`.

### M10 · Plan start and severe risk execution window · 2026-12-14

`FROM_TRADING_DAY` starts the plan on `trading_day` (inclusive) and sets no automatic end. The plan still requires explicit review and activation. `TRADING_DAY` retains its single-day meaning.

A `SEVERE_TECHNICAL` branch may set `execution_window` to `NEXT_EXCHANGE_SESSION_ONLY` when the source explicitly limits execution to the next exchange session. Omitting the field or specifying `null` preserves the existing behavior. The window limits a single confirmation. It leaves the plan duration and the lots covered by `holding_scope` unchanged.

After official close confirmation, use the exchange calendar to identify the next session. A missed execution expires at that session's close without changing holdings. A later qualifying close may establish a new confirmation. Persist the window in `DailyRiskState.execution_window` and expose it as `DailyRiskApiView.executionWindow`. Removing only the new activation option and the optional risk fields must reproduce both 2026-12-13 MTS contracts byte for byte.

OpenAPI snapshot SHA-256: `893c50002e7ca821f6374a59cf26e256c44cd08390cc6e7d5d45746f4a7b00b0`

Canonical monitor v2 OpenAPI snapshot SHA-256: `b85f0eebae53fd1420701780bb0c58596e3be72f00a9c33bf39c03e3677111a1`

Generated TypeScript SHA-256: compatibility `23a4936180acd5c33a2a5df1caa64dab4970f484eb58682cef5c64d2dfd0bc59`, canonical `e989d80860c21cfa2ddab84605a8e3bb8d812f1121bbdc436faaec9d2e7f588a`.

### P0-1 · Prepare the exchange calendar for a saved draft · 2026-12-14

The user explicitly requests calendar preparation with `POST /api/v1/plan-calendar-preparations` and a required `Idempotency-Key`. `PlanCalendarCommand` accepts only the saved `DRAFT` version's `planVersionId` and `contentHash`. The server derives the symbol and exchange from the draft and uses the current registration date as `asOf`. Preparation grants no approval or activation and leaves holdings unchanged.

Reuse a verified local calendar (`CACHE`). Only if coverage is insufficient may this request fetch the exchange calendar (`PROVIDER`). Recheck the draft and date before saving missing dates. Reject a mismatched draft or date with `PLAN_CALENDAR_STALE`, conflicting calendar entries with `PLAN_CALENDAR_CONFLICT`, and unverifiable sessions with `PLAN_CALENDAR_UNAVAILABLE`. Registering holdings without the required calendar returns `TRADING_CALENDAR_MISSING`.

On success, `PlanCalendarReceipt` returns `planVersionId`, `symbol`, `exchange`, `asOf`, `previousOpen`, `firstOpen`, `nextOpen` and `source`. The three consecutive exchange sessions satisfy `previousOpen < asOf ≤ firstOpen < nextOpen`. Removing exactly this operation and its two schemas must reproduce both M10 OpenAPI and TypeScript snapshots byte for byte.

OpenAPI snapshot SHA-256: `661aa765207a8a9efd25d6b8d3ab99ec00c4372e10c976a992a306a0d60edc29`

Canonical monitor v2 OpenAPI snapshot SHA-256: `f28cc176ae44d790abe9af551e8088672c80978550fba4dddf46c4a7bb5159f7`

Generated TypeScript SHA-256: compatibility `bdee9198aa7589086eec5c17b37308d3e13715935631d5e668d1805407ebd6a4`, canonical `f2a02b13ede9d01540765735f64c5dbab130707da86012307998a4adcc52b6d6`.

### M10 · Identifying saved versions in the workbench

`GET /api/v1/plan-versions` returns a `PlanVersionSummary` with optional `activation` from the validated plan. The workbench shows Shanghai creation time from `createdAt` separately from the effective period. For `FROM_TRADING_DAY` and `TRADING_DAY`, use `trading_day` as the inclusive start or single valid day respectively. For `DATE_RANGE`, show `start_date` through `end_date`. For `MANUAL`, show manual activation. Leave absent dates unspecified. The period never grants approval or changes the plan state.

Each row still opens by immutable version ID. No per-row requests or plan text are needed. Removing only this property must reproduce both previous API and TypeScript snapshots. The detail response is unchanged.

OpenAPI snapshot SHA-256: `cec49b90cfd87f8c1df3e334b8c3be0236d2b37a0726417e3ecc03acdc0b1cdd`

Canonical monitor v2 OpenAPI snapshot SHA-256: `aa1b84cbbcb89df030c1490c633dfceef0027fefb47eecdea66c34ad3b48a20b`

Generated TypeScript SHA-256: compatibility `86b3d01b8787f4d7f226548b3a1183266e66ce34857690f6a8836a7a95371370`, canonical `ece0e5deebe95599ca9801051019113082212cb3f0a18d0577b69adbcd8e80ba`.

### M10-D · Official close display and stock history

The installed v2 dashboard and stock detail can present `closeOverview` on `ConditionPlanEntryView` and `UnavailablePlanEntryView`. Removing that optional property and the three schemas `CloseOverviewView`, `OfficialCloseView` and `CloseScheduleView` reproduces the preceding v2 fingerprints. The compatibility profile is unchanged. Reading stored stock events independently of WebSocket replay changes neither API schema.

Canonical monitor v2 OpenAPI snapshot SHA-256: `136dbe4c0f780a58fe4c19b38aeaec159d6f9fe15df3110c8bc77f678340fca1`

Canonical monitor v2 generated TypeScript SHA-256: `3f420b2fe8a192e396e57f26f59153109291bebe8d4e298588a25b7e8804fce1`

### M1-06 · Local research evidence snapshots

`research.enabled` defaults to off. `POST /api/v1/research/snapshots` retains same-origin, `Idempotency-Key` and request correlation requirements. The body contains `symbol`, optional `allowFetch` (default false) and optional `supplement` (`research-supplement-v1`). Only explicit `allowFetch=true` with no usable local series may prepare daily data through the current generation’s controlled access. Omitting `news` means unconfigured and `news=[]` means no matches.

Submission returns 202, `jobId`, `status` and `Location`. Replaying the same key and request returns the original receipt. Conflicts return 409, disabled import 403, invalid fields 422 and unavailable research 503. `GET /api/v1/research/jobs/{jobId}` returns `status`, `stage`, `resultId`, `errorCode` and `warnings`. Interrupted jobs marked for dispatch recover as `UNKNOWN` without automatic redispatch.

`GET /api/v1/research/snapshots/{snapshotId}` verifies the digest and returns immutable `research-snapshot-v1` with `snapshotHash`, `sourceRevision`, `seriesHash`, `basisId`, `asOf`, `retrievedAt`, evidence, quality, level provenance and gaps. Both GETs read locally and return 404 for unknown IDs. These routes never dispatch models or mutate plans or positions. Both profiles add the same three paths and eight schemas. Removing this delta reproduces all four preceding digests.

- Compatibility monitor v1 OpenAPI snapshot SHA-256: `1184aacc25c5c8c5b1ed9a673a1ec84f8d6db390196399e3edf61e358f85caf4`
- Compatibility monitor v1 generated TypeScript SHA-256: `5b609ff4ad25ed796ec35db4a4f988c1b6c96b1d62fda8dc08e009ffdb5e9a16`
- Canonical monitor v2 OpenAPI snapshot SHA-256: `a6e7ce5d5457b52c027257a452832d15e823b4434616b00f8486738c547b54e7`
- Canonical monitor v2 generated TypeScript SHA-256: `49139d1328086511f0c5a7c2f15818a99a7d78d76419bd731c4c338e66587c0f`

### M1C-02 · Local enhanced market charts

`GET /api/v1/charts/capabilities` exposes only the current app’s `enhancedEnabled` and `canPrepare`. `charts.enhanced_enabled` defaults off. Only when both enhanced charts and research are available may the UI offer preparation. Failed capability reads fall back to the original minute chart. The `GET /api/v1/symbols/{symbol}/bars` contract is unchanged.

`GET /api/v1/symbols/{symbol}/chart-series` accepts a Shanghai or Shenzhen symbol, `interval` and inclusive Shanghai timestamps `startAt` and `endAt`. Only `DAILY` accepts a same-symbol `snapshotId`. Disabled charts return 503, missing or mismatched snapshots 404 and bad queries 422. Returns `symbol`, `interval`, `asOf`, `basisId`, `formulaVersion`, `seriesHash`, `items` and `gaps`. Rows ascend by `time` and contain decimal strings `openYuan`, `highYuan`, `lowYuan`, `closeYuan`, integer `volumeShares` and `indicators`. Warm-up values stay `null`. Gap entries explain `time` and `code`.

Daily charts reuse the full adjusted `daily-ta-v2` series. `FIVE_MINUTES` filters to `ta-v1` and warms up from a fixed origin before slicing. `ONE_MINUTE` reads only raw records in the window and has no indicators. More than 10000 five-minute bars including warm-up or one-minute bars in the window return 422 with `error.details[0].code` equal to `CHART_WINDOW_TOO_LARGE`. Neither read triggers fetching or business actions. Only explicit confirmation submits preparation through M1.

- Compatibility monitor v1 OpenAPI snapshot SHA-256: `b998a732b62dc88f202799a142a82d319fc3300316144089b3930e7f27ce6831`
- Compatibility monitor v1 generated TypeScript SHA-256: `e04a4ffb50fe17a6aa8cb30d4b7c585d2ba3aac072526cf15a5de3269b8f1aeb`
- Canonical monitor v2 OpenAPI snapshot SHA-256: `b6761043f1582ab1be92fb6e265df71475178c783d387ebce921350ca1f6e9f4`
- Canonical monitor v2 generated TypeScript SHA-256: `1033bf9a01a03429725629811f1d3f125cd8de9b6cfd85d3b3078610ec8a994c`

### M2-04 · Read-only stock research reports

`GET /api/v1/research/capabilities` reads local configuration and exposes `model`, `modelBindingHash`, `available`, `maxInputChars`, `canImport` and `reasonCodes` per `operation` and `providerId`. Bind `RESEARCH_REPORT`, `PLAN_PROPOSAL` and `EXTRACT_PLAN` separately. `GET /api/v1/ai-runtime` and the existing extraction contract are unchanged. This stage exposes report generation only. Proposal generation and transfer commands are deferred.

`POST /api/v1/research/report-previews` accepts `snapshotId`, `snapshotHash`, `providerId` and `modelBindingHash`. It returns 200 with `previewId`, `previewHash`, the full `requestBody` and `omissions` without inference. After confirmation, `POST /api/v1/research/reports` accepts `previewId`, `previewHash`, `providerId` and `modelBindingHash` and returns 202 with `jobId`. Both commands require `Idempotency-Key`. Identical commands replay the receipt. Conflicts or stale input return 409, invalid input 422 and disabled writes 503.

`GET /api/v1/research/jobs/{jobId}` adds stage `MODEL` and status `RECONFIRM_REQUIRED`. Recheck frozen inputs before dispatch. Mark ambiguous dispatches `UNKNOWN` without automatic retries. On success `resultId` identifies `reportId`. `GET /api/v1/research/reports` accepts `symbol`, `limit` (default 20, range 1–100) and optional `cursor` and returns `items` and `nextCursor`. `GET /api/v1/research/reports/{reportId}` returns `reportHash`, raw and verified views, risks, references and the frozen snapshot. History remains readable with research or charts disabled.

- Compatibility monitor v1 OpenAPI snapshot SHA-256: `522c007d352b1ae7bf6ba57233c1bafcdd78bbeb62bfd48573ea920e898959e6`
- Compatibility monitor v1 generated TypeScript SHA-256: `653bfc70b4c715f2b0321eeff9f2dd9cb4594ad118d9a580ab339e548c5f2ae7`
- Canonical monitor v2 OpenAPI snapshot SHA-256: `9163dafa243c6fdb32a8dcb8235145346af99527acde8e1fb55a7a0e84fa4094`
- Canonical monitor v2 generated TypeScript SHA-256: `2c449d66e278cfc68d8753c9114e7c118278aa7bb0e8de0417eb82371d64b3f9`

### M2N-09 · External notification targets and delivery history

`GET /api/v1/notification-targets` returns `externalEnabled`, resolvable `destinations` and saved `items`. `POST /api/v1/notification-targets` and `PUT /api/v1/notification-targets/{targetId}` accept only locally configured `alias`, `channel`, `destinationId` and `destinationRevision` plus `enabled`, `categories` and `symbols`. An empty symbol list means all symbols. Categories are `TRADE`, `RISK` and `REMINDER`. Saving sends nothing. A target can still be disabled after credential removal.

`POST /api/v1/notification-targets/{targetId}/test` sends synthetic content to one enabled target. `GET /api/v1/notification-deliveries?eventId={eventId}` returns target revisions, sanitized outcomes and attempts per event. `POST /api/v1/notification-deliveries/{deliveryId}/retry` requeues an original target's `FAILED` or `UNKNOWN` delivery once after fresh admission. Each send still requires current authorization. Tests and manual retries require `confirmed=true`, `destinationId` and `destinationRevision`. Neither acknowledges alerts or trades.

All writes require `Idempotency-Key`. Existing objects require `expectedRevision`, using the delivery revision on retry. Success returns 200, revision or identity conflicts 409, invalid input 422 and new tests or retries with external delivery disabled 503. Responses and logs omit addresses, raw provider text and secrets.

- Compatibility monitor v1 OpenAPI snapshot SHA-256: `88d82a8d921a5d38c0656ab87e774b29e3e2a2b162e7400569e68615d0134792`
- Compatibility monitor v1 generated TypeScript SHA-256: `f949ea15e15f8c49b07c595bd71611964aded131373208be12b498a6f2790f2c`
- Canonical monitor v2 OpenAPI snapshot SHA-256: `b9081f1ffd4f6e80c38132c3a329f081996fa2a0a18e497b2b0b8db02d414c66`
- Canonical monitor v2 generated TypeScript SHA-256: `6b5b4ed616d692f3d2a8c7c0bc1990cccb1d16fd56517dda2cd6d779037dd3c6`

### M3-05 · Trading plan proposals and transfer preparation

`POST /api/v1/research/plan-inputs` accepts `reportId`, `reportHash`, the `PLAN_PROPOSAL` binding (`providerId`, `modelBindingHash`), `templateVersion` (`cn-daily-plan-v1`), `asOfTradeDate`, `positionSource`, `inventoryRevision`, `currentQty` and `maxQty`. `maxQty` must be positive, at most 9 digits and a multiple of 100 shares. The largest allowed cap is 999999900 shares. `REGISTERED` requires `coreQty` and the current simulation revision, including when holdings are zero. `MANUAL` requires an unregistered ledger and a `null` revision. Optional `tacticalQty` must match the difference. `costFen` stays local. The date supplies sellability context only. The server freezes the activation revision and returns `PENDING`, `inputId`, `inputHash`, `position` and `candidates`.

`POST /api/v1/research/plan-inputs/{inputId}/confirm` requires the current `inputHash`, `modelBindingHash`, nonempty `selectedCandidates` and `excludedCandidateIds`. The two sets must cover all candidates without overlap or duplicates. Each selected `candidateId` must match its `levelId`, ordered `evidenceRefs`, integer `priceFen` and `purpose` (`SEVERE_EXIT` or `REMINDER`). The sole winning revision returns `CONFIRMED`, new `inputId` and `inputHash`, exact `requestBody` and `previewHash`. Neither preparation nor confirmation calls a model.

`POST /api/v1/research/proposals` requires confirmed `inputId`, `inputHash`, `previewHash`, `providerId` and `modelBindingHash`. It returns 202 and `jobId`. Only confirmed candidates enter the request. `GET /api/v1/research/jobs/{jobId}` supplies `resultId` on success. Use it as `proposalId` in `GET /api/v1/research/proposals/{proposalId}` to read `proposalHash`, `sectionA`, `sectionB`, `rules`, `importable` and `reasonCodes`. An empty model selection or stale input leaves the result read-only.

`POST /api/v1/research/proposals/{proposalId}/prepare-import` accepts `proposalHash` and the `EXTRACT_PLAN` binding (`providerId`, `modelBindingHash`). Recheck the report, market data, simulation ledger, activation, rules, `canImport` and `maxInputChars`. Return `importId`, `sourceText` containing only `sectionA` and `sourceHash` over its UTF-8 bytes. This records provenance without extraction, draft creation, activation or trading.

All writes require `Idempotency-Key`. Synchronous success returns 200. Conflicting keys, stale revisions or unconfirmed inputs return 409. Invalid input, forged selections or no eligible rules return 422.

- Compatibility monitor v1 OpenAPI snapshot SHA-256: `f43b8c1ae09ab41136d931fbfc83cff4a3f41791a2e10767cd131f6a51d40f0a`
- Compatibility monitor v1 generated TypeScript SHA-256: `242808169028615ce4f73ba7a6d39d177a98a9dc11ff5ab87777b89aada684e2`
- Canonical monitor v2 OpenAPI snapshot SHA-256: `85b9d90df42cd79edd5fad63529b761c1600afd01ee10ff910c0ac129b1afa40`
- Canonical monitor v2 generated TypeScript SHA-256: `46356c19e466a4fd1512d3c0adaf3bc088b42426bd77ba4a352f9c1fcf25fba9`

### M4-04 · Workbench transfer and inactive drafts

`GET /api/v1/research/proposals/{proposalId}` adds `requiredInputChars`, which counts section A and the entire `plan-extract-v14` prompt. Gate transfer on the chosen extractor’s `canImport`, `reasonCodes`, `modelBindingHash` and `maxInputChars`. `ResearchSelection.purpose` adds `A1`, `A2`, `REDUCE` and `ORDINARY_EXIT`. Ordinary proposals require `research.ordinary_rules_enabled`. It defaults off and depends on `research.proposal_enabled`.

`POST /api/v1/plan-extractions` and `POST /api/v1/plan-drafts` accept an optional UUID `researchImportId` from the preparation receipt’s `importId`. Manual paste may omit it. Extraction still uses `expectedRevision` 0. Draft saving uses the symbol’s activation revision. Use a separate `Idempotency-Key` per write. Identical retries return the receipt. Reusing a key for another request returns 409. Recheck the source, clause setting and model binding before dispatch. `GET /api/v1/plan-extractions/{operation_id}` can recover a persisted success after restart. Interrupted operations return `CANCELLED` without automatic resubmission.

Submit the latest `extractionId`, `sourceText`, `planJson` and `dailyMapping`. The server verifies original and submitted digests, rules, simulation registration and revision, active version and model binding in the transaction that records provenance and the `DRAFT`. Stale or mismatched provenance returns 409. Editing requires a fresh extraction and review. Saving never confirms review, activates the plan, registers holdings or records a simulated fill.

- Compatibility monitor v1 OpenAPI snapshot SHA-256: `0047bb8347e7f870a6ddbdcccd9f646a73ae2cb0cba224d4a653d16f8901697e`
- Compatibility monitor v1 generated TypeScript SHA-256: `6bca7e9f40e63b107b95855773bec407a9baa3d14465bec888f7a308e293fe0c`
- Canonical monitor v2 OpenAPI snapshot SHA-256: `9bb24e14762dd2f4d7327cbaa34e260f4b80e07d408c7a3977f597c45d13ae2b`
- Canonical monitor v2 generated TypeScript SHA-256: `6a904373baafec8ca8538c57d2ed4bf52fad872f2d06b1be1981a6ea6260e280`

### F14 — Local supplement import

`GET /api/v1/research/capabilities` adds `allowSupplementImport`. A missing flag keeps older servers usable. A false value disables input and submission. `POST /api/v1/research/snapshots` checks the setting again and returns 403 `RESEARCH_IMPORT_DISABLED` when disabled. The panel checks the symbol and `research-supplement-v1`, then sends `supplement` with `allowFetch=false` even after a vendor refusal. `test_review_api_projection.py` verifies both prior profiles.

- Compatibility monitor v1 OpenAPI snapshot SHA-256: `18ab8950ab283027abf1bc1cd5f70b0d53d97f93afcd14fa712e805274260197`
- Compatibility monitor v1 generated TypeScript SHA-256: `655c2a64ffc8c74d9a36bdebe3d11ee23673b8f51227eb978e17b78ebea65e3a`
- Canonical monitor v2 OpenAPI snapshot SHA-256: `7952f55f8cde9a0af813044505d760fe33f8bba2e28974d67a0c6d71ce7f600d`
- Canonical monitor v2 generated TypeScript SHA-256: `4b6a3c785988cf379591fe1ccbc68bbe6ebb728293f7ea549944bd4c5d82763a`

### F18 — Current notification retry eligibility

`GET /api/v1/notification-deliveries` and `POST /api/v1/notification-deliveries/{deliveryId}/retry` return the required nullable `retryBlockReason`. Keep `status`, `reasonCode` and `attempts` as the original receipt. For `FAILED` or `UNKNOWN`, an expired, acknowledged or revoked event, disabled configuration, unavailable runtime owner or denied permission prevents retry. The UI uses `canRetry` and the separate reason. POST verifies eligibility again. Upgrade the UI and server together. `test_review_api_projection.py` verifies both prior profiles.

- Compatibility monitor v1 OpenAPI snapshot SHA-256: `18de3ac63d4ba62fbe4478e59a3738bf680e5c2c174e637fdf5ed67042372422`
- Compatibility monitor v1 generated TypeScript SHA-256: `36c3c17b2014f317b1c8186884e1ced11e68fea953eef4dd2b0e2aeb1d54c2a6`
- Canonical monitor v2 OpenAPI snapshot SHA-256: `d9d2cea8d996ee3f339a499eef6805ada3aaf6001ddb7df9eb36df5303ff6195`
- Canonical monitor v2 generated TypeScript SHA-256: `5a8e7ae598bc75c50cb2b8ad0c595254a9b4819a4e4bd505ad91f23be7c26fe4`

### P1 · Local history

`GET /api/v1/system/close-history` returns local dates for manual review. It grants no execution authority.

OpenAPI snapshot SHA-256: `e133faf24d24018db4b69c6ea6a4b58c26e1c56d068e681fdd232b8da5800595`

Canonical monitor v2 OpenAPI snapshot SHA-256: `5127c6b6300b4fa4e7f2e896bb95e81212731c0bb01a6d644da8082c02551610`

Compatibility v1 generated TypeScript SHA-256: `37c3a4194209e89298765408b8af9edf818fe5170f66a0a181e2d385807c12bb`

Canonical monitor v2 generated TypeScript SHA-256: `2974d93826c2a04b706653f5a11aebd6d9c82542bc08822b0e2137d9ece270ea`

### P1 · Interruption review

`INTERRUPTION_REVIEW_REQUIRED` blocks monitoring. `GET /api/v1/system/interruption-review` provides the last heartbeat and exact active-plan preview. `POST` to the same path requires the fingerprint and `CONFIRM_INTERRUPTION_REVIEW`. A successful response with `restartRequired=true` records review only. Recheck the unchanged evidence at safe restart on the same Shanghai date.

OpenAPI snapshot SHA-256: `7c131c1f2224a19dd63c13e1a6d915112f3328a8eaa8e3e1cf85d9e81c961a06`

Canonical monitor v2 OpenAPI snapshot SHA-256: `1029f35bb98c0d4f1a1536fa20c3fb917bf07583d7c17769f4fed5da65d10205`

Compatibility v1 generated TypeScript SHA-256: `6c5318e6fe25787eda5704d7c92bc6f1bf13b3f2e44c0d1d171f00f6a7118ef6`

Canonical monitor v2 generated TypeScript SHA-256: `8ef5252026c02014097e1f5ad51c44581576880f44a885bbd6663f50c83d638e`

### P7 · Combined research and monitoring continuity contracts

Retain close history and interruption review alongside research snapshots, charts, reports, notifications, proposals and drafts. Reading saved plans works independently of AI configuration.

- Compatibility monitor v1 OpenAPI snapshot SHA-256: `ad797d7ef119844495b5c2887b9b1da317942ceb2e6667239c8a1f46c14a2a88`
- Compatibility monitor v1 generated TypeScript SHA-256: `2ef7f9b13012d4483604d66d73803310c7f550d9b0ccaf0e272dba4b3e84d89d`
- Canonical monitor v2 OpenAPI snapshot SHA-256: `65eadea5cc9fdd6e59a562ccaf9e7b072e9d8ff4e5dec2c794172b88e24f05b9`
- Canonical monitor v2 generated TypeScript SHA-256: `8f2e5823b59e0b96e410e0aa4aabc9397ffb8fd7f0314125de6519a6593377a5`
