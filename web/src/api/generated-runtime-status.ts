// This file is generated from openapi.runtime-status.json by scripts/generate_frontend_types.py.
// Canonical installed monitor contract v2.
// Do not edit it by hand; update the FastAPI contract and rerun the generator.

export type AIProviderConfiguration = {
  allowRedirects?: false;
  baseUrl: string;
  displayName: string;
  enabled?: boolean;
  maxInputChars?: number;
  maxOutputTokens?: number;
  maxRetries?: number;
  model: string;
  promptVersion?: string;
  providerId: string;
  providerType?: components["schemas"]["AIProviderType"];
  secretReference: components["schemas"]["SecretReferenceView"];
  temperature?: number;
  timeoutSeconds?: number;
};

export type AIProviderPage = {
  items?: Array<components["schemas"]["AIProviderView"]>;
  limit: number;
  offset: number;
  total: number;
};

export type AIProviderType = "OPENAI_COMPATIBLE";

export type AIProviderView = {
  config: components["schemas"]["AIProviderConfiguration"];
  createdAt: string;
  revision: number;
  secretStatus: components["schemas"]["SecretStatusView"];
  updatedAt: string;
};

export type AIUsageView = {
  completionTokens: number;
  promptTokens: number;
  totalTokens: number;
};

export type ActionableSignalType = "BUY_CORE_READY" | "BUY_TACTICAL_READY" | "PRESSURE_REDUCE_READY" | "RISK_BREACH" | "RISK_EXIT_READY" | "RISK_EXIT_PENDING_SETTLEMENT";

export type ActivePlanView = {
  active: boolean;
  changedAt: string;
  planVersionId: (string) | (null);
  revision: number;
  symbol: string;
};

export type AfterRuleCompleted = {
  mode: "AFTER_RULE_COMPLETED";
  prior_rule_id: string;
};

export type AlertAcknowledgementCommand = {
  alertId: string;
  expectedRevision: number;
};

export type AlertPage = {
  acknowledged?: (boolean) | (null);
  endAt?: (string) | (null);
  items?: Array<(components["schemas"]["AlertView"]) | (components["schemas"]["ExplicitAlertView"]) | (components["schemas"]["DailyAlertCenterView"]) | (components["schemas"]["ObsoleteDailyAlertView"])>;
  limit: number;
  offset: number;
  signalType?: (components["schemas"]["ActionableSignalType"]) | ("BUY" | "SELL" | "RISK_ALERT" | "RISK_EXIT") | (null);
  startAt?: (string) | (null);
  symbol?: (string) | (null);
  total: number;
};

export type AlertPriceZoneView = {
  highFen: number;
  includeHigh: boolean;
  includeLow: boolean;
  lowFen: number;
  zone: "LOW_BUY" | "PRESSURE";
};

export type AlertSeverity = "INFO" | "ACTION" | "RISK" | "CRITICAL";

export type AlertView = {
  acknowledgedAt?: (string) | (null);
  blockers?: Array<components["schemas"]["DecisionEvidenceView"]>;
  bucket: ("CORE" | "TACTICAL") | (null);
  causeId: string;
  createdAt: string;
  currentActionable: boolean;
  dataAgeSeconds: (number) | (null);
  dedupKey: string;
  evaluatedAt: string;
  eventId: string;
  marketDataAt: (string) | (null);
  matchedConditions: Array<components["schemas"]["DecisionEvidenceView"]>;
  messageText: string;
  name: string;
  nextStep: components["schemas"]["NextStepView"];
  planHash: string;
  planId: string;
  planVersion: number;
  positionPrefill?: (components["schemas"]["PositionPrefillView"]) | (null);
  priceFen: (number) | (null);
  quantity: (number) | (null);
  relevantZone: (components["schemas"]["AlertPriceZoneView"]) | (null);
  revision: number;
  riskLineFen: (number) | (null);
  satisfiedConditions?: Array<components["schemas"]["DecisionEvidenceView"]>;
  sequence: number;
  severity: components["schemas"]["AlertSeverity"];
  signalType: components["schemas"]["ActionableSignalType"];
  symbol: string;
  targetLotId?: (string) | (null);
  tradingDate: string;
  unmetConditions?: Array<components["schemas"]["DecisionEvidenceView"]>;
  zone: components["schemas"]["DecisionZone"];
};

export type ApiErrorCode = "BAD_REQUEST" | "VALIDATION_ERROR" | "UNAUTHORIZED" | "FORBIDDEN" | "NOT_FOUND" | "METHOD_NOT_ALLOWED" | "CONFLICT" | "PAYLOAD_TOO_LARGE" | "RATE_LIMITED" | "SERVICE_UNAVAILABLE" | "INTERNAL_ERROR";

export type AuthoritativeDecisionView = {
  dataAgeSeconds: (number) | (null);
  dataHealth: components["schemas"]["DataHealthView"];
  episodeLowFen: (number) | (null);
  episodeStatus: (components["schemas"]["EpisodeStatus"]) | (null);
  evaluatedAt: string;
  evidence?: Array<components["schemas"]["DecisionEvidenceView"]>;
  marketDataAt: (string) | (null);
  nextStep: components["schemas"]["NextStepView"];
  planHash: string;
  planId: string;
  planVersion: number;
  position: components["schemas"]["PositionSummaryView"];
  priceFen: (number) | (null);
  resultHash: string;
  riskBreachTradeDate: (string) | (null);
  riskStatus: components["schemas"]["RiskStatus"];
  signalType: components["schemas"]["SignalType"];
  symbol: string;
  zone: components["schemas"]["DecisionZone"];
};

export type AxisReadiness = {
  axis: "SOURCE_COVERAGE" | "REVIEW_ACTIVATION" | "RUNTIME_OWNERSHIP" | "DATA_EVALUATION" | "INVENTORY_CAPITAL" | "NOTIFICATION_DELIVERY";
  observation?: (components["schemas"]["ReadinessObservation"]) | (null);
  reason?: ("SOURCE_REVIEW_REQUIRED" | "SAFETY_BLOCKED" | "CONFIGURATION_BLOCKED" | "MISSING_DATA" | "STALE_DATA" | "UNDEFINED_RULE" | "HUMAN_EVIDENCE_REQUIRED" | "EXPECTED_CONFIRMATION" | "SERVICE_PENDING" | "AWAITING_FIRST_EVALUATION" | "AUTHORITY_UNAVAILABLE" | "CONTEXT_CHANGED" | "TARGET_MISMATCH" | "EVIDENCE_EXPIRED" | "DELIVERY_UNVERIFIED" | "UPGRADE_REQUIRED" | "DEPENDENCY_UNVERIFIED" | "BUY_SUSPENSION_LATCHED" | "STRATEGY_START_NOT_REACHED") | (null);
  state: "PASS" | "WAIT" | "BLOCKED" | "UNKNOWN" | "NOT_APPLICABLE";
};

export type BacktestAssumptionsView = {
  eventRiskAssumption: "NO_EVENT_RISK" | "MANUAL_EVENT_RISK";
  executionConfig: components["schemas"]["BacktestExecutionConfigView"];
  executionConfigHash: string;
  historicalProfile: "TUSHARE_STK_MINS_241_END_V1";
  priceAdjustmentPolicy: "NONE";
};

export type BacktestAuthoritativeDecisionView = {
  dataAgeSeconds: (number) | (null);
  dataHealth: components["schemas"]["BacktestDataHealthView"];
  episodeLowFen: (string) | (null);
  episodeStatus: (components["schemas"]["EpisodeStatus"]) | (null);
  evaluatedAt: string;
  evidence: Array<components["schemas"]["BacktestDecisionEvidenceView"]>;
  marketDataAt: (string) | (null);
  nextStep: components["schemas"]["BacktestNextStepView"];
  planHash: string;
  planId: string;
  planVersion: number;
  position: components["schemas"]["BacktestPositionSummaryView"];
  priceFen: (string) | (null);
  referenceMarket?: (components["schemas"]["BacktestDecisionReferenceMarketView"]) | (null);
  resultHash: string;
  riskBreachTradeDate: (string) | (null);
  riskStatus: components["schemas"]["RiskStatus"];
  signalType: components["schemas"]["SignalType"];
  symbol: string;
  zone: components["schemas"]["DecisionZone"];
};

export type BacktestDataHealthView = {
  dataAgeSeconds: (number) | (null);
  fresh: boolean;
  latestBarEnd: (string) | (null);
  requiredDataComplete: boolean;
  status: components["schemas"]["DataHealthStatus"];
};

export type BacktestDataSyncCommand = {
  allowNetwork: true;
  refresh: boolean;
  scope: components["schemas"]["BacktestDatasetScopeInput"];
};

export type BacktestDataSyncJobResultView = {
  calendarRows: number;
  dailyBarRows: number;
  dailyLimitRows: number;
  kind: "DATA_SYNC";
  minuteDays: number;
  networkCalls: number;
};

export type BacktestDatasetCoverageView = {
  blockers: Array<string>;
  calendarRowCount: number;
  dailyBarRowCount: number;
  dailyLimitRowCount: number;
  minuteBarCount: number;
  minuteDayCount: number;
  symbolCount: number;
  tradingDayCount: number;
};

export type BacktestDatasetFiltersView = {
  adjustmentPolicy: ("NONE") | (null);
  endOnOrBefore: (string) | (null);
  historicalProfile: ("TUSHARE_STK_MINS_241_END_V1") | (null);
  startOnOrAfter: (string) | (null);
  symbol: (string) | (null);
};

export type BacktestDatasetPage = {
  filters: components["schemas"]["BacktestDatasetFiltersView"];
  hasMore: boolean;
  highWatermark: string;
  items: Array<components["schemas"]["BacktestDatasetView"]>;
  limit: number;
  nextCursor: (string) | (null);
};

export type BacktestDatasetScopeInput = {
  adjustmentPolicy: "NONE";
  end: string;
  historicalProfile: "TUSHARE_STK_MINS_241_END_V1";
  start: string;
  symbols: Array<string>;
  warmupStart: string;
};

export type BacktestDatasetScopeView = {
  adjustmentPolicy: "NONE";
  end: string;
  historicalProfile: "TUSHARE_STK_MINS_241_END_V1";
  start: string;
  symbols: Array<string>;
  warmupStart: string;
};

export type BacktestDatasetVerificationCommand = {
  scope: components["schemas"]["BacktestDatasetScopeInput"];
};

export type BacktestDatasetVerificationJobResultView = {
  blockers: Array<string>;
  coverage: components["schemas"]["BacktestDatasetCoverageView"];
  datasetHash: (string) | (null);
  kind: "DATASET_VERIFY";
  ready: boolean;
};

export type BacktestDatasetView = {
  coverage: components["schemas"]["BacktestDatasetCoverageView"];
  createdAt: string;
  datasetHash: string;
  schemaVersion: "backtest-dataset-v1" | "backtest-dataset-v2";
  scope: components["schemas"]["BacktestDatasetScopeView"];
  verifiedAt: string;
};

export type BacktestDecisionEvidenceView = {
  children: Array<components["schemas"]["BacktestDecisionEvidenceView"]>;
  code: string;
  facts: Array<components["schemas"]["BacktestEvidenceFactView"]>;
  kind: "CONDITION" | "RULE";
  missingInputs: Array<components["schemas"]["MissingInputCode"]>;
  outcome: components["schemas"]["ConditionOutcome"];
};

export type BacktestDecisionReferenceMarketView = {
  dataAt: (string) | (null);
  evidence: Array<components["schemas"]["IndexConditionEvidenceView"]>;
  health: components["schemas"]["MarketIndexHealth"];
  indexCode: components["schemas"]["MarketIndexCode"];
  snapshotHash: (string) | (null);
};

export type BacktestDecisionView = {
  decision: components["schemas"]["BacktestAuthoritativeDecisionView"];
  detailId: string;
  eventAt: string;
  kind: "DECISION";
  resultHash: string;
  runId: string;
};

export type BacktestDetailFiltersView = {
  kind: "DECISION" | "SIGNAL" | "EXECUTION_OUTCOME";
};

export type BacktestDetailPage = {
  availability: "AVAILABLE" | "EXPIRED" | "NOT_RECORDED";
  filters: components["schemas"]["BacktestDetailFiltersView"];
  hasMore: boolean;
  highWatermark: string;
  items: Array<components["schemas"]["BacktestDetailView"]>;
  kind: "DECISION" | "SIGNAL" | "EXECUTION_OUTCOME";
  limit: number;
  nextCursor: (string) | (null);
};

export type BacktestDetailView = (components["schemas"]["BacktestDecisionView"]) | (components["schemas"]["BacktestSignalView"]) | (components["schemas"]["BacktestExecutionOutcomeView"]) | (components["schemas"]["ResearchDecisionView"]) | (components["schemas"]["ResearchOperationView"]) | (components["schemas"]["BacktestLoopEventView"]) | (components["schemas"]["BacktestScheduledEventView"]);

export type BacktestEquityPointView = {
  cashFen: string;
  costBasisFen: string;
  equityFen: string;
  markPriceFen: string;
  markedAt: string;
  marketValueFen: string;
  positionQuantity: number;
  realizedPnlFen: string;
  runId: string;
  snapshotId: string;
  symbol: string;
  totalCostFen: string;
  unrealizedPnlFen: string;
};

export type BacktestEquitySeries = {
  availability: "AVAILABLE" | "EXPIRED" | "NOT_RECORDED";
  items: Array<(components["schemas"]["BacktestEquityPointView"]) | (components["schemas"]["ResearchEquityView"])>;
};

export type BacktestEvidenceFactView = {
  key: string;
  unit: components["schemas"]["EvidenceUnit"];
  value: components["schemas"]["BacktestEvidenceScalar"];
};

export type BacktestEvidenceScalar = (boolean) | (number) | (string) | (string) | (string) | (string);

export type BacktestExecutionConfigInput = {
  buySlippageBps: string;
  commissionRate: string;
  minimumCommissionFen: number;
  sellSlippageBps: string;
  stampDutyRate: string;
  transferFeeRate: string;
};

export type BacktestExecutionConfigView = {
  buySlippageBps: string;
  commissionRate: string;
  minimumCommissionFen: string;
  sellSlippageBps: string;
  stampDutyRate: string;
  transferFeeRate: string;
};

export type BacktestExecutionOutcomeView = {
  detailId: string;
  eventAt: string;
  fillId: (string) | (null);
  kind: "EXECUTION_OUTCOME";
  orderId: (string) | (null);
  outcomeId: string;
  reason: (components["schemas"]["UnfilledReason"]) | (null);
  runId: string;
  signalId: string;
  sourceBarId: (string) | (null);
  status: components["schemas"]["ExecutionStatus"];
};

export type BacktestFeeBreakdownView = {
  commissionFen: string;
  stampDutyFen: string;
  totalFen: string;
  transferFeeFen: string;
};

export type BacktestFillFiltersView = {
};

export type BacktestFillPage = {
  filters: components["schemas"]["BacktestFillFiltersView"];
  hasMore: boolean;
  highWatermark: string;
  items: Array<(components["schemas"]["BacktestFillView"]) | (components["schemas"]["BacktestLoopFillView"])>;
  limit: number;
  nextCursor: (string) | (null);
};

export type BacktestFillView = {
  bucket: "CORE" | "TACTICAL";
  cashDeltaFen: string;
  configHash: string;
  costBasisReleasedFen: string;
  datasetHash: string;
  fees: components["schemas"]["BacktestFeeBreakdownView"];
  fillId: string;
  filledAt: string;
  notionalFen: string;
  orderId: string;
  planHash: string;
  priceFen: string;
  quantity: number;
  realizedPnlFen: (string) | (null);
  requestedQuantity: number;
  resultHash: string;
  runId: string;
  side: "BUY" | "SELL";
  signalId: string;
  sourceBarId: string;
  symbol: string;
  targetLotId: (string) | (null);
};

export type BacktestFormulaVersionsView = {
  executionFormulaVersion: string;
  metricFormulaVersion: string;
  reportSchemaVersion: string;
  runFormulaVersion: string;
};

export type BacktestIndexConditionSummaryView = {
  applicableBranchCount: number;
  conditionType: "INDEX_CLOSE_GTE_MA" | "INDEX_CLOSE_LTE_MA" | "INDEX_MA_NON_DECREASING" | "INDEX_MA_NON_INCREASING" | "INDEX_RETURN_GTE" | "INDEX_RETURN_LTE";
  formulaId: "SMA" | "SMA_LOOKBACK" | "RETURN";
  missingCount: number;
  parameters: (components["schemas"]["BacktestIndexMaParametersView"]) | (components["schemas"]["BacktestIndexMaLookbackParametersView"]) | (components["schemas"]["BacktestIndexReturnParametersView"]);
  planPath: string;
  satisfiedCount: number;
  unsatisfiedCount: number;
};

export type BacktestIndexMaLookbackParametersView = {
  lookback: number;
  period: number;
};

export type BacktestIndexMaParametersView = {
  period: number;
};

export type BacktestIndexReturnParametersView = {
  thresholdRatio: string;
  window: components["schemas"]["ReturnWindow"];
  windowSize: number;
};

export type BacktestInitialLotInput = {
  acquiredTradeDate: string;
  bucket: "CORE" | "TACTICAL";
  costBasisFen: number;
  lotKey: string;
  quantity: number;
};

export type BacktestJobCancellationCommand = {
  jobId: string;
};

export type BacktestJobFiltersView = {
  createdFrom: (string) | (null);
  createdTo: (string) | (null);
  datasetHash: (string) | (null);
  kind: (Array<"DATA_SYNC" | "DATASET_VERIFY" | "BACKTEST_RUN">) | (null);
  runId: (string) | (null);
  status: (Array<"QUEUED" | "RUNNING" | "CANCEL_REQUESTED" | "COMPLETED" | "FAILED" | "CANCELLED">) | (null);
};

export type BacktestJobPage = {
  filters: components["schemas"]["BacktestJobFiltersView"];
  hasMore: boolean;
  highWatermark: string;
  items: Array<components["schemas"]["BacktestJobView"]>;
  limit: number;
  nextCursor: (string) | (null);
};

export type BacktestJobProgressView = {
  completedUnits: number;
  phase: "QUEUED" | "VALIDATING_INPUT" | "SYNCING_DATA" | "VERIFYING_DATASET" | "REPLAYING" | "MATERIALIZING_RESULTS" | "FINALIZING" | "TERMINAL";
  totalUnits: (number) | (null);
  unit: "ITEMS" | "SYMBOL_DAYS" | "EVENTS" | "ROWS";
  updatedAt: string;
};

export type BacktestJobReceipt = {
  attempt: number;
  datasetHash: (string) | (null);
  jobId: string;
  kind: "DATA_SYNC" | "DATASET_VERIFY" | "BACKTEST_RUN";
  reused: boolean;
  revision: number;
  runId: (string) | (null);
  status: "QUEUED" | "RUNNING" | "CANCEL_REQUESTED" | "COMPLETED" | "FAILED" | "CANCELLED";
  submittedAt: string;
};

export type BacktestJobResultView = (components["schemas"]["BacktestDataSyncJobResultView"] & { kind: "DATA_SYNC" }) | (components["schemas"]["BacktestDatasetVerificationJobResultView"] & { kind: "DATASET_VERIFY" }) | (components["schemas"]["BacktestRunJobResultView"] & { kind: "BACKTEST_RUN" });

export type BacktestJobView = {
  attempt: number;
  cancelRequestedAt: (string) | (null);
  createdAt: string;
  datasetHash: (string) | (null);
  errorCode: (string) | (null);
  errorMessage: (string) | (null);
  finishedAt: (string) | (null);
  jobId: string;
  kind: "DATA_SYNC" | "DATASET_VERIFY" | "BACKTEST_RUN";
  progress: components["schemas"]["BacktestJobProgressView"];
  requestHash: string;
  result: (components["schemas"]["BacktestJobResultView"]) | (null);
  reused: boolean;
  revision: number;
  runId: (string) | (null);
  startedAt: (string) | (null);
  status: "QUEUED" | "RUNNING" | "CANCEL_REQUESTED" | "COMPLETED" | "FAILED" | "CANCELLED";
  updatedAt: string;
};

export type BacktestLoopCostsInput = {
  buySlippageFen: number;
  commissionRate: string;
  minimumCommissionFen: number;
  sellSlippageFen: number;
  stampDutyRate: string;
  transferFeeRate: string;
};

export type BacktestLoopEventView = {
  detailId: string;
  event: components["schemas"]["LoopAuditEvent"];
  eventAt: string;
  kind: "DECISION";
  runId: string;
  schemaVersion: "monitor-loop-event-v1";
};

export type BacktestLoopFillView = {
  eventId: string;
  fillId: string;
  filledAt: string;
  receipt: components["schemas"]["LoopAccountReceipt"];
  runId: string;
  schemaVersion: "monitor-loop-fill-v1";
};

export type BacktestLoopProvenanceView = {
  candidateHash: string;
  candidateRevision: number;
  inputHash: string;
  manifestHash: string;
  preparationId: string;
  sourceRevision: number;
};

export type BacktestLoopResponseInput = {
  mode: "FOLLOW_REMINDERS" | "OBSERVE_ONLY";
  responseDelaySeconds?: number;
};

export type BacktestLoopRunSummaryView = {
  availability: components["schemas"]["BacktestResultAvailabilityView"];
  completedAt: string;
  datasetHash: string;
  eventEnd: string;
  eventStart: string;
  fillCount: number;
  metrics: components["schemas"]["LoopMetrics"];
  pinned: boolean;
  planHash: string;
  planVersionId: null;
  reportHash: string;
  revision: number;
  runId: string;
  schemaVersion: "monitor-loop-result-v1";
  status: "COMPLETED";
  symbol: string;
};

export type BacktestLoopRunView = {
  availability: components["schemas"]["BacktestResultAvailabilityView"];
  completedAt: string;
  costs: components["schemas"]["LoopCosts"];
  datasetHash: string;
  eventEnd: string;
  eventStart: string;
  fillCount: number;
  frozenPlan: components["schemas"]["LoopPlanVersion"];
  metrics: components["schemas"]["LoopMetrics"];
  openingAccount: components["schemas"]["LoopAccountInput"];
  pinned: boolean;
  planDiagnostics?: (components["schemas"]["LoopDiagnostics"]) | (null);
  planHash: string;
  planVersionId: null;
  provenance: components["schemas"]["BacktestLoopProvenanceView"];
  report: components["schemas"]["MonitorLoopReport"];
  reportHash: string;
  response: components["schemas"]["LoopResponsePolicy"];
  revision: number;
  runId: string;
  schemaVersion: "monitor-loop-result-v1";
  status: "COMPLETED";
  symbol: string;
};

export type BacktestMarketIndexHealthPointView = {
  dataAt: string;
  health: components["schemas"]["MarketIndexHealth"];
  issues: Array<components["schemas"]["MarketIndexIssueCode"]>;
};

export type BacktestMarketIndexPointView = {
  closePoints: string;
  dataAt: string;
  health: components["schemas"]["MarketIndexHealth"];
  indicatorFacts: Array<(components["schemas"]["SmaIndicatorFactView"] & { formulaId: "SMA" }) | (components["schemas"]["SmaLookbackIndicatorFactView"] & { formulaId: "SMA_LOOKBACK" }) | (components["schemas"]["ReturnIndicatorFactView"] & { formulaId: "RETURN" })>;
  issues: Array<components["schemas"]["MarketIndexIssueCode"]>;
  snapshotHash: string;
  tradeDate: string;
};

export type BacktestMarketIndexSeriesView = {
  conditionSummaries: Array<components["schemas"]["BacktestIndexConditionSummaryView"]>;
  healthTimeline: Array<components["schemas"]["BacktestMarketIndexHealthPointView"]>;
  items: Array<components["schemas"]["BacktestMarketIndexPointView"]>;
  referenceMarket: (components["schemas"]["BacktestReferenceMarketView"]) | (null);
  runId: string;
};

export type BacktestMetricsView = {
  blockedCount: number;
  finalCashFen: string;
  finalEquityFen: string;
  initialCashFen: string;
  initialEquityFen: string;
  maximumDrawdown: string;
  realizedPnlFen: string;
  skippedCount: number;
  totalCostFen: string;
  totalReturn: string;
  tradeCount: number;
  turnoverFen: string;
  unrealizedPnlFen: string;
  winRate: string;
  winningSellCount: number;
};

export type BacktestNextStepView = {
  code: components["schemas"]["NextStepCode"];
  notBefore: (string) | (string) | (null);
  requiredInputs: Array<components["schemas"]["MissingInputCode"]>;
};

export type BacktestPositionSummaryView = {
  coreQuantity: number;
  sellableCoreQuantity: number;
  sellableTacticalQuantity: number;
  tacticalQuantity: number;
  totalQuantity: number;
};

export type BacktestReferenceMarketBindingView = {
  board: components["schemas"]["Board"];
  displayName: string;
  indexCode: components["schemas"]["MarketIndexCode"];
  mappingVersion: "board-index-map-v1";
  selection: "AUTO_BOARD";
};

export type BacktestReferenceMarketCoverageView = {
  availableFiveMinuteCount: number;
  availableOfficialDayCount: number;
  binding: components["schemas"]["BacktestReferenceMarketBindingView"];
  blockers: Array<string>;
  conditionPaths: Array<string>;
  coverageStatus: "AVAILABLE" | "BLOCKED" | "NOT_REQUIRED";
  datasetHash: string;
  formulaDefinitionHash: string;
  indexRequirementHash: string;
  marketIndexDataHash: (string) | (null);
  planVersionId: string;
  required: boolean;
  requiredFiveMinuteCount: number;
  requiredOfficialDayCount: number;
  warmupEnd: string;
  warmupStart: string;
};

export type BacktestReferenceMarketView = {
  binding: components["schemas"]["BacktestReferenceMarketBindingView"];
  blockers: Array<string>;
  conditionPaths: Array<string>;
  conditionSummaries: Array<components["schemas"]["BacktestIndexConditionSummaryView"]>;
  coverageStatus: "AVAILABLE" | "BLOCKED" | "EXPIRED" | "NOT_RECORDED";
  datasetHash: string;
  formulaDefinitionHash: string;
  indexRequirementHash: string;
  marketIndexDataHash: string;
  required: true;
  warmupStart: string;
};

export type BacktestResultAvailabilityView = {
  decisionDetails: "AVAILABLE" | "EXPIRED" | "NOT_RECORDED";
  equitySeries: "AVAILABLE" | "EXPIRED" | "NOT_RECORDED";
  executionOutcomeDetails: "AVAILABLE" | "EXPIRED" | "NOT_RECORDED";
  signalDetails: "AVAILABLE" | "EXPIRED" | "NOT_RECORDED";
};

export type BacktestReviewContext = {
  availability: "AVAILABLE" | "EXPIRED" | "NOT_RECORDED";
  completeness: "COMPLETE" | "PARTIAL";
  evidence: Array<components["schemas"]["BacktestReviewEvidence"]>;
  fill: (components["schemas"]["BacktestLoopFillView"]) | (null);
  hasMore: boolean;
  items: Array<(components["schemas"]["BacktestLoopEventView"]) | (components["schemas"]["BacktestScheduledEventView"])>;
  limit: number;
  missingEventId: (string) | (null);
  nextCursor: (string) | (null);
  projectionStatus: "READY" | "NOT_READY";
  relation: "CAUSES" | "EFFECTS";
  runId: string;
  selected: (components["schemas"]["BacktestLoopEventView"]) | (components["schemas"]["BacktestScheduledEventView"]) | (null);
  selector: components["schemas"]["BacktestReviewSelector"];
};

export type BacktestReviewEvidence = {
  actual: string;
  at: string;
  reason: string;
  requirement: string;
  rootOutcome: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  ruleId: string;
  sequence: number;
};

export type BacktestReviewSelector = {
  eventId?: (string) | (null);
  fillId?: (string) | (null);
  sequence?: (number) | (null);
};

export type BacktestRuleChangesView = {
  changes: Array<components["schemas"]["PlanChange"]>;
  manifestHash: string;
  previousSourceId: (string) | (null);
  previousVersionId: (string) | (null);
  relationship: "INITIAL" | "INHERITED" | "INDEPENDENT";
  runId: string;
  sourceId: string;
  versionId: string;
};

export type BacktestRunCommand = {
  datasetHash: string;
  eventRiskAssumption: "NO_EVENT_RISK" | "MANUAL_EVENT_RISK";
  executionConfig: components["schemas"]["BacktestExecutionConfigInput"];
  initialCashFen: number;
  initialLots: Array<components["schemas"]["BacktestInitialLotInput"]>;
  planVersionId: string;
  researchInput?: (components["schemas"]["CapitalResearchInput"]) | (components["schemas"]["ExceptionResearchInput"]) | (components["schemas"]["UnifiedResearchInput"]) | (null);
};

export type BacktestRunCoverageView = {
  decisionCount: number;
  equityPointCount: number;
  eventEnd: string;
  eventStart: string;
  fillCount: number;
  orderCount: number;
  outcomeCount: number;
  signalCount: number;
  tradingDayCount: number;
};

export type BacktestRunFiltersView = {
  completedFrom: (string) | (null);
  completedTo: (string) | (null);
  datasetHash: (string) | (null);
  eventEndFrom?: (string) | (null);
  eventEndTo?: (string) | (null);
  pinned: (boolean) | (null);
  planVersionId: (string) | (null);
  symbol: (string) | (null);
};

export type BacktestRunJobResultView = {
  kind: "BACKTEST_RUN";
  reportHash: string;
  reused: boolean;
  runId: string;
};

export type BacktestRunPage = {
  filters: components["schemas"]["BacktestRunFiltersView"];
  hasMore: boolean;
  highWatermark: string;
  items: Array<(components["schemas"]["BacktestRunSummaryView"]) | (components["schemas"]["BacktestLoopRunSummaryView"]) | (components["schemas"]["BacktestScheduledRunSummaryView"])>;
  limit: number;
  nextCursor: (string) | (null);
};

export type BacktestRunPinCommand = {
  expectedRevision: number;
  pinned: boolean;
};

export type BacktestRunSummaryView = {
  availability: components["schemas"]["BacktestResultAvailabilityView"];
  completedAt: string;
  datasetHash: string;
  eventEnd: string;
  eventStart: string;
  fillCount: number;
  metrics: (components["schemas"]["BacktestMetricsView"]) | (components["schemas"]["ResearchMetricsView"]);
  pinned: boolean;
  planHash: string;
  planVersionId: (string) | (null);
  reportHash: string;
  revision: number;
  runId: string;
  status: "COMPLETED";
  symbol: string;
};

export type BacktestRunView = {
  assumptions: components["schemas"]["BacktestAssumptionsView"];
  availability: components["schemas"]["BacktestResultAvailabilityView"];
  completedAt: string;
  coverage: components["schemas"]["BacktestRunCoverageView"];
  datasetHash: string;
  eventEnd: string;
  eventStart: string;
  fillCount: number;
  formulaVersions: components["schemas"]["BacktestFormulaVersionsView"];
  initialCashFen: string;
  limitations: Array<string>;
  metrics: (components["schemas"]["BacktestMetricsView"]) | (components["schemas"]["ResearchMetricsView"]);
  pinned: boolean;
  planHash: string;
  planVersionId: (string) | (null);
  referenceMarket?: (components["schemas"]["BacktestReferenceMarketView"]) | (null);
  reportHash: string;
  revision: number;
  runId: string;
  status: "COMPLETED";
  symbol: string;
};

export type BacktestScheduledEventView = {
  detailId: string;
  event: components["schemas"]["ScheduledLoopAuditEvent"];
  eventAt: string;
  kind: "DECISION";
  runId: string;
  schemaVersion: "monitor-loop-event-v2";
};

export type BacktestScheduledProvenanceView = {
  inputHash: string;
  manifestHash: string;
  preparationId: string;
  revision: number;
  sources: Array<components["schemas"]["BacktestScheduledSourceView"]>;
};

export type BacktestScheduledReportHeader = {
  boundary: components["schemas"]["LoopEndBoundary"];
  capital_outcomes?: (Array<components["schemas"]["CapitalReplayOutcome"]>) | (null);
  cycle: components["schemas"]["LoopCycleSummary"];
  dataset_hash: string;
  event_count: number;
  event_set_hash: string;
  exception_outcomes?: (Array<components["schemas"]["ExceptionReplayOutcome"]>) | (null);
  exception_provenance?: (Array<"RECORDED_LOCAL" | "RESEARCH_SCENARIO">) | (null);
  exception_requests?: (Array<components["schemas"]["ExceptionExecutionRequestOutcome"]>) | (null);
  final_account: components["schemas"]["LoopAccountState"];
  final_inventory: components["schemas"]["DailyInventoryView"];
  final_valuation: components["schemas"]["LoopValuation"];
  input_hash: string;
  last_evidence_at: (string) | (null);
  last_valuation_at: string;
  metrics: components["schemas"]["LoopMetrics"];
  opening_valuation: components["schemas"]["LoopValuation"];
  report_hash: string;
  report_schema_version: "backtest-report-v5";
  run_id: string;
  symbol: string;
};

export type BacktestScheduledRunSummaryView = {
  availability: components["schemas"]["BacktestResultAvailabilityView"];
  completedAt: string;
  datasetHash: string;
  eventEnd: string;
  eventStart: string;
  fillCount: number;
  metrics: components["schemas"]["LoopMetrics"];
  pinned: boolean;
  planHash: string;
  planVersionId: null;
  reportHash: string;
  revision: number;
  runId: string;
  schemaVersion: "monitor-loop-result-v2";
  status: "COMPLETED";
  symbol: string;
};

export type BacktestScheduledRunView = {
  availability: components["schemas"]["BacktestResultAvailabilityView"];
  completedAt: string;
  costs: components["schemas"]["LoopCosts"];
  datasetHash: string;
  eventEnd: string;
  eventStart: string;
  fillCount: number;
  metrics: components["schemas"]["LoopMetrics"];
  openingAccount: components["schemas"]["LoopAccountInput"];
  pinned: boolean;
  planDiagnostics?: (components["schemas"]["LoopDiagnostics"]) | (null);
  planHash: string;
  planVersionId: null;
  provenance: components["schemas"]["BacktestScheduledProvenanceView"];
  report: components["schemas"]["BacktestScheduledReportHeader"];
  reportHash: string;
  response: components["schemas"]["LoopResponsePolicy"];
  revision: number;
  runId: string;
  schemaVersion: "monitor-loop-result-v2";
  status: "COMPLETED";
  symbol: string;
  versions: Array<components["schemas"]["CollectionVersionView"]>;
};

export type BacktestScheduledSourceView = {
  baseHash: (string) | (null);
  candidateHash: string;
  candidateRevision: number;
  evidenceHash: string;
  sourceHash: string;
  sourceId: string;
  sourceRevision: number;
};

export type BacktestServiceControlReceipt = {
  accepted?: true;
  action: "STOP" | "RETRY_PREPARATION" | "RESUME_JOBS";
  epoch: string;
  revision: number;
};

export type BacktestServiceRecoveryCommand = {
  action: "RETRY_PREPARATION" | "RESUME_JOBS";
  epoch: string;
  expectedRevision: number;
  resumeJobIds: Array<string>;
};

export type BacktestServiceState = "DISABLED" | "NOT_INITIALIZED" | "STARTING" | "READ_READY" | "READY" | "RECOVERING" | "DEGRADED" | "STOPPING" | "STOPPED";

export type BacktestServiceStopCommand = {
  epoch: string;
  expectedRevision: number;
};

export type BacktestServiceView = {
  authorizedJobIds: Array<string>;
  canCancel: boolean;
  canExport: boolean;
  canRead: boolean;
  canSubmit: boolean;
  epoch: (string) | (null);
  generation: number;
  physicallyDrained: boolean;
  reason: ("SERVICE_REPAIR_REQUIRED") | (null);
  revision: number;
  state: components["schemas"]["BacktestServiceState"];
};

export type BacktestSignalView = {
  bucket: ("CORE" | "TACTICAL") | (null);
  causeId: string;
  detailId: string;
  eventAt: string;
  kind: "SIGNAL";
  quantity: (number) | (null);
  resultHash: string;
  runId: string;
  signalId: string;
  signalType: components["schemas"]["ActionableSignalType"];
  symbol: string;
  targetLotId: (string) | (null);
};

export type BarInterval = "ONE_MINUTE" | "FIVE_MINUTES";

export type BarPage = {
  endAt: string;
  items?: Array<components["schemas"]["BarView"]>;
  limit: number;
  offset: number;
  startAt: string;
  total: number;
};

export type BarView = {
  amountYuan: string;
  barEnd: string;
  closeFen: number;
  formulaVersion: (string) | (null);
  highFen: number;
  interval: components["schemas"]["BarInterval"];
  lowFen: number;
  openFen: number;
  receivedAt: string;
  symbol: string;
  volumeShares: number;
};

export type BindingKind = "VALUE" | "STRUCTURE";

export type BindingOrigin = "SOURCE" | "USER_SUPPLEMENT" | "CONTRACT";

export type BindingUnit = "FEN" | "SHARES" | "BARS" | "MINUTES" | "RATIO" | "NONE";

export type Board = "SSE_MAIN" | "SZSE_MAIN" | "CHINEXT" | "STAR_MARKET" | "BSE";

export type BoundedCapacity = {
  mode?: "BOUNDED";
  remaining_qty: number;
};

export type BuyDebitResult = {
  debit_fen?: (number) | (null);
  fees?: ({
    [key: string]: number;
  }) | (null);
  notional_fen?: (number) | (null);
  outcome: "PASS" | "UNKNOWN";
  reason?: (string) | (null);
  total_fees_fen?: (number) | (null);
};

export type BuySignalLotReference = {
  kind?: "BUY_SIGNAL";
  signal_id: string;
};

export type BuySuspensionCoverage = {
  anchor_date: (string) | (null);
  anchor_factor: (string) | (null);
  content_hash: string;
  generation: string;
  through: string;
};

export type BuySuspensionDefinition = {
  condition: components["schemas"]["MinuteCloseBelow"];
  effective_from: string;
};

export type BuySuspensionDraftDefinition = {
  condition: (components["schemas"]["MinuteCloseBelow"]) | (null);
  effective_from: (string) | (null);
};

export type BuySuspensionPriceBasis = {
  anchor_date: string;
  anchor_factor: string;
  source_contract: "TUSHARE_STK_MINS_241_END_V1";
  trade_date: string;
  trade_date_factor: string;
  verified_at: string;
};

export type BuySuspensionReplacementBinding = {
  authority_granted?: false;
  confirmed_at: string;
  evidence_hash: string;
  intent: components["schemas"]["BuySuspensionReplacementIntent"];
  new_content_hash: string;
  new_guard: (components["schemas"]["BuySuspensionDefinition"]) | (null);
  new_plan_hash: string;
  new_plan_id: string;
  new_plan_version: number;
  new_plan_version_id: string;
  new_review_id: string;
  new_review_revision: number;
  new_source_hash: string;
  predecessor_activation_revision: number;
  predecessor_content_hash: string;
  predecessor_guard: components["schemas"]["BuySuspensionDefinition"];
  predecessor_guard_owner_hash?: (string) | (null);
  predecessor_guard_owner_plan_version_id?: (string) | (null);
  predecessor_plan_hash: string;
  predecessor_plan_id: string;
  predecessor_plan_version: number;
  predecessor_plan_version_id: string;
  predecessor_review_id: string;
  predecessor_review_revision: number;
  predecessor_source_hash: string;
  predecessor_state_hash: (string) | (null);
  predecessor_state_revision: number;
  predecessor_unresolved_from: (string) | (null);
  predecessor_unresolved_through: (string) | (null);
  symbol: string;
  version?: "buy-suspension-replacement-v1";
};

export type BuySuspensionReplacementIntent = {
  acknowledge_unverified_predecessor: boolean;
  authority_granted?: false;
  candidate_content_hash: string;
  excerpt: string;
  replacement_reason: string;
  retire_predecessor_guard: boolean;
  source_end: number;
  source_hash: string;
  source_start: number;
  strategy_effective_from: string;
};

export type BuySuspensionTrigger = {
  bar_end: string;
  basis: components["schemas"]["BuySuspensionPriceBasis"];
  close_fen: number;
  observed_at: string;
  source_hash: string;
};

export type CalendarScopeView = {
  dataCutoff: (string) | (null);
  kind: "CALENDAR";
  nextRetryAt: (string) | (null);
  progress: components["schemas"]["ScopeProgressView"];
  reasonCode: ("RUNTIME_STARTING" | "RUNTIME_STOPPING" | "RUNTIME_STOPPED" | "RUNTIME_FAULT" | "COORDINATOR_STALLED" | "STORAGE_UNAVAILABLE" | "BEFORE_FIRST_MINUTE" | "SESSION_BREAK" | "SESSION_CLOSED" | "NO_ACTIVE_PLANS" | "AWAITING_FIRST_EVALUATION" | "CALENDAR_UNKNOWN" | "REFERENCE_PENDING" | "COVERAGE_INCOMPLETE" | "CLOSE_PENDING" | "PUBLICATION_PENDING" | "PROVIDER_UNAVAILABLE" | "RATE_LIMITED" | "CREDENTIAL_MISSING" | "PERMISSION_DENIED" | "SEMANTICS_INCOMPATIBLE" | "CONFIGURATION_INVALID" | "HISTORY_UNAVAILABLE" | "STATE_UNAVAILABLE" | "GENERATION_CHANGED" | "NEEDS_RESTART" | "LEGACY_PLANS_REQUIRE_REVIEW" | "INTERRUPTION_REVIEW_REQUIRED" | "SCOPED_DEPENDENCY_FAILURE") | (null);
  requiredTarget: ((components["schemas"]["IntradayTargetView"] & { kind: "INTRADAY" }) | (components["schemas"]["OfficialCloseTargetView"] & { kind: "OFFICIAL_CLOSE" })) | (null);
  scopeKey: string;
  status: "WAITING" | "RECOVERING" | "READY" | "BLOCKED";
};

export type CapitalAssessment = {
  after_fen: (number) | (null);
  before_fen: (number) | (null);
  blockers: Array<string>;
  book_revision: (number) | (null);
  buy_debit: (components["schemas"]["BuyDebitResult"]) | (null);
  cap_fen: number;
  evidence_hash: string;
  inventory_revision: (number) | (null);
  mode: "OPEN_COST_CAP" | "MARKET_VALUE_CAP";
  outcome: "PASS" | "FAIL" | "UNKNOWN";
  phase: "CONFIRMATION" | "CURRENT" | "EXECUTION";
  policy_hash: string;
  price_fen: (number) | (null);
  quantity: (number) | (null);
  remaining_fen: (number) | (null);
  share_capacity: (components["schemas"]["BoundedCapacity"] & { mode: "BOUNDED" }) | (components["schemas"]["UnboundedCapacity"] & { mode: "UNBOUNDED" }) | (components["schemas"]["UnknownCapacity"] & { mode: "UNKNOWN" });
  total_qty: (number) | (null);
  version?: "capital-limit-evidence-v1";
};

export type CapitalAuthorityContext = {
  authority_hash: string;
  binding_hash: string;
  blockers: Array<string>;
  book_revision: (number) | (null);
  evaluation_revision: number;
  inventory_revision: number;
  position: components["schemas"]["P3Position"];
  pretrade: components["schemas"]["P2EconomicsContext"];
  price_fen: (number) | (null);
  retained_basis_fen: (number) | (null);
  session: string;
  share_capacity: (components["schemas"]["BoundedCapacity"] & { mode: "BOUNDED" }) | (components["schemas"]["UnboundedCapacity"] & { mode: "UNBOUNDED" }) | (components["schemas"]["UnknownCapacity"] & { mode: "UNKNOWN" });
  symbol: string;
  total_qty: (number) | (null);
};

export type CapitalBook = {
  evidence_hash: string;
  inventory_revision: number;
  lots: Array<components["schemas"]["CapitalLot"]>;
  revision: number;
  symbol: string;
  updated_at: string;
  version?: "capital-book-v1";
};

export type CapitalBookEvent = {
  before_hash: (string) | (null);
  before_revision: number;
  book: components["schemas"]["CapitalBook"];
  command_id: string;
  details: {
    [key: string]: components["schemas"]["JsonValue"];
  };
  event_hash: string;
  kind: "OPENING" | "RECONCILIATION" | "BUY" | "SELL" | "UNKNOWN_CHANGE";
  received_at: string;
  request_hash: string;
  version?: "capital-book-event-v1";
};

export type CapitalBookView = {
  authorityGranted?: false;
  book: (components["schemas"]["CapitalBook"]) | (null);
  bookRevision: (number) | (null);
  computedAt: string;
  inventoryKnown: boolean;
  inventoryLots: Array<components["schemas"]["CapitalInventoryLot"]>;
  inventoryRevision: number;
  retainedBasisFen: (number) | (null);
  symbol: string;
};

export type CapitalCalculation = {
  approval: (components["schemas"]["ExceptionEvent"]) | (null);
  authorized_quantity: number;
  base_quantity: number;
  blockers: Array<string>;
  calculation_hash: string;
  candidate_quantity: (number) | (null);
  capital: components["schemas"]["CapitalAssessment"];
  ceiling: (number) | (null);
  factor: ("1" | "0.5") | (null);
  formula_version?: "capital-market-calculation-v1";
  increment: (number) | (null);
  minimum: (number) | (null);
  route: ("WEAK_MINIMUM" | "BROKEN_STRONG") | (null);
  share_capacity: (components["schemas"]["BoundedCapacity"] & { mode: "BOUNDED" }) | (components["schemas"]["UnboundedCapacity"] & { mode: "UNBOUNDED" }) | (components["schemas"]["UnknownCapacity"] & { mode: "UNKNOWN" });
};

export type CapitalExceptionReplayProgram = {
  exception_authorization_events?: Array<(components["schemas"]["FrozenCapitalExceptionEvent"]) | (components["schemas"]["FrozenExceptionEvent"])>;
  operations?: Array<components["schemas"]["ResearchSimulation"]>;
  schema_version?: "capital-exception-program-v1";
};

export type CapitalInventoryLot = {
  bucket: "CORE" | "TACTICAL";
  lot_id: string;
  quantity: number;
};

export type CapitalLinkageReference = {
  approval_binding: (components["schemas"]["ExceptionBinding"]) | (null);
  base_evidence_hash: string;
  calculation: components["schemas"]["CapitalCalculation"];
  evidence_hash: string;
};

export type CapitalLot = {
  bucket: "CORE" | "TACTICAL";
  lot_id: string;
  provenance_ref?: (string) | (null);
  quantity: number;
  retained_basis_fen: (number) | (null);
};

export type CapitalMarketDecision = {
  approval_binding: (components["schemas"]["ExceptionBinding"]) | (null);
  calculation: components["schemas"]["CapitalCalculation"];
  confirmation: Array<components["schemas"]["UnifiedConditionEvidence"]>;
  consumed_hash: string;
  content_hash: string;
  decision_session: string;
  evidence_cutoff: string;
  evidence_hash: string;
  market: components["schemas"]["MarketRegimeEvidence"];
  quantity_rules: (components["schemas"]["MarketQuantityRules"]) | (null);
  rule_id: string;
  selection: components["schemas"]["ConfirmationSelection"];
  strength: (components["schemas"]["RelativeStrengthEvidence"]) | (null);
  version?: "capital-market-evidence-v1";
};

export type CapitalMarketDecisionInput = {
  approval_binding: (components["schemas"]["ExceptionBinding"]) | (null);
  calculation: components["schemas"]["CapitalCalculation"];
  confirmation: Array<components["schemas"]["UnifiedConditionEvidenceInput"]>;
  consumed_hash: string;
  content_hash: string;
  decision_session: string;
  evidence_cutoff: string;
  evidence_hash: string;
  market: components["schemas"]["MarketRegimeEvidenceInput"];
  quantity_rules: (components["schemas"]["MarketQuantityRules"]) | (null);
  rule_id: string;
  selection: components["schemas"]["ConfirmationSelection"];
  strength: (components["schemas"]["RelativeStrengthEvidenceInput"]) | (null);
  version?: "capital-market-evidence-v1";
};

export type CapitalOnlyLimit = {
  capital_policy: (components["schemas"]["OpenCostCap"] & { mode: "OPEN_COST_CAP" }) | (components["schemas"]["MarketValueCap"] & { mode: "MARKET_VALUE_CAP" });
  mode: "CAPITAL_ONLY";
};

export type CapitalOpeningApiCommand = {
  confirmed: boolean;
  excerpt: string;
  expectedBookRevision: number;
  expectedInventoryRevision: number;
  lots: Array<components["schemas"]["CapitalOpeningLot"]>;
  observedAt: string;
  planVersionId: string;
  reason: string;
  source: string;
};

export type CapitalOpeningLot = {
  bucket: "CORE" | "TACTICAL";
  lot_id: string;
  quantity: number;
  retained_basis_fen: number;
};

export type CapitalOpeningReceipt = {
  authorityGranted?: false;
  event: components["schemas"]["CapitalBookEvent"];
  inventoryChanged?: false;
};

export type CapitalPreviewCommand = {
  occurrenceId?: (string) | (null);
  planVersionId: string;
  proposedQuantity?: (number) | (null);
  ruleId: string;
};

export type CapitalPreviewView = {
  assessment: components["schemas"]["CapitalAssessment"];
  authorityGranted?: false;
  computedAt: string;
  evidence: components["schemas"]["FrozenPretrade"];
  planVersionId: string;
  quantity: (number) | (null);
  ruleId: string;
};

export type CapitalReplayOutcome = {
  at: string;
  blockers: Array<string>;
  envelope_hash: string;
  private_event_hash?: (string) | (null);
  provenance: "RECORDED_LOCAL" | "RESEARCH_SCENARIO";
  schema_version?: "capital-replay-outcome-v1";
  source_event_id: string;
  status: "APPLIED" | "BLOCKED";
};

export type CapitalReplayProgram = {
  opening_events?: Array<components["schemas"]["FrozenCapitalOpening"]>;
  schema_version?: "capital-replay-program-v1";
};

export type CapitalResearchInput = {
  adjustment_proofs?: Array<components["schemas"]["ResearchAdjustmentProof"]>;
  calendar_extension?: Array<components["schemas"]["TradingDay"]>;
  capital_program: components["schemas"]["CapitalReplayProgram"];
  exception_authorization_events?: Array<(components["schemas"]["FrozenCapitalExceptionEvent"]) | (components["schemas"]["FrozenExceptionEvent"])>;
  inventory_known: boolean;
  operations?: Array<(components["schemas"]["ResearchFact"] & { kind: "FACT" }) | (components["schemas"]["ResearchDeactivate"] & { kind: "DEACTIVATE" }) | (components["schemas"]["ResearchReplace"] & { kind: "REPLACE" }) | (components["schemas"]["ResearchSimulation"] & { kind: "SIMULATE" }) | (components["schemas"]["ResearchReassessment"] & { kind: "REASSESS" })>;
  review: components["schemas"]["ResearchReview"];
  schema_version?: "unified-research-input-v3";
  started_at: string;
};

export type CapitalSignalReference = {
  basis_id: string;
  blockers: Array<string>;
  bucket: "TACTICAL";
  capital_execution_ref: (string) | (null);
  confirmation_kind?: "OFFICIAL_DAILY_CLOSE" | "COMPLETED_BAR_CLOSE";
  confirmed_at?: (string) | (null);
  confirmed_trade_date: string;
  evidence: Array<(components["schemas"]["DailyConditionEvidence"]) | (components["schemas"]["UnifiedConditionEvidence"])>;
  evidence_fingerprint: string;
  executable_qty: number;
  execution_date: (string) | (null);
  execution_expires_at?: (string) | (null);
  execution_window?: "NEXT_EXCHANGE_SESSION_ONLY" | "CURRENT_SESSION";
  lineage: string;
  market_linkage_ref: string;
  occurrence_mode?: ("ONCE_PER_RULE" | "AFTER_RULE_COMPLETED") | (null);
  plan_version_id: string;
  planned_qty: number;
  pretrade_execution?: (components["schemas"]["EconomicsResult"]) | (null);
  pretrade_ref?: (string) | (null);
  reset_trade_date?: (string) | (null);
  review_id: string;
  revision?: (number) | (null);
  risk_invalidated?: boolean;
  rule_id: string;
  side: "BUY" | "SELL";
  signal_id: string;
  simulated_qty: number;
  state: "CONFIRMED" | "READY" | "EXPIRED" | "INVALIDATED" | "SIMULATED";
};

export type CapturedReminder = {
  captured_at: string;
  cause_revision: (number) | (null);
  event: components["schemas"]["DailyAlertEvent"];
  inventory_revision: number;
  sequence: number;
  status: "CAPTURED" | "SUPPRESSED";
};

export type CertifiedDailyBar = {
  adjustment_as_of: string;
  available_at: string;
  bar_id: string;
  basis_id: string;
  close: string;
  high: string;
  low: string;
  official: true;
  open: string;
  price_basis?: "QFQ";
  provider: string;
  received_at: string;
  symbol: string;
  trade_date: string;
  volume_shares: number;
};

export type ChannelErrorCode = "WEBHOOK_DISABLED" | "CONSOLE_WRITE_FAILED" | "WEBHOOK_TIMEOUT" | "WEBHOOK_TRANSPORT" | "UNSAFE_REDIRECT" | "WEBHOOK_REJECTED" | "WEBHOOK_TRANSIENT" | "CHANNEL_FAILURE";

export type ChartCapabilities = {
  canPrepare: boolean;
  enhancedEnabled: boolean;
};

export type ChartGap = {
  code: string;
  time: (string) | (null);
};

export type ChartSeriesItem = {
  closeYuan: string;
  highYuan: string;
  indicators: {
    [key: string]: (string) | (null);
  };
  lowYuan: string;
  openYuan: string;
  time: string;
  volumeShares: number;
};

export type ChartSeriesView = {
  asOf: (string) | (null);
  basisId: (string) | (null);
  formulaVersion: ("daily-ta-v2" | "ta-v1") | (null);
  gaps: Array<components["schemas"]["ChartGap"]>;
  interval: "DAILY" | "FIVE_MINUTES" | "ONE_MINUTE";
  items: Array<components["schemas"]["ChartSeriesItem"]>;
  seriesHash: (string) | (null);
  symbol: string;
};

export type ClauseDisposition = "MAPPED" | "UNRESOLVED" | "UNSUPPORTED";

export type CloseHistoryResponse = {
  observedAt: string;
  rows: Array<components["schemas"]["CloseHistoryRow"]>;
};

export type CloseHistoryRow = {
  dueCount: number;
  incomplete: Array<string>;
  late: Array<string>;
  missing: Array<string>;
  symbol: string;
  unknownCalendar: Array<string>;
};

export type CloseOverviewView = {
  lastSession: (string) | (null);
  latestClose: (components["schemas"]["OfficialCloseView"]) | (null);
  nextJudgment: (components["schemas"]["CloseScheduleView"]) | (null);
  priceLevelsFen: Array<number>;
};

export type CloseScheduleView = {
  attemptAt: string;
  closeAt: string;
  retryTimes: Array<string>;
};

export type CollectionAttemptView = {
  attempt_id: string;
  base_hash: (string) | (null);
  error_code?: (string) | (null);
  finished_at?: (string) | (null);
  repair_context_json?: (string) | (null);
  repair_feedback?: Array<string>;
  retryable?: boolean;
  source_hash: string;
  source_revision: number;
  started_at: string;
  status: "RUNNING" | "CANCEL_REQUESTED" | "SUCCEEDED" | "FAILED" | "CANCELLED";
};

export type CollectionCandidateView = {
  candidateHash: string;
  confirmationSummary?: (components["schemas"]["PreparationConfirmationSummary"]) | (null);
  draft?: ((components["schemas"]["P3PlanDraft"] & { schema_version: 9 }) | (components["schemas"]["P2PlanDraft"] & { schema_version: 8 }) | (components["schemas"]["MarketExceptionPlanDraft"] & { schema_version: 7 }) | (components["schemas"]["MarketLinkedPlanDraft"] & { schema_version: 6 }) | (components["schemas"]["UnifiedPlanDraft"] & { schema_version: 5 })) | (null);
  evidenceHash: string;
  issues: Array<string>;
  kind: "INITIAL" | "UPDATE" | "MATERIALIZED" | "CORRECTED" | "UNAVAILABLE";
  mapping?: (components["schemas"]["DailyMapping"]) | (null);
  openingAccount?: (components["schemas"]["OpeningAccountFacts"]) | (null);
  review?: (components["schemas"]["PlanCandidateReview"]) | (null);
  update?: (components["schemas"]["PlanUpdateExtractionOutput"]) | (null);
  validation: "VALID" | "INVALID" | "UNRESOLVED";
};

export type CollectionChainReviewDeclaration = {
  account?: (components["schemas"]["LoopAccountInput"]) | (null);
  confirmed: true;
  evidence: string;
  expected_revision: number;
  items: Array<components["schemas"]["CollectionItemReviewDeclaration"]>;
};

export type CollectionCorrectionDeclaration = {
  binding: components["schemas"]["CollectionItemReviewDeclaration"];
  confirmed: true;
  draft?: ((components["schemas"]["P3PlanDraftInput"] & { schema_version: 9 }) | (components["schemas"]["P2PlanDraftInput"] & { schema_version: 8 }) | (components["schemas"]["MarketExceptionPlanDraftInput"] & { schema_version: 7 }) | (components["schemas"]["MarketLinkedPlanDraftInput"] & { schema_version: 6 }) | (components["schemas"]["UnifiedPlanDraftInput"] & { schema_version: 5 })) | (null);
  evidence: string;
  expected_revision: number;
  mapping?: (components["schemas"]["DailyMapping"]) | (null);
  update?: (components["schemas"]["PlanUpdateExtractionOutputInput"]) | (null);
};

export type CollectionExtractionCommand = {
  expectedBaseHash?: (string) | (null);
  expectedRevision: number;
  expectedSourceRevision?: (number) | (null);
  schemaVersion: "backtest-preparation-v2";
  sourceId?: (string) | (null);
};

export type CollectionItemCorrectionInput = {
  kind: "ITEM_CORRECTION";
  review: components["schemas"]["CollectionCorrectionDeclaration"];
  schemaVersion: "backtest-preparation-v2";
};

export type CollectionItemReviewDeclaration = {
  base_hash: (string) | (null);
  candidate_hash: string;
  candidate_revision: number;
  evidence_hash: string;
  source_id: string;
  source_revision: number;
};

export type CollectionItemSummary = {
  attemptCount: number;
  baseHash: (string) | (null);
  candidateHash: (string) | (null);
  candidateRevision: number;
  effectiveTradeDate: (string) | (null);
  evidenceHash: (string) | (null);
  sourceId: string;
  sourceRevision: number;
  status: "WAITING" | "DRAFT" | "EXTRACTING" | "CANCEL_REQUESTED" | "CANDIDATE" | "FAILED" | "CANCELLED";
  validation: ("VALID" | "INVALID" | "UNRESOLVED") | (null);
};

export type CollectionItemView = {
  attemptCount: number;
  attempts: Array<components["schemas"]["CollectionAttemptView"]>;
  baseHash: (string) | (null);
  candidate: (components["schemas"]["CollectionCandidateView"]) | (null);
  candidateHash: (string) | (null);
  candidateRevision: number;
  effectiveTradeDate: (string) | (null);
  evidenceHash: (string) | (null);
  source: components["schemas"]["PreparationSource"];
  sourceId: string;
  sourceRevision: number;
  status: "WAITING" | "DRAFT" | "EXTRACTING" | "CANCEL_REQUESTED" | "CANDIDATE" | "FAILED" | "CANCELLED";
  validation: ("VALID" | "INVALID" | "UNRESOLVED") | (null);
};

export type CollectionItemsPage = {
  items: Array<components["schemas"]["CollectionItemView"]>;
  limit: number;
  nextOffset: (number) | (null);
  offset: number;
  preparationId: string;
  revision: number;
  total: number;
};

export type CollectionPreparationCreateInput = {
  preparation_id: string;
  schema_version: "backtest-preparation-v2";
  sources: Array<components["schemas"]["PreparationSource"]>;
};

export type CollectionPreparationFrozenView = {
  account: components["schemas"]["LoopAccountInput"];
  accountOrigin: "SOURCE" | "HUMAN_REVIEW";
  manifestHash: string;
  preparationId: string;
  reviewedAt: string;
  revision: number;
  schemaVersion?: "prepared-loop-plan-v2";
  versions: Array<components["schemas"]["CollectionVersionView"]>;
};

export type CollectionPreparationView = {
  baseAccount?: (components["schemas"]["LoopAccountInput"]) | (null);
  currentSourceId: (string) | (null);
  editableSourceId?: (string) | (null);
  frozen: (components["schemas"]["CollectionPreparationFrozenView"]) | (null);
  generation: (string) | (null);
  itemCount: number;
  items: Array<components["schemas"]["CollectionItemSummary"]>;
  preparationId: string;
  reviewRevision: number;
  revision: number;
  schemaVersion?: "backtest-preparation-v2";
  status: "DRAFT" | "EXTRACTING" | "CANCEL_REQUESTED" | "CANDIDATE" | "REVIEWED" | "FAILED" | "CANCELLED";
  workPhase: ("READY" | "CALLING" | "UNKNOWN" | "ENDED") | (null);
  workflow?: "LEGACY" | "SINGLE" | "COMPOSITION";
};

export type CollectionRecoveryCommand = {
  confirmedEnded: true;
  expectedRevision: number;
  generation: string;
  schemaVersion: "backtest-preparation-v2";
};

export type CollectionReviewInput = {
  kind: "CHAIN_REVIEW";
  review: components["schemas"]["CollectionChainReviewDeclaration"];
  schemaVersion: "backtest-preparation-v2";
};

export type CollectionRevisionCommand = {
  expectedRevision: number;
  schemaVersion: "backtest-preparation-v2";
};

export type CollectionSourceCommand = {
  expectedRevision: number;
  schemaVersion: "backtest-preparation-v2";
  source?: (components["schemas"]["PreparationSource"]) | (null);
  sourceOrder?: (Array<string>) | (null);
};

export type CollectionVersionView = {
  accountContext: (components["schemas"]["LoopAccountContext"]) | (null);
  availableAt: string;
  candidateRevision: number;
  effectiveTradeDate: string;
  evidenceHash: string;
  planHash: string;
  sourceId: string;
  sourceRevision: number;
  versionId: string;
};

export type CombinedCapitalLimit = {
  capital_policy: (components["schemas"]["OpenCostCap"] & { mode: "OPEN_COST_CAP" }) | (components["schemas"]["MarketValueCap"] & { mode: "MARKET_VALUE_CAP" });
  max_qty: number;
  mode: "QUANTITY_AND_CAPITAL";
};

export type CompanyIn = {
  asOf?: (string) | (null);
  board: string;
  exchange?: ("SSE" | "SZSE") | (null);
  name: string;
  source: string;
};

export type CompletedMinuteConfirmation = {
  kind: "COMPLETED_BAR_CLOSE";
  timeframe_minutes: 5;
};

export type ConditionOutcome = "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";

export type ConditionPlanEntryView = {
  activationRevision: number;
  availability: "CURRENT" | "CACHED";
  closeOverview?: (components["schemas"]["CloseOverviewView"]) | (null);
  currentActionable: boolean;
  name: string;
  observedAt: string;
  planFamily: "CONDITION_PLAN";
  planHash: string;
  planRuntime: components["schemas"]["DailyEvaluationApiView"];
  planVersionId: string;
  scope: components["schemas"]["PlanScopeView"];
  symbol: string;
};

export type ConditionReadiness = {
  conditionPath: string;
  evidenceRefs?: Array<string>;
  reason?: ("SOURCE_REVIEW_REQUIRED" | "SAFETY_BLOCKED" | "CONFIGURATION_BLOCKED" | "MISSING_DATA" | "STALE_DATA" | "UNDEFINED_RULE" | "HUMAN_EVIDENCE_REQUIRED" | "EXPECTED_CONFIRMATION" | "SERVICE_PENDING" | "AWAITING_FIRST_EVALUATION" | "AUTHORITY_UNAVAILABLE" | "CONTEXT_CHANGED" | "TARGET_MISMATCH" | "EVIDENCE_EXPIRED" | "DELIVERY_UNVERIFIED" | "UPGRADE_REQUIRED" | "DEPENDENCY_UNVERIFIED" | "BUY_SUSPENSION_LATCHED" | "STRATEGY_START_NOT_REACHED") | (null);
  state: "CONDITION_TRUE" | "CONDITION_FALSE" | "MISSING_INPUT" | "BLOCKED" | "UNKNOWN";
};

export type ConfiguredAIProviderRuntimeView = {
  baseUrl: string;
  configured: boolean;
  displayName: string;
  enabled: boolean;
  maxInputChars: number;
  maxOutputTokens: number;
  model: string;
  providerId: string;
  revision?: 0;
};

export type ConfiguredAIRuntimeView = {
  alternativeProviders?: (Array<components["schemas"]["ConfiguredAIProviderRuntimeView"]>) | (null);
  baseUrl: string;
  configured: boolean;
  displayName: string;
  enabled: boolean;
  maxInputChars: number;
  maxOutputTokens: number;
  model: string;
  providerId: string;
  revision?: 0;
};

export type ConfirmationSelection = {
  blocker: (string) | (null);
  group: ("S0" | "S1" | "S2") | (null);
  needs_strength: boolean;
};

export type CoordinatorStatusView = {
  progressDueAt: (string) | (null);
  state: "STARTING" | "SCHEDULED" | "WORKING" | "STALLED" | "STOPPED";
};

export type DailyAlertCenterView = {
  acknowledgedAt?: (string) | (null);
  activationRevision: number;
  alertKind?: ("RISK_ALERT" | "EXCEPTION_REVIEW") | (null);
  capitalMode?: ("OPEN_COST_CAP" | "MARKET_VALUE_CAP") | (null);
  causeId: string;
  confirmedTradeDate: (string) | (null);
  createdAt: string;
  currentActionable: boolean;
  dedupKey: string;
  evaluatedAt: string;
  eventId: string;
  evidence: Array<{
      [key: string]: unknown;
    }>;
  executionDate: (string) | (null);
  messageText: string;
  name: string;
  nextStep: "CONFIRM_SIMULATED_TRADE" | "REVIEW_RISK_EXIT" | "REVIEW_ALERT";
  payloadSchemaVersion?: "daily-simulation-alert-v1";
  planHash: string;
  planId: string;
  planVersion: number;
  planVersionId: string;
  pretradeMode?: ("NONE" | "PREVIEW_ONLY" | "REQUIRED") | (null);
  quantity: (number) | (null);
  reviewId: string;
  revision: number;
  riskScope: ({
    [key: string]: unknown;
  }) | (null);
  ruleId?: (string) | (null);
  sequence: number;
  severity: "ACTION" | "RISK" | "INFO";
  signalType: "BUY" | "SELL" | "RISK_EXIT" | "REMINDER";
  simulatedQty: number;
  symbol: string;
  tradingDate: string;
};

export type DailyAlertEvent = {
  acknowledged_at?: (string) | (null);
  activation_revision: number;
  alert_kind?: ("RISK_ALERT" | "EXCEPTION_REVIEW") | (null);
  capital_mode?: ("OPEN_COST_CAP" | "MARKET_VALUE_CAP") | (null);
  cause_id: string;
  confirmed_trade_date: (string) | (null);
  created_at: string;
  dedup_key: string;
  evaluated_at: string;
  event_id: string;
  evidence: Array<{
      [key: string]: unknown;
    }>;
  execution_date: (string) | (null);
  message_text: string;
  name: string;
  next_step: "CONFIRM_SIMULATED_TRADE" | "REVIEW_RISK_EXIT" | "REVIEW_ALERT";
  payload_schema_version?: "daily-simulation-alert-v1";
  plan_hash: string;
  plan_id: string;
  plan_version: number;
  plan_version_id: string;
  pretrade_mode?: ("NONE" | "PREVIEW_ONLY" | "REQUIRED") | (null);
  quantity: (number) | (null);
  review_id: string;
  risk_scope: ({
    [key: string]: unknown;
  }) | (null);
  rule_id?: (string) | (null);
  sequence: number;
  severity: "ACTION" | "RISK" | "INFO";
  signal_type: "BUY" | "SELL" | "RISK_EXIT" | "REMINDER";
  simulated_qty: number;
  symbol: string;
  trading_date: string;
};

export type DailyAll = {
  conditions: Array<(components["schemas"]["DailyPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["DailyAll"] & { type: "ALL" }) | (components["schemas"]["DailyAny"] & { type: "ANY" })>;
  type: "ALL";
};

export type DailyAny = {
  conditions: Array<(components["schemas"]["DailyPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["DailyAll"] & { type: "ALL" }) | (components["schemas"]["DailyAny"] & { type: "ANY" })>;
  type: "ANY";
};

export type DailyBreakoutRetestRoute = {
  breakout_close_fen: number;
  breakout_volume_window: number;
  confirmation_close_floor_fen: number;
  max_retest_volume_ratio: string;
  min_breakout_volume_ratio: string;
  retest_close_floor_fen: number;
  retest_low_max_fen: number;
  retest_sessions: number;
  start_date: string;
  type: "DAILY_BREAKOUT_RETEST_ROUTE";
};

export type DailyBreakoutRetestRouteInput = {
  breakout_close_fen: number;
  breakout_volume_window: number;
  confirmation_close_floor_fen: number;
  max_retest_volume_ratio: (number) | (string);
  min_breakout_volume_ratio: (number) | (string);
  retest_close_floor_fen: number;
  retest_low_max_fen: number;
  retest_sessions: number;
  start_date: string;
  type: "DAILY_BREAKOUT_RETEST_ROUTE";
};

export type DailyBuyLifecycle = {
  after_risk_exit: "LOCK_PLAN_VERSION";
  entry_paths: "RESTORE_OTHER_ON_EXPIRY";
  entry_rule_id: string;
};

export type DailyBuySuspensionState = {
  birth_activation_revision: number;
  blocker?: ("HISTORY_PENDING" | "START_NOT_REACHED" | "MINUTE_GAP" | "CALENDAR_UNVERIFIED" | "PRICE_BASIS_UNVERIFIED" | "SOURCE_UNVERIFIED" | "PROOF_INVALIDATED" | "GENERATION_CHANGED" | "BATCH_BUDGET_EXHAUSTED") | (null);
  content_hash: string;
  coverage?: (components["schemas"]["BuySuspensionCoverage"]) | (null);
  definition: components["schemas"]["BuySuspensionDefinition"];
  evaluated_at: string;
  owner_plan_version_id: string;
  review_id: string;
  source_hash: string;
  symbol: string;
  target: string;
  trigger?: (components["schemas"]["BuySuspensionTrigger"]) | (null);
  version?: "buy-suspension-state-v1";
};

export type DailyCandleRatio = {
  comparator: "LT" | "LTE" | "EQ" | "GTE" | "GT";
  component: "LOWER_WICK" | "UPPER_WICK" | "BODY";
  offset: number;
  ratio: string;
  type: "DAILY_CANDLE_RATIO";
};

export type DailyCandleRatioInput = {
  comparator: "LT" | "LTE" | "EQ" | "GTE" | "GT";
  component: "LOWER_WICK" | "UPPER_WICK" | "BODY";
  offset: number;
  ratio: (number) | (string);
  type: "DAILY_CANDLE_RATIO";
};

export type DailyClause = {
  clause_id: string;
  disposition: "POLICY" | "INVENTORY_ASSERTION" | "BACKGROUND" | "CONTEXT" | "UNRESOLVED" | "UNSUPPORTED";
  end: number;
  excerpt: string;
  exclusions?: Array<components["schemas"]["DailySourceExclusion"]>;
  paths: Array<string>;
  reason: string;
  remainders?: Array<components["schemas"]["DailyTechnicalRemainder"]>;
  semantic_role?: ("DIRECTIVE" | "HISTORICAL" | "ACCOUNT" | "COMMENTARY" | "AMBIGUOUS") | (null);
  start: number;
};

export type DailyCloseSequence = {
  comparator: ("LT" | "LTE" | "EQ" | "GTE" | "GT") | (null);
  mode: "PAIRWISE_NONDECREASING" | "COMPARE_REFERENCE";
  offset: number;
  reference: ((components["schemas"]["FixedDailyReference"] & { mode: "FIXED" }) | (components["schemas"]["DynamicDailyReference"] & { mode: "DYNAMIC" })) | (null);
  sessions: number;
  type: "DAILY_CLOSE_SEQUENCE";
};

export type DailyCloseSequenceInput = {
  comparator: ("LT" | "LTE" | "EQ" | "GTE" | "GT") | (null);
  mode: "PAIRWISE_NONDECREASING" | "COMPARE_REFERENCE";
  offset: number;
  reference: ((components["schemas"]["FixedDailyReferenceInput"] & { mode: "FIXED" }) | (components["schemas"]["DynamicDailyReference"] & { mode: "DYNAMIC" })) | (null);
  sessions: number;
  type: "DAILY_CLOSE_SEQUENCE";
};

export type DailyConditionEvidence = {
  bar_ids?: Array<string>;
  basis_id?: (string) | (null);
  children?: Array<components["schemas"]["DailyConditionEvidence"]>;
  condition: (components["schemas"]["DailyPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["DailyAll"] & { type: "ALL" }) | (components["schemas"]["DailyAny"] & { type: "ANY" });
  fact_ids?: Array<string>;
  operands?: Array<string>;
  outcome: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  reason?: (string) | (null);
  session_dates?: Array<string>;
};

export type DailyConfirmationIndexGate = {
  index_code: components["schemas"]["MarketIndexCode"];
  max_lag_bps?: (number) | (null);
  mode: "EXCLUDE_WEAK_BROKEN";
};

export type DailyDayActivation = {
  mode: "TRADING_DAY";
  trading_day: string;
};

export type DailyDraftZone = {
  high_fen: (number) | (null);
  include_high: (boolean) | (null);
  include_low: (boolean) | (null);
  low_fen: (number) | (null);
};

export type DailyEditorSchemaView = {
  buySuspensionCandidateSchema?: ({
    [key: string]: unknown;
  }) | (null);
  candidateSchema: {
    [key: string]: unknown;
  };
  capitalCandidateSchema: {
    [key: string]: unknown;
  };
  exceptionCandidateSchema: {
    [key: string]: unknown;
  };
  exceptionPolicyDefinitions: {
    [key: string]: string;
  };
  linkedCandidateSchema: {
    [key: string]: unknown;
  };
  linkedPolicyDefinitions: {
    [key: string]: string;
  };
  operationSchemas: {
    [key: string]: unknown;
  };
  pretradeCandidateSchema: {
    [key: string]: unknown;
  };
  schemaVersion?: 5;
  supportedSchemaVersions?: Array<number>;
};

export type DailyEvaluationApiView = {
  activationRevision: number;
  alerts?: Array<components["schemas"]["DailyRuleReminderState"]>;
  buySuspensionBlocker?: ("BUY_SUSPENSION_UNVERIFIED" | "BUY_SUSPENSION_LATCHED") | (null);
  buySuspensionOwnerPlanVersionId?: (string) | (null);
  buySuspensionRevision?: (number) | (null);
  buySuspensionSkippedRules?: (Array<string>) | (null);
  buySuspensionTarget?: (string) | (null);
  contentHash: string;
  dailyEvidence: (components["schemas"]["DailySeries"]) | (null);
  dataBlockers: Array<string>;
  evaluatedAt: string;
  exceptionCandidates?: (Array<components["schemas"]["ExceptionCandidateResource"]>) | (null);
  factRevisions: Array<components["schemas"]["DailyFactRevision"]>;
  fiveMinuteBars?: Array<components["schemas"]["FiveMinuteBar"]>;
  inventory: components["schemas"]["DailyInventoryApiView"];
  linkedIndexSource?: (components["schemas"]["MarketIndexSnapshot"]) | (null);
  marketLinkage?: (Array<(components["schemas"]["CapitalMarketDecision"]) | (components["schemas"]["MarketExceptionDecision"]) | (components["schemas"]["MarketLinkageDecision"])>) | (null);
  minutePrefix?: Array<components["schemas"]["MinuteBar"]>;
  minuteTarget?: (string) | (null);
  nextAction: "REVIEW_RISK_EXIT" | "CONFIRM_SIMULATED_TRADE" | "WAIT_FOR_VERIFIED_INPUT_OR_NEXT_SESSION";
  officialTradeDate: (string) | (null);
  planHash: string;
  planVersionId: string;
  pretrade?: (Array<components["schemas"]["FrozenPretrade"]>) | (null);
  quote: (components["schemas"]["DailyExecutionQuote"]) | (null);
  reviewId: string;
  riskAction: components["schemas"]["DailyRiskActionApiView"];
  riskInputKnown?: (boolean) | (null);
  risks: Array<components["schemas"]["DailyRiskApiView"]>;
  runtimeGeneration?: (string) | (null);
  signals: Array<components["schemas"]["DailySignalApiView"]>;
  symbol: string;
};

export type DailyExecutionQuote = {
  available_at: string;
  evaluated_at: string;
  liquidity_available: boolean;
  price_fen: number;
  quote_at: string;
  special_state_verified: boolean;
  symbol: string;
  tradable: boolean;
};

export type DailyFactCommand = {
  conditionSelection?: components["schemas"]["DailyFactConditionSelection"];
  contentHash: string;
  evidence: string;
  expectedRevision: number;
  factId: string;
  kind: "PRICE_STRUCTURE" | "VOLUME_OR_CANDLE" | "TECHNICAL" | "TRADE_VIABILITY" | "SIGNAL_INVALIDATION" | "INDEPENDENT_EVENT" | "SEVERE_STRUCTURE" | "SEVERE_DETERIORATION" | "TRADABILITY" | "FULL_SESSION_SUSPENSION";
  officialEvidence?: (components["schemas"]["DailyOfficialEvidence"]) | (null);
  planVersionId: string;
  satisfied?: boolean;
  signalId?: (string) | (null);
  tradeDate: string;
};

export type DailyFactConditionSelection = {
  conditionPath: string;
  ownerId: string;
  ownerKind: "ORDINARY_RULE" | "ALERT_RULE" | "RISK_BRANCH";
};

export type DailyFactRevision = {
  id: string;
  revision: number;
};

export type DailyFieldBinding = {
  clause_ids: Array<string>;
  origin: "SOURCE" | "SOURCE_INTERPRETATION" | "SOURCE_SEMANTIC" | "HUMAN_SUPPLEMENT" | "PRODUCT_CONTRACT" | "AI_PROPOSED";
  path: string;
  supplement_id: (string) | (null);
  unit: "JSON" | "FEN_FROM_YUAN" | "SHARES" | "RATIO" | "TEXT" | "STRUCTURE";
  value: components["schemas"]["JsonValue"];
};

export type DailyIndependentEvent = {
  evidence_requirement: string;
  mode: "REVIEWED_INDEPENDENT_EVENT";
};

export type DailyIndicatorCompare = {
  comparator: "LT" | "LTE" | "EQ" | "GTE" | "GT";
  formula_version: "daily-ta-v2";
  indicator: "MA20" | "MA60" | "MACD_DIF" | "MACD_DEA" | "MACD_HIST" | "RSI14" | "ATR14" | "BOLL_LOWER" | "BOLL_MIDDLE" | "BOLL_UPPER" | "BOLL_BANDWIDTH";
  offset: number;
  parameters: {
    [key: string]: number;
  };
  reference: (components["schemas"]["FixedDailyReference"] & { mode: "FIXED" }) | (components["schemas"]["DynamicDailyReference"] & { mode: "DYNAMIC" });
  type: "DAILY_INDICATOR_COMPARE";
};

export type DailyIndicatorCompareInput = {
  comparator: "LT" | "LTE" | "EQ" | "GTE" | "GT";
  formula_version: "daily-ta-v2";
  indicator: "MA20" | "MA60" | "MACD_DIF" | "MACD_DEA" | "MACD_HIST" | "RSI14" | "ATR14" | "BOLL_LOWER" | "BOLL_MIDDLE" | "BOLL_UPPER" | "BOLL_BANDWIDTH";
  offset: number;
  parameters: {
    [key: string]: number;
  };
  reference: (components["schemas"]["FixedDailyReferenceInput"] & { mode: "FIXED" }) | (components["schemas"]["DynamicDailyReference"] & { mode: "DYNAMIC" });
  type: "DAILY_INDICATOR_COMPARE";
};

export type DailyInventoryApiView = {
  coreQty: (number) | (null);
  known: boolean;
  revision: number;
  sellableCore: (number) | (null);
  sellableTactical: (number) | (null);
  symbol: string;
  tacticalQty: (number) | (null);
  totalQty: (number) | (null);
};

export type DailyInventoryResource = {
  evaluatedAt: string;
  reason?: (string) | (null);
  snapshot: (components["schemas"]["DailyInventoryApiView"]) | (null);
  status: "CURRENT" | "UNSUPPORTED";
  symbol: string;
};

export type DailyInventoryView = {
  core_qty: (number) | (null);
  known: boolean;
  revision: number;
  sellable_core: (number) | (null);
  sellable_tactical: (number) | (null);
  symbol: string;
  tactical_qty: (number) | (null);
  total_qty: (number) | (null);
};

export type DailyManualActivation = {
  mode: "MANUAL";
};

export type DailyMapping = {
  bindings: Array<components["schemas"]["DailyFieldBinding"]>;
  candidate_content_hash: string;
  clauses: Array<components["schemas"]["DailyClause"]>;
  mapping_version: "daily-mapping-v1";
  supplements: Array<components["schemas"]["DailySupplement"]>;
};

export type DailyMetadata = {
  reference_price_fen?: (number) | (null);
  report_at?: (string) | (null);
};

export type DailyMutationReceipt = {
  id: string;
  recordedAt: string;
  revision: number;
};

export type DailyObsoleteRiskApiView = {
  confirmedTradeDate: (string) | (null);
  kind: "ORDINARY_TECHNICAL" | "SEVERE_TECHNICAL";
  riskId: (string) | (null);
  scopeEvidence: string;
  status: "CLEAR" | "PENDING" | "OBSERVATION" | "CONFIRMED" | "FULFILLED";
};

export type DailyOfficialEvidence = {
  applicableAssertion: string;
  documentTitle: string;
  documentUrl: string;
  issuer: string;
  publishedAt: string;
  verifiedAt: string;
};

export type DailyOfficialProof = {
  applicable_assertion: string;
  document_title: string;
  document_url: string;
  issuer: string;
  published_at: string;
  verified_at: string;
};

export type DailyPositionCommand = {
  coreQty: number;
  expectedRevision: number;
  symbol: string;
  tacticalQty: number;
};

export type DailyPriceCompare = {
  comparator: "LT" | "LTE" | "EQ" | "GTE" | "GT";
  field: "open" | "high" | "low" | "close";
  offset: number;
  reference: (components["schemas"]["FixedDailyReference"] & { mode: "FIXED" }) | (components["schemas"]["DynamicDailyReference"] & { mode: "DYNAMIC" });
  type: "DAILY_PRICE_COMPARE";
};

export type DailyPriceInRange = {
  field: "open" | "high" | "low" | "close";
  offset: number;
  range: components["schemas"]["DailyZone"];
  type: "DAILY_PRICE_IN_RANGE";
};

export type DailyPriorClose = {
  comparator: "GT" | "GTE";
  price_fen: number;
  since_date: string;
  type: "DAILY_PRIOR_CLOSE";
};

export type DailyPullbackRoute = {
  close_floor_fen: number;
  entry_low_max_fen: number;
  max_volume_ratio: string;
  min_lower_wick_ratio: string;
  start_date: string;
  type: "DAILY_PULLBACK_ROUTE";
  volume_reference_date: string;
};

export type DailyPullbackRouteInput = {
  close_floor_fen: number;
  entry_low_max_fen: number;
  max_volume_ratio: (number) | (string);
  min_lower_wick_ratio: (number) | (string);
  start_date: string;
  type: "DAILY_PULLBACK_ROUTE";
  volume_reference_date: string;
};

export type DailyRangeActivation = {
  end_date: string;
  mode: "DATE_RANGE";
  start_date: string;
};

export type DailyReviewIssue = {
  code: string;
  issue_id: string;
  path: string;
  reason: string;
};

export type DailyReviewPreview = {
  buySuspensionReplacementIntent?: (components["schemas"]["BuySuspensionReplacementIntent"]) | (null);
  candidateJson: string;
  review: components["schemas"]["DailyReviewSnapshot"];
  supplementRevision: number;
};

export type DailyReviewPreviewCommand = {
  candidateJson: string;
  mapping?: (components["schemas"]["DailyMapping"]) | (null);
  scopeSelections?: Array<components["schemas"]["DailySourceExclusion"]>;
  sourceText: string;
};

export type DailyReviewSnapshot = {
  content_hash: string;
  evidence_hash: string;
  issues: Array<components["schemas"]["DailyReviewIssue"]>;
  mapping: components["schemas"]["DailyMapping"];
  source_hash: string;
};

export type DailyRiskAction = {
  blockers: Array<string>;
  branch?: ("ORDINARY_TECHNICAL" | "SEVERE_TECHNICAL") | (null);
  cause_id?: (string) | (null);
  cause_revision?: (number) | (null);
  core_qty: (number) | (null);
  lot_allocations?: Array<components["schemas"]["RiskLotAllocation"]>;
  status: "WAITING" | "NONE" | "RISK_EXIT";
  tactical_qty: (number) | (null);
  target_core_qty?: (number) | (null);
  target_tactical_qty?: (number) | (null);
  unavailable_core_qty: (number) | (null);
  unavailable_tactical_qty: (number) | (null);
};

export type DailyRiskActionApiView = {
  blockers: Array<string>;
  branch?: ("ORDINARY_TECHNICAL" | "SEVERE_TECHNICAL") | (null);
  causeId?: (string) | (null);
  causeRevision?: (number) | (null);
  coreQty: (number) | (null);
  lotAllocations?: Array<components["schemas"]["RiskLotAllocation"]>;
  status: "WAITING" | "NONE" | "RISK_EXIT";
  tacticalQty: (number) | (null);
  targetCoreQty?: (number) | (null);
  targetTacticalQty?: (number) | (null);
  unavailableCoreQty: (number) | (null);
  unavailableTacticalQty: (number) | (null);
};

export type DailyRiskApiView = {
  basisId?: (string) | (null);
  blockers: Array<string>;
  breachTradeDate?: (string) | (null);
  causeCutoverAt?: (string) | (null);
  causeCutoverDate?: (string) | (null);
  confirmedTradeDate?: (string) | (null);
  consumedEvidenceIds?: Array<string>;
  earliestExecutionDate: (string) | (null);
  evidenceIds: Array<string>;
  executionWindow?: ("NEXT_EXCHANGE_SESSION_ONLY") | (null);
  fulfilledAt?: (string) | (null);
  holdingScope?: (components["schemas"]["RiskHoldingScope"]) | (null);
  involvesCore: boolean;
  kind: "ORDINARY_TECHNICAL" | "SEVERE_TECHNICAL";
  priority: number;
  reassessmentId?: (string) | (null);
  revision?: (number) | (null);
  riskComparison?: ("LT" | "LTE") | (null);
  riskId?: (string) | (null);
  riskLineFen?: (number) | (null);
  ruleId?: (string) | (null);
  scopeEvidence: string;
  secondCloseDate?: (string) | (null);
  status: "CLEAR" | "PENDING" | "OBSERVATION" | "CONFIRMED" | "FULFILLED";
  suspensionConfirmationPolicy?: ("RESUME_FIRST_CLOSE" | "RESTART_ADJACENT_PAIR") | (null);
  targetCoreQty: number;
  targetTacticalQty: number;
  technicalEvidence?: Array<components["schemas"]["UnifiedConditionEvidence"]>;
  verifiedAt?: (string) | (null);
};

export type DailyRiskBirth = {
  close_date: string;
  entry_route_index?: (number) | (null);
  kind: "ORDINARY_TECHNICAL" | "SEVERE_TECHNICAL";
  risk_identity: string;
  status_after: "PENDING" | "CONFIRMED";
  status_before: "CLEAR";
};

export type DailyRiskEvaluation = {
  activation_revision: number;
  content_hash: string;
  evaluated_at: string;
  evidence: (components["schemas"]["UnifiedConditionEvidence"]) | (null);
  kind: "ORDINARY_TECHNICAL" | "SEVERE_TECHNICAL";
  ordinary_close: (components["schemas"]["OrdinaryRiskCloseObservation"]) | (null);
  plan_version_id: string;
  review_id: string;
  risk_identity: string;
  target: ((components["schemas"]["IntradayEvaluationTarget"] & { kind: "INTRADAY" }) | (components["schemas"]["OfficialCloseEvaluationTarget"] & { kind: "OFFICIAL_CLOSE" })) | (null);
};

export type DailyRiskReassessmentCommand = {
  contentHash: string;
  expectedRevision: number;
  involvesCore: boolean;
  planVersionId: string;
  removalEvidence: string;
  riskId: string;
  scopeEvidence: string;
  symbol: string;
  targetCoreQty: number;
  targetTacticalQty: number;
};

export type DailyRiskState = {
  basis_id?: (string) | (null);
  blockers: Array<string>;
  breach_trade_date?: (string) | (null);
  cause_cutover_at?: (string) | (null);
  cause_cutover_date?: (string) | (null);
  confirmed_trade_date?: (string) | (null);
  consumed_evidence_ids?: Array<string>;
  earliest_execution_date: (string) | (null);
  evidence_ids: Array<string>;
  execution_window?: ("NEXT_EXCHANGE_SESSION_ONLY") | (null);
  fulfilled_at?: (string) | (null);
  holding_scope?: (components["schemas"]["RiskHoldingScope"]) | (null);
  involves_core: boolean;
  kind: "ORDINARY_TECHNICAL" | "SEVERE_TECHNICAL";
  priority: number;
  reassessment_id?: (string) | (null);
  revision?: (number) | (null);
  risk_comparison?: ("LT" | "LTE") | (null);
  risk_id?: (string) | (null);
  risk_line_fen?: (number) | (null);
  rule_id?: (string) | (null);
  scope_evidence: string;
  second_close_date?: (string) | (null);
  status: "CLEAR" | "PENDING" | "OBSERVATION" | "CONFIRMED" | "FULFILLED";
  suspension_confirmation_policy?: ("RESUME_FIRST_CLOSE" | "RESTART_ADJACENT_PAIR") | (null);
  target_core_qty: number;
  target_tactical_qty: number;
  technical_evidence?: Array<components["schemas"]["UnifiedConditionEvidence"]>;
  verified_at?: (string) | (null);
};

export type DailyRuleReminderState = {
  alert_kind: "RISK_ALERT";
  cause_id: (string) | (null);
  confirmation_kind: "OFFICIAL_DAILY_CLOSE" | "COMPLETED_BAR_CLOSE";
  confirmed_at: (string) | (null);
  confirmed_trade_date: (string) | (null);
  evidence: Array<{
      [key: string]: unknown;
    }>;
  outcome: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  rule_id: string;
};

export type DailySeries = {
  adjustment_as_of: string;
  bars: Array<components["schemas"]["CertifiedDailyBar"]>;
  basis_id: string;
  cutoff: string;
  provider: string;
  quote_comparable: true;
  session_dates: Array<string>;
  suspended_dates: Array<string>;
  symbol: string;
};

export type DailySignalApiView = {
  basisId: string;
  blockers: Array<string>;
  bucket: "TACTICAL";
  capitalExecution?: (components["schemas"]["CapitalAssessment"]) | (null);
  confirmationKind?: "OFFICIAL_DAILY_CLOSE" | "COMPLETED_BAR_CLOSE";
  confirmedAt?: (string) | (null);
  confirmedTradeDate: string;
  evidence: Array<(components["schemas"]["DailyConditionEvidence"]) | (components["schemas"]["UnifiedConditionEvidence"])>;
  evidenceFingerprint: string;
  executableQty: number;
  executionDate: (string) | (null);
  executionExpiresAt?: (string) | (null);
  executionWindow?: "NEXT_EXCHANGE_SESSION_ONLY" | "CURRENT_SESSION";
  lineage: string;
  marketLinkage?: (components["schemas"]["CapitalMarketDecision"]) | (components["schemas"]["MarketExceptionDecision"]) | (components["schemas"]["MarketLinkageDecision"]) | (null);
  occurrenceMode?: ("ONCE_PER_RULE" | "AFTER_RULE_COMPLETED") | (null);
  planVersionId: string;
  plannedQty: number;
  pretrade?: (components["schemas"]["FrozenPretrade"]) | (null);
  pretradeExecution?: (components["schemas"]["EconomicsResult"]) | (null);
  resetTradeDate?: (string) | (null);
  reviewId: string;
  revision?: (number) | (null);
  riskInvalidated?: boolean;
  ruleId: string;
  side: "BUY" | "SELL";
  signalId: string;
  simulatedQty: number;
  state: "CONFIRMED" | "READY" | "EXPIRED" | "INVALIDATED" | "SIMULATED";
};

export type DailySignalState = {
  basis_id: string;
  blockers: Array<string>;
  bucket: "TACTICAL";
  capital_execution?: (components["schemas"]["CapitalAssessment"]) | (null);
  confirmation_kind?: "OFFICIAL_DAILY_CLOSE" | "COMPLETED_BAR_CLOSE";
  confirmed_at?: (string) | (null);
  confirmed_trade_date: string;
  evidence: Array<(components["schemas"]["DailyConditionEvidence"]) | (components["schemas"]["UnifiedConditionEvidence"])>;
  evidence_fingerprint: string;
  executable_qty: number;
  execution_date: (string) | (null);
  execution_expires_at?: (string) | (null);
  execution_window?: "NEXT_EXCHANGE_SESSION_ONLY" | "CURRENT_SESSION";
  lineage: string;
  market_linkage?: (components["schemas"]["CapitalMarketDecision"]) | (components["schemas"]["MarketExceptionDecision"]) | (components["schemas"]["MarketLinkageDecision"]) | (null);
  occurrence_mode?: ("ONCE_PER_RULE" | "AFTER_RULE_COMPLETED") | (null);
  plan_version_id: string;
  planned_qty: number;
  pretrade?: (components["schemas"]["FrozenPretrade"]) | (null);
  pretrade_execution?: (components["schemas"]["EconomicsResult"]) | (null);
  reset_trade_date?: (string) | (null);
  review_id: string;
  revision?: (number) | (null);
  risk_invalidated?: boolean;
  rule_id: string;
  side: "BUY" | "SELL";
  signal_id: string;
  simulated_qty: number;
  state: "CONFIRMED" | "READY" | "EXPIRED" | "INVALIDATED" | "SIMULATED";
};

export type DailySimulationCommand = {
  actualPriceFen?: (number) | (null);
  causeId: string;
  expectedCauseRevision: number;
  expectedInventoryRevision: number;
  planVersionId: string;
  quantity: number;
};

export type DailySimulationReceipt = {
  inventory: components["schemas"]["DailyInventoryApiView"];
  inventoryRevision: number;
  priceFen: number;
  quantity: number;
  side: "BUY" | "SELL";
  signalId: (string) | (null);
  simulatedAt: string;
  simulationId: string;
};

export type DailySourceExclusion = {
  end: number;
  excerpt: string;
  origin?: "REGISTERED_FRAGMENT" | "HUMAN_SCOPE_SELECTION";
  reason: "FUNDAMENTALS_REVIEWED_AT_PLAN_GENERATION";
  source_hash: string;
  start: number;
};

export type DailyStateView = {
  evaluatedAt: (string) | (null);
  reason?: (string) | (null);
  risks?: Array<components["schemas"]["DailyObsoleteRiskApiView"]>;
  snapshot: (components["schemas"]["DailyEvaluationApiView"]) | (null);
  status: "CURRENT" | "AWAITING_EVALUATION" | "INACTIVE" | "UNSUPPORTED";
  symbol: string;
};

export type DailySupplement = {
  buy_suspension_clarification?: ("ALL_PLAN_BUY_REVIEWED_REPLACEMENT_ONLY") | (null);
  candidate_content_hash: string;
  obligation_id?: (string) | (null);
  path: string;
  reason: string;
  source_hash?: (string) | (null);
  supplement_id: string;
  value: components["schemas"]["JsonValue"];
};

export type DailySupplementCommand = {
  buySuspensionReplacementIntent?: (components["schemas"]["BuySuspensionReplacementIntent"]) | (null);
  candidateJson: string;
  contentHash: string;
  expectedRevision: number;
  sourceText?: (string) | (null);
  supplements: Array<components["schemas"]["DailySupplement"]>;
};

export type DailyTechnicalRemainder = {
  disposition: "POLICY" | "UNRESOLVED" | "UNSUPPORTED";
  end: number;
  excerpt: string;
  paths: Array<string>;
  reason: string;
  start: number;
};

export type DailyTradingRules = {
  settlement?: "NEXT_EXCHANGE_SESSION";
  special_state_restrictions?: "BLOCK_UNVERIFIED";
  tick_size_fen?: 1;
};

export type DailyValidity = {
  end_date: string;
  mode?: "DATE_RANGE";
  start_date: string;
};

export type DailyVolumeRatio = {
  baseline: "PREVIOUS" | "MEAN";
  comparator: "LT" | "LTE" | "EQ" | "GTE" | "GT";
  offset: number;
  ratio: string;
  type: "DAILY_VOLUME_RATIO";
  window: number;
};

export type DailyVolumeRatioInput = {
  baseline: "PREVIOUS" | "MEAN";
  comparator: "LT" | "LTE" | "EQ" | "GTE" | "GT";
  offset: number;
  ratio: (number) | (string);
  type: "DAILY_VOLUME_RATIO";
  window: number;
};

export type DailyZone = {
  high_fen: number;
  include_high: boolean;
  include_low: boolean;
  low_fen: number;
};

export type DashboardCounts = {
  actionable: number;
  blocked: number;
  lowZoneWatch: number;
  normal: number;
  risk: number;
  stale: number;
};

export type DataHealthStatus = "STARTING" | "LIVE" | "STALE" | "GAPPED" | "DEGRADED" | "BLOCKED" | "CLOSE_PENDING";

export type DataHealthView = {
  dataAgeSeconds: (number) | (null);
  fresh: boolean;
  latestBarEnd: (string) | (null);
  requiredDataComplete: boolean;
  status: components["schemas"]["DataHealthStatus"];
};

export type DatabaseHealthView = {
  errorCode: (string) | (null);
  lastBackupAt: (string) | (null);
  lastCheckpointAt: (string) | (null);
  status: components["schemas"]["RuntimeResourceStatus"];
  walStatus: components["schemas"]["RuntimeResourceStatus"];
};

export type DecisionEvidenceView = {
  children?: Array<components["schemas"]["DecisionEvidenceView"]>;
  code: string;
  facts?: Array<components["schemas"]["EvidenceFactView"]>;
  kind: components["schemas"]["EvidenceKind"];
  missingInputs?: Array<components["schemas"]["MissingInputCode"]>;
  outcome: components["schemas"]["ConditionOutcome"];
};

export type DecisionZone = "LOW_BUY" | "OBSERVATION" | "PRESSURE" | "BELOW_RISK" | "OUTSIDE" | "UNKNOWN";

export type DeliveryAttemptStatus = "CLAIMED" | "DELIVERED" | "RETRY_PENDING" | "FAILED";

export type DeliveryChannel = "IN_APP" | "CONSOLE" | "WEBHOOK";

export type DeliveryHealthView = {
  errorCode: (string) | (null);
  failedCount: number;
  lastDeliveredAt: (string) | (null);
  nextRetryAt: (string) | (null);
  pendingCount: number;
  status: components["schemas"]["RuntimeResourceStatus"];
};

export type DerivedQuantityPolicy = {
  capacity_policy: "BLOCK_FULL";
  mode: "DERIVED_MARKET_FACTOR";
  normal_factor: "1";
  rounding: "LEGAL_FLOOR";
  signal_quantity_policy: "FREEZE";
  weak_factor: "0.5";
};

export type DiagnosticEvaluationCommand = {
  bucketEnd?: (string) | (null);
  evaluationKind: components["schemas"]["EvaluationKind"];
  expectedRevision: number;
  officialTradeDate?: (string) | (null);
  symbol: string;
};

export type DiagnosticEvaluationView = {
  alertEnqueued: false;
  audited: boolean;
  decision: components["schemas"]["AuthoritativeDecisionView"];
  evaluationIdentity: (components["schemas"]["IntradayDiagnosticIdentityView"] & { kind: "INTRADAY" }) | (components["schemas"]["OfficialCloseDiagnosticIdentityView"] & { kind: "OFFICIAL_CLOSE" });
  positionChanged: false;
  sourceRevision: number;
  stateMutationApplied: false;
};

export type DraftCapitalOnlyLimit = {
  capital_policy: (components["schemas"]["DraftOpenCostCap"]) | (components["schemas"]["DraftMarketValueCap"]) | (null);
  mode: ("CAPITAL_ONLY") | (null);
};

export type DraftCapitalOnlyLimitInput = {
  capital_policy: (components["schemas"]["DraftOpenCostCapInput"]) | (components["schemas"]["DraftMarketValueCap"]) | (null);
  mode: ("CAPITAL_ONLY") | (null);
};

export type DraftCombinedCapitalLimit = {
  capital_policy: (components["schemas"]["DraftOpenCostCap"]) | (components["schemas"]["DraftMarketValueCap"]) | (null);
  max_qty: (number) | (null);
  mode: ("QUANTITY_AND_CAPITAL") | (null);
};

export type DraftCombinedCapitalLimitInput = {
  capital_policy: (components["schemas"]["DraftOpenCostCapInput"]) | (components["schemas"]["DraftMarketValueCap"]) | (null);
  max_qty: (number) | (null);
  mode: ("QUANTITY_AND_CAPITAL") | (null);
};

export type DraftDerivedQuantityPolicy = {
  capacity_policy: ("BLOCK_FULL") | (null);
  mode: ("DERIVED_MARKET_FACTOR") | (null);
  normal_factor: ("1") | (null);
  rounding: ("LEGAL_FLOOR") | (null);
  signal_quantity_policy: ("FREEZE") | (null);
  weak_factor: ("0.5") | (null);
};

export type DraftEconomicsGates = {
  min_net_reward_fen: (number) | (null);
  min_reward_risk_ratio: (string) | (null);
};

export type DraftEconomicsGatesInput = {
  min_net_reward_fen: (number) | (null);
  min_reward_risk_ratio: ((number) | (string)) | (null);
};

export type DraftEconomicsPreview = {
  entry_price_mode: ("CONFIRMED_CLOSE_THEN_EXECUTION_QUOTE") | (null);
  fee_schedule: (components["schemas"]["DraftFeeSchedule"]) | (null);
  mode: ("PREVIEW_ONLY") | (null);
  risk_price_fen: (number) | (null);
  target_price_fen: (number) | (null);
};

export type DraftEconomicsPreviewInput = {
  entry_price_mode: ("CONFIRMED_CLOSE_THEN_EXECUTION_QUOTE") | (null);
  fee_schedule: (components["schemas"]["DraftFeeScheduleInput"]) | (null);
  mode: ("PREVIEW_ONLY") | (null);
  risk_price_fen: (number) | (null);
  target_price_fen: (number) | (null);
};

export type DraftExceptionPolicy = {
  base_confirmation: ("S0") | (null);
  exception_policy: ("REVIEW_PER_OCCURRENCE") | (null);
  exception_routes: (components["schemas"]["DraftExceptionRoutes"]) | (null);
  policy_version: ("market-linkage-v2") | (null);
};

export type DraftExceptionRoutes = {
  broken_strong: ("DISABLED" | "PER_OCCURRENCE") | (null);
  weak_minimum: ("DISABLED" | "PER_OCCURRENCE") | (null);
};

export type DraftFeeComponent = {
  id: (string) | (null);
  included_in: (string) | (null);
  kind: ("TAX" | "TRANSFER" | "HANDLING") | (null);
  rate: (string) | (null);
  side: ("BUY" | "SELL" | "BOTH") | (null);
};

export type DraftFeeComponentInput = {
  id: (string) | (null);
  included_in: (string) | (null);
  kind: ("TAX" | "TRANSFER" | "HANDLING") | (null);
  rate: ((number) | (string)) | (null);
  side: ("BUY" | "SELL" | "BOTH") | (null);
};

export type DraftFeeSchedule = {
  buy_slippage_fen: (number) | (null);
  commission_rate: (string) | (null);
  components: (Array<components["schemas"]["DraftFeeComponent"]>) | (null);
  currency: ("CNY") | (null);
  effective_from: (string) | (null);
  effective_through: (string) | (null);
  minimum_commission_fen: (number) | (null);
  provenance: (components["schemas"]["DraftProvenance"]) | (null);
  schedule_id: (string) | (null);
  sell_slippage_fen: (number) | (null);
  symbols: (Array<string>) | (null);
  version: (string) | (null);
};

export type DraftFeeScheduleInput = {
  buy_slippage_fen: (number) | (null);
  commission_rate: ((number) | (string)) | (null);
  components: (Array<components["schemas"]["DraftFeeComponentInput"]>) | (null);
  currency: ("CNY") | (null);
  effective_from: (string) | (null);
  effective_through: (string) | (null);
  minimum_commission_fen: (number) | (null);
  provenance: (components["schemas"]["DraftProvenance"]) | (null);
  schedule_id: (string) | (null);
  sell_slippage_fen: (number) | (null);
  symbols: (Array<string>) | (null);
  version: (string) | (null);
};

export type DraftLevelEvidence = {
  as_of: (string) | (null);
  dimension: ("PRICE_STRUCTURE" | "TREND" | "VOLUME_OR_CANDLE" | "VOLATILITY") | (null);
  excerpt: (string) | (null);
  indicator: (string) | (null);
  level: ("PRESSURE" | "RISK") | (null);
  source: (string) | (null);
};

export type DraftMarketPolicy = {
  base_confirmation: ("S0") | (null);
  exception_policy: ("BLOCK_P1") | (null);
  policy_version: ("market-linkage-v1") | (null);
};

export type DraftMarketValueCap = {
  account_scope: ("SIMULATION") | (null);
  cap_fen: (number) | (null);
  currency: ("CNY") | (null);
  mode: ("MARKET_VALUE_CAP") | (null);
  policy_version: ("capital-policy-v1") | (null);
  scope: ("SYMBOL_CORE_AND_TACTICAL") | (null);
  valuation: ("CURRENT_ADMITTED_QUOTE") | (null);
};

export type DraftOpenCostCap = {
  account_scope: ("SIMULATION") | (null);
  buy_cost_schedule: (components["schemas"]["DraftFeeSchedule"]) | (null);
  cap_fen: (number) | (null);
  currency: ("CNY") | (null);
  mode: ("OPEN_COST_CAP") | (null);
  policy_version: ("capital-policy-v1") | (null);
  scope: ("SYMBOL_CORE_AND_TACTICAL") | (null);
};

export type DraftOpenCostCapInput = {
  account_scope: ("SIMULATION") | (null);
  buy_cost_schedule: (components["schemas"]["DraftFeeScheduleInput"]) | (null);
  cap_fen: (number) | (null);
  currency: ("CNY") | (null);
  mode: ("OPEN_COST_CAP") | (null);
  policy_version: ("capital-policy-v1") | (null);
  scope: ("SYMBOL_CORE_AND_TACTICAL") | (null);
};

export type DraftP3Position = {
  allocation_evidence: (string) | (null);
  allocation_provenance: ("EXISTING_CONFIRMED" | "PROPOSED") | (null);
  core_target_qty: (number) | (null);
  limit: (components["schemas"]["DraftCapitalOnlyLimit"]) | (components["schemas"]["DraftCombinedCapitalLimit"]) | (null);
  tactical_target_qty: (number) | (null);
};

export type DraftP3PositionInput = {
  allocation_evidence: (string) | (null);
  allocation_provenance: ("EXISTING_CONFIRMED" | "PROPOSED") | (null);
  core_target_qty: (number) | (null);
  limit: (components["schemas"]["DraftCapitalOnlyLimitInput"]) | (components["schemas"]["DraftCombinedCapitalLimitInput"]) | (null);
  tactical_target_qty: (number) | (null);
};

export type DraftPretradePolicy = {
  economics: (components["schemas"]["NoEconomics"]) | (components["schemas"]["DraftEconomicsPreview"]) | (components["schemas"]["DraftRequiredEconomics"]) | (null);
  level_evidence: (Array<components["schemas"]["DraftLevelEvidence"]>) | (null);
  policy_version: ("pretrade-policy-v1") | (null);
  sizing: (components["schemas"]["FixedSizing"]) | (components["schemas"]["DraftTierSizing"]) | (null);
};

export type DraftPretradePolicyInput = {
  economics: (components["schemas"]["NoEconomics"]) | (components["schemas"]["DraftEconomicsPreviewInput"]) | (components["schemas"]["DraftRequiredEconomicsInput"]) | (null);
  level_evidence: (Array<components["schemas"]["DraftLevelEvidence"]>) | (null);
  policy_version: ("pretrade-policy-v1") | (null);
  sizing: (components["schemas"]["FixedSizing"]) | (components["schemas"]["DraftTierSizingInput"]) | (null);
};

export type DraftProvenance = {
  as_of: (string) | (null);
  classification: ("ESTIMATE") | (null);
  excerpt: (string) | (null);
  source: (string) | (null);
};

export type DraftQuantityPolicy = {
  base_quantity: (number) | (null);
  capacity_policy: ("BLOCK_FULL") | (null);
  mode: ("MARKET_FACTOR") | (null);
  normal_factor: ("1") | (null);
  rounding: ("LEGAL_FLOOR") | (null);
  signal_quantity_policy: ("FREEZE") | (null);
  weak_factor: ("0.5") | (null);
};

export type DraftRequiredEconomics = {
  entry_price_mode: ("CONFIRMED_CLOSE_THEN_EXECUTION_QUOTE") | (null);
  fee_schedule: (components["schemas"]["DraftFeeSchedule"]) | (null);
  gates: (components["schemas"]["DraftEconomicsGates"]) | (null);
  mode: ("REQUIRED") | (null);
  risk_price_fen: (number) | (null);
  target_price_fen: (number) | (null);
};

export type DraftRequiredEconomicsInput = {
  entry_price_mode: ("CONFIRMED_CLOSE_THEN_EXECUTION_QUOTE") | (null);
  fee_schedule: (components["schemas"]["DraftFeeScheduleInput"]) | (null);
  gates: (components["schemas"]["DraftEconomicsGatesInput"]) | (null);
  mode: ("REQUIRED") | (null);
  risk_price_fen: (number) | (null);
  target_price_fen: (number) | (null);
};

export type DraftReviewIssue = {
  kind: components["schemas"]["ReviewIssueKind"];
  material: boolean;
  path: string;
  resolved?: boolean;
};

export type DraftTierSizing = {
  base_qty: (number) | (null);
  metric: ("ATR14_OVER_CLOSE") | (null);
  mode: ("ATR_RATIO_TIERS") | (null);
  tiers: (Array<components["schemas"]["DraftVolatilityTier"]>) | (null);
};

export type DraftTierSizingInput = {
  base_qty: (number) | (null);
  metric: ("ATR14_OVER_CLOSE") | (null);
  mode: ("ATR_RATIO_TIERS") | (null);
  tiers: (Array<components["schemas"]["DraftVolatilityTierInput"]>) | (null);
};

export type DraftVolatilityTier = {
  lower: (string) | (null);
  multiplier: (string) | (null);
  upper: (string) | (null);
};

export type DraftVolatilityTierInput = {
  lower: ((number) | (string)) | (null);
  multiplier: ((number) | (string)) | (null);
  upper: ((number) | (string)) | (null);
};

export type DynamicDailyReference = {
  formula_version: "daily-ta-v2";
  indicator: "MA20" | "MA60" | "MACD_DIF" | "MACD_DEA" | "MACD_HIST" | "RSI14" | "ATR14" | "BOLL_LOWER" | "BOLL_MIDDLE" | "BOLL_UPPER" | "BOLL_BANDWIDTH";
  mode: "DYNAMIC";
  offset: number;
  parameters: {
    [key: string]: number;
  };
};

export type EconomicsGates = {
  min_net_reward_fen: (number) | (null);
  min_reward_risk_ratio: (string) | (null);
};

export type EconomicsGatesInput = {
  min_net_reward_fen: (number) | (null);
  min_reward_risk_ratio: ((number) | (string)) | (null);
};

export type EconomicsPreview = {
  entry_price_mode: "CONFIRMED_CLOSE_THEN_EXECUTION_QUOTE";
  fee_schedule: components["schemas"]["FeeSchedule"];
  mode: "PREVIEW_ONLY";
  risk_price_fen: number;
  target_price_fen: number;
};

export type EconomicsPreviewInput = {
  entry_price_mode: "CONFIRMED_CLOSE_THEN_EXECUTION_QUOTE";
  fee_schedule: components["schemas"]["FeeScheduleInput"];
  mode: "PREVIEW_ONLY";
  risk_price_fen: number;
  target_price_fen: number;
};

export type EconomicsResult = {
  blockers?: Array<string>;
  entry_debit_fen?: (number) | (null);
  entry_fees?: ({
    [key: string]: number;
  }) | (null);
  net_reward_fen?: (number) | (null);
  outcome: "NONE" | "PASS" | "FAIL" | "UNKNOWN";
  planned_loss_fen?: (number) | (null);
  quantity?: (number) | (null);
  reason?: (string) | (null);
  risk_fees?: ({
    [key: string]: number;
  }) | (null);
  risk_proceeds_fen?: (number) | (null);
  spread_denominator?: (number) | (null);
  spread_numerator?: (number) | (null);
  target_fees?: ({
    [key: string]: number;
  }) | (null);
  target_proceeds_fen?: (number) | (null);
  total_cost_fen?: (number) | (null);
  version?: "p2-economics-v1";
};

export type EpisodeStatus = "ACTIVE" | "ALERTED" | "CLOSED";

export type ErrorDetail = {
  code: string;
  location: Array<(string) | (number)>;
  message: string;
};

export type ErrorPayload = {
  code: components["schemas"]["ApiErrorCode"];
  details?: Array<components["schemas"]["ErrorDetail"]>;
  message: string;
  requestId: string;
};

export type ErrorResponse = {
  error: components["schemas"]["ErrorPayload"];
};

export type EvaluationKind = "INTRADAY" | "OFFICIAL_CLOSE";

export type EvidenceFactView = {
  key: string;
  unit: components["schemas"]["EvidenceUnit"];
  value: (boolean) | (number) | (string) | (string) | (string) | (string);
};

export type EvidenceKind = "CONDITION" | "RULE";

export type EvidenceUnit = "FEN" | "SHARES" | "RATIO" | "BARS" | "YUAN" | "COUNT" | "BOOLEAN" | "DATE" | "DATETIME" | "CODE" | "POINTS";

export type ExceptionAuthorityContext = {
  authority_hash: string;
  binding_hash: string;
  blockers: Array<string>;
  capacity: (number) | (null);
  evaluation_revision: number;
  inventory_revision: number;
  pretrade?: (components["schemas"]["P2EconomicsContext"]) | (null);
};

export type ExceptionBinding = {
  activation_revision: number;
  base_quantity: number;
  consumed_hash: string;
  content_hash: string;
  decision_session: string;
  evidence_cutoff: string;
  evidence_hash: string;
  execution_date: string;
  expires_at: string;
  grid_hash: string;
  increment: number;
  lineage: string;
  minimum: number;
  occurrence_id: string;
  plan_version_id: string;
  review_id: string;
  route: "WEAK_MINIMUM" | "BROKEN_STRONG";
  rule_id: string;
  symbol: string;
};

export type ExceptionCalculation = {
  approval: (components["schemas"]["ExceptionEvent"]) | (null);
  authorized_quantity: number;
  base_quantity: number;
  blockers: Array<string>;
  calculation_hash: string;
  candidate_quantity: (number) | (null);
  capacity: (number) | (null);
  ceiling: (number) | (null);
  factor: ("1" | "0.5") | (null);
  formula_version?: "market-linkage-calculation-v2";
  increment: (number) | (null);
  minimum: (number) | (null);
  route: ("WEAK_MINIMUM" | "BROKEN_STRONG") | (null);
};

export type ExceptionCandidate = {
  approval_id: (string) | (null);
  binding: components["schemas"]["ExceptionBinding"];
  binding_hash: string;
  candidate_id: string;
  created_at: string;
  frozen_quantity: (number) | (null);
  last_event_id: (string) | (null);
  projection_hash: string;
  signal_seed?: (components["schemas"]["ExceptionSignalSeed"]) | (null);
  state: "PENDING" | "APPROVED" | "REJECTED" | "REVOKED" | "EXPIRED" | "INVALIDATED" | "CONSUMED";
  version?: "market-linkage-exception-candidate-v1";
};

export type ExceptionCandidateInput = {
  approval_id: (string) | (null);
  binding: components["schemas"]["ExceptionBinding"];
  binding_hash: string;
  candidate_id: string;
  created_at: string;
  frozen_quantity: (number) | (null);
  last_event_id: (string) | (null);
  projection_hash: string;
  signal_seed?: (components["schemas"]["ExceptionSignalSeedInput"]) | (null);
  state: "PENDING" | "APPROVED" | "REJECTED" | "REVOKED" | "EXPIRED" | "INVALIDATED" | "CONSUMED";
  version?: "market-linkage-exception-candidate-v1";
};

export type ExceptionCandidateResource = {
  blockers?: Array<string>;
  candidate: components["schemas"]["ExceptionCandidate"];
  revision: number;
};

export type ExceptionDecisionApiCommand = {
  candidateId: string;
  commandId: string;
  decision: "APPROVE" | "REJECT";
  expectedRevision: number;
  previewHash?: (string) | (null);
  previewId?: (string) | (null);
  reason: string;
};

export type ExceptionEvent = {
  actor_kind: "LOCAL_USER" | "SYSTEM";
  approval_id: (string) | (null);
  binding_hash: string;
  candidate_id: string;
  command_id: string;
  event_hash: string;
  event_id: string;
  expected_revision: number;
  from_state: "PENDING" | "APPROVED" | "REJECTED" | "REVOKED" | "EXPIRED" | "INVALIDATED" | "CONSUMED";
  preview_hash: (string) | (null);
  quantity: (number) | (null);
  reason: string;
  received_at: string;
  request_hash: string;
  to_state: "PENDING" | "APPROVED" | "REJECTED" | "REVOKED" | "EXPIRED" | "INVALIDATED" | "CONSUMED";
  version?: "market-linkage-exception-authorization-v1";
};

export type ExceptionExecutionRequestOutcome = {
  at: string;
  blockers: Array<string>;
  intent_id?: (string) | (null);
  operation_id: string;
  status: "REQUESTED" | "BLOCKED";
};

export type ExceptionPreviewApiCommand = {
  candidateId: string;
  expectedRevision: number;
  proposedQuantity?: (number) | (null);
};

export type ExceptionPreviewApiView = {
  bindingHash: string;
  candidateId: string;
  capital?: (components["schemas"]["CapitalAssessment"]) | (null);
  createdAt: string;
  current: (components["schemas"]["CapitalAuthorityContext"]) | (components["schemas"]["ExceptionAuthorityContext"]);
  economics?: (components["schemas"]["EconomicsResult"]) | (null);
  expectedRevision: number;
  previewHash: string;
  previewId: string;
  proposedQuantity: (number) | (null);
  quantity: number;
  version?: "market-linkage-exception-preview-v1";
};

export type ExceptionReceiptApiView = {
  candidate: components["schemas"]["ExceptionCandidate"];
  event: components["schemas"]["ExceptionEvent"];
  revision: number;
};

export type ExceptionReplayOutcome = {
  at: string;
  blockers: Array<string>;
  candidate_id: string;
  envelope_hash: string;
  private_event_id?: (string) | (null);
  provenance: "RECORDED_LOCAL" | "RESEARCH_SCENARIO";
  schema_version?: "exception-replay-outcome-v1";
  source_event_id: string;
  status: "APPLIED" | "BLOCKED" | "VERIFIED";
};

export type ExceptionReplayProgram = {
  exception_authorization_events?: Array<components["schemas"]["FrozenExceptionEvent"]>;
  operations?: Array<components["schemas"]["ResearchSimulation"]>;
  schema_version?: "exception-replay-program-v1";
};

export type ExceptionResearchInput = {
  adjustment_proofs?: Array<components["schemas"]["ResearchAdjustmentProof"]>;
  calendar_extension?: Array<components["schemas"]["TradingDay"]>;
  exception_authorization_events?: Array<components["schemas"]["FrozenExceptionEvent"]>;
  inventory_known: boolean;
  operations?: Array<(components["schemas"]["ResearchFact"] & { kind: "FACT" }) | (components["schemas"]["ResearchDeactivate"] & { kind: "DEACTIVATE" }) | (components["schemas"]["ResearchReplace"] & { kind: "REPLACE" }) | (components["schemas"]["ResearchSimulation"] & { kind: "SIMULATE" }) | (components["schemas"]["ResearchReassessment"] & { kind: "REASSESS" })>;
  review: components["schemas"]["ResearchReview"];
  schema_version?: "unified-research-input-v2";
  started_at: string;
};

export type ExceptionRevocationApiCommand = {
  approvalId: string;
  commandId: string;
  expectedRevision: number;
  reason: string;
};

export type ExceptionRoutes = {
  broken_strong: "DISABLED" | "PER_OCCURRENCE";
  weak_minimum: "DISABLED" | "PER_OCCURRENCE";
};

export type ExceptionSignalSeed = {
  basis_id: string;
  evidence: Array<components["schemas"]["UnifiedConditionEvidence"]>;
  evidence_fingerprint: string;
  occurrence_mode?: ("ONCE_PER_RULE" | "AFTER_RULE_COMPLETED") | (null);
  pretrade?: (components["schemas"]["FrozenPretrade"]) | (null);
  signal_id: string;
};

export type ExceptionSignalSeedInput = {
  basis_id: string;
  evidence: Array<components["schemas"]["UnifiedConditionEvidenceInput"]>;
  evidence_fingerprint: string;
  occurrence_mode?: ("ONCE_PER_RULE" | "AFTER_RULE_COMPLETED") | (null);
  pretrade?: (components["schemas"]["FrozenPretradeInput"]) | (null);
  signal_id: string;
};

export type ExecutionStatus = "FILLED" | "UNFILLED" | "IGNORED";

export type ExecutorHealthView = {
  activeCount: number;
  maxWorkers: number;
  waitingCount: number;
};

export type ExpectedConfirmation = {
  calendarReference: string;
  expectedAt: string;
  observation: components["schemas"]["ReadinessObservation"];
  priorInputsComplete: boolean;
  target: (components["schemas"]["IntradayEvaluationTarget"] & { kind: "INTRADAY" }) | (components["schemas"]["OfficialCloseEvaluationTarget"] & { kind: "OFFICIAL_CLOSE" });
};

export type ExplicitAlertView = {
  acknowledgedAt?: (string) | (null);
  activationRevision: number;
  causeId: string;
  conditionEvidence: components["schemas"]["ExplicitConditionEvidenceView"];
  createdAt: string;
  currentActionable: boolean;
  dedupKey: string;
  evaluatedAt: string;
  eventId: string;
  messageText: string;
  name: string;
  nextStep: "REVIEW_BUY_REMINDER" | "REVIEW_SELL_REMINDER" | "REVIEW_RISK_REMINDER";
  payloadSchemaVersion: "explicit-rule-alert-v1";
  planHash: string;
  planId: string;
  planVersion: number;
  quantity: (number) | (null);
  revision: number;
  ruleId: string;
  safetyEvidence: (components["schemas"]["ExplicitConditionEvidenceView"]) | (null);
  sequence: number;
  severity: "ACTION" | "RISK";
  signalType: "BUY" | "SELL" | "RISK_ALERT" | "RISK_EXIT";
  symbol: string;
  targetBucketEnd: string;
  tradingDate: string;
};

export type ExplicitConditionEvidenceView = {
  barEnds?: Array<string>;
  children?: Array<components["schemas"]["ExplicitConditionEvidenceView"]>;
  code: string;
  facts?: Array<components["schemas"]["EvidenceFactView"]>;
  missingInputs?: Array<string>;
  outcome: string;
  planPath: string;
};

export type ExplicitPlanCapabilityView = {
  buySuspensionExecutionVersion?: "condition-plan-v6";
  capitalExecutionVersion?: "condition-plan-v5";
  exceptionExecutionVersion?: "condition-plan-v3";
  executionMode?: "CONDITION_PLAN";
  executionVersion?: "condition-plan-v1";
  isolatedTrustedReviewOnly?: false;
  linkedExecutionVersion?: "condition-plan-v2";
  pendingRequirements?: Array<string>;
  pretradeExecutionVersion?: "condition-plan-v4";
  publicActivationAvailable?: true;
  schemaVersion?: 5;
  supportedActions?: Array<"BUY" | "SELL" | "RISK_ALERT">;
  supportedSchemaVersions?: Array<number>;
};

export type ExplicitPlanEntryView = {
  actionableRuleIds: Array<string>;
  activationRevision: number;
  availability: "CURRENT" | "CACHED";
  currentActionable: boolean;
  explicitRuntime: components["schemas"]["ExplicitPlanRuntimeView"];
  name: string;
  observedAt: string;
  planFamily: "EXPLICIT_RULES";
  planHash: string;
  planVersionId: string;
  resultHash: string;
  ruleEligibility: Array<components["schemas"]["RuleEligibilityView"]>;
  scope: components["schemas"]["PlanScopeView"];
  symbol: string;
};

export type ExplicitPlanRuntimeView = {
  activationRevision: number;
  evaluatedAt: (string) | (null);
  planHash: string;
  planVersionId: string;
  ruleOutcomes: Array<components["schemas"]["ExplicitRuleOutcomeView"]>;
  status: "AWAITING_EVALUATION" | "CURRENT";
  symbol: string;
  targetBucketEnd: (string) | (null);
};

export type ExplicitRuleOutcomeView = {
  action: "BUY" | "SELL" | "RISK_ALERT";
  blockers?: Array<string>;
  conditionCode: string;
  conditionEvidence?: (components["schemas"]["ExplicitConditionEvidenceView"]) | (null);
  missingInputs?: Array<string>;
  outcome: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  ruleId: string;
  suppressionReason: ("ONCE_ALREADY_EMITTED" | "TARGET_ALREADY_EMITTED") | (null);
};

export type ExternalAttemptView = {
  number: number;
  reasonCode: string;
  startedAt: string;
  status: string;
};

export type ExternalDeliveryPage = {
  externalEnabled: boolean;
  items: Array<components["schemas"]["ExternalDeliveryView"]>;
};

export type ExternalDeliveryView = {
  alias: string;
  attempts: Array<components["schemas"]["ExternalAttemptView"]>;
  canRetry: boolean;
  channel: "WEBHOOK" | "FEISHU" | "DINGTALK" | "WECOM" | "EMAIL" | "TELEGRAM" | "DISCORD";
  deliveryId: string;
  destinationId: string;
  destinationRevision: number;
  eventId: string;
  reasonCode: string;
  retryBlockReason: (string) | (null);
  revision: number;
  status: string;
  targetId: string;
  targetRevision: number;
};

export type ExtractionIssue = {
  material: boolean;
  message: string;
  path: string;
};

export type FeeComponent = {
  id: string;
  included_in: (string) | (null);
  kind: "TAX" | "TRANSFER" | "HANDLING";
  rate: string;
  side: "BUY" | "SELL" | "BOTH";
};

export type FeeComponentInput = {
  id: string;
  included_in: (string) | (null);
  kind: "TAX" | "TRANSFER" | "HANDLING";
  rate: (number) | (string);
  side: "BUY" | "SELL" | "BOTH";
};

export type FeeSchedule = {
  buy_slippage_fen: number;
  commission_rate: string;
  components: Array<components["schemas"]["FeeComponent"]>;
  currency: "CNY";
  effective_from: string;
  effective_through: string;
  minimum_commission_fen: number;
  provenance: components["schemas"]["Provenance"];
  schedule_id: string;
  sell_slippage_fen: number;
  symbols: Array<string>;
  version: string;
};

export type FeeScheduleInput = {
  buy_slippage_fen: number;
  commission_rate: (number) | (string);
  components: Array<components["schemas"]["FeeComponentInput"]>;
  currency: "CNY";
  effective_from: string;
  effective_through: string;
  minimum_commission_fen: number;
  provenance: components["schemas"]["Provenance"];
  schedule_id: string;
  sell_slippage_fen: number;
  symbols: Array<string>;
  version: string;
};

export type FieldBindingView = {
  bindingKind?: components["schemas"]["BindingKind"];
  clauseIds?: Array<string>;
  contractId?: (string) | (null);
  origin: components["schemas"]["BindingOrigin"];
  path: string;
  supplementId?: (string) | (null);
  unit: components["schemas"]["BindingUnit"];
  value: (boolean) | (number) | (string) | (null);
};

export type FieldEvidence = {
  end?: (number) | (null);
  excerpt: string;
  path: string;
  start?: (number) | (null);
};

export type FilledRouteRiskBranch = {
  condition: null;
  evidence_mode: "ONE_OFFICIAL_CLOSE";
  holding_scope?: null;
  involves_core: boolean;
  kind: "ORDINARY_TECHNICAL";
  priority: number;
  risk_comparison?: null;
  risk_line_fen?: null;
  route_stop: components["schemas"]["FilledRouteStop"];
  rule_id: string;
  scope_evidence: string;
  suspension_confirmation_policy?: null;
  target_core_qty: number;
  target_tactical_qty: number;
};

export type FilledRouteStop = {
  either_after_rule_id?: (string) | (null);
  entry_rule_id: string;
  lines_fen: Array<number>;
};

export type FinancialIn = {
  asOf?: (string) | (null);
  metric: "market_cap" | "profit_margin" | "revenue_growth" | "roe" | "pe_ratio" | "pb_ratio" | "debt_to_equity" | "current_ratio" | "free_cash_flow";
  period?: (string) | (null);
  publishedAt?: (string) | (null);
  publishedOn?: (string) | (null);
  source: string;
  unit: string;
  value?: (string) | (null);
};

export type FiveMinuteBar = {
  amount_yuan: string;
  bar_end: string;
  close_fen: number;
  formula_version?: "ta-v1";
  high_fen: number;
  low_fen: number;
  open_fen: number;
  symbol: string;
  volume_shares: number;
};

export type FixedDailyReference = {
  as_of: string;
  mode: "FIXED";
  source: string;
  unit: "FEN" | "INDICATOR";
  value: string;
};

export type FixedDailyReferenceInput = {
  as_of: string;
  mode: "FIXED";
  source: string;
  unit: "FEN" | "INDICATOR";
  value: (number) | (string);
};

export type FixedSizing = {
  mode: "FIXED_Q0";
};

export type FrozenCapitalExceptionEvent = {
  candidate: components["schemas"]["ExceptionCandidateInput"];
  decision: components["schemas"]["CapitalMarketDecisionInput"];
  envelope_hash: string;
  event: components["schemas"]["ExceptionEvent"];
  order: number;
  plan_hash: string;
  provenance: "RECORDED_LOCAL" | "RESEARCH_SCENARIO";
  schema_version?: "capital-exception-event-v1";
};

export type FrozenCapitalLot = {
  bucket: "CORE" | "TACTICAL";
  quantity: number;
  reference: (components["schemas"]["OpeningLotReference"] & { kind: "OPENING" }) | (components["schemas"]["BuySignalLotReference"] & { kind: "BUY_SIGNAL" });
  retained_basis_fen: number;
  source_lot_id: (string) | (null);
};

export type FrozenCapitalOpening = {
  available_at: string;
  confirmed: true;
  envelope_hash: string;
  excerpt: string;
  lots: Array<components["schemas"]["FrozenCapitalLot"]>;
  observed_at: string;
  order: number;
  plan_hash: string;
  provenance: "RECORDED_LOCAL" | "RESEARCH_SCENARIO";
  reason: string;
  received_at: string;
  recorded_event: (components["schemas"]["CapitalBookEvent"]) | (null);
  schema_version?: "capital-opening-event-v1";
  source: string;
  source_event_id: string;
  symbol: string;
};

export type FrozenExceptionEvent = {
  candidate: components["schemas"]["ExceptionCandidateInput"];
  decision: components["schemas"]["MarketExceptionDecisionInput"];
  envelope_hash: string;
  event: components["schemas"]["ExceptionEvent"];
  order: number;
  plan_hash: string;
  provenance: "RECORDED_LOCAL" | "RESEARCH_SCENARIO";
  schema_version?: "frozen-exception-event-v1";
};

export type FrozenPretrade = {
  content_hash: string;
  cutoff: string;
  decision_session: string;
  economics: (components["schemas"]["EconomicsResult"]) | (null);
  evidence_hash: string;
  policy: components["schemas"]["PretradePolicy"];
  rule_id: string;
  sizing: components["schemas"]["SizingResult"];
  version?: "p2-pretrade-evidence-v1";
};

export type FrozenPretradeInput = {
  content_hash: string;
  cutoff: string;
  decision_session: string;
  economics: (components["schemas"]["EconomicsResult"]) | (null);
  evidence_hash: string;
  policy: components["schemas"]["PretradePolicyInput"];
  rule_id: string;
  sizing: components["schemas"]["SizingResultInput"];
  version?: "p2-pretrade-evidence-v1";
};

export type IndexConditionEvidenceView = {
  actualValue: (string) | (null);
  comparisonValue: (string) | (null);
  conditionType: "INDEX_CLOSE_GTE_MA" | "INDEX_CLOSE_LTE_MA" | "INDEX_MA_NON_DECREASING" | "INDEX_MA_NON_INCREASING" | "INDEX_RETURN_GTE" | "INDEX_RETURN_LTE";
  dataCutoff: (string) | (null);
  decisionCutoff: string;
  formulaDefinitionHash: (string) | (null);
  formulaId: "SMA" | "SMA_LOOKBACK" | "RETURN";
  indexCode: components["schemas"]["MarketIndexCode"];
  mappingVersion: "board-index-map-v1";
  missingInputs?: Array<components["schemas"]["MissingInputCode"]>;
  outcome: components["schemas"]["ConditionOutcome"];
  parameters?: Array<components["schemas"]["EvidenceFactView"]>;
  planPath: string;
  snapshotHash: (string) | (null);
  unit: components["schemas"]["MarketIndexFactUnit"];
};

export type IndexConditionProgressView = {
  missing: number;
  satisfied: number;
  total: number;
  unsatisfied: number;
};

export type IndexScopeView = {
  dataCutoff: (string) | (null);
  indexCode: components["schemas"]["MarketIndexCode"];
  kind: "INDEX";
  nextRetryAt: (string) | (null);
  progress: components["schemas"]["ScopeProgressView"];
  reasonCode: ("RUNTIME_STARTING" | "RUNTIME_STOPPING" | "RUNTIME_STOPPED" | "RUNTIME_FAULT" | "COORDINATOR_STALLED" | "STORAGE_UNAVAILABLE" | "BEFORE_FIRST_MINUTE" | "SESSION_BREAK" | "SESSION_CLOSED" | "NO_ACTIVE_PLANS" | "AWAITING_FIRST_EVALUATION" | "CALENDAR_UNKNOWN" | "REFERENCE_PENDING" | "COVERAGE_INCOMPLETE" | "CLOSE_PENDING" | "PUBLICATION_PENDING" | "PROVIDER_UNAVAILABLE" | "RATE_LIMITED" | "CREDENTIAL_MISSING" | "PERMISSION_DENIED" | "SEMANTICS_INCOMPATIBLE" | "CONFIGURATION_INVALID" | "HISTORY_UNAVAILABLE" | "STATE_UNAVAILABLE" | "GENERATION_CHANGED" | "NEEDS_RESTART" | "LEGACY_PLANS_REQUIRE_REVIEW" | "INTERRUPTION_REVIEW_REQUIRED" | "SCOPED_DEPENDENCY_FAILURE") | (null);
  requiredTarget: ((components["schemas"]["IntradayTargetView"] & { kind: "INTRADAY" }) | (components["schemas"]["OfficialCloseTargetView"] & { kind: "OFFICIAL_CLOSE" })) | (null);
  scopeKey: string;
  status: "WAITING" | "RECOVERING" | "READY" | "BLOCKED";
};

export type InterruptionReviewCommand = {
  confirmation: "CONFIRM_INTERRUPTION_REVIEW";
  fingerprint: string;
};

export type InterruptionReviewResponse = {
  confirmed: boolean;
  fingerprint: string;
  lastAliveAt: string;
  plans: Array<components["schemas"]["LegacyPlanItemView"]>;
};

export type InterruptionReviewResult = {
  restartRequired?: true;
};

export type IntradayDiagnosticIdentityView = {
  bucketEnd: string;
  formulaVersion: "ta-v1";
  kind: "INTRADAY";
  planHash: string;
  symbol: string;
};

export type IntradayEvaluationTarget = {
  bucket_end: string;
  kind?: "INTRADAY";
};

export type IntradayTargetView = {
  kind: "INTRADAY";
  targetEnd: string;
};

export type InventoryRequirements = {
  costBasis?: boolean;
  economics?: boolean;
  fees?: boolean;
  inventory?: boolean;
  quote?: boolean;
  sellability?: boolean;
  simulationBook?: boolean;
};

export type InventoryReviewCommand = {
  expectedInventoryRevision: number;
  expectedRevision: number;
  paused: boolean;
  planVersionId: string;
  reason: string;
};

export type InventoryReviewView = {
  inventoryRevision: number;
  paused: boolean;
  reason: (string) | (null);
  revision: number;
};

export type InventorySourceTreatmentView = {
  contractId: "independent-inventory-v1";
  kind: "INVENTORY_ASSERTION";
  ledgerEffect: "NONE_REQUIRES_INDEPENDENT_CONFIRMATION";
  requiredOperation: "/api/v1/position-inventory-confirmations";
  sellableQuantity: number;
  settlementBasis: "HELD_BEFORE_TEST_DATE_ALL_SELLABLE";
  spans: Array<components["schemas"]["SourceSpanView"]>;
  symbol: string;
  symbolSpan: components["schemas"]["SourceSpanView"];
  totalQuantity: number;
  treatmentId: string;
};

export type JsonValue = unknown;

export type KnownLoopCash = {
  balance_fen: number;
  kind?: "KNOWN";
};

export type LegacyPlanEntryView = {
  actionableUntil: (string) | (null);
  activationRevision: number;
  availability: "CURRENT" | "CACHED";
  currentActionable: boolean;
  decision: components["schemas"]["AuthoritativeDecisionView"];
  name: string;
  observedAt: string;
  planFamily: "LEGACY_LOW_BUY";
  planHash: string;
  planVersionId: string;
  referenceMarket: (components["schemas"]["SymbolReferenceMarketView"]) | (null);
  riskDistanceFen: (number) | (null);
  satisfiedConditionCount: number;
  scope: components["schemas"]["PlanScopeView"];
  symbol: string;
  totalConditionCount: number;
};

export type LegacyPlanInvalidateCommand = {
  confirmation: "INVALIDATE_LEGACY_PLANS";
  fingerprint: string;
};

export type LegacyPlanInvalidateResult = {
  restartRequired?: true;
  symbols: Array<string>;
};

export type LegacyPlanItemView = {
  planVersionId: string;
  revision: number;
  symbol: string;
};

export type LegacyPlanPreviewResponse = {
  available: boolean;
  fingerprint?: (string) | (null);
  plans?: Array<components["schemas"]["LegacyPlanItemView"]>;
};

export type LevelEvidence = {
  as_of: (string) | (null);
  dimension: "PRICE_STRUCTURE" | "TREND" | "VOLUME_OR_CANDLE" | "VOLATILITY";
  excerpt: string;
  indicator: (string) | (null);
  level: "PRESSURE" | "RISK";
  source: string;
};

export type LinkedDraftRisk = {
  condition: ((components["schemas"]["UnifiedPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRoute"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRoute"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGte"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAll"] & { type: "ALL" }) | (components["schemas"]["UnifiedAny"] & { type: "ANY" })) | (null);
  evidence_mode: ("TWO_OFFICIAL_CLOSES" | "STRUCTURE_AND_DETERIORATION") | (null);
  execution_window?: ("NEXT_EXCHANGE_SESSION_ONLY") | (null);
  holding_scope?: (components["schemas"]["RiskHoldingScope"]) | (null);
  involves_core: (boolean) | (null);
  kind: "ORDINARY_TECHNICAL" | "SEVERE_TECHNICAL";
  priority: (number) | (null);
  risk_comparison?: ("LT" | "LTE") | (null);
  risk_line_fen?: (number) | (null);
  rule_id?: (string) | (null);
  scope_evidence: (string) | (null);
  suspension_confirmation_policy?: ("RESUME_FIRST_CLOSE" | "RESTART_ADJACENT_PAIR") | (null);
  target_core_qty: (number) | (null);
  target_tactical_qty: (number) | (null);
};

export type LinkedDraftRiskInput = {
  condition: ((components["schemas"]["UnifiedPriceCompareInput"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatioInput"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatioInput"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompareInput"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequenceInput"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRouteInput"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRouteInput"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGteInput"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAllInput"] & { type: "ALL" }) | (components["schemas"]["UnifiedAnyInput"] & { type: "ANY" })) | (null);
  evidence_mode: ("TWO_OFFICIAL_CLOSES" | "STRUCTURE_AND_DETERIORATION") | (null);
  execution_window?: ("NEXT_EXCHANGE_SESSION_ONLY") | (null);
  holding_scope?: (components["schemas"]["RiskHoldingScope"]) | (null);
  involves_core: (boolean) | (null);
  kind: "ORDINARY_TECHNICAL" | "SEVERE_TECHNICAL";
  priority: (number) | (null);
  risk_comparison?: ("LT" | "LTE") | (null);
  risk_line_fen?: (number) | (null);
  rule_id?: (string) | (null);
  scope_evidence: (string) | (null);
  suspension_confirmation_policy?: ("RESUME_FIRST_CLOSE" | "RESTART_ADJACENT_PAIR") | (null);
  target_core_qty: (number) | (null);
  target_tactical_qty: (number) | (null);
};

export type LinkedIndexFacts = {
  close?: (string) | (null);
  decision_session: string;
  evidence_cutoff: string;
  formula_version?: "market-linkage-index-v1";
  low20?: (string) | (null);
  ma20?: (string) | (null);
  ma20_5?: (string) | (null);
  ma60?: (string) | (null);
  reasons?: Array<string>;
  reference_market: components["schemas"]["ReferenceMarketBinding"];
  source_hashes?: Array<[string, string]>;
};

export type LinkedIndexFactsInput = {
  close?: (number) | (string) | (null);
  decision_session: string;
  evidence_cutoff: string;
  formula_version?: "market-linkage-index-v1";
  low20?: (number) | (string) | (null);
  ma20?: (number) | (string) | (null);
  ma20_5?: (number) | (string) | (null);
  ma60?: (number) | (string) | (null);
  reasons?: Array<string>;
  reference_market: components["schemas"]["ReferenceMarketBinding"];
  source_hashes?: Array<[string, string]>;
};

export type LoopAccountContext = {
  core_qty?: (number) | (null);
  dependent_rule_ids?: Array<string>;
  evidence: string;
  tactical_qty?: (number) | (null);
};

export type LoopAccountDiscrepancy = {
  actual_qty: (number) | (null);
  bucket: "CORE" | "TACTICAL";
  stated_qty: number;
};

export type LoopAccountInput = {
  cash: (components["schemas"]["KnownLoopCash"] & { kind: "KNOWN" }) | (components["schemas"]["UnknownLoopCash"] & { kind: "UNKNOWN" }) | (components["schemas"]["PositionLimitFunding"] & { kind: "POSITION_LIMIT_ONLY" });
  evidence: string;
  inventory_known: boolean;
  lots: Array<components["schemas"]["LoopInitialLot"]>;
  opening_mark: (components["schemas"]["LoopOpeningMark"]) | (null);
  snapshot_at: string;
};

export type LoopAccountReceipt = {
  account: components["schemas"]["LoopAccountState"];
  authority_receipt: components["schemas"]["SimulationReceipt"];
  command: components["schemas"]["SimulationCommand"];
  costs: components["schemas"]["LoopCosts"];
  released_cost_fen: (number) | (null);
  request_key: string;
  settlement: components["schemas"]["LoopFillCosts"];
};

export type LoopAccountState = {
  cash: (components["schemas"]["KnownLoopCash"]) | (components["schemas"]["UnknownLoopCash"]) | (components["schemas"]["PositionLimitFunding"]);
  inventory_known: boolean;
  lots: Array<components["schemas"]["LoopLedgerLot"]>;
  paid_fees_fen: number;
  realized_pnl_fen: (number) | (null);
  revision: number;
};

export type LoopAttempt = {
  at: string;
  cause_id: string;
  intent_id: string;
  minute: components["schemas"]["MinuteBar"];
  reason: (string) | (null);
  receipt?: (components["schemas"]["LoopAccountReceipt"]) | (null);
  status: "FILLED" | "BLOCKED" | "CLOSED";
};

export type LoopAuditEvent = {
  at: string;
  cause_event_id: (string) | (null);
  event_id: string;
  payload: components["schemas"]["LoopAuditPayload"];
  run_id: string;
  schema_version?: "monitor-loop-event-v1";
  sequence: number;
};

export type LoopAuditPayload = (components["schemas"]["LoopEvaluation"] & { kind: "EVALUATED" }) | (components["schemas"]["LoopReminder"] & { kind: "REMINDED" }) | (components["schemas"]["LoopRequest"] & { kind: "REQUESTED" }) | (components["schemas"]["LoopExecution"] & { kind: "EXECUTED" }) | (components["schemas"]["LoopResultingState"] & { kind: "STATE" }) | (components["schemas"]["LoopValuationEvent"] & { kind: "VALUATION" });

export type LoopCosts = {
  buy_slippage_fen: number;
  commission_rate: string;
  formula_version?: "monitor-loop-costs-v1";
  minimum_commission_fen: number;
  sell_slippage_fen: number;
  stamp_duty_rate: string;
  transfer_fee_rate: string;
};

export type LoopCycleSummary = {
  attempts: number;
  evaluations: number;
  fills: number;
  intents: number;
  unfilled_intents: number;
};

export type LoopDiagnosticExample = {
  actual: string;
  at: string;
  category: "MARKET_UNMET" | "QUALITATIVE_UNRESOLVED" | "PROCESSING_ERROR" | "DATA_UNAVAILABLE" | "EXECUTION_BLOCKED" | "NO_BUY_RULE" | "NO_EVALUATION" | "CONDITION_MET";
  reason: string;
  requirement: string;
  root_outcome: ("SATISFIED" | "UNSATISFIED" | "MISSING_INPUT") | (null);
  rule_id: string;
  sequence: number;
};

export type LoopDiagnostics = {
  availability: "AVAILABLE" | "EXPIRED" | "UNAVAILABLE";
  plans: Array<components["schemas"]["LoopPlanDiagnostic"]>;
};

export type LoopEndBoundary = {
  evidence_cutoff: string;
  origin: "EXPLICIT" | "DEFAULTED";
  requested_end_date: (string) | (null);
  resolved_end_date: string;
  started_at: string;
  submitted_at: string;
};

export type LoopEvaluation = {
  alerts: Array<components["schemas"]["ResearchReminder"]>;
  blockers: Array<string>;
  conditions: Array<components["schemas"]["ResearchRuleEvidence"]>;
  duplicate: boolean;
  evaluation_id: (string) | (null);
  inventory: components["schemas"]["DailyInventoryView"];
  kind?: "EVALUATED";
  market_linkage?: (Array<(components["schemas"]["CapitalMarketDecision"]) | (components["schemas"]["MarketExceptionDecision"]) | (components["schemas"]["MarketLinkageDecision"])>) | (null);
  minute_target: (string) | (null);
  official_trade_date: (string) | (null);
  risk_action: components["schemas"]["DailyRiskAction"];
  risks: Array<components["schemas"]["DailyRiskState"]>;
  signals: Array<components["schemas"]["DailySignalState"]>;
};

export type LoopExecution = {
  attempt: components["schemas"]["LoopAttempt"];
  kind?: "EXECUTED";
};

export type LoopFillCosts = {
  commission_fen: number;
  fill_price_fen: number;
  notional_fen: number;
  quantity: number;
  quote_fen: number;
  side: "BUY" | "SELL";
  stamp_duty_fen: number;
  total_fees_fen: number;
  transfer_fee_fen: number;
};

export type LoopInitialLot = {
  acquired_trade_date: (string) | (null);
  bucket: "CORE" | "TACTICAL";
  cost_basis_fen: (number) | (null);
  evidence: string;
  lot_key: string;
  quantity: number;
  sellable_quantity: (number) | (null);
};

export type LoopLedgerLot = {
  acquired_trade_date: (string) | (null);
  bucket: "CORE" | "TACTICAL";
  cost_basis_fen: (number) | (null);
  lot_key: string;
  plan_version_id?: (string) | (null);
  quantity: number;
};

export type LoopMetrics = {
  blockers: Array<string>;
  cost_pnl_fen: (number) | (null);
  equity_change_fen: (number) | (null);
  final_equity_fen: (number) | (null);
  initial_equity_fen: (number) | (null);
  interval_return: (string) | (null);
  maximum_drawdown: (string) | (null);
  paid_fees_fen: number;
  realized_pnl_fen: (number) | (null);
  slippage_fen: number;
  turnover: (string) | (null);
  unrealized_pnl_fen: (number) | (null);
  valuation_valid: boolean;
};

export type LoopOpeningMark = {
  available_at: string;
  evidence: string;
  price_at: string;
  price_fen: number;
};

export type LoopPlanDiagnostic = {
  buy_rule_count: number;
  categories: Array<"MARKET_UNMET" | "QUALITATIVE_UNRESOLVED" | "PROCESSING_ERROR" | "DATA_UNAVAILABLE" | "EXECUTION_BLOCKED" | "NO_BUY_RULE" | "NO_EVALUATION" | "CONDITION_MET">;
  effective_trade_date: string;
  evaluation_count: number;
  examples: Array<components["schemas"]["LoopDiagnosticExample"]>;
  fill_count: (number) | (null);
  missing_count: number;
  review_status?: "PASSED";
  sampled: boolean;
  satisfied_count: number;
  source_id: string;
  unmet_count: number;
  version_id: string;
};

export type LoopPlanReview = {
  confirmed: true;
  content_hash: string;
  evidence: string;
  evidence_hash: string;
  reviewed_at: string;
  source_hashes: Array<string>;
};

export type LoopPlanTransition = {
  at: string;
  authority_id: (string) | (null);
  blocked_rule_ids?: Array<string>;
  closed_intent_ids?: Array<string>;
  context_mismatches?: Array<components["schemas"]["LoopAccountDiscrepancy"]>;
  from_version_id: string;
  kind: "REPLACED" | "CONTINUED" | "NO_AUTHORITY";
  version_id: (string) | (null);
};

export type LoopPlanVersion = {
  authored_at?: (string) | (null);
  authored_date?: (string) | (null);
  available_at: string;
  evidence_hash: string;
  information_cutoff: string;
  plan_hash: string;
  review: components["schemas"]["LoopPlanReview"];
  snapshot: (components["schemas"]["P3TradePlan"]) | (components["schemas"]["P2TradePlan"]) | (components["schemas"]["MarketExceptionTradePlan"]) | (components["schemas"]["MarketLinkedTradePlan"]) | (components["schemas"]["UnifiedTradePlan"]);
  source_hashes: Array<string>;
  version_id: string;
};

export type LoopReminder = {
  kind?: "REMINDED";
  reminder: components["schemas"]["CapturedReminder"];
};

export type LoopRequest = {
  cause_id: string;
  intent_id: string;
  kind?: "REQUESTED";
  ready_at: string;
  source_operation?: (components["schemas"]["ResearchSimulation"]) | (null);
};

export type LoopResponsePolicy = {
  fill_model?: "NEXT_ELIGIBLE_MINUTE_CLOSE";
  mode: "FOLLOW_REMINDERS" | "OBSERVE_ONLY" | "RECORDED_ACTIONS";
  response_delay_seconds?: number;
};

export type LoopResultingState = {
  account: components["schemas"]["LoopAccountState"];
  inventory: components["schemas"]["DailyInventoryView"];
  kind?: "STATE";
};

export type LoopValuation = {
  account_revision: number;
  accounting_cost_fen: (number) | (null);
  at: string;
  available_at: (string) | (null);
  blockers: Array<string>;
  cash_fen: (number) | (null);
  cost_pnl_fen: (number) | (null);
  equity_fen: (number) | (null);
  market_value_fen: (number) | (null);
  position_quantity: (number) | (null);
  price_at: (string) | (null);
  price_fen: (number) | (null);
  realized_pnl_fen: (number) | (null);
  unrealized_pnl_fen: (number) | (null);
  valuation_valid: boolean;
};

export type LoopValuationEvent = {
  kind?: "VALUATION";
  valuation: components["schemas"]["LoopValuation"];
};

export type ManualEventRiskUnknownReason = "NO_ACTIVE_PLAN" | "MISSING_CONFIRMATION" | "PLAN_CHANGED" | "EXPIRED";

export type ManualEventRiskView = {
  confirmedAt?: (string) | (null);
  expiresOn?: (string) | (null);
  planVersionId?: (string) | (null);
  reason?: (components["schemas"]["ManualEventRiskUnknownReason"]) | (null);
  revision: number;
  status: components["schemas"]["ManualEventRiskViewStatus"];
  symbol: string;
};

export type ManualEventRiskViewStatus = "UNKNOWN" | "CLEAR" | "RISK_PRESENT";

export type MarketExceptionDecision = {
  approval_binding: (components["schemas"]["ExceptionBinding"]) | (null);
  calculation: components["schemas"]["ExceptionCalculation"];
  confirmation: Array<components["schemas"]["UnifiedConditionEvidence"]>;
  consumed_hash: string;
  content_hash: string;
  decision_session: string;
  evidence_cutoff: string;
  evidence_hash: string;
  market: components["schemas"]["MarketRegimeEvidence"];
  quantity_rules: (components["schemas"]["MarketQuantityRules"]) | (null);
  rule_id: string;
  selection: components["schemas"]["ConfirmationSelection"];
  strength: (components["schemas"]["RelativeStrengthEvidence"]) | (null);
  version?: "market-linkage-evidence-v2";
};

export type MarketExceptionDecisionInput = {
  approval_binding: (components["schemas"]["ExceptionBinding"]) | (null);
  calculation: components["schemas"]["ExceptionCalculation"];
  confirmation: Array<components["schemas"]["UnifiedConditionEvidenceInput"]>;
  consumed_hash: string;
  content_hash: string;
  decision_session: string;
  evidence_cutoff: string;
  evidence_hash: string;
  market: components["schemas"]["MarketRegimeEvidenceInput"];
  quantity_rules: (components["schemas"]["MarketQuantityRules"]) | (null);
  rule_id: string;
  selection: components["schemas"]["ConfirmationSelection"];
  strength: (components["schemas"]["RelativeStrengthEvidenceInput"]) | (null);
  version?: "market-linkage-evidence-v2";
};

export type MarketExceptionDraftRule = {
  bucket: ("TACTICAL") | (null);
  condition: ((components["schemas"]["UnifiedPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRoute"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRoute"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGte"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAll"] & { type: "ALL" }) | (components["schemas"]["UnifiedAny"] & { type: "ANY" })) | (null);
  confirmation: ((components["schemas"]["OfficialDailyConfirmation"] & { kind: "OFFICIAL_DAILY_CLOSE" }) | (components["schemas"]["CompletedMinuteConfirmation"] & { kind: "COMPLETED_BAR_CLOSE" })) | (null);
  execution_window: ("NEXT_EXCHANGE_SESSION_ONLY") | (null);
  independent_signal: ((components["schemas"]["DailyIndependentEvent"] & { mode: "REVIEWED_INDEPENDENT_EVENT" }) | (components["schemas"]["UnifiedResetPolicy"] & { mode: "LATER_CLOSE_RESET_THEN_CONFIRM" }) | (components["schemas"]["OncePerRule"] & { mode: "ONCE_PER_RULE" }) | (components["schemas"]["AfterRuleCompleted"] & { mode: "AFTER_RULE_COMPLETED" })) | (null);
  invalidation: ("RISK_OR_REVIEWED_INVALIDATION") | (null);
  market_policy: (components["schemas"]["DraftExceptionPolicy"]) | (null);
  quantity_policy: (components["schemas"]["DraftQuantityPolicy"]) | (null);
  rule_id: (string) | (null);
  side: ("BUY") | (null);
  status: ("ENABLED") | (null);
  validity: (components["schemas"]["PlanActiveValidity"]) | (components["schemas"]["DailyValidity"]) | (null);
  zone: ("LOW_BUY") | (null);
};

export type MarketExceptionDraftRuleInput = {
  bucket: ("TACTICAL") | (null);
  condition: ((components["schemas"]["UnifiedPriceCompareInput"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatioInput"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatioInput"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompareInput"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequenceInput"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRouteInput"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRouteInput"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGteInput"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAllInput"] & { type: "ALL" }) | (components["schemas"]["UnifiedAnyInput"] & { type: "ANY" })) | (null);
  confirmation: ((components["schemas"]["OfficialDailyConfirmation"] & { kind: "OFFICIAL_DAILY_CLOSE" }) | (components["schemas"]["CompletedMinuteConfirmation"] & { kind: "COMPLETED_BAR_CLOSE" })) | (null);
  execution_window: ("NEXT_EXCHANGE_SESSION_ONLY") | (null);
  independent_signal: ((components["schemas"]["DailyIndependentEvent"] & { mode: "REVIEWED_INDEPENDENT_EVENT" }) | (components["schemas"]["UnifiedResetPolicyInput"] & { mode: "LATER_CLOSE_RESET_THEN_CONFIRM" }) | (components["schemas"]["OncePerRule"] & { mode: "ONCE_PER_RULE" }) | (components["schemas"]["AfterRuleCompleted"] & { mode: "AFTER_RULE_COMPLETED" })) | (null);
  invalidation: ("RISK_OR_REVIEWED_INVALIDATION") | (null);
  market_policy: (components["schemas"]["DraftExceptionPolicy"]) | (null);
  quantity_policy: (components["schemas"]["DraftQuantityPolicy"]) | (null);
  rule_id: (string) | (null);
  side: ("BUY") | (null);
  status: ("ENABLED") | (null);
  validity: (components["schemas"]["PlanActiveValidity"]) | (components["schemas"]["DailyValidity"]) | (null);
  zone: ("LOW_BUY") | (null);
};

export type MarketExceptionPlanDraft = {
  activation: ((components["schemas"]["DailyManualActivation"] & { mode: "MANUAL" }) | (components["schemas"]["DailyDayActivation"] & { mode: "TRADING_DAY" }) | (components["schemas"]["DailyRangeActivation"] & { mode: "DATE_RANGE" }) | (components["schemas"]["UnifiedFromDayActivation"] & { mode: "FROM_TRADING_DAY" })) | (null);
  alert_rules?: Array<components["schemas"]["UnifiedDraftAlertRule"]>;
  buy_lifecycle?: (components["schemas"]["DailyBuyLifecycle"]) | (null);
  execution_mode?: "CONDITION_PLAN";
  execution_policy: (components["schemas"]["UnifiedExecutionPolicy"]) | (null);
  execution_version?: "condition-plan-v3";
  levels: (components["schemas"]["UnifiedDraftLevels"]) | (null);
  market: "SSE" | "SZSE" | "BSE";
  metadata: components["schemas"]["DailyMetadata"];
  monitoring: (components["schemas"]["UnifiedMonitoring"]) | (null);
  name: string;
  ordinary_rules: Array<(components["schemas"]["MarketExceptionDraftRule"]) | (components["schemas"]["UnifiedDraftRule"])>;
  plan_id: string;
  position: components["schemas"]["UnifiedDraftPosition"];
  reference_market: (components["schemas"]["ReferenceMarketBinding"]) | (null);
  risk_branches: Array<(components["schemas"]["LinkedDraftRisk"]) | (components["schemas"]["FilledRouteRiskBranch"])>;
  schema_version?: 7;
  symbol: string;
  trading_rules?: components["schemas"]["DailyTradingRules"];
  version: number;
};

export type MarketExceptionPlanDraftInput = {
  activation: ((components["schemas"]["DailyManualActivation"] & { mode: "MANUAL" }) | (components["schemas"]["DailyDayActivation"] & { mode: "TRADING_DAY" }) | (components["schemas"]["DailyRangeActivation"] & { mode: "DATE_RANGE" }) | (components["schemas"]["UnifiedFromDayActivation"] & { mode: "FROM_TRADING_DAY" })) | (null);
  alert_rules?: Array<components["schemas"]["UnifiedDraftAlertRuleInput"]>;
  buy_lifecycle?: (components["schemas"]["DailyBuyLifecycle"]) | (null);
  execution_mode?: "CONDITION_PLAN";
  execution_policy: (components["schemas"]["UnifiedExecutionPolicy"]) | (null);
  execution_version?: "condition-plan-v3";
  levels: (components["schemas"]["UnifiedDraftLevels"]) | (null);
  market: "SSE" | "SZSE" | "BSE";
  metadata: components["schemas"]["DailyMetadata"];
  monitoring: (components["schemas"]["UnifiedMonitoring"]) | (null);
  name: string;
  ordinary_rules: Array<(components["schemas"]["MarketExceptionDraftRuleInput"]) | (components["schemas"]["UnifiedDraftRuleInput"])>;
  plan_id: string;
  position: components["schemas"]["UnifiedDraftPosition"];
  reference_market: (components["schemas"]["ReferenceMarketBinding"]) | (null);
  risk_branches: Array<(components["schemas"]["LinkedDraftRiskInput"]) | (components["schemas"]["FilledRouteRiskBranch"])>;
  schema_version?: 7;
  symbol: string;
  trading_rules?: components["schemas"]["DailyTradingRules"];
  version: number;
};

export type MarketExceptionPolicy = {
  base_confirmation: "S0";
  exception_policy: "REVIEW_PER_OCCURRENCE";
  exception_routes: components["schemas"]["ExceptionRoutes"];
  policy_version: "market-linkage-v2";
};

export type MarketExceptionRule = {
  bucket: "TACTICAL";
  condition: (components["schemas"]["UnifiedPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRoute"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRoute"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGte"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAll"] & { type: "ALL" }) | (components["schemas"]["UnifiedAny"] & { type: "ANY" });
  confirmation: components["schemas"]["OfficialDailyConfirmation"];
  execution_window: "NEXT_EXCHANGE_SESSION_ONLY";
  independent_signal: (components["schemas"]["DailyIndependentEvent"] & { mode: "REVIEWED_INDEPENDENT_EVENT" }) | (components["schemas"]["UnifiedResetPolicy"] & { mode: "LATER_CLOSE_RESET_THEN_CONFIRM" }) | (components["schemas"]["OncePerRule"] & { mode: "ONCE_PER_RULE" }) | (components["schemas"]["AfterRuleCompleted"] & { mode: "AFTER_RULE_COMPLETED" });
  invalidation: "RISK_OR_REVIEWED_INVALIDATION";
  market_policy: components["schemas"]["MarketExceptionPolicy"];
  quantity_policy: components["schemas"]["QuantityPolicy"];
  rule_id: string;
  side: "BUY";
  status: "ENABLED";
  validity: (components["schemas"]["PlanActiveValidity"]) | (components["schemas"]["DailyValidity"]);
  zone: "LOW_BUY";
};

export type MarketExceptionTradePlan = {
  activation: (components["schemas"]["DailyManualActivation"] & { mode: "MANUAL" }) | (components["schemas"]["DailyDayActivation"] & { mode: "TRADING_DAY" }) | (components["schemas"]["DailyRangeActivation"] & { mode: "DATE_RANGE" }) | (components["schemas"]["UnifiedFromDayActivation"] & { mode: "FROM_TRADING_DAY" });
  alert_rules?: Array<components["schemas"]["UnifiedAlertRule"]>;
  buy_lifecycle?: (components["schemas"]["DailyBuyLifecycle"]) | (null);
  execution_mode?: "CONDITION_PLAN";
  execution_policy: components["schemas"]["UnifiedExecutionPolicy"];
  execution_version?: "condition-plan-v3";
  levels: (components["schemas"]["UnifiedLevels"]) | (null);
  market: "SSE" | "SZSE" | "BSE";
  metadata: components["schemas"]["DailyMetadata"];
  monitoring: (components["schemas"]["UnifiedMonitoring"]) | (null);
  name: string;
  ordinary_rules: Array<(components["schemas"]["MarketExceptionRule"]) | (components["schemas"]["UnifiedRule"])>;
  plan_id: string;
  position: components["schemas"]["UnifiedPositionPolicy"];
  reference_market: components["schemas"]["ReferenceMarketBinding"];
  risk_branches: Array<(components["schemas"]["UnifiedRiskBranch"]) | (components["schemas"]["FilledRouteRiskBranch"])>;
  schema_version?: 7;
  symbol: string;
  trading_rules: components["schemas"]["DailyTradingRules"];
  version: number;
};

export type MarketIndexBar = {
  amount?: (string) | (null);
  bar_at: string;
  close_points: string;
  high_points: string;
  index_code: components["schemas"]["MarketIndexCode"];
  interval: components["schemas"]["MarketIndexInterval"];
  low_points: string;
  observed_at: string;
  open_points: string;
  provider_revision: number;
  source_kind: components["schemas"]["MarketIndexSourceKind"];
  volume?: (string) | (null);
};

export type MarketIndexBarPage = {
  hasMore: boolean;
  items?: Array<components["schemas"]["MarketIndexBarView"]>;
  limit: number;
  nextCursor: (string) | (null);
  snapshotHash: string;
};

export type MarketIndexBarView = {
  amount: (string) | (null);
  barAt: string;
  closePoints: string;
  highPoints: string;
  indexCode: components["schemas"]["MarketIndexCode"];
  interval: components["schemas"]["MarketIndexInterval"];
  lowPoints: string;
  observedAt: string;
  openPoints: string;
  providerRevision: number;
  sourceKind: components["schemas"]["MarketIndexSourceKind"];
  volume: (string) | (null);
};

export type MarketIndexCode = "000001.SH" | "399001.SZ" | "399107.SZ" | "399006.SZ" | "000688.SH" | "899050.BJ";

export type MarketIndexFactUnit = "POINTS" | "RATIO";

export type MarketIndexHealth = "LIVE" | "STALE" | "GAPPED" | "BLOCKED";

export type MarketIndexIndicatorFact = {
  comparison_value?: (string) | (null);
  formula_definition_hash: string;
  health?: "LIVE";
  input_cutoff: string;
  request: (components["schemas"]["SmaFactRequest"] & { formula_id: "SMA" }) | (components["schemas"]["SmaLookbackFactRequest"] & { formula_id: "SMA_LOOKBACK" }) | (components["schemas"]["ReturnFactRequest"] & { formula_id: "RETURN" });
  source_bar_hash: string;
  unit: components["schemas"]["MarketIndexFactUnit"];
  value: string;
};

export type MarketIndexInterval = "FIVE_MINUTE" | "OFFICIAL_DAILY";

export type MarketIndexIssueCode = "MISSING_FIVE_MINUTE_BAR" | "MISSING_OFFICIAL_DAILY_BAR" | "INSUFFICIENT_HISTORY" | "STALE_DATA" | "DUPLICATE_IDENTITY" | "GAPPED_SERIES" | "INDEX_IDENTITY_MISMATCH" | "FUTURE_DATA" | "INVALID_TIMESTAMP" | "NONCANONICAL_DECIMAL" | "INVALID_OHLC" | "FORMULA_MISMATCH" | "PROVIDER_UNAVAILABLE";

export type MarketIndexLatestAcquisition = {
  decisionCutoff: string;
  health: components["schemas"]["MarketIndexHealth"];
  issues: Array<components["schemas"]["MarketIndexIssueCode"]>;
  nextRetryAt: (string) | (null);
  observedAt: string;
};

export type MarketIndexOverviewData = {
  amount: (string) | (null);
  bars: Array<components["schemas"]["MarketIndexBarView"]>;
  closePoints: string;
  completedBucketAt: string;
  highPoints: string;
  lowPoints: string;
  observedAt: string;
  priorClosePoints: (string) | (null);
  sessionChangeRatio: (string) | (null);
  snapshotHash: string;
  sourceKind: components["schemas"]["MarketIndexSourceKind"];
};

export type MarketIndexOverviewItem = {
  board: components["schemas"]["Board"];
  data: (components["schemas"]["MarketIndexOverviewData"]) | (null);
  dataStatus: "CURRENT" | "INCOMPLETE" | "CACHED" | "EMPTY" | "UNVERIFIED";
  displayName: string;
  indexCode: components["schemas"]["MarketIndexCode"];
  latestAcquisition: (components["schemas"]["MarketIndexLatestAcquisition"]) | (null);
};

export type MarketIndexOverviewResponse = {
  indexes: Array<components["schemas"]["MarketIndexOverviewItem"]>;
  marketSession: components["schemas"]["MarketSessionView"];
  marketTurnover: (components["schemas"]["MarketTurnoverSummaryView"]) | (null);
  observedAt: string;
  runtimeGeneration: (string) | (null);
  schemaVersion?: 1;
  sequence: number;
};

export type MarketIndexSnapshot = {
  bar_set_hash: string;
  board: components["schemas"]["Board"];
  completed_bucket_at?: (string) | (null);
  decision_cutoff: string;
  display_name: string;
  fact_requests?: Array<(components["schemas"]["SmaFactRequest"] & { formula_id: "SMA" }) | (components["schemas"]["SmaLookbackFactRequest"] & { formula_id: "SMA_LOOKBACK" }) | (components["schemas"]["ReturnFactRequest"] & { formula_id: "RETURN" })>;
  five_minute_bars?: Array<components["schemas"]["MarketIndexBar"]>;
  formula_definition_hash: string;
  health: components["schemas"]["MarketIndexHealth"];
  index_code: components["schemas"]["MarketIndexCode"];
  indicator_facts?: Array<components["schemas"]["MarketIndexIndicatorFact"]>;
  issues?: Array<components["schemas"]["MarketIndexIssueCode"]>;
  latest_completed_five_minute?: (components["schemas"]["MarketIndexBar"]) | (null);
  mapping_version?: "board-index-map-v1";
  observed_at: string;
  official_daily_bars?: Array<components["schemas"]["MarketIndexBar"]>;
  prior_official_close_points?: (string) | (null);
  request_set_hash: string;
  revision: number;
  snapshot_hash: string;
};

export type MarketIndexSnapshotView = {
  board: components["schemas"]["Board"];
  closePoints: (string) | (null);
  completedBucketAt: (string) | (null);
  displayName: string;
  health: components["schemas"]["MarketIndexHealth"];
  indexCode: components["schemas"]["MarketIndexCode"];
  indicatorFacts: Array<(components["schemas"]["SmaIndicatorFactView"] & { formulaId: "SMA" }) | (components["schemas"]["SmaLookbackIndicatorFactView"] & { formulaId: "SMA_LOOKBACK" }) | (components["schemas"]["ReturnIndicatorFactView"] & { formulaId: "RETURN" })>;
  issues: Array<components["schemas"]["MarketIndexIssueCode"]>;
  mappedSymbolCount: number;
  mappingVersion: "board-index-map-v1";
  nextRetryAt?: (string) | (null);
  observedAt: string;
  priorClosePoints: (string) | (null);
  recoveryAttempts?: (number) | (null);
  revision: number;
  sessionChangeRatio: (string) | (null);
  snapshotHash: string;
};

export type MarketIndexSourceKind = "PROVISIONAL" | "OFFICIAL";

export type MarketLinkageDecision = {
  calculation: components["schemas"]["QuantityCalculation"];
  confirmation: Array<components["schemas"]["UnifiedConditionEvidence"]>;
  consumed_hash: string;
  content_hash: string;
  decision_session: string;
  evidence_cutoff: string;
  evidence_hash: string;
  market: components["schemas"]["MarketRegimeEvidence"];
  quantity_rules: (components["schemas"]["MarketQuantityRules"]) | (null);
  rule_id: string;
  selection: components["schemas"]["ConfirmationSelection"];
  strength: (components["schemas"]["RelativeStrengthEvidence"]) | (null);
  version?: "market-linkage-evidence-v1";
};

export type MarketLinkedDraftRule = {
  bucket: ("TACTICAL") | (null);
  condition: ((components["schemas"]["UnifiedPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRoute"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRoute"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGte"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAll"] & { type: "ALL" }) | (components["schemas"]["UnifiedAny"] & { type: "ANY" })) | (null);
  confirmation: ((components["schemas"]["OfficialDailyConfirmation"] & { kind: "OFFICIAL_DAILY_CLOSE" }) | (components["schemas"]["CompletedMinuteConfirmation"] & { kind: "COMPLETED_BAR_CLOSE" })) | (null);
  execution_window: ("NEXT_EXCHANGE_SESSION_ONLY") | (null);
  independent_signal: ((components["schemas"]["DailyIndependentEvent"] & { mode: "REVIEWED_INDEPENDENT_EVENT" }) | (components["schemas"]["UnifiedResetPolicy"] & { mode: "LATER_CLOSE_RESET_THEN_CONFIRM" }) | (components["schemas"]["OncePerRule"] & { mode: "ONCE_PER_RULE" }) | (components["schemas"]["AfterRuleCompleted"] & { mode: "AFTER_RULE_COMPLETED" })) | (null);
  invalidation: ("RISK_OR_REVIEWED_INVALIDATION") | (null);
  market_policy: (components["schemas"]["DraftMarketPolicy"]) | (null);
  quantity_policy: (components["schemas"]["DraftQuantityPolicy"]) | (null);
  rule_id: (string) | (null);
  side: ("BUY") | (null);
  status: ("ENABLED") | (null);
  validity: (components["schemas"]["PlanActiveValidity"]) | (components["schemas"]["DailyValidity"]) | (null);
  zone: ("LOW_BUY") | (null);
};

export type MarketLinkedDraftRuleInput = {
  bucket: ("TACTICAL") | (null);
  condition: ((components["schemas"]["UnifiedPriceCompareInput"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatioInput"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatioInput"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompareInput"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequenceInput"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRouteInput"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRouteInput"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGteInput"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAllInput"] & { type: "ALL" }) | (components["schemas"]["UnifiedAnyInput"] & { type: "ANY" })) | (null);
  confirmation: ((components["schemas"]["OfficialDailyConfirmation"] & { kind: "OFFICIAL_DAILY_CLOSE" }) | (components["schemas"]["CompletedMinuteConfirmation"] & { kind: "COMPLETED_BAR_CLOSE" })) | (null);
  execution_window: ("NEXT_EXCHANGE_SESSION_ONLY") | (null);
  independent_signal: ((components["schemas"]["DailyIndependentEvent"] & { mode: "REVIEWED_INDEPENDENT_EVENT" }) | (components["schemas"]["UnifiedResetPolicyInput"] & { mode: "LATER_CLOSE_RESET_THEN_CONFIRM" }) | (components["schemas"]["OncePerRule"] & { mode: "ONCE_PER_RULE" }) | (components["schemas"]["AfterRuleCompleted"] & { mode: "AFTER_RULE_COMPLETED" })) | (null);
  invalidation: ("RISK_OR_REVIEWED_INVALIDATION") | (null);
  market_policy: (components["schemas"]["DraftMarketPolicy"]) | (null);
  quantity_policy: (components["schemas"]["DraftQuantityPolicy"]) | (null);
  rule_id: (string) | (null);
  side: ("BUY") | (null);
  status: ("ENABLED") | (null);
  validity: (components["schemas"]["PlanActiveValidity"]) | (components["schemas"]["DailyValidity"]) | (null);
  zone: ("LOW_BUY") | (null);
};

export type MarketLinkedPlanDraft = {
  activation: ((components["schemas"]["DailyManualActivation"] & { mode: "MANUAL" }) | (components["schemas"]["DailyDayActivation"] & { mode: "TRADING_DAY" }) | (components["schemas"]["DailyRangeActivation"] & { mode: "DATE_RANGE" }) | (components["schemas"]["UnifiedFromDayActivation"] & { mode: "FROM_TRADING_DAY" })) | (null);
  alert_rules?: Array<components["schemas"]["UnifiedDraftAlertRule"]>;
  buy_lifecycle?: (components["schemas"]["DailyBuyLifecycle"]) | (null);
  execution_mode?: "CONDITION_PLAN";
  execution_policy: (components["schemas"]["UnifiedExecutionPolicy"]) | (null);
  execution_version?: "condition-plan-v2";
  levels: (components["schemas"]["UnifiedDraftLevels"]) | (null);
  market: "SSE" | "SZSE" | "BSE";
  metadata: components["schemas"]["DailyMetadata"];
  monitoring: (components["schemas"]["UnifiedMonitoring"]) | (null);
  name: string;
  ordinary_rules: Array<(components["schemas"]["MarketLinkedDraftRule"]) | (components["schemas"]["UnifiedDraftRule"])>;
  plan_id: string;
  position: components["schemas"]["UnifiedDraftPosition"];
  reference_market: (components["schemas"]["ReferenceMarketBinding"]) | (null);
  risk_branches: Array<(components["schemas"]["LinkedDraftRisk"]) | (components["schemas"]["FilledRouteRiskBranch"])>;
  schema_version?: 6;
  symbol: string;
  trading_rules?: components["schemas"]["DailyTradingRules"];
  version: number;
};

export type MarketLinkedPlanDraftInput = {
  activation: ((components["schemas"]["DailyManualActivation"] & { mode: "MANUAL" }) | (components["schemas"]["DailyDayActivation"] & { mode: "TRADING_DAY" }) | (components["schemas"]["DailyRangeActivation"] & { mode: "DATE_RANGE" }) | (components["schemas"]["UnifiedFromDayActivation"] & { mode: "FROM_TRADING_DAY" })) | (null);
  alert_rules?: Array<components["schemas"]["UnifiedDraftAlertRuleInput"]>;
  buy_lifecycle?: (components["schemas"]["DailyBuyLifecycle"]) | (null);
  execution_mode?: "CONDITION_PLAN";
  execution_policy: (components["schemas"]["UnifiedExecutionPolicy"]) | (null);
  execution_version?: "condition-plan-v2";
  levels: (components["schemas"]["UnifiedDraftLevels"]) | (null);
  market: "SSE" | "SZSE" | "BSE";
  metadata: components["schemas"]["DailyMetadata"];
  monitoring: (components["schemas"]["UnifiedMonitoring"]) | (null);
  name: string;
  ordinary_rules: Array<(components["schemas"]["MarketLinkedDraftRuleInput"]) | (components["schemas"]["UnifiedDraftRuleInput"])>;
  plan_id: string;
  position: components["schemas"]["UnifiedDraftPosition"];
  reference_market: (components["schemas"]["ReferenceMarketBinding"]) | (null);
  risk_branches: Array<(components["schemas"]["LinkedDraftRiskInput"]) | (components["schemas"]["FilledRouteRiskBranch"])>;
  schema_version?: 6;
  symbol: string;
  trading_rules?: components["schemas"]["DailyTradingRules"];
  version: number;
};

export type MarketLinkedRule = {
  bucket: "TACTICAL";
  condition: (components["schemas"]["UnifiedPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRoute"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRoute"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGte"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAll"] & { type: "ALL" }) | (components["schemas"]["UnifiedAny"] & { type: "ANY" });
  confirmation: components["schemas"]["OfficialDailyConfirmation"];
  execution_window: "NEXT_EXCHANGE_SESSION_ONLY";
  independent_signal: (components["schemas"]["DailyIndependentEvent"] & { mode: "REVIEWED_INDEPENDENT_EVENT" }) | (components["schemas"]["UnifiedResetPolicy"] & { mode: "LATER_CLOSE_RESET_THEN_CONFIRM" }) | (components["schemas"]["OncePerRule"] & { mode: "ONCE_PER_RULE" }) | (components["schemas"]["AfterRuleCompleted"] & { mode: "AFTER_RULE_COMPLETED" });
  invalidation: "RISK_OR_REVIEWED_INVALIDATION";
  market_policy: components["schemas"]["MarketPolicy"];
  quantity_policy: components["schemas"]["QuantityPolicy"];
  rule_id: string;
  side: "BUY";
  status: "ENABLED";
  validity: (components["schemas"]["PlanActiveValidity"]) | (components["schemas"]["DailyValidity"]);
  zone: "LOW_BUY";
};

export type MarketLinkedTradePlan = {
  activation: (components["schemas"]["DailyManualActivation"] & { mode: "MANUAL" }) | (components["schemas"]["DailyDayActivation"] & { mode: "TRADING_DAY" }) | (components["schemas"]["DailyRangeActivation"] & { mode: "DATE_RANGE" }) | (components["schemas"]["UnifiedFromDayActivation"] & { mode: "FROM_TRADING_DAY" });
  alert_rules?: Array<components["schemas"]["UnifiedAlertRule"]>;
  buy_lifecycle?: (components["schemas"]["DailyBuyLifecycle"]) | (null);
  execution_mode?: "CONDITION_PLAN";
  execution_policy: components["schemas"]["UnifiedExecutionPolicy"];
  execution_version?: "condition-plan-v2";
  levels: (components["schemas"]["UnifiedLevels"]) | (null);
  market: "SSE" | "SZSE" | "BSE";
  metadata: components["schemas"]["DailyMetadata"];
  monitoring: (components["schemas"]["UnifiedMonitoring"]) | (null);
  name: string;
  ordinary_rules: Array<(components["schemas"]["MarketLinkedRule"]) | (components["schemas"]["UnifiedRule"])>;
  plan_id: string;
  position: components["schemas"]["UnifiedPositionPolicy"];
  reference_market: components["schemas"]["ReferenceMarketBinding"];
  risk_branches: Array<(components["schemas"]["UnifiedRiskBranch"]) | (components["schemas"]["FilledRouteRiskBranch"])>;
  schema_version?: 6;
  symbol: string;
  trading_rules: components["schemas"]["DailyTradingRules"];
  version: number;
};

export type MarketPolicy = {
  base_confirmation: "S0";
  exception_policy: "BLOCK_P1";
  policy_version: "market-linkage-v1";
};

export type MarketQuantityRules = {
  article: string;
  board: components["schemas"]["Board"];
  effective_from: string;
  increment: number;
  minimum: number;
  published_on: string;
  source_url: string;
  version?: "cn-equity-buy-grid-2026-07-06";
};

export type MarketRegimeEvidence = {
  below_low20: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  below_ma20: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  below_ma60: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  broken: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  facts: components["schemas"]["LinkedIndexFacts"];
  falling_ma20: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  formula_version?: "market-linkage-v1";
  regime: "BROKEN" | "WEAK" | "NORMAL_TRANSITION" | "UNKNOWN";
  weak: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
};

export type MarketRegimeEvidenceInput = {
  below_low20: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  below_ma20: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  below_ma60: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  broken: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  facts: components["schemas"]["LinkedIndexFactsInput"];
  falling_ma20: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  formula_version?: "market-linkage-v1";
  regime: "BROKEN" | "WEAK" | "NORMAL_TRANSITION" | "UNKNOWN";
  weak: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
};

export type MarketSessionView = {
  calendarStatus: "KNOWN" | "UNKNOWN";
  displayTradeDate: (string) | (null);
  expectedBucketAt: (string) | (null);
  phase: "PREOPEN" | "OPEN" | "BREAK" | "CLOSED" | "UNKNOWN";
  sessionDate: string;
};

export type MarketTurnoverSummaryView = {
  benchmarkCodes: Array<components["schemas"]["MarketIndexCode"]>;
  changeAmount: string;
  completedBucketAt: string;
  currentAmount: string;
  estimateMethod: "LINEAR_COMPLETED_FIVE_MINUTE_BUCKETS";
  estimatedFullDayAmount: string;
  previousAmount: string;
};

export type MarketValueCap = {
  account_scope: "SIMULATION";
  cap_fen: number;
  currency: "CNY";
  mode: "MARKET_VALUE_CAP";
  policy_version: "capital-policy-v1";
  scope: "SYMBOL_CORE_AND_TACTICAL";
  valuation: "CURRENT_ADMITTED_QUOTE";
};

export type MinuteBar = {
  amount_yuan: string;
  bar_end: string;
  close_fen: number;
  high_fen: number;
  low_fen: number;
  open_fen: number;
  received_at: string;
  symbol: string;
  volume_shares: number;
};

export type MinuteCloseBelow = {
  price_fen: number;
  timeframe_minutes: 5;
  type: "MINUTE_CLOSE_BELOW";
};

export type MinuteCloseInRange = {
  high_fen: number;
  include_high: boolean;
  include_low: boolean;
  low_fen: number;
  timeframe_minutes: 5;
  type: "MINUTE_CLOSE_IN_RANGE";
};

export type MinutePriceThreshold = {
  field: "CLOSE" | "HIGH" | "LOW";
  operator: "GTE" | "LTE";
  price_fen: number;
  timeframe_minutes: 1;
  type: "MINUTE_PRICE_THRESHOLD";
};

export type MinuteVolumeToMeanGte = {
  history_scope: "CONTIGUOUS_TRADING_BARS";
  minimum_ratio: string;
  timeframe_minutes: 5;
  type: "MINUTE_VOLUME_TO_MEAN_GTE";
  window_bars: number;
};

export type MinuteVolumeToMeanGteInput = {
  history_scope: "CONTIGUOUS_TRADING_BARS";
  minimum_ratio: (number) | (string);
  timeframe_minutes: 5;
  type: "MINUTE_VOLUME_TO_MEAN_GTE";
  window_bars: number;
};

export type MissingInputCode = "COMPLETE_MINUTE_BAR" | "PREVIOUS_MINUTE_BAR" | "COMPLETE_5M_BAR" | "PREVIOUS_5M_BAR" | "COMPLETE_5M_BAR_WINDOW" | "ROLLING_VOLUME_WINDOW" | "SESSION_BARS" | "DAILY_INDICATORS" | "PROVISIONAL_DAILY_BAR" | "FIVE_MINUTE_INDICATORS" | "INDICATOR_VALUE" | "OFFICIAL_DAILY_CLOSE" | "TRADING_CALENDAR" | "DAILY_LIMIT" | "MANUAL_EVENT_RISK" | "INDEX_SNAPSHOT" | "INDEX_IDENTITY" | "INDEX_CUTOFF" | "INDEX_HEALTH" | "INDEX_FACT" | "INDEX_HISTORY" | "INDEX_FORMULA";

export type MonitorLoopReport = {
  authority_id: string;
  boundary: components["schemas"]["LoopEndBoundary"];
  capital_outcomes?: (Array<components["schemas"]["CapitalReplayOutcome"]>) | (null);
  cycle: components["schemas"]["LoopCycleSummary"];
  dataset_hash: string;
  event_count: number;
  event_set_hash: string;
  exception_outcomes?: (Array<components["schemas"]["ExceptionReplayOutcome"]>) | (null);
  exception_provenance?: (Array<"RECORDED_LOCAL" | "RESEARCH_SCENARIO">) | (null);
  exception_requests?: (Array<components["schemas"]["ExceptionExecutionRequestOutcome"]>) | (null);
  final_account: components["schemas"]["LoopAccountState"];
  final_inventory: components["schemas"]["DailyInventoryView"];
  final_valuation: components["schemas"]["LoopValuation"];
  input_hash: string;
  last_evidence_at: (string) | (null);
  last_valuation_at: string;
  metrics: components["schemas"]["LoopMetrics"];
  opening_valuation: components["schemas"]["LoopValuation"];
  plan_hash: string;
  report_hash: string;
  run_id: string;
  schema_version?: "backtest-report-v4";
  symbol: string;
};

export type NewsIn = {
  assetRelevance?: "direct" | "material" | "general" | "unverified" | "unrelated";
  publishedAt?: (string) | (null);
  publishedOn?: (string) | (null);
  source: string;
  summary?: (string) | (null);
  symbol: string;
  title: string;
};

export type NextStepCode = "WAIT_FOR_COMPLETE_BAR" | "WAIT_FOR_REQUIRED_DATA" | "WATCH_LOW_ZONE" | "WATCH_PRESSURE" | "REVIEW_BLOCKER" | "WAIT_FOR_OFFICIAL_CLOSE" | "WAIT_FOR_NEXT_TRADING_DAY" | "WAIT_FOR_SETTLEMENT" | "RECORD_CONFIRMED_FILL";

export type NextStepView = {
  code: components["schemas"]["NextStepCode"];
  notBefore?: (string) | (string) | (null);
  requiredInputs?: Array<components["schemas"]["MissingInputCode"]>;
};

export type NoEconomics = {
  mode: "NONE";
};

export type NotificationConfirmation = {
  confirmed: boolean;
  destinationId: string;
  destinationRevision: number;
  expectedRevision: number;
};

export type NotificationDestinationView = {
  alias: string;
  channel: "WEBHOOK" | "FEISHU" | "DINGTALK" | "WECOM" | "EMAIL" | "TELEGRAM" | "DISCORD";
  destinationId: string;
  destinationRevision: number;
};

export type NotificationTargetCreate = {
  alias: string;
  categories: Array<"TRADE" | "RISK" | "REMINDER">;
  channel: "WEBHOOK" | "FEISHU" | "DINGTALK" | "WECOM" | "EMAIL" | "TELEGRAM" | "DISCORD";
  destinationId: string;
  destinationRevision: number;
  enabled: boolean;
  symbols: Array<string>;
};

export type NotificationTargetPage = {
  destinations: Array<components["schemas"]["NotificationDestinationView"]>;
  externalEnabled: boolean;
  items: Array<components["schemas"]["NotificationTargetView"]>;
};

export type NotificationTargetUpdate = {
  alias: string;
  categories: Array<"TRADE" | "RISK" | "REMINDER">;
  channel: "WEBHOOK" | "FEISHU" | "DINGTALK" | "WECOM" | "EMAIL" | "TELEGRAM" | "DISCORD";
  destinationId: string;
  destinationRevision: number;
  enabled: boolean;
  expectedRevision: number;
  symbols: Array<string>;
};

export type NotificationTargetView = {
  alias: string;
  available: boolean;
  categories: Array<"TRADE" | "RISK" | "REMINDER">;
  channel: "WEBHOOK" | "FEISHU" | "DINGTALK" | "WECOM" | "EMAIL" | "TELEGRAM" | "DISCORD";
  destinationId: string;
  destinationRevision: number;
  enabled: boolean;
  revision: number;
  symbols: Array<string>;
  targetId: string;
};

export type NotificationTestResult = {
  reasonCode: string;
  status: string;
};

export type ObsoleteDailyAlertView = {
  acknowledgedAt: (string) | (null);
  createdAt: string;
  currentActionable?: false;
  dedupKey: string;
  evaluatedAt: string;
  eventId: string;
  messageText: string;
  name: string;
  payloadSchemaVersion?: "daily-plan-alert-v1";
  planHash: string;
  planId: string;
  planVersion: number;
  reason?: "DAILY_SIMULATION_LEGACY_DATA_UNSUPPORTED";
  revision: number;
  sequence: number;
  signalType: "BUY" | "SELL" | "RISK_EXIT";
  status?: "UNSUPPORTED";
  symbol: string;
  tradingDate: string;
};

export type OfficialCloseDiagnosticIdentityView = {
  formulaVersion: "ta-v1";
  kind: "OFFICIAL_CLOSE";
  officialTradeDate: string;
  planHash: string;
  symbol: string;
};

export type OfficialCloseEvaluationTarget = {
  kind?: "OFFICIAL_CLOSE";
  trade_date: string;
};

export type OfficialCloseTargetView = {
  kind: "OFFICIAL_CLOSE";
  tradeDate: string;
};

export type OfficialCloseView = {
  closeFen: number;
  receivedAt: string;
  tradeDate: string;
  volumeShares: number;
};

export type OfficialDailyConfirmation = {
  kind: "OFFICIAL_DAILY_CLOSE";
};

export type OncePerRule = {
  mode: "ONCE_PER_RULE";
};

export type OneMinuteConfirmation = {
  kind: "COMPLETED_BAR_CLOSE";
  timeframe_minutes: 1;
};

export type OpenCostCap = {
  account_scope: "SIMULATION";
  buy_cost_schedule: components["schemas"]["FeeSchedule"];
  cap_fen: number;
  currency: "CNY";
  mode: "OPEN_COST_CAP";
  policy_version: "capital-policy-v1";
  scope: "SYMBOL_CORE_AND_TACTICAL";
};

export type OpeningAccountFacts = {
  cash_fen: (components["schemas"]["OpeningFact_Annotated_int__FieldInfo_annotation_NoneType__required_True__metadata__Ge_ge_0___Le_le_9007199254740991_____"]) | (null);
  inventory_quantity: (components["schemas"]["OpeningFact_Annotated_int__FieldInfo_annotation_NoneType__required_True__metadata__Ge_ge_0___Le_le_9007199254740991___MultipleOf_multiple_of_100_____"]) | (null);
  lots: Array<components["schemas"]["OpeningLotFacts"]>;
  snapshot_at: (components["schemas"]["OpeningFact_Annotated_datetime__BeforeValidator__AfterValidator__"]) | (null);
};

export type OpeningFact_Annotated_Decimal__BeforeValidator__FieldInfo_annotation_NoneType__required_True__metadata__Ge_ge_0___Le_le_9007199254740991____PydanticGeneralMetadata_allow_inf_nan_False_____ = {
  end: number;
  excerpt: string;
  start: number;
  value: string;
};

export type OpeningFact_Annotated_datetime__BeforeValidator__AfterValidator__ = {
  end: number;
  excerpt: string;
  start: number;
  value: string;
};

export type OpeningFact_Annotated_int__FieldInfo_annotation_NoneType__required_True__metadata__Ge_ge_0___Le_le_9007199254740991___MultipleOf_multiple_of_100_____ = {
  end: number;
  excerpt: string;
  start: number;
  value: number;
};

export type OpeningFact_Annotated_int__FieldInfo_annotation_NoneType__required_True__metadata__Ge_ge_0___Le_le_9007199254740991_____ = {
  end: number;
  excerpt: string;
  start: number;
  value: number;
};

export type OpeningFact_Annotated_int__FieldInfo_annotation_NoneType__required_True__metadata__Gt_gt_0___Le_le_9007199254740991___MultipleOf_multiple_of_100_____ = {
  end: number;
  excerpt: string;
  start: number;
  value: number;
};

export type OpeningFact_Literal__CORE____TACTICAL___ = {
  end: number;
  excerpt: string;
  start: number;
  value: "CORE" | "TACTICAL";
};

export type OpeningFact_date_ = {
  end: number;
  excerpt: string;
  start: number;
  value: string;
};

export type OpeningLotFacts = {
  acquired_trade_date: (components["schemas"]["OpeningFact_date_"]) | (null);
  bucket: (components["schemas"]["OpeningFact_Literal__CORE____TACTICAL___"]) | (null);
  lot_key: string;
  quantity: components["schemas"]["OpeningFact_Annotated_int__FieldInfo_annotation_NoneType__required_True__metadata__Gt_gt_0___Le_le_9007199254740991___MultipleOf_multiple_of_100_____"];
  sellable_quantity: (components["schemas"]["OpeningFact_Annotated_int__FieldInfo_annotation_NoneType__required_True__metadata__Ge_ge_0___Le_le_9007199254740991___MultipleOf_multiple_of_100_____"]) | (null);
  unit_cost_yuan: (components["schemas"]["OpeningFact_Annotated_Decimal__BeforeValidator__FieldInfo_annotation_NoneType__required_True__metadata__Ge_ge_0___Le_le_9007199254740991____PydanticGeneralMetadata_allow_inf_nan_False_____"]) | (null);
};

export type OpeningLotReference = {
  kind?: "OPENING";
  lot_key: string;
};

export type OperationKind = "PLAN_EXTRACTION" | "AI_PROVIDER_TEST";

export type OperationReceipt = {
  kind: components["schemas"]["OperationKind"];
  operationId: string;
  status: "QUEUED";
  submittedAt: string;
};

export type OrdinaryRiskCloseObservation = {
  below: boolean;
  blockers: Array<string>;
  breach_trade_date_after: (string) | (null);
  breach_trade_date_before: (string) | (null);
  close_date: string;
  close_fen: string;
  confirmation_close_used: boolean;
  current_basis_id: (string) | (null);
  entry_route_index?: (number) | (null);
  expected_second_close_date: (string) | (null);
  kind: "ORDINARY_TECHNICAL";
  latched_basis_id: (string) | (null);
  risk_comparison: "LT" | "LTE";
  risk_identity: string;
  risk_line_fen: number;
  second_close_date_after: (string) | (null);
  second_close_date_before: (string) | (null);
  status_after: "CLEAR" | "PENDING" | "OBSERVATION" | "CONFIRMED";
  status_before: "CLEAR" | "PENDING" | "OBSERVATION";
};

export type P2DraftRule = {
  bucket: ("TACTICAL") | (null);
  condition: ((components["schemas"]["UnifiedPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRoute"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRoute"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGte"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAll"] & { type: "ALL" }) | (components["schemas"]["UnifiedAny"] & { type: "ANY" })) | (null);
  confirmation: ((components["schemas"]["OfficialDailyConfirmation"] & { kind: "OFFICIAL_DAILY_CLOSE" }) | (components["schemas"]["CompletedMinuteConfirmation"] & { kind: "COMPLETED_BAR_CLOSE" })) | (null);
  execution_window: ("NEXT_EXCHANGE_SESSION_ONLY") | (null);
  independent_signal: ((components["schemas"]["DailyIndependentEvent"] & { mode: "REVIEWED_INDEPENDENT_EVENT" }) | (components["schemas"]["UnifiedResetPolicy"] & { mode: "LATER_CLOSE_RESET_THEN_CONFIRM" }) | (components["schemas"]["OncePerRule"] & { mode: "ONCE_PER_RULE" }) | (components["schemas"]["AfterRuleCompleted"] & { mode: "AFTER_RULE_COMPLETED" })) | (null);
  invalidation: ("RISK_OR_REVIEWED_INVALIDATION") | (null);
  market_policy: (components["schemas"]["DraftExceptionPolicy"]) | (null);
  pretrade_policy: (components["schemas"]["DraftPretradePolicy"]) | (null);
  quantity_policy: (components["schemas"]["DraftQuantityPolicy"]) | (components["schemas"]["DraftDerivedQuantityPolicy"]) | (null);
  rule_id: (string) | (null);
  side: ("BUY") | (null);
  status: ("ENABLED") | (null);
  validity: (components["schemas"]["PlanActiveValidity"]) | (components["schemas"]["DailyValidity"]) | (null);
  zone: ("LOW_BUY") | (null);
};

export type P2DraftRuleInput = {
  bucket: ("TACTICAL") | (null);
  condition: ((components["schemas"]["UnifiedPriceCompareInput"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatioInput"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatioInput"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompareInput"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequenceInput"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRouteInput"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRouteInput"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGteInput"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAllInput"] & { type: "ALL" }) | (components["schemas"]["UnifiedAnyInput"] & { type: "ANY" })) | (null);
  confirmation: ((components["schemas"]["OfficialDailyConfirmation"] & { kind: "OFFICIAL_DAILY_CLOSE" }) | (components["schemas"]["CompletedMinuteConfirmation"] & { kind: "COMPLETED_BAR_CLOSE" })) | (null);
  execution_window: ("NEXT_EXCHANGE_SESSION_ONLY") | (null);
  independent_signal: ((components["schemas"]["DailyIndependentEvent"] & { mode: "REVIEWED_INDEPENDENT_EVENT" }) | (components["schemas"]["UnifiedResetPolicyInput"] & { mode: "LATER_CLOSE_RESET_THEN_CONFIRM" }) | (components["schemas"]["OncePerRule"] & { mode: "ONCE_PER_RULE" }) | (components["schemas"]["AfterRuleCompleted"] & { mode: "AFTER_RULE_COMPLETED" })) | (null);
  invalidation: ("RISK_OR_REVIEWED_INVALIDATION") | (null);
  market_policy: (components["schemas"]["DraftExceptionPolicy"]) | (null);
  pretrade_policy: (components["schemas"]["DraftPretradePolicyInput"]) | (null);
  quantity_policy: (components["schemas"]["DraftQuantityPolicy"]) | (components["schemas"]["DraftDerivedQuantityPolicy"]) | (null);
  rule_id: (string) | (null);
  side: ("BUY") | (null);
  status: ("ENABLED") | (null);
  validity: (components["schemas"]["PlanActiveValidity"]) | (components["schemas"]["DailyValidity"]) | (null);
  zone: ("LOW_BUY") | (null);
};

export type P2EconomicsContext = {
  entry_fen: (number) | (null);
  policy: (components["schemas"]["NoEconomics"] & { mode: "NONE" }) | (components["schemas"]["EconomicsPreview"] & { mode: "PREVIEW_ONLY" }) | (components["schemas"]["RequiredEconomics"] & { mode: "REQUIRED" });
  session: string;
  symbol: string;
};

export type P2PlanDraft = {
  activation: ((components["schemas"]["DailyManualActivation"] & { mode: "MANUAL" }) | (components["schemas"]["DailyDayActivation"] & { mode: "TRADING_DAY" }) | (components["schemas"]["DailyRangeActivation"] & { mode: "DATE_RANGE" }) | (components["schemas"]["UnifiedFromDayActivation"] & { mode: "FROM_TRADING_DAY" })) | (null);
  alert_rules?: Array<components["schemas"]["UnifiedDraftAlertRule"]>;
  buy_lifecycle?: (components["schemas"]["DailyBuyLifecycle"]) | (null);
  execution_mode?: "CONDITION_PLAN";
  execution_policy: (components["schemas"]["UnifiedExecutionPolicy"]) | (null);
  execution_version?: "condition-plan-v4";
  levels: (components["schemas"]["UnifiedDraftLevels"]) | (null);
  market: "SSE" | "SZSE" | "BSE";
  metadata: components["schemas"]["DailyMetadata"];
  monitoring: (components["schemas"]["UnifiedMonitoring"]) | (null);
  name: string;
  ordinary_rules: Array<(components["schemas"]["P2DraftRule"]) | (components["schemas"]["UnifiedDraftRule"])>;
  plan_id: string;
  position: components["schemas"]["UnifiedDraftPosition"];
  reference_market: (components["schemas"]["ReferenceMarketBinding"]) | (null);
  risk_branches: Array<(components["schemas"]["LinkedDraftRisk"]) | (components["schemas"]["FilledRouteRiskBranch"])>;
  schema_version?: 8;
  symbol: string;
  trading_rules?: components["schemas"]["DailyTradingRules"];
  version: number;
};

export type P2PlanDraftInput = {
  activation: ((components["schemas"]["DailyManualActivation"] & { mode: "MANUAL" }) | (components["schemas"]["DailyDayActivation"] & { mode: "TRADING_DAY" }) | (components["schemas"]["DailyRangeActivation"] & { mode: "DATE_RANGE" }) | (components["schemas"]["UnifiedFromDayActivation"] & { mode: "FROM_TRADING_DAY" })) | (null);
  alert_rules?: Array<components["schemas"]["UnifiedDraftAlertRuleInput"]>;
  buy_lifecycle?: (components["schemas"]["DailyBuyLifecycle"]) | (null);
  execution_mode?: "CONDITION_PLAN";
  execution_policy: (components["schemas"]["UnifiedExecutionPolicy"]) | (null);
  execution_version?: "condition-plan-v4";
  levels: (components["schemas"]["UnifiedDraftLevels"]) | (null);
  market: "SSE" | "SZSE" | "BSE";
  metadata: components["schemas"]["DailyMetadata"];
  monitoring: (components["schemas"]["UnifiedMonitoring"]) | (null);
  name: string;
  ordinary_rules: Array<(components["schemas"]["P2DraftRuleInput"]) | (components["schemas"]["UnifiedDraftRuleInput"])>;
  plan_id: string;
  position: components["schemas"]["UnifiedDraftPosition"];
  reference_market: (components["schemas"]["ReferenceMarketBinding"]) | (null);
  risk_branches: Array<(components["schemas"]["LinkedDraftRiskInput"]) | (components["schemas"]["FilledRouteRiskBranch"])>;
  schema_version?: 8;
  symbol: string;
  trading_rules?: components["schemas"]["DailyTradingRules"];
  version: number;
};

export type P2PreviewCommand = {
  occurrenceId?: (string) | (null);
  planVersionId: string;
  proposedQuantity?: (number) | (null);
  ruleId: string;
};

export type P2PreviewView = {
  authorityGranted?: false;
  computedAt: string;
  economics: components["schemas"]["EconomicsResult"];
  evidence: components["schemas"]["FrozenPretrade"];
  planVersionId: string;
  quantity: (number) | (null);
  ruleId: string;
};

export type P2Rule = {
  bucket: "TACTICAL";
  condition: (components["schemas"]["UnifiedPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRoute"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRoute"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGte"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAll"] & { type: "ALL" }) | (components["schemas"]["UnifiedAny"] & { type: "ANY" });
  confirmation: components["schemas"]["OfficialDailyConfirmation"];
  execution_window: "NEXT_EXCHANGE_SESSION_ONLY";
  independent_signal: (components["schemas"]["DailyIndependentEvent"] & { mode: "REVIEWED_INDEPENDENT_EVENT" }) | (components["schemas"]["UnifiedResetPolicy"] & { mode: "LATER_CLOSE_RESET_THEN_CONFIRM" }) | (components["schemas"]["OncePerRule"] & { mode: "ONCE_PER_RULE" }) | (components["schemas"]["AfterRuleCompleted"] & { mode: "AFTER_RULE_COMPLETED" });
  invalidation: "RISK_OR_REVIEWED_INVALIDATION";
  market_policy: components["schemas"]["MarketExceptionPolicy"];
  pretrade_policy: components["schemas"]["PretradePolicy"];
  quantity_policy: (components["schemas"]["QuantityPolicy"] & { mode: "MARKET_FACTOR" }) | (components["schemas"]["DerivedQuantityPolicy"] & { mode: "DERIVED_MARKET_FACTOR" });
  rule_id: string;
  side: "BUY";
  status: "ENABLED";
  validity: (components["schemas"]["PlanActiveValidity"]) | (components["schemas"]["DailyValidity"]);
  zone: "LOW_BUY";
};

export type P2TradePlan = {
  activation: (components["schemas"]["DailyManualActivation"] & { mode: "MANUAL" }) | (components["schemas"]["DailyDayActivation"] & { mode: "TRADING_DAY" }) | (components["schemas"]["DailyRangeActivation"] & { mode: "DATE_RANGE" }) | (components["schemas"]["UnifiedFromDayActivation"] & { mode: "FROM_TRADING_DAY" });
  alert_rules?: Array<components["schemas"]["UnifiedAlertRule"]>;
  buy_lifecycle?: (components["schemas"]["DailyBuyLifecycle"]) | (null);
  execution_mode?: "CONDITION_PLAN";
  execution_policy: components["schemas"]["UnifiedExecutionPolicy"];
  execution_version?: "condition-plan-v4";
  levels: (components["schemas"]["UnifiedLevels"]) | (null);
  market: "SSE" | "SZSE" | "BSE";
  metadata: components["schemas"]["DailyMetadata"];
  monitoring: (components["schemas"]["UnifiedMonitoring"]) | (null);
  name: string;
  ordinary_rules: Array<(components["schemas"]["P2Rule"]) | (components["schemas"]["UnifiedRule"])>;
  plan_id: string;
  position: components["schemas"]["UnifiedPositionPolicy"];
  reference_market: components["schemas"]["ReferenceMarketBinding"];
  risk_branches: Array<(components["schemas"]["UnifiedRiskBranch"]) | (components["schemas"]["FilledRouteRiskBranch"])>;
  schema_version?: 8;
  symbol: string;
  trading_rules: components["schemas"]["DailyTradingRules"];
  version: number;
};

export type P3PlanDraft = {
  activation: ((components["schemas"]["DailyManualActivation"] & { mode: "MANUAL" }) | (components["schemas"]["DailyDayActivation"] & { mode: "TRADING_DAY" }) | (components["schemas"]["DailyRangeActivation"] & { mode: "DATE_RANGE" }) | (components["schemas"]["UnifiedFromDayActivation"] & { mode: "FROM_TRADING_DAY" })) | (null);
  alert_rules?: Array<components["schemas"]["UnifiedDraftAlertRule"]>;
  buy_lifecycle?: (components["schemas"]["DailyBuyLifecycle"]) | (null);
  execution_mode?: "CONDITION_PLAN";
  execution_policy: (components["schemas"]["UnifiedExecutionPolicy"]) | (null);
  execution_version?: "condition-plan-v5";
  levels: (components["schemas"]["UnifiedDraftLevels"]) | (null);
  market: "SSE" | "SZSE" | "BSE";
  metadata: components["schemas"]["DailyMetadata"];
  monitoring: (components["schemas"]["UnifiedMonitoring"]) | (null);
  name: string;
  ordinary_rules: Array<(components["schemas"]["P2DraftRule"]) | (components["schemas"]["UnifiedDraftRule"])>;
  plan_id: string;
  position: components["schemas"]["DraftP3Position"];
  reference_market: (components["schemas"]["ReferenceMarketBinding"]) | (null);
  risk_branches: Array<(components["schemas"]["LinkedDraftRisk"]) | (components["schemas"]["FilledRouteRiskBranch"])>;
  schema_version?: 9;
  symbol: string;
  trading_rules?: components["schemas"]["DailyTradingRules"];
  version: number;
};

export type P3PlanDraftInput = {
  activation: ((components["schemas"]["DailyManualActivation"] & { mode: "MANUAL" }) | (components["schemas"]["DailyDayActivation"] & { mode: "TRADING_DAY" }) | (components["schemas"]["DailyRangeActivation"] & { mode: "DATE_RANGE" }) | (components["schemas"]["UnifiedFromDayActivation"] & { mode: "FROM_TRADING_DAY" })) | (null);
  alert_rules?: Array<components["schemas"]["UnifiedDraftAlertRuleInput"]>;
  buy_lifecycle?: (components["schemas"]["DailyBuyLifecycle"]) | (null);
  execution_mode?: "CONDITION_PLAN";
  execution_policy: (components["schemas"]["UnifiedExecutionPolicy"]) | (null);
  execution_version?: "condition-plan-v5";
  levels: (components["schemas"]["UnifiedDraftLevels"]) | (null);
  market: "SSE" | "SZSE" | "BSE";
  metadata: components["schemas"]["DailyMetadata"];
  monitoring: (components["schemas"]["UnifiedMonitoring"]) | (null);
  name: string;
  ordinary_rules: Array<(components["schemas"]["P2DraftRuleInput"]) | (components["schemas"]["UnifiedDraftRuleInput"])>;
  plan_id: string;
  position: components["schemas"]["DraftP3PositionInput"];
  reference_market: (components["schemas"]["ReferenceMarketBinding"]) | (null);
  risk_branches: Array<(components["schemas"]["LinkedDraftRiskInput"]) | (components["schemas"]["FilledRouteRiskBranch"])>;
  schema_version?: 9;
  symbol: string;
  trading_rules?: components["schemas"]["DailyTradingRules"];
  version: number;
};

export type P3Position = {
  allocation_evidence?: (string) | (null);
  allocation_provenance?: ("EXISTING_CONFIRMED" | "PROPOSED") | (null);
  core_target_qty?: (number) | (null);
  limit: (components["schemas"]["CapitalOnlyLimit"] & { mode: "CAPITAL_ONLY" }) | (components["schemas"]["CombinedCapitalLimit"] & { mode: "QUANTITY_AND_CAPITAL" });
  tactical_target_qty?: (number) | (null);
};

export type P3TradePlan = {
  activation: (components["schemas"]["DailyManualActivation"] & { mode: "MANUAL" }) | (components["schemas"]["DailyDayActivation"] & { mode: "TRADING_DAY" }) | (components["schemas"]["DailyRangeActivation"] & { mode: "DATE_RANGE" }) | (components["schemas"]["UnifiedFromDayActivation"] & { mode: "FROM_TRADING_DAY" });
  alert_rules?: Array<components["schemas"]["UnifiedAlertRule"]>;
  buy_lifecycle?: (components["schemas"]["DailyBuyLifecycle"]) | (null);
  execution_mode?: "CONDITION_PLAN";
  execution_policy: components["schemas"]["UnifiedExecutionPolicy"];
  execution_version?: "condition-plan-v5";
  levels: (components["schemas"]["UnifiedLevels"]) | (null);
  market: "SSE" | "SZSE" | "BSE";
  metadata: components["schemas"]["DailyMetadata"];
  monitoring: (components["schemas"]["UnifiedMonitoring"]) | (null);
  name: string;
  ordinary_rules: Array<(components["schemas"]["P2Rule"]) | (components["schemas"]["UnifiedRule"])>;
  plan_id: string;
  position: components["schemas"]["P3Position"];
  reference_market: components["schemas"]["ReferenceMarketBinding"];
  risk_branches: Array<(components["schemas"]["UnifiedRiskBranch"]) | (components["schemas"]["FilledRouteRiskBranch"])>;
  schema_version?: 9;
  symbol: string;
  trading_rules: components["schemas"]["DailyTradingRules"];
  version: number;
};

export type PlanActivationCommand = {
  contentHash?: (string) | (null);
  expectedRevision: number;
  planVersionId: string;
  reviewEvidenceHash?: (string) | (null);
  reviewId?: (string) | (null);
  reviewRevision?: (number) | (null);
  sourceHash?: (string) | (null);
};

export type PlanActiveValidity = {
  mode: "PLAN_ACTIVE";
};

export type PlanCalendarCommand = {
  contentHash: string;
  planVersionId: string;
};

export type PlanCalendarReceipt = {
  asOf: string;
  exchange: "SSE" | "SZSE" | "BSE";
  firstOpen: string;
  nextOpen: string;
  planVersionId: string;
  previousOpen: string;
  source: "CACHE" | "PROVIDER";
  symbol: string;
};

export type PlanCandidateReview = {
  account_context?: (components["schemas"]["UpdateAccountContext"]) | (null);
  available_at: (string) | (null);
  bindings: Array<components["schemas"]["SourceBoundField"]>;
  changes?: Array<components["schemas"]["PlanChange"]>;
  draft: (components["schemas"]["P3PlanDraft"] & { schema_version: 9 }) | (components["schemas"]["P2PlanDraft"] & { schema_version: 8 }) | (components["schemas"]["MarketExceptionPlanDraft"] & { schema_version: 7 }) | (components["schemas"]["MarketLinkedPlanDraft"] & { schema_version: 6 }) | (components["schemas"]["UnifiedPlanDraft"] & { schema_version: 5 });
  issues: Array<string>;
  schema_version?: "monitor-loop-candidate-evidence-v1";
  source_hash: string;
  source_id: string;
};

export type PlanChange = {
  action: "ADD" | "MODIFY" | "REVOKE" | "RETAIN";
  after: components["schemas"]["JsonValue"];
  before: components["schemas"]["JsonValue"];
  clause_ids: Array<string>;
  rule_id: (string) | (null);
  target: string;
};

export type PlanDeactivationCommand = {
  expectedRevision: number;
  symbol: string;
};

export type PlanDraftCommand = {
  basePlanVersionId?: (string) | (null);
  dailyMapping?: (components["schemas"]["DailyMapping"]) | (null);
  expectedRevision: number;
  extractionId?: (string) | (null);
  mapping?: (components["schemas"]["PlanMappingView"]) | (null);
  planJson: string;
  researchImportId?: (string) | (null);
  reviewIssues?: Array<components["schemas"]["DraftReviewIssue"]>;
  sourceText: string;
};

export type PlanExtractionCommand = {
  expectedRevision: number;
  providerId: string;
  researchImportId?: (string) | (null);
  sourceText: string;
};

export type PlanExtractionOperationStatus = "QUEUED" | "RUNNING" | "SUCCEEDED" | "INVALID_OUTPUT" | "PROVIDER_ERROR" | "CANCELLED";

export type PlanExtractionView = {
  assumptions?: Array<components["schemas"]["ExtractionIssue"]>;
  completedAt?: (string) | (null);
  dailyMapping?: (components["schemas"]["DailyMapping"]) | (null);
  diagnosticStatus?: ("RECORDED" | "WRITE_FAILED") | (null);
  draftPlanJson?: (string) | (null);
  evidence?: Array<components["schemas"]["FieldEvidence"]>;
  id: string;
  mapping?: (components["schemas"]["PlanMappingView"]) | (null);
  model?: (string) | (null);
  promptVersion?: (string) | (null);
  providerId: string;
  sourceCoverage?: (components["schemas"]["SourceCoverageSummaryView"]) | (null);
  sourceTextSha256?: (string) | (null);
  startedAt?: (string) | (null);
  status: components["schemas"]["PlanExtractionOperationStatus"];
  submittedAt: string;
  unmappedText?: Array<components["schemas"]["UnmappedText"]>;
  usage?: (components["schemas"]["AIUsageView"]) | (null);
  validationIssues?: Array<components["schemas"]["ValidationIssue"]>;
  warnings?: Array<components["schemas"]["ExtractionIssue"]>;
};

export type PlanInputCommand = {
  asOfTradeDate: string;
  coreQty?: (number) | (null);
  costFen?: (number) | (null);
  currentQty: number;
  inventoryRevision: (number) | (null);
  maxQty: number;
  modelBindingHash: string;
  positionSource: "REGISTERED" | "MANUAL";
  providerId: string;
  reportHash: string;
  reportId: string;
  tacticalQty?: (number) | (null);
  templateVersion: "cn-daily-plan-v1";
};

export type PlanMappingView = {
  fieldBindings?: Array<components["schemas"]["FieldBindingView"]>;
  mappingVersion?: "plan-mapping-v1" | "plan-mapping-v2";
  sourceClauses: Array<components["schemas"]["SourceClauseView"]>;
  sourceProcessing?: (components["schemas"]["SourceProcessingView"]) | (null);
  userSupplements?: Array<components["schemas"]["UserSupplementView"]>;
};

export type PlanReviewConfirmationCommand = {
  contentHash: string;
  coverageEvidenceHash?: (string) | (null);
  coverageRulesVersion?: (string) | (null);
  expectedRevision: number;
  planVersionId: string;
  resolutions?: Array<components["schemas"]["PlanReviewResolution"]>;
  reviewEvidenceHash: string;
  sourceHash: string;
};

export type PlanReviewConfirmationView = {
  canActivate: boolean;
  confirmedAt: (string) | (null);
  contentHash: string;
  planVersionId: string;
  reviewEvidenceHash: string;
  reviewId: (string) | (null);
  revision: number;
  sourceHash: string;
  unresolvedIssues?: Array<components["schemas"]["RequiredReviewIssueView"]>;
};

export type PlanReviewResolution = {
  bindingPath?: (string) | (null);
  issueId: string;
  resolution: components["schemas"]["ReviewResolutionKind"];
  supplementId?: (string) | (null);
};

export type PlanScopeView = {
  activationRevision: number;
  dataCutoff: (string) | (null);
  kind: "PLAN";
  nextRetryAt: (string) | (null);
  planFamily: "LEGACY_LOW_BUY" | "EXPLICIT_RULES" | "CONDITION_PLAN";
  planHash: string;
  planVersionId: string;
  progress: components["schemas"]["ScopeProgressView"];
  readOnly: boolean;
  reasonCode: ("RUNTIME_STARTING" | "RUNTIME_STOPPING" | "RUNTIME_STOPPED" | "RUNTIME_FAULT" | "COORDINATOR_STALLED" | "STORAGE_UNAVAILABLE" | "BEFORE_FIRST_MINUTE" | "SESSION_BREAK" | "SESSION_CLOSED" | "NO_ACTIVE_PLANS" | "AWAITING_FIRST_EVALUATION" | "CALENDAR_UNKNOWN" | "REFERENCE_PENDING" | "COVERAGE_INCOMPLETE" | "CLOSE_PENDING" | "PUBLICATION_PENDING" | "PROVIDER_UNAVAILABLE" | "RATE_LIMITED" | "CREDENTIAL_MISSING" | "PERMISSION_DENIED" | "SEMANTICS_INCOMPATIBLE" | "CONFIGURATION_INVALID" | "HISTORY_UNAVAILABLE" | "STATE_UNAVAILABLE" | "GENERATION_CHANGED" | "NEEDS_RESTART" | "LEGACY_PLANS_REQUIRE_REVIEW" | "INTERRUPTION_REVIEW_REQUIRED" | "SCOPED_DEPENDENCY_FAILURE") | (null);
  requiredTarget: ((components["schemas"]["IntradayTargetView"] & { kind: "INTRADAY" }) | (components["schemas"]["OfficialCloseTargetView"] & { kind: "OFFICIAL_CLOSE" })) | (null);
  scopeKey: string;
  status: "WAITING" | "RECOVERING" | "READY" | "BLOCKED";
  symbol: string;
};

export type PlanUpdateExtractionOutput = {
  account_context?: (components["schemas"]["UpdateAccountContext"]) | (null);
  assumptions?: Array<components["schemas"]["ExtractionIssue"]>;
  bindings: Array<components["schemas"]["DailyFieldBinding"]>;
  clauses: Array<components["schemas"]["DailyClause"]>;
  draft: (components["schemas"]["P3PlanDraft"] & { schema_version: 9 }) | (components["schemas"]["P2PlanDraft"] & { schema_version: 8 }) | (components["schemas"]["MarketExceptionPlanDraft"] & { schema_version: 7 }) | (components["schemas"]["MarketLinkedPlanDraft"] & { schema_version: 6 }) | (components["schemas"]["UnifiedPlanDraft"] & { schema_version: 5 });
  inheritance_mode?: "LEGACY" | "PREDECESSOR_PATCH";
  operations: Array<components["schemas"]["PlanUpdateOperation"]>;
  retain_unmentioned: (boolean) | (null);
  schema_version: "monitor-loop-update-extraction-v1";
  scope: "FULL_REPLACEMENT" | "EXPLICIT_CHANGES" | "UNRESOLVED";
  scope_clause_ids: Array<string>;
  warnings?: Array<components["schemas"]["ExtractionIssue"]>;
};

export type PlanUpdateExtractionOutputInput = {
  account_context?: (components["schemas"]["UpdateAccountContext"]) | (null);
  assumptions?: Array<components["schemas"]["ExtractionIssue"]>;
  bindings: Array<components["schemas"]["DailyFieldBinding"]>;
  clauses: Array<components["schemas"]["DailyClause"]>;
  draft: (components["schemas"]["P3PlanDraftInput"] & { schema_version: 9 }) | (components["schemas"]["P2PlanDraftInput"] & { schema_version: 8 }) | (components["schemas"]["MarketExceptionPlanDraftInput"] & { schema_version: 7 }) | (components["schemas"]["MarketLinkedPlanDraftInput"] & { schema_version: 6 }) | (components["schemas"]["UnifiedPlanDraftInput"] & { schema_version: 5 });
  inheritance_mode?: "LEGACY" | "PREDECESSOR_PATCH";
  operations: Array<components["schemas"]["PlanUpdateOperation"]>;
  retain_unmentioned: (boolean) | (null);
  schema_version: "monitor-loop-update-extraction-v1";
  scope: "FULL_REPLACEMENT" | "EXPLICIT_CHANGES" | "UNRESOLVED";
  scope_clause_ids: Array<string>;
  warnings?: Array<components["schemas"]["ExtractionIssue"]>;
};

export type PlanUpdateOperation = {
  action: "ADD" | "MODIFY" | "REVOKE" | "RETAIN";
  clause_ids: Array<string>;
  intent?: ("ASSERTED" | "AMBIGUOUS" | "CONTEXT") | (null);
  rationale?: (string) | (null);
  rule_id?: (string) | (null);
  scope_assessment?: ("ENTIRE_RULE" | "PARTIAL_RULE" | "CONTEXT_ONLY" | "UNCLEAR") | (null);
  scope_change?: ("EXISTING_POSITIONS_ONLY" | "NEW_POSITIONS_ONLY") | (null);
  target: "ordinary_rules" | "risk_branches" | "alert_rules" | "activation" | "levels" | "position" | "monitoring" | "execution_policy" | "trading_rules" | "metadata";
};

export type PlanVersionPage = {
  items?: Array<components["schemas"]["PlanVersionSummary"]>;
  limit: number;
  offset: number;
  total: number;
};

export type PlanVersionStatus = "DRAFT" | "ACTIVE" | "SUPERSEDED";

export type PlanVersionSummary = {
  activation?: ((components["schemas"]["DailyManualActivation"] & { mode: "MANUAL" }) | (components["schemas"]["DailyDayActivation"] & { mode: "TRADING_DAY" }) | (components["schemas"]["DailyRangeActivation"] & { mode: "DATE_RANGE" }) | (components["schemas"]["UnifiedFromDayActivation"] & { mode: "FROM_TRADING_DAY" })) | (null);
  canActivate: boolean;
  createdAt: string;
  id: string;
  obsoleteReason?: ("DAILY_DRAFT_OBSOLETE" | "LEGACY_PLANS_REQUIRE_REVIEW") | (null);
  planHash: string;
  planId: string;
  revision: number;
  sourceCoverage?: (components["schemas"]["SourceCoverageSummaryView"]) | (null);
  status: components["schemas"]["PlanVersionStatus"];
  symbol: string;
  version: number;
};

export type PlanVersionView = {
  canActivate: boolean;
  contentHash?: (string) | (null);
  createdAt: string;
  dailyIssues?: Array<components["schemas"]["DailyReviewIssue"]>;
  dailyMapping?: (components["schemas"]["DailyMapping"]) | (null);
  executionReadiness?: ("NOT_EVALUATED") | (null);
  id: string;
  mapping?: (components["schemas"]["PlanMappingView"]) | (null);
  obsoleteReason?: ("DAILY_DRAFT_OBSOLETE" | "LEGACY_PLANS_REQUIRE_REVIEW") | (null);
  planHash: string;
  planId: string;
  planJson: string;
  requiredReviewIssues?: Array<components["schemas"]["RequiredReviewIssueView"]>;
  resolvedIssueIds?: Array<string>;
  reviewEvidenceHash?: (string) | (null);
  reviewId?: (string) | (null);
  reviewIssues?: Array<components["schemas"]["DraftReviewIssue"]>;
  reviewRevision?: (number) | (null);
  revision: number;
  sourceCoverage?: (components["schemas"]["SourceCoverageSummaryView"]) | (null);
  sourceHash?: (string) | (null);
  sourceText: string;
  status: components["schemas"]["PlanVersionStatus"];
  symbol: string;
  unresolvedReviewIssues?: Array<components["schemas"]["RequiredReviewIssueView"]>;
  validationIssues?: Array<components["schemas"]["ValidationIssue"]>;
  version: number;
};

export type PositionInventoryView = {
  asOfTradeDate: string;
  confirmationId?: (string) | (null);
  confirmedAt: (string) | (null);
  cutoff: string;
  includedLotIds?: Array<string>;
  inventoryRevision: number;
  missingReasons?: Array<"POSITION_UNKNOWN" | "SELLABLE_QUANTITY_UNKNOWN">;
  openingBalances?: Array<components["schemas"]["PositionOpeningBalanceView"]>;
  sellableQuantity: (number) | (null);
  status: "KNOWN" | "UNKNOWN";
  symbol: string;
  totalQuantity: (number) | (null);
};

export type PositionLimitFunding = {
  kind?: "POSITION_LIMIT_ONLY";
};

export type PositionLotPage = {
  asOfTradeDate: string;
  items?: Array<components["schemas"]["trade_plan_monitor__web__routers__positions__PositionLotView"]>;
  limit: number;
  offset: number;
  symbol: string;
  total: number;
};

export type PositionOpeningBalanceView = {
  openingBalanceId: string;
  originalQuantity: number;
  remainingQuantity: number;
  revision: number;
  sellableFrom: string;
  symbol: string;
};

export type PositionPrefillAction = "BUY" | "CLOSE";

export type PositionPrefillView = {
  action: components["schemas"]["PositionPrefillAction"];
  bucket: "CORE" | "TACTICAL";
  quantity: number;
  relatedAlertId: string;
  symbol: string;
  targetLotId?: (string) | (null);
};

export type PositionSummaryView = {
  coreQuantity: number;
  sellableCoreQuantity: number;
  sellableTacticalQuantity: number;
  tacticalQuantity: number;
  totalQuantity: number;
};

export type PreparationAttemptView = {
  attempt_id: string;
  error_code?: (string) | (null);
  finished_at?: (string) | (null);
  repair_context_json?: (string) | (null);
  repair_feedback?: Array<string>;
  retryable?: boolean;
  source_hash: string;
  source_revision: number;
  started_at: string;
  status: "RUNNING" | "CANCEL_REQUESTED" | "SUCCEEDED" | "FAILED" | "CANCELLED";
};

export type PreparationConfirmationSummary = {
  automaticFacts: Array<string>;
  processingIssues: Array<string>;
  questions: Array<components["schemas"]["PreparationQuestion"]>;
};

export type PreparationCreateCommand = {
  input: (components["schemas"]["SinglePlanPreparationInput"]) | (components["schemas"]["CollectionPreparationCreateInput"]);
};

export type PreparationExtractionCandidate = {
  candidateHash: string;
  confirmationSummary?: (components["schemas"]["PreparationConfirmationSummary"]) | (null);
  draft: (components["schemas"]["P3PlanDraft"] & { schema_version: 9 }) | (components["schemas"]["P2PlanDraft"] & { schema_version: 8 }) | (components["schemas"]["MarketExceptionPlanDraft"] & { schema_version: 7 }) | (components["schemas"]["MarketLinkedPlanDraft"] & { schema_version: 6 }) | (components["schemas"]["UnifiedPlanDraft"] & { schema_version: 5 });
  evidenceHash: string;
  frozen?: null;
  issues: Array<string>;
  kind: "EXTRACTION";
  mapping: components["schemas"]["DailyMapping"];
  openingAccount: components["schemas"]["OpeningAccountFacts"];
  validation: "VALID" | "INVALID" | "UNRESOLVED";
};

export type PreparationFrozenCandidate = {
  candidateHash: string;
  confirmationSummary?: (components["schemas"]["PreparationConfirmationSummary"]) | (null);
  draft?: null;
  evidenceHash: string;
  frozen: components["schemas"]["PreparationFrozenManifest"];
  issues: Array<string>;
  kind: "FROZEN";
  mapping?: null;
  openingAccount?: null;
  validation: "VALID" | "INVALID" | "UNRESOLVED";
};

export type PreparationFrozenManifest = {
  account: components["schemas"]["LoopAccountInput"];
  account_origin: "SOURCE" | "HUMAN_REVIEW";
  extraction_candidate_hash: string;
  extraction_candidate_revision: number;
  extraction_evidence_hash: string;
  mapping: components["schemas"]["DailyMapping"];
  opening_evidence: components["schemas"]["OpeningAccountFacts"];
  preparation_id: string;
  schema_version?: "prepared-loop-plan-v1";
  source: components["schemas"]["PreparationSource"];
  source_revision: number;
  version: components["schemas"]["LoopPlanVersion"];
};

export type PreparationFrozenView = {
  frozen: components["schemas"]["PreparationFrozenManifest"];
  manifestHash: string;
  preparationId: string;
};

export type PreparationQuestion = {
  category: string;
  excerpts?: Array<string>;
  message: string;
  questionId: string;
};

export type PreparationRecoveryCommand = {
  confirmedEnded: true;
  expectedRevision: number;
  generation: string;
};

export type PreparationReviewDeclaration = {
  account?: (components["schemas"]["LoopAccountInput"]) | (null);
  candidate_hash: string;
  confirmed: true;
  draft?: ((components["schemas"]["P3PlanDraftInput"] & { schema_version: 9 }) | (components["schemas"]["P2PlanDraftInput"] & { schema_version: 8 }) | (components["schemas"]["MarketExceptionPlanDraftInput"] & { schema_version: 7 }) | (components["schemas"]["MarketLinkedPlanDraftInput"] & { schema_version: 6 }) | (components["schemas"]["UnifiedPlanDraftInput"] & { schema_version: 5 })) | (null);
  evidence: string;
  evidence_hash: string;
  expected_candidate_revision: number;
  expected_revision: number;
  expected_source_revision: number;
  mapping?: (components["schemas"]["DailyMapping"]) | (null);
};

export type PreparationReviewInput = {
  review: components["schemas"]["PreparationReviewDeclaration"];
};

export type PreparationRevisionCommand = {
  expectedRevision: number;
};

export type PreparationSource = {
  authored_at?: (string) | (null);
  available_at?: (string) | (null);
  effective_trade_date?: (string) | (null);
  source_id: string;
  text: string;
};

export type PreparationSourceCommand = {
  expectedRevision: number;
  source: components["schemas"]["PreparationSource"];
};

export type PreparationUnavailableCandidate = {
  candidateHash: string;
  confirmationSummary?: (components["schemas"]["PreparationConfirmationSummary"]) | (null);
  draft?: null;
  evidenceHash: string;
  frozen?: null;
  issues: Array<string>;
  kind: "UNAVAILABLE";
  mapping?: null;
  openingAccount?: null;
  validation: "INVALID";
};

export type PreparationView = {
  attempts: Array<components["schemas"]["PreparationAttemptView"]>;
  candidate: ((components["schemas"]["PreparationExtractionCandidate"] & { kind: "EXTRACTION" }) | (components["schemas"]["PreparationFrozenCandidate"] & { kind: "FROZEN" }) | (components["schemas"]["PreparationUnavailableCandidate"] & { kind: "UNAVAILABLE" })) | (null);
  candidateRevision: number;
  generation: (string) | (null);
  preparationId: string;
  reviewRevision: number;
  revision: number;
  source: components["schemas"]["PreparationSource"];
  sourceEditPending: boolean;
  sourceRevision: number;
  status: "DRAFT" | "EXTRACTING" | "CANCEL_REQUESTED" | "CANDIDATE" | "REVIEWED" | "FAILED" | "CANCELLED";
  workPhase: ("READY" | "CALLING" | "UNKNOWN" | "ENDED") | (null);
};

export type PreparedBacktestDataView = {
  blockers: Array<string>;
  endDate: string;
  manifestHash: string;
  preparationId: string;
  ready: boolean;
  syncScope: (components["schemas"]["BacktestDatasetScopeInput"]) | (null);
};

export type PreparedBacktestRunCommand = {
  capitalProgram?: (components["schemas"]["CapitalReplayProgram"]) | (null);
  costs: components["schemas"]["BacktestLoopCostsInput"];
  endDate?: (string) | (null);
  exceptionProgram?: (components["schemas"]["CapitalExceptionReplayProgram"]) | (components["schemas"]["ExceptionReplayProgram"]) | (null);
  manifestHash: string;
  preparationId: string;
  response: components["schemas"]["BacktestLoopResponseInput"];
};

export type PreparedPlanCompositionInput = {
  plans: Array<components["schemas"]["ReviewedPlanReference"]>;
  preparation_id: string;
};

export type PretradePolicy = {
  economics: (components["schemas"]["NoEconomics"] & { mode: "NONE" }) | (components["schemas"]["EconomicsPreview"] & { mode: "PREVIEW_ONLY" }) | (components["schemas"]["RequiredEconomics"] & { mode: "REQUIRED" });
  level_evidence: Array<components["schemas"]["LevelEvidence"]>;
  policy_version: "pretrade-policy-v1";
  sizing: (components["schemas"]["FixedSizing"] & { mode: "FIXED_Q0" }) | (components["schemas"]["TierSizing"] & { mode: "ATR_RATIO_TIERS" });
};

export type PretradePolicyInput = {
  economics: (components["schemas"]["NoEconomics"] & { mode: "NONE" }) | (components["schemas"]["EconomicsPreviewInput"] & { mode: "PREVIEW_ONLY" }) | (components["schemas"]["RequiredEconomicsInput"] & { mode: "REQUIRED" });
  level_evidence: Array<components["schemas"]["LevelEvidence"]>;
  policy_version: "pretrade-policy-v1";
  sizing: (components["schemas"]["FixedSizing"] & { mode: "FIXED_Q0" }) | (components["schemas"]["TierSizingInput"] & { mode: "ATR_RATIO_TIERS" });
};

export type ProductSourceTreatmentView = {
  contractId: "alert-position-isolation-v1";
  guarantee: "ALERTS_AND_ACKNOWLEDGEMENTS_DO_NOT_CHANGE_POSITIONS";
  kind: "PRODUCT_GUARANTEE";
  spans: Array<components["schemas"]["SourceSpanView"]>;
  treatmentId: string;
};

export type Provenance = {
  as_of: (string) | (null);
  classification: "ESTIMATE";
  excerpt: string;
  source: string;
};

export type ProviderCapabilityStatus = "UNVERIFIED" | "READY" | "BLOCKED_PERMISSION" | "RATE_LIMITED" | "ERROR";

export type ProviderHealthView = {
  capability: string;
  checkedAt: string;
  errorCode: (string) | (null);
  latencyMs: number;
  nextRetryAt: (string) | (null);
  status: components["schemas"]["ProviderCapabilityStatus"];
};

export type ProviderScopeView = {
  dataCutoff: (string) | (null);
  kind: "PROVIDER";
  nextRetryAt: (string) | (null);
  progress: components["schemas"]["ScopeProgressView"];
  reasonCode: ("RUNTIME_STARTING" | "RUNTIME_STOPPING" | "RUNTIME_STOPPED" | "RUNTIME_FAULT" | "COORDINATOR_STALLED" | "STORAGE_UNAVAILABLE" | "BEFORE_FIRST_MINUTE" | "SESSION_BREAK" | "SESSION_CLOSED" | "NO_ACTIVE_PLANS" | "AWAITING_FIRST_EVALUATION" | "CALENDAR_UNKNOWN" | "REFERENCE_PENDING" | "COVERAGE_INCOMPLETE" | "CLOSE_PENDING" | "PUBLICATION_PENDING" | "PROVIDER_UNAVAILABLE" | "RATE_LIMITED" | "CREDENTIAL_MISSING" | "PERMISSION_DENIED" | "SEMANTICS_INCOMPATIBLE" | "CONFIGURATION_INVALID" | "HISTORY_UNAVAILABLE" | "STATE_UNAVAILABLE" | "GENERATION_CHANGED" | "NEEDS_RESTART" | "LEGACY_PLANS_REQUIRE_REVIEW" | "INTERRUPTION_REVIEW_REQUIRED" | "SCOPED_DEPENDENCY_FAILURE") | (null);
  requiredTarget: ((components["schemas"]["IntradayTargetView"] & { kind: "INTRADAY" }) | (components["schemas"]["OfficialCloseTargetView"] & { kind: "OFFICIAL_CLOSE" })) | (null);
  scopeKey: string;
  status: "WAITING" | "RECOVERING" | "READY" | "BLOCKED";
};

export type QuantityCalculation = {
  authorized_quantity: number;
  base_quantity: number;
  blockers: Array<string>;
  calculation_hash: string;
  candidate_quantity: (number) | (null);
  capacity: (number) | (null);
  ceiling: (number) | (null);
  factor: ("1" | "0.5") | (null);
  formula_version?: "market-linkage-calculation-v1";
  increment: (number) | (null);
  minimum: (number) | (null);
};

export type QuantityPolicy = {
  base_quantity: number;
  capacity_policy: "BLOCK_FULL";
  mode: "MARKET_FACTOR";
  normal_factor: "1";
  rounding: "LEGAL_FLOOR";
  signal_quantity_policy: "FREEZE";
  weak_factor: "0.5";
};

export type ReadinessAssessment = {
  authorityGranted?: false;
  axes: Array<components["schemas"]["AxisReadiness"]>;
  contractVersion?: "plan-monitor-readiness-v1";
  freshUntil: (string) | (null);
  rules: Array<components["schemas"]["RuleReadiness"]>;
  snapshot: components["schemas"]["ReadinessSnapshot"];
  summary: "READY_FOR_MONITORING" | "WAITING_EXPECTED_CONFIRMATION" | "WAITING_REQUIRED_SERVICE" | "NEEDS_REVIEW" | "BLOCKED" | "UNKNOWN";
};

export type ReadinessBuySuspension = {
  birthActivationRevision: (number) | (null);
  blocker: (string) | (null);
  definition: (components["schemas"]["BuySuspensionDraftDefinition"]) | (null);
  maintenance: components["schemas"]["AxisReadiness"];
  outcome: ("UNVERIFIED" | "CLEAR_THROUGH_TARGET" | "LATCHED") | (null);
  ownerHash: (string) | (null);
  ownerPlanVersionId: (string) | (null);
  replacement?: (components["schemas"]["BuySuspensionReplacementBinding"]) | (null);
  skippedRules?: Array<string>;
  state: (components["schemas"]["DailyBuySuspensionState"]) | (null);
  stateRevision: (number) | (null);
  strategyEffectiveFrom?: (string) | (null);
  target: (string) | (null);
};

export type ReadinessContext = {
  activationRevision: (number) | (null);
  bookRevision?: (number) | (null);
  contentHash: string;
  coverageHash: (string) | (null);
  inventoryRevision?: (number) | (null);
  planVersionId: string;
  reviewReceiptHash: (string) | (null);
  runtimeGeneration: (string) | (null);
  sourceHash: (string) | (null);
};

export type ReadinessDeliveryAttempt = {
  attempt: number;
  channel: components["schemas"]["DeliveryChannel"];
  deliveredAt?: (string) | (null);
  errorCode?: (components["schemas"]["ChannelErrorCode"]) | (null);
  eventId: string;
  id: string;
  nextRetryAt?: (string) | (null);
  responseCode?: (number) | (null);
  status: components["schemas"]["DeliveryAttemptStatus"];
};

export type ReadinessExecutionState = {
  approvedQuantity?: (number) | (null);
  blockers?: (Array<string>) | (null);
  consumed?: (boolean) | (null);
  eligible?: (boolean) | (null);
  executionDate?: (string) | (null);
  executionWindow?: ("CURRENT_SESSION" | "NEXT_EXCHANGE_SESSION_ONLY") | (null);
  observation?: (components["schemas"]["ReadinessObservation"]) | (null);
  reason?: (string) | (null);
  signalId?: (string) | (null);
  signalRevision?: (number) | (null);
  windowState?: "OPEN" | "CLOSED" | "UNKNOWN";
};

export type ReadinessMoneyFacts = {
  capital?: (components["schemas"]["CapitalAssessment"]) | (null);
  economics?: (components["schemas"]["EconomicsResult"]) | (null);
  inputs: components["schemas"]["AxisReadiness"];
};

export type ReadinessNotificationChannel = {
  channel: components["schemas"]["DeliveryChannel"];
  configured?: (boolean) | (null);
  eligible?: (boolean) | (null);
  enabled?: (boolean) | (null);
  historicalStatus?: (components["schemas"]["RecoveryDeliveryStatus"]) | (null);
  historicalUpdatedAt?: (string) | (null);
  latestAttempt?: (components["schemas"]["ReadinessDeliveryAttempt"]) | (null);
};

export type ReadinessNotificationFacts = {
  causeId?: (string) | (null);
  channels?: Array<components["schemas"]["ReadinessNotificationChannel"]>;
  createdAt?: (string) | (null);
  eventId?: (string) | (null);
  observation?: (components["schemas"]["ReadinessObservation"]) | (null);
  target?: ((components["schemas"]["IntradayEvaluationTarget"] & { kind: "INTRADAY" }) | (components["schemas"]["OfficialCloseEvaluationTarget"] & { kind: "OFFICIAL_CLOSE" })) | (null);
};

export type ReadinessObservation = {
  asOf: (string) | (null);
  availability: "CURRENT" | "CACHED" | "UNAVAILABLE" | "PERSISTED_ONLY";
  calendarReference?: (string) | (null);
  context: components["schemas"]["ReadinessContext"];
  evidenceRefs: Array<string>;
  expiresAt: (string) | (null);
  formulaVersion?: (string) | (null);
  observedAt: string;
  priceBasis?: (string) | (null);
  provider?: (string) | (null);
};

export type ReadinessRiskFacts = {
  current?: (components["schemas"]["DailyRiskEvaluation"]) | (null);
  maintenance: components["schemas"]["AxisReadiness"];
  obligation?: (components["schemas"]["ReadinessRiskObligation"]) | (null);
  origin?: (components["schemas"]["ReadinessRiskOrigin"]) | (null);
};

export type ReadinessRiskObligation = {
  blockers: Array<string>;
  confirmedTradeDate: (string) | (null);
  earliestExecutionDate: (string) | (null);
  fulfilledAt: (string) | (null);
  kind: "ORDINARY_TECHNICAL" | "SEVERE_TECHNICAL";
  revision: number;
  riskId: string;
  status: "CLEAR" | "PENDING" | "OBSERVATION" | "CONFIRMED" | "FULFILLED";
};

export type ReadinessRiskOrigin = {
  activationRevision: number;
  birth: components["schemas"]["DailyRiskBirth"];
  contentHash: string;
  evaluatedAt: string;
  evaluationId: string;
  planVersionId: string;
  reviewId: string;
};

export type ReadinessSnapshot = {
  axes: Array<components["schemas"]["AxisReadiness"]>;
  buySuspension?: (components["schemas"]["ReadinessBuySuspension"]) | (null);
  computedAt: string;
  context: components["schemas"]["ReadinessContext"];
  rules: Array<components["schemas"]["RuleReadinessFacts"]>;
  scope: "ALERT_ONLY" | "TRADE_RULES" | "MIXED";
};

export type RecoveryDeliveryStatus = "ELIGIBLE" | "HOLD" | "SUPPRESS";

export type ReferenceMarketBinding = {
  index_code: components["schemas"]["MarketIndexCode"];
  mapping_version?: "board-index-map-v1";
  selection?: "AUTO_BOARD";
};

export type RelativeStrengthEvidence = {
  above_ma20?: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  basis_id?: (string) | (null);
  cutoff: string;
  decision_session: string;
  difference20?: (string) | (null);
  difference5?: (string) | (null);
  endpoint_dates?: Array<string>;
  formula_version?: "market-linkage-strength-v1";
  index_endpoints?: Array<string>;
  index_return20?: (string) | (null);
  index_return5?: (string) | (null);
  outperform20?: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  outperform5?: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  reasons?: Array<string>;
  source_hashes?: Array<string>;
  stock_close?: (string) | (null);
  stock_endpoints?: Array<string>;
  stock_ma20?: (string) | (null);
  stock_provider?: (string) | (null);
  stock_return20?: (string) | (null);
  stock_return5?: (string) | (null);
  strength: "STRONG" | "NOT_STRONG" | "UNKNOWN";
};

export type RelativeStrengthEvidenceInput = {
  above_ma20?: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  basis_id?: (string) | (null);
  cutoff: string;
  decision_session: string;
  difference20?: (number) | (string) | (null);
  difference5?: (number) | (string) | (null);
  endpoint_dates?: Array<string>;
  formula_version?: "market-linkage-strength-v1";
  index_endpoints?: Array<(number) | (string)>;
  index_return20?: (number) | (string) | (null);
  index_return5?: (number) | (string) | (null);
  outperform20?: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  outperform5?: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  reasons?: Array<string>;
  source_hashes?: Array<string>;
  stock_close?: (number) | (string) | (null);
  stock_endpoints?: Array<(number) | (string)>;
  stock_ma20?: (number) | (string) | (null);
  stock_provider?: (string) | (null);
  stock_return20?: (number) | (string) | (null);
  stock_return5?: (number) | (string) | (null);
  strength: "STRONG" | "NOT_STRONG" | "UNKNOWN";
};

export type RequiredEconomics = {
  entry_price_mode: "CONFIRMED_CLOSE_THEN_EXECUTION_QUOTE";
  fee_schedule: components["schemas"]["FeeSchedule"];
  gates: components["schemas"]["EconomicsGates"];
  mode: "REQUIRED";
  risk_price_fen: number;
  target_price_fen: number;
};

export type RequiredEconomicsInput = {
  entry_price_mode: "CONFIRMED_CLOSE_THEN_EXECUTION_QUOTE";
  fee_schedule: components["schemas"]["FeeScheduleInput"];
  gates: components["schemas"]["EconomicsGatesInput"];
  mode: "REQUIRED";
  risk_price_fen: number;
  target_price_fen: number;
};

export type RequiredReviewIssueView = {
  allowedResolutions: Array<components["schemas"]["ReviewResolutionKind"]>;
  bindingPath?: (string) | (null);
  clauseId?: (string) | (null);
  code: string;
  issueId: string;
  path: string;
  reason: string;
};

export type ResearchAdjustmentProof = {
  adjustment_as_of: string;
  available_at: string;
  dataset_hash: string;
  evidence: string;
  factors: Array<components["schemas"]["ResearchFactor"]>;
  proof_id: string;
  provider: "TUSHARE";
  quote_basis_factor: (number) | (string);
  received_at: string;
  symbol: string;
};

export type ResearchAnalysis = {
  fundamental: string;
  sentiment: string;
  technical: string;
};

export type ResearchCapabilities = {
  allowSupplementImport?: boolean;
  enabled: boolean;
  operations: Array<components["schemas"]["ResearchModelCapability"]>;
};

export type ResearchClaim = {
  evidenceRefs: Array<string>;
  kind: string;
  text: string;
};

export type ResearchConditionEvidence = {
  bar_ids?: Array<string>;
  basis_id?: (string) | (null);
  children?: Array<components["schemas"]["ResearchConditionEvidence"]>;
  condition: (components["schemas"]["UnifiedPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRoute"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRoute"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGte"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAll"] & { type: "ALL" }) | (components["schemas"]["UnifiedAny"] & { type: "ANY" });
  execution_expires_at?: (string) | (null);
  fact_ids?: Array<string>;
  operands?: Array<string>;
  outcome: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  reason?: (string) | (null);
  session_dates?: Array<string>;
};

export type ResearchConfirmation = {
  excludedCandidateIds: Array<string>;
  inputHash: string;
  modelBindingHash: string;
  selectedCandidates: Array<components["schemas"]["ResearchSelection"]>;
};

export type ResearchDeactivate = {
  at: string;
  kind: "DEACTIVATE";
  operation_id: string;
  order: number;
};

export type ResearchDecisionEvent = {
  alerts: Array<components["schemas"]["ResearchReminder"]>;
  at: string;
  blockers: Array<string>;
  capital_outcomes?: (Array<components["schemas"]["CapitalReplayOutcome"]>) | (null);
  conditions: Array<components["schemas"]["ResearchRuleEvidence"]>;
  evaluation_id: (string) | (null);
  event_id: string;
  exception_outcomes?: (Array<components["schemas"]["ExceptionReplayOutcome"]>) | (null);
  inventory_after: components["schemas"]["DailyInventoryView"];
  inventory_before: components["schemas"]["DailyInventoryView"];
  market_linkage?: (Array<(components["schemas"]["CapitalMarketDecision"]) | (components["schemas"]["MarketExceptionDecision"]) | (components["schemas"]["MarketLinkageDecision"])>) | (null);
  minute_target: (string) | (null);
  official_trade_date: (string) | (null);
  resulting_risks: Array<components["schemas"]["DailyRiskState"]>;
  resulting_signals: Array<(components["schemas"]["CapitalSignalReference"]) | (components["schemas"]["ResearchSignalReference"]) | (components["schemas"]["DailySignalState"])>;
  risk_action: components["schemas"]["DailyRiskAction"];
  risks: Array<components["schemas"]["DailyRiskState"]>;
  schema_version?: "unified-research-decision-v1";
  signal_capital?: (Array<components["schemas"]["CapitalAssessment"]>) | (null);
  signal_linkage?: (Array<(components["schemas"]["CapitalLinkageReference"]) | (components["schemas"]["CapitalMarketDecision"]) | (components["schemas"]["MarketExceptionDecision"])>) | (null);
  signal_pretrade?: (Array<components["schemas"]["FrozenPretrade"]>) | (null);
  signals: Array<(components["schemas"]["CapitalSignalReference"]) | (components["schemas"]["ResearchSignalReference"]) | (components["schemas"]["DailySignalState"])>;
};

export type ResearchDecisionView = {
  detailId: string;
  eventAt: string;
  kind: "DECISION";
  researchDecision: components["schemas"]["ResearchDecisionEvent"];
  runId: string;
};

export type ResearchEquityView = {
  blockers: Array<string>;
  cashFen: (string) | (null);
  equityFen: (string) | (null);
  markPriceFen: (string) | (null);
  markedAt: string;
  marketValueFen: (string) | (null);
  positionQuantity: (number) | (null);
  runId: string;
  schemaVersion: "unified-research-equity-v1";
  snapshotId: string;
  valuationValid: boolean;
};

export type ResearchFact = {
  at: string;
  evidence: string;
  fact_id: string;
  fact_kind: "PRICE_STRUCTURE" | "VOLUME_OR_CANDLE" | "TECHNICAL" | "TRADE_VIABILITY" | "SIGNAL_INVALIDATION" | "INDEPENDENT_EVENT" | "SEVERE_STRUCTURE" | "SEVERE_DETERIORATION" | "TRADABILITY" | "FULL_SESSION_SUSPENSION";
  kind: "FACT";
  occurrence?: (number) | (null);
  official_evidence?: (components["schemas"]["DailyOfficialProof"]) | (null);
  operation_id: string;
  order: number;
  rule_id?: (string) | (null);
  satisfied: boolean;
  trade_date: string;
};

export type ResearchFactor = {
  factor: (number) | (string);
  trade_date: string;
};

export type ResearchImportCommand = {
  modelBindingHash: string;
  proposalHash: string;
  providerId: string;
};

export type ResearchImportSource = {
  importId: string;
  sourceHash: string;
  sourceText: string;
};

export type ResearchJobView = {
  errorCode: (string) | (null);
  jobId: string;
  resultId: (string) | (null);
  stage: "QUEUED" | "LOCAL" | "FETCH" | "EVIDENCE" | "COMPLETE" | "MODEL";
  status: "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED" | "UNKNOWN" | "RECONFIRM_REQUIRED";
  warnings: Array<string>;
};

export type ResearchMetricsView = {
  blockedCount: number;
  finalCashFen: (string) | (null);
  finalEquityFen: (string) | (null);
  initialCashFen: string;
  initialEquityFen: (string) | (null);
  schemaVersion: "explicit-simulation-metrics-v1";
  totalCostFen: string;
  totalReturn: (string) | (null);
  tradeCount: number;
  valuationValid: boolean;
};

export type ResearchModelCapability = {
  available: boolean;
  canImport: boolean;
  maxInputChars: number;
  model: string;
  modelBindingHash: string;
  operation: "RESEARCH_REPORT" | "PLAN_PROPOSAL" | "EXTRACT_PLAN";
  providerId: string;
  reasonCodes: Array<string>;
};

export type ResearchOperationOutcome = {
  at: string;
  blockers: Array<string>;
  cause_id?: (string) | (null);
  inventory_after: components["schemas"]["DailyInventoryView"];
  inventory_before: components["schemas"]["DailyInventoryView"];
  kind: "FACT" | "DEACTIVATE" | "REPLACE" | "SIMULATE" | "REASSESS";
  monitor_price_fen?: (number) | (null);
  operation_id: string;
  quantity?: (number) | (null);
  schema_version?: "unified-research-operation-v1";
  side?: ("BUY" | "SELL") | (null);
  simulation_id?: (string) | (null);
  status: "APPLIED" | "BLOCKED" | "REPLAYED";
  valuation?: (components["schemas"]["ResearchOperationValuation"]) | (null);
};

export type ResearchOperationValuation = {
  blockers: Array<string>;
  cash_after_fen: (number) | (null);
  cash_delta_fen: number;
  fees_fen: number;
  notional_fen: number;
  research_price_fen: number;
  schema_version?: "explicit-simulation-valuation-v1";
  status: "PROJECTED" | "BLOCKED";
};

export type ResearchOperationView = {
  detailId: string;
  eventAt: string;
  kind: "EXECUTION_OUTCOME";
  researchOperation: components["schemas"]["ResearchOperationOutcome"];
  runId: string;
};

export type ResearchPlanInput = {
  candidates: Array<{
      [key: string]: components["schemas"]["JsonValue"];
    }>;
  excludedCandidateIds?: (Array<string>) | (null);
  inputHash: string;
  inputId: string;
  modelBindingHash: string;
  position: {
    [key: string]: components["schemas"]["JsonValue"];
  };
  previewHash?: (string) | (null);
  providerId: string;
  reportHash: string;
  reportId: string;
  requestBody?: ({
    [key: string]: components["schemas"]["JsonValue"];
  }) | (null);
  selectedCandidates?: (Array<components["schemas"]["ResearchSelection"]>) | (null);
  status: "PENDING" | "CONFIRMED";
  symbol: string;
  templateHash: string;
  templateVersion: "cn-daily-plan-v1";
  tradeDate: string;
};

export type ResearchPreviewCommand = {
  modelBindingHash: string;
  providerId: string;
  snapshotHash: string;
  snapshotId: string;
};

export type ResearchProposal = {
  asOf: string;
  choices: {
    [key: string]: components["schemas"]["JsonValue"];
  };
  createdAt: string;
  importable: boolean;
  inputHash: string;
  inputId: string;
  issues: Array<string>;
  model: string;
  modelBindingHash: string;
  previewHash: string;
  proposalHash: string;
  proposalId: string;
  providerId: string;
  reasonCodes: Array<string>;
  reportHash: string;
  reportId: string;
  requiredInputChars: number;
  rules: Array<{
      [key: string]: components["schemas"]["JsonValue"];
    }>;
  sectionA: string;
  sectionB: string;
  seriesHash: string;
  symbol: string;
  templateHash: string;
  templateVersion: "cn-daily-plan-v1";
  tradeDate: string;
  warnings: Array<string>;
};

export type ResearchProposalCommand = {
  inputHash: string;
  inputId: string;
  modelBindingHash: string;
  previewHash: string;
  providerId: string;
};

export type ResearchReassessment = {
  at: string;
  kind: "REASSESS";
  operation_id: string;
  order: number;
  removal_evidence: string;
  risk_kind: "ORDINARY_TECHNICAL" | "SEVERE_TECHNICAL";
};

export type ResearchReceipt = {
  jobId: string;
  status?: "QUEUED";
};

export type ResearchReminder = {
  alert_kind: "RISK_ALERT";
  cause_id: (string) | (null);
  confirmation_kind: "OFFICIAL_DAILY_CLOSE" | "COMPLETED_BAR_CLOSE";
  confirmed_at: (string) | (null);
  confirmed_trade_date: (string) | (null);
  evidence: Array<components["schemas"]["ResearchConditionEvidence"]>;
  outcome: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  rule_id: string;
};

export type ResearchReplace = {
  at: string;
  kind: "REPLACE";
  operation_id: string;
  order: number;
  replacement_plan_hash: string;
  replacement_review: components["schemas"]["ResearchReview"];
  replacement_version_id: string;
};

export type ResearchReport = {
  analysis: components["schemas"]["ResearchAnalysis"];
  asOf: string;
  confidence: number;
  createdAt: string;
  decision: "BUY" | "HOLD" | "SELL";
  directionalAllowed: boolean;
  evidenceClaims: Array<components["schemas"]["ResearchClaim"]>;
  gateReasons: Array<string>;
  model: string;
  modelBindingHash: string;
  previewHash: string;
  previewId: string;
  providerId: string;
  rawConfidence: number;
  rawDecision: "BUY" | "HOLD" | "SELL";
  reportHash: string;
  reportId: string;
  risks: Array<string>;
  seriesHash: string;
  snapshot: components["schemas"]["ResearchSnapshotView"];
  snapshotId: string;
  status: "SUCCEEDED";
  summary: string;
  symbol: string;
  tradeDate: string;
  warnings: Array<string>;
};

export type ResearchReportCommand = {
  modelBindingHash: string;
  previewHash: string;
  previewId: string;
  providerId: string;
};

export type ResearchReportPage = {
  items: Array<components["schemas"]["ResearchReportSummary"]>;
  nextCursor: (string) | (null);
};

export type ResearchReportPreview = {
  modelBindingHash: string;
  omissions: Array<string>;
  previewHash: string;
  previewId: string;
  providerId: string;
  requestBody: {
    [key: string]: components["schemas"]["JsonValue"];
  };
  snapshotHash: string;
  snapshotId: string;
  symbol: string;
};

export type ResearchReportSummary = {
  createdAt: string;
  decision: "BUY" | "HOLD" | "SELL";
  model: string;
  providerId: string;
  reportHash: string;
  reportId: string;
  seriesHash: string;
  snapshotId: string;
  status: "SUCCEEDED";
  symbol: string;
  tradeDate: string;
};

export type ResearchReview = {
  confirmed: true;
  content_hash: string;
  evidence: string;
  reviewed_at: string;
};

export type ResearchRuleEvidence = {
  evidence: components["schemas"]["ResearchConditionEvidence"];
  rule_id: string;
};

export type ResearchSelection = {
  candidateId: string;
  evidenceRefs: Array<string>;
  levelId: string;
  priceFen: number;
  purpose: "SEVERE_EXIT" | "REMINDER" | "A1" | "A2" | "REDUCE" | "ORDINARY_EXIT";
};

export type ResearchSignalReference = {
  basis_id: string;
  blockers: Array<string>;
  bucket: "TACTICAL";
  capital_execution?: (components["schemas"]["CapitalAssessment"]) | (null);
  confirmation_kind?: "OFFICIAL_DAILY_CLOSE" | "COMPLETED_BAR_CLOSE";
  confirmed_at?: (string) | (null);
  confirmed_trade_date: string;
  evidence: Array<(components["schemas"]["DailyConditionEvidence"]) | (components["schemas"]["UnifiedConditionEvidence"])>;
  evidence_fingerprint: string;
  executable_qty: number;
  execution_date: (string) | (null);
  execution_expires_at?: (string) | (null);
  execution_window?: "NEXT_EXCHANGE_SESSION_ONLY" | "CURRENT_SESSION";
  lineage: string;
  market_linkage_ref: string;
  occurrence_mode?: ("ONCE_PER_RULE" | "AFTER_RULE_COMPLETED") | (null);
  plan_version_id: string;
  planned_qty: number;
  pretrade_execution?: (components["schemas"]["EconomicsResult"]) | (null);
  pretrade_ref?: (string) | (null);
  reset_trade_date?: (string) | (null);
  review_id: string;
  revision?: (number) | (null);
  risk_invalidated?: boolean;
  rule_id: string;
  side: "BUY" | "SELL";
  signal_id: string;
  simulated_qty: number;
  state: "CONFIRMED" | "READY" | "EXPIRED" | "INVALIDATED" | "SIMULATED";
};

export type ResearchSimulation = {
  at: string;
  kind: "SIMULATE";
  occurrence?: (number) | (null);
  operation_id: string;
  order: number;
  quantity: number;
  risk_kind?: ("ORDINARY_TECHNICAL" | "SEVERE_TECHNICAL") | (null);
  rule_id?: (string) | (null);
};

export type ResearchSnapshotCommand = {
  allowFetch?: boolean;
  supplement?: (components["schemas"]["SupplementIn"]) | (null);
  symbol: string;
};

export type ResearchSnapshotView = {
  asOf: string;
  basisId: string;
  diagnostics: Array<{
      [key: string]: string;
    }>;
  evidence: {
    [key: string]: components["schemas"]["JsonValue"];
  };
  financials: Array<{
      [key: string]: components["schemas"]["JsonValue"];
    }>;
  formulaVersion: "daily-ta-v2";
  gaps: Array<string>;
  identity: {
    [key: string]: string;
  };
  indicators: {
    [key: string]: (string) | (null);
  };
  levels: Array<{
      [key: string]: components["schemas"]["JsonValue"];
    }>;
  newsStatus: string;
  quality: {
    [key: string]: components["schemas"]["JsonValue"];
  };
  ranges: Array<{
      [key: string]: components["schemas"]["JsonValue"];
    }>;
  readinessPosture: string;
  retrievedAt: string;
  schemaVersion: "research-snapshot-v1";
  seriesHash: string;
  snapshotHash: string;
  snapshotId: string;
  sourceRevision: number;
  symbol: string;
  tradeDate: string;
};

export type ReturnFactRequest = {
  formula_id?: "RETURN";
  window: components["schemas"]["ReturnWindow"];
  window_size: number;
};

export type ReturnIndicatorFactView = {
  formulaDefinitionHash: string;
  formulaId: "RETURN";
  sourceBarHash: string;
  unit: "RATIO";
  value: string;
  window: components["schemas"]["ReturnWindow"];
  windowSize: number;
};

export type ReturnWindow = "FIVE_MINUTE_BUCKETS" | "OFFICIAL_OPEN_DAYS";

export type ReviewIssueKind = "ASSUMPTION" | "WARNING" | "UNMAPPED_TEXT" | "MISSING_EVIDENCE";

export type ReviewResolutionKind = "CONFIRM_MAPPING" | "CONFIRM_POLICY" | "CONFIRM_SOURCE_TREATMENT" | "REPLACED_BY_REVIEWED_CONTENT";

export type ReviewedDailyFact = {
  evidence_requirement: string;
  fact_kind: "PRICE_STRUCTURE" | "VOLUME_OR_CANDLE" | "TECHNICAL" | "TRADE_VIABILITY" | "SIGNAL_INVALIDATION" | "INDEPENDENT_EVENT" | "SEVERE_STRUCTURE" | "SEVERE_DETERIORATION" | "TRADABILITY" | "FULL_SESSION_SUSPENSION";
  type: "REVIEWED_FACT";
  validity_scope: "TRADE_DATE" | "SIGNAL";
};

export type ReviewedPlanLibraryIdentity = {
  planHash: string;
  planVersionId: string;
  reviewedVersionHash: string;
  sourceHash: string;
};

export type ReviewedPlanLibraryItem = {
  effectiveTradeDate: string;
  identity?: (components["schemas"]["ReviewedPlanLibraryIdentity"]) | (null);
  manifestHash: string;
  name: string;
  preparationId: string;
  reviewedAt: string;
  reviewedBase: (components["schemas"]["ReviewedPlanReference"]) | (null);
  sourceId: string;
  symbol: string;
};

export type ReviewedPlanLibraryPage = {
  items: Array<components["schemas"]["ReviewedPlanLibraryItem"]>;
  limit: number;
  offset: number;
  total: number;
};

export type ReviewedPlanReference = {
  manifest_hash: string;
  preparation_id: string;
};

export type RiskHoldingScope = {
  end_trade_date?: (string) | (null);
  mode: "BEFORE_TRADE_DATE" | "FROM_TRADE_DATE";
  trade_date: string;
};

export type RiskLotAllocation = {
  bucket: "CORE" | "TACTICAL";
  id: string;
  quantity: number;
};

export type RiskStatus = "CLEAR" | "BREACHED_PENDING_CONFIRMATION" | "EXIT_PENDING_SETTLEMENT";

export type RuleEligibilityView = {
  action: "BUY" | "SELL" | "RISK_ALERT";
  actionableUntil: (string) | (null);
  currentActionable: boolean;
  reasonCode: ("NO_CURRENT_SIGNAL" | "INTRADAY_EXPIRED" | "RECOVERY_HOLD" | "RISK_NO_LONGER_VALID" | "CURRENT_STATE_UNVERIFIED" | "CACHED_RESULT") | (null);
  ruleId: string;
  sourceAlert: (components["schemas"]["SourceAlertView"]) | (null);
};

export type RuleReadiness = {
  facts: components["schemas"]["RuleReadinessFacts"];
  reason?: ("SOURCE_REVIEW_REQUIRED" | "SAFETY_BLOCKED" | "CONFIGURATION_BLOCKED" | "MISSING_DATA" | "STALE_DATA" | "UNDEFINED_RULE" | "HUMAN_EVIDENCE_REQUIRED" | "EXPECTED_CONFIRMATION" | "SERVICE_PENDING" | "AWAITING_FIRST_EVALUATION" | "AUTHORITY_UNAVAILABLE" | "CONTEXT_CHANGED" | "TARGET_MISMATCH" | "EVIDENCE_EXPIRED" | "DELIVERY_UNVERIFIED" | "UPGRADE_REQUIRED" | "DEPENDENCY_UNVERIFIED" | "BUY_SUSPENSION_LATCHED" | "STRATEGY_START_NOT_REACHED") | (null);
  state: "CONDITION_TRUE" | "CONDITION_FALSE" | "WAITING_OFFICIAL_CONFIRMATION" | "AWAITING_FIRST_EVALUATION" | "MISSING_INPUT" | "BLOCKED" | "UNKNOWN" | "BUY_SUSPENDED";
};

export type RuleReadinessFacts = {
  evaluatedAt: (string) | (null);
  evaluatedTarget: ((components["schemas"]["IntradayEvaluationTarget"] & { kind: "INTRADAY" }) | (components["schemas"]["OfficialCloseEvaluationTarget"] & { kind: "OFFICIAL_CLOSE" })) | (null);
  execution?: components["schemas"]["ReadinessExecutionState"];
  expectedConfirmation?: (components["schemas"]["ExpectedConfirmation"]) | (null);
  expectedTarget: ((components["schemas"]["IntradayEvaluationTarget"] & { kind: "INTRADAY" }) | (components["schemas"]["OfficialCloseEvaluationTarget"] & { kind: "OFFICIAL_CLOSE" })) | (null);
  leaves: Array<components["schemas"]["ConditionReadiness"]>;
  money?: (components["schemas"]["ReadinessMoneyFacts"]) | (null);
  notification?: (components["schemas"]["ReadinessNotificationFacts"]) | (null);
  observation: (components["schemas"]["ReadinessObservation"]) | (null);
  ownerId: string;
  ownerKind: "ORDINARY_RULE" | "ALERT_RULE" | "RISK_BRANCH";
  requirements: components["schemas"]["InventoryRequirements"];
  risk?: (components["schemas"]["ReadinessRiskFacts"]) | (null);
  rootOutcome: ("SATISFIED" | "UNSATISFIED" | "MISSING_INPUT") | (null);
  side: ("BUY" | "SELL") | (null);
};

export type RuntimeDashboardResponse = {
  counts: components["schemas"]["DashboardCounts"];
  marketIndexes: Array<components["schemas"]["MarketIndexSnapshotView"]>;
  marketTurnover: (components["schemas"]["MarketTurnoverSummaryView"]) | (null);
  monitorContractVersion: 2;
  observedAt: string;
  runtimeGeneration: (string) | (null);
  runtimeStatus: components["schemas"]["RuntimeStatusView"];
  sequence: number;
  symbols: Array<(components["schemas"]["UnavailablePlanEntryView"]) | (components["schemas"]["LegacyPlanEntryView"]) | (components["schemas"]["ExplicitPlanEntryView"]) | (components["schemas"]["ConditionPlanEntryView"])>;
};

export type RuntimeGapView = {
  barEnd: string;
  symbol: string;
};

export type RuntimeHealthV2Response = {
  cooldownUntil: (string) | (null);
  database: components["schemas"]["DatabaseHealthView"];
  delivery: components["schemas"]["DeliveryHealthView"];
  executor: components["schemas"]["ExecutorHealthView"];
  gaps: Array<components["schemas"]["RuntimeGapView"]>;
  lastCompletedMinute: (string) | (null);
  lastCompletedMinuteAgeSeconds: (number) | (null);
  latestEvaluationAgeSeconds: (number) | (null);
  latestEvaluationAt: (string) | (null);
  monitorContractVersion: 2;
  observedAt: string;
  providers: Array<components["schemas"]["ProviderHealthView"]>;
  runtimeGeneration: (string) | (null);
  runtimeStatus: components["schemas"]["RuntimeStatusView"];
  startedAt: (string) | (null);
  stoppedAt: (string) | (null);
};

export type RuntimeHeartbeatFrame = {
  monitorContractVersion: 2;
  observedAt: string;
  runtimeGeneration: (string) | (null);
  runtimeStatus: components["schemas"]["RuntimeStatusView"];
  sequence: number;
  type: "heartbeat";
};

export type RuntimeInactiveSymbolResponse = {
  availability: "UNAVAILABLE";
  monitorContractVersion: 2;
  observedAt: string;
  reasonCode: "NO_ACTIVE_PLAN";
  runtimeGeneration: (string) | (null);
  runtimeStatus: components["schemas"]["RuntimeStatusView"];
  sequence: number;
  symbol: string;
};

export type RuntimeLegacyDetailsView = {
  indexConditionEvidence: Array<components["schemas"]["IndexConditionEvidenceView"]>;
  positionLots: Array<components["schemas"]["trade_plan_monitor__web__routers__symbols__PositionLotView"]>;
  referenceMarket: (components["schemas"]["SymbolReferenceMarketView"]) | (null);
};

export type RuntimeResourceStatus = "UNVERIFIED" | "READY" | "DEGRADED" | "ERROR" | "STOPPED";

export type RuntimeSnapshotRequiredFrame = {
  monitorContractVersion: 2;
  reason: "REPLAY_UNAVAILABLE";
  sequence: number;
  type: "snapshot.required";
};

export type RuntimeStatusView = {
  coordinator: components["schemas"]["CoordinatorStatusView"];
  lastProgressAt: (string) | (null);
  lifecycle: "STARTING" | "RUNNING" | "STOPPING" | "STOPPED";
  mode: "RECOVERING" | "MONITORING" | "STANDBY" | "DEGRADED" | "BLOCKED";
  nextRetryAt: (string) | (null);
  nextWakeAt: (string) | (null);
  reasonCode: ("RUNTIME_STARTING" | "RUNTIME_STOPPING" | "RUNTIME_STOPPED" | "RUNTIME_FAULT" | "COORDINATOR_STALLED" | "STORAGE_UNAVAILABLE" | "BEFORE_FIRST_MINUTE" | "SESSION_BREAK" | "SESSION_CLOSED" | "NO_ACTIVE_PLANS" | "AWAITING_FIRST_EVALUATION" | "CALENDAR_UNKNOWN" | "REFERENCE_PENDING" | "COVERAGE_INCOMPLETE" | "CLOSE_PENDING" | "PUBLICATION_PENDING" | "PROVIDER_UNAVAILABLE" | "RATE_LIMITED" | "CREDENTIAL_MISSING" | "PERMISSION_DENIED" | "SEMANTICS_INCOMPATIBLE" | "CONFIGURATION_INVALID" | "HISTORY_UNAVAILABLE" | "STATE_UNAVAILABLE" | "GENERATION_CHANGED" | "NEEDS_RESTART" | "LEGACY_PLANS_REQUIRE_REVIEW" | "INTERRUPTION_REVIEW_REQUIRED" | "SCOPED_DEPENDENCY_FAILURE") | (null);
  scopes: Array<(components["schemas"]["PlanScopeView"] & { kind: "PLAN" }) | (components["schemas"]["IndexScopeView"] & { kind: "INDEX" }) | (components["schemas"]["ProviderScopeView"] & { kind: "PROVIDER" }) | (components["schemas"]["CalendarScopeView"] & { kind: "CALENDAR" })>;
};

export type RuntimeSymbolCollectionResponse = {
  items: Array<(components["schemas"]["UnavailablePlanEntryView"]) | (components["schemas"]["LegacyPlanEntryView"]) | (components["schemas"]["ExplicitPlanEntryView"]) | (components["schemas"]["ConditionPlanEntryView"])>;
  limit: number;
  monitorContractVersion: 2;
  observedAt: string;
  offset: number;
  runtimeGeneration: (string) | (null);
  runtimeStatus: components["schemas"]["RuntimeStatusView"];
  sequence: number;
  total: number;
};

export type RuntimeSymbolDetailResponse = {
  legacyDetails: (components["schemas"]["RuntimeLegacyDetailsView"]) | (null);
  monitorContractVersion: 2;
  observedAt: string;
  runtimeGeneration: (string) | (null);
  runtimeStatus: components["schemas"]["RuntimeStatusView"];
  sequence: number;
  summary: (components["schemas"]["UnavailablePlanEntryView"]) | (components["schemas"]["LegacyPlanEntryView"]) | (components["schemas"]["ExplicitPlanEntryView"]) | (components["schemas"]["ConditionPlanEntryView"]);
};

export type RuntimeSymbolHealthResponse = {
  monitorContractVersion: 2;
  observedAt: string;
  runtimeGeneration: (string) | (null);
  runtimeStatus: components["schemas"]["RuntimeStatusView"];
  scope: components["schemas"]["PlanScopeView"];
};

export type ScheduledLoopAuditEvent = {
  at: string;
  authority_id: (string) | (null);
  cause_event_id: (string) | (null);
  event_id: string;
  payload: (components["schemas"]["LoopAuditPayload"]) | (components["schemas"]["LoopPlanTransition"]);
  run_id: string;
  schema_version?: "monitor-loop-event-v2";
  sequence: number;
  version_id: (string) | (null);
};

export type ScheduledPreparedBacktestRunCommand = {
  capitalProgram?: (components["schemas"]["CapitalReplayProgram"]) | (null);
  costs: components["schemas"]["BacktestLoopCostsInput"];
  endDate?: (string) | (null);
  exceptionProgram?: (components["schemas"]["CapitalExceptionReplayProgram"]) | (components["schemas"]["ExceptionReplayProgram"]) | (null);
  manifestHash: string;
  preparationId: string;
  response: components["schemas"]["BacktestLoopResponseInput"];
  schemaVersion: "prepared-loop-plan-v2";
};

export type ScopeProgressView = {
  completedCount: (number) | (null);
  requiredCount: (number) | (null);
};

export type SecretReferenceView = {
  key: string;
};

export type SecretSource = "NONE" | "STORE";

export type SecretStatusView = {
  configured: boolean;
  generation: number;
  maskedValue: ("********") | (null);
  source: components["schemas"]["SecretSource"];
};

export type SignalType = "WAIT" | "LOW_ZONE_WATCH" | "BLOCKED_DATA" | "BLOCKED_RISK" | "BUY_CORE_READY" | "BUY_TACTICAL_READY" | "PRESSURE_REDUCE_READY" | "RISK_BREACH" | "RISK_RECOVERED" | "RISK_EXIT_READY" | "RISK_EXIT_PENDING_SETTLEMENT";

export type SimulationCommand = {
  cause_id: string;
  expected_cause_revision: number;
  expected_inventory_revision: number;
  plan_version_id: string;
  quantity: number;
};

export type SimulationReceipt = {
  inventory: components["schemas"]["DailyInventoryView"];
  inventory_revision: number;
  lot_allocations?: Array<components["schemas"]["RiskLotAllocation"]>;
  price_fen: number;
  quantity: number;
  side: "BUY" | "SELL";
  signal_id: (string) | (null);
  simulated_at: string;
  simulation_id: string;
};

export type SinglePlanPreparationInput = {
  preparation_id: string;
  sources: Array<components["schemas"]["PreparationSource"]>;
};

export type SingleSourcePreparationInput = {
  preparation_id: string;
  reviewed_base?: (components["schemas"]["ReviewedPlanReference"]) | (null);
  source: components["schemas"]["PreparationSource"];
};

export type SizingResult = {
  atr_fen: (string) | (null);
  blocker: (string) | (null);
  close_fen: (string) | (null);
  q0: (number) | (null);
  tier_index: (number) | (null);
};

export type SizingResultInput = {
  atr_fen: ((number) | (string)) | (null);
  blocker: (string) | (null);
  close_fen: ((number) | (string)) | (null);
  q0: (number) | (null);
  tier_index: (number) | (null);
};

export type SmaFactRequest = {
  formula_id?: "SMA";
  period: number;
};

export type SmaIndicatorFactView = {
  formulaDefinitionHash: string;
  formulaId: "SMA";
  period: number;
  sourceBarHash: string;
  unit: "POINTS";
  value: string;
};

export type SmaLookbackFactRequest = {
  formula_id?: "SMA_LOOKBACK";
  lookback: number;
  period: number;
};

export type SmaLookbackIndicatorFactView = {
  comparisonValue: string;
  formulaDefinitionHash: string;
  formulaId: "SMA_LOOKBACK";
  lookback: number;
  period: number;
  sourceBarHash: string;
  unit: "POINTS";
  value: string;
};

export type SourceAlertView = {
  dataCutoff: string;
  evaluatedAt: string;
  eventId: string;
  resultHash: string;
};

export type SourceBoundField = {
  binding: components["schemas"]["DailyFieldBinding"];
  candidate_content_hash: string;
  clauses: Array<components["schemas"]["DailyClause"]>;
  original_path: string;
  path: string;
  source_hash: string;
  source_id: string;
  supplement?: (components["schemas"]["DailySupplement"]) | (null);
};

export type SourceClauseView = {
  clauseId: string;
  disposition: components["schemas"]["ClauseDisposition"];
  end: number;
  excerpt: string;
  paths?: Array<string>;
  start: number;
};

export type SourceCoverageIssueView = {
  code: string;
  end: (number) | (null);
  message: string;
  path: string;
  start: (number) | (null);
};

export type SourceCoveragePage = {
  authorityGranted?: false;
  items: Array<(components["schemas"]["SourceObligationRow"] & { kind: "OBLIGATION" }) | (components["schemas"]["SourceIssueRow"] & { kind: "ISSUE" }) | (components["schemas"]["SourceNormalizationRow"] & { kind: "NORMALIZATION_CHANGE" })>;
  limit: number;
  nextCursor: (string) | (null);
  planVersionId: string;
  returnedCount: number;
  summary: components["schemas"]["SourceCoverageSummaryView"];
  totalRows: number;
};

export type SourceCoverageSummaryView = {
  authorityGranted?: false;
  automaticFidelityVerified: boolean;
  canConfirmReview: boolean;
  candidatePlanHash: string;
  contentHash: (string) | (null);
  coverageBundleHash: (string) | (null);
  coverageComplete: boolean;
  coverageEvidenceHash: (string) | (null);
  coverageReviewReceiptHash: (string) | (null);
  coverageRevision: (number) | (null);
  currentReviewBound: boolean;
  issueCount: number;
  mappingHash: (string) | (null);
  normalizationChangeCount: number;
  normalizationHash: (string) | (null);
  obligationCount: number;
  origin: ("AI_NEW" | "AI_HISTORICAL" | "HUMAN") | (null);
  originalReviewEvidenceHash: (string) | (null);
  reason: ("SOURCE_COVERAGE_REQUIRED" | "SOURCE_COVERAGE_STALE" | "SOURCE_COVERAGE_UPGRADE_REQUIRED" | "SOURCE_COVERAGE_LIMIT_EXCEEDED") | (null);
  reviewId: (string) | (null);
  reviewRevision: number;
  reviewState: "UNCONFIRMED" | "CURRENT" | "NEEDS_REVIEW" | "UNKNOWN";
  rulesVersion: ("source-coverage-rules-v1" | "source-coverage-rules-v2") | (null);
  sourceHash: string;
  status: "COMPLETE" | "BLOCKED" | "LEGACY_UNASSESSED" | "UNKNOWN";
  totalRows: number;
};

export type SourceHumanSupplementLinkView = {
  candidateContentHash: string;
  path: string;
  supplementId: string;
};

export type SourceIssueRow = {
  issue: components["schemas"]["SourceCoverageIssueView"];
  kind?: "ISSUE";
  rowIndex: number;
};

export type SourceMappingProposalView = {
  proposedDisposition: "POLICY" | "INVENTORY_ASSERTION" | "BACKGROUND" | "CONTEXT" | "UNRESOLVED" | "UNSUPPORTED";
  proposedPaths: Array<string>;
  reason: string;
  semanticRole: ("DIRECTIVE" | "HISTORICAL" | "ACCOUNT" | "COMMENTARY" | "AMBIGUOUS") | (null);
};

export type SourceNormalizationChangeView = {
  afterHash: string;
  afterJson: string;
  beforeHash: string;
  beforeJson: string;
  evidenceHash: string;
  path: string;
  reason: string;
  sourceHash: string;
  traceRole: "CURRENT_ASSESSMENT" | "HISTORICAL_INPUT";
};

export type SourceNormalizationRow = {
  change: components["schemas"]["SourceNormalizationChangeView"];
  kind?: "NORMALIZATION_CHANGE";
  rowIndex: number;
};

export type SourceObligationRow = {
  kind?: "OBLIGATION";
  obligation: components["schemas"]["SourceObligationView"];
  rowIndex: number;
};

export type SourceObligationView = {
  clauseId: string;
  end: number;
  excerpt: string;
  groupId: (string) | (null);
  humanSupplements: Array<components["schemas"]["SourceHumanSupplementLinkView"]>;
  kind: "DECLARATION" | "PREDICATE" | "RELATION" | "CONTEXT" | "SCOPE_EXCLUSION" | "UNKNOWN";
  mappingProposal: (components["schemas"]["SourceMappingProposalView"]) | (null);
  obligationId: string;
  paths: Array<string>;
  relationIds: Array<string>;
  rulesVersion: "source-coverage-rules-v1" | "source-coverage-rules-v2";
  scope: "PLAN" | "BUY" | "SELL" | "RISK" | "ALERT" | "UNKNOWN";
  semanticsJson: (string) | (null);
  serverState: "MAPPED" | "MAPPED_WITH_REGISTERED_SUPPLEMENT" | "CONTEXT_VERIFIED" | "SCOPE_EXCLUDED" | "UNRESOLVED" | "UNSUPPORTED" | "CONFLICT";
  sourceHash: string;
  start: number;
  version: "source-obligation-v1";
};

export type SourceProcessingView = {
  treatments: Array<(components["schemas"]["InventorySourceTreatmentView"] & { kind: "INVENTORY_ASSERTION" }) | (components["schemas"]["ProductSourceTreatmentView"] & { kind: "PRODUCT_GUARANTEE" })>;
  version: "source-processing-v1";
};

export type SourceSpanView = {
  clauseId: string;
  end: number;
  excerpt: string;
  start: number;
};

export type SupplementIn = {
  company?: (components["schemas"]["CompanyIn"]) | (null);
  financials?: Array<components["schemas"]["FinancialIn"]>;
  news?: Array<components["schemas"]["NewsIn"]>;
  schemaVersion: "research-supplement-v1";
  symbol: string;
};

export type SymbolEventPage = {
  endAt: string;
  items?: Array<components["schemas"]["SymbolEventView"]>;
  limit: number;
  offset: number;
  startAt: string;
  total: number;
};

export type SymbolEventType = "DECISION" | "EPISODE" | "RISK" | "ALERT" | "HEALTH";

export type SymbolEventView = {
  eventId: string;
  eventType: components["schemas"]["SymbolEventType"];
  messageText: (string) | (null);
  occurredAt: string;
  resultHash: (string) | (null);
  sequence: number;
  signalType: (components["schemas"]["SignalType"]) | (null);
  symbol: string;
};

export type SymbolReferenceMarketView = {
  board: components["schemas"]["Board"];
  conditionProgress: components["schemas"]["IndexConditionProgressView"];
  dataAt: (string) | (null);
  displayName: string;
  health: components["schemas"]["MarketIndexHealth"];
  indexCode: components["schemas"]["MarketIndexCode"];
  issues: Array<components["schemas"]["MarketIndexIssueCode"]>;
  mappingVersion: "board-index-map-v1";
  snapshotHash: (string) | (null);
};

export type TierSizing = {
  base_qty: number;
  metric: "ATR14_OVER_CLOSE";
  mode: "ATR_RATIO_TIERS";
  tiers: Array<components["schemas"]["VolatilityTier"]>;
};

export type TierSizingInput = {
  base_qty: number;
  metric: "ATR14_OVER_CLOSE";
  mode: "ATR_RATIO_TIERS";
  tiers: Array<components["schemas"]["VolatilityTierInput"]>;
};

export type TradeReconciliationCommand = {
  action: "REGISTER" | "REVERSE";
  actualPriceFen?: (number) | (null);
  causeId: string;
  executedAt?: (string) | (null);
  expectedCauseRevision: number;
  expectedInventoryRevision: number;
  planVersionId: string;
  quantity: number;
  reason: string;
  simulationId?: (string) | (null);
};

export type TradeReconciliationOption = {
  action: "REGISTER" | "REVERSE";
  blocker: (string) | (null);
  causeId: string;
  causeRevision: number;
  executionDate: string;
  inventoryRevision: number;
  priceFen: (number) | (null);
  quantity: number;
  ruleId: string;
  side: "BUY" | "SELL";
  simulationId: (string) | (null);
};

export type TradeReconciliationReceipt = {
  action: "REGISTER" | "REVERSE";
  executedAt: string;
  inventory: components["schemas"]["DailyInventoryApiView"];
  priceFen: number;
  quantity: number;
  recordedAt: string;
  side: "BUY" | "SELL";
  simulationId: string;
};

export type TradingDay = {
  cal_date: string;
  exchange: "SSE" | "SZSE" | "BSE";
  is_open: boolean;
  previous_trade_date: string;
};

export type UnavailablePlanEntryView = {
  activationRevision: number;
  availability: "UNAVAILABLE";
  closeOverview?: (components["schemas"]["CloseOverviewView"]) | (null);
  currentActionable: false;
  name: string;
  observedAt: string;
  planFamily: "LEGACY_LOW_BUY" | "EXPLICIT_RULES" | "CONDITION_PLAN";
  planHash: string;
  planVersionId: string;
  projectionState: "WAITING" | "RECOVERING" | "BLOCKED";
  reasonCode: "RUNTIME_STARTING" | "RUNTIME_STOPPING" | "RUNTIME_STOPPED" | "RUNTIME_FAULT" | "COORDINATOR_STALLED" | "STORAGE_UNAVAILABLE" | "BEFORE_FIRST_MINUTE" | "SESSION_BREAK" | "SESSION_CLOSED" | "NO_ACTIVE_PLANS" | "AWAITING_FIRST_EVALUATION" | "CALENDAR_UNKNOWN" | "REFERENCE_PENDING" | "COVERAGE_INCOMPLETE" | "CLOSE_PENDING" | "PUBLICATION_PENDING" | "PROVIDER_UNAVAILABLE" | "RATE_LIMITED" | "CREDENTIAL_MISSING" | "PERMISSION_DENIED" | "SEMANTICS_INCOMPATIBLE" | "CONFIGURATION_INVALID" | "HISTORY_UNAVAILABLE" | "STATE_UNAVAILABLE" | "GENERATION_CHANGED" | "NEEDS_RESTART" | "LEGACY_PLANS_REQUIRE_REVIEW" | "INTERRUPTION_REVIEW_REQUIRED" | "SCOPED_DEPENDENCY_FAILURE";
  scope: components["schemas"]["PlanScopeView"];
  symbol: string;
};

export type UnboundedCapacity = {
  mode?: "UNBOUNDED";
};

export type UnfilledReason = "NON_EXECUTABLE_SIGNAL" | "SUSPENDED" | "MISSING_NEXT_MINUTE" | "NO_NEXT_MINUTE" | "LIMIT_UP_LOCKED" | "LIMIT_DOWN_LOCKED" | "INSUFFICIENT_CASH" | "MAX_POSITION_REACHED" | "TARGET_POSITION_REACHED" | "TARGET_LOT_NOT_FOUND" | "T_PLUS_ONE";

export type UnifiedAlertRule = {
  condition: ((components["schemas"]["UnifiedPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRoute"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRoute"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGte"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAll"] & { type: "ALL" }) | (components["schemas"]["UnifiedAny"] & { type: "ANY" })) | (components["schemas"]["MinutePriceThreshold"]);
  confirmation: ((components["schemas"]["OfficialDailyConfirmation"] & { kind: "OFFICIAL_DAILY_CLOSE" }) | (components["schemas"]["CompletedMinuteConfirmation"] & { kind: "COMPLETED_BAR_CLOSE" })) | (components["schemas"]["OneMinuteConfirmation"]);
  kind: "RISK_ALERT";
  rule_id: string;
};

export type UnifiedAll = {
  conditions: Array<(components["schemas"]["UnifiedPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRoute"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRoute"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGte"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAll"] & { type: "ALL" }) | (components["schemas"]["UnifiedAny"] & { type: "ANY" })>;
  type: "ALL";
};

export type UnifiedAllInput = {
  conditions: Array<(components["schemas"]["UnifiedPriceCompareInput"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatioInput"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatioInput"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompareInput"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequenceInput"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRouteInput"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRouteInput"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGteInput"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAllInput"] & { type: "ALL" }) | (components["schemas"]["UnifiedAnyInput"] & { type: "ANY" })>;
  type: "ALL";
};

export type UnifiedAny = {
  conditions: Array<(components["schemas"]["UnifiedPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRoute"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRoute"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGte"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAll"] & { type: "ALL" }) | (components["schemas"]["UnifiedAny"] & { type: "ANY" })>;
  type: "ANY";
};

export type UnifiedAnyInput = {
  conditions: Array<(components["schemas"]["UnifiedPriceCompareInput"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatioInput"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatioInput"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompareInput"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequenceInput"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRouteInput"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRouteInput"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGteInput"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAllInput"] & { type: "ALL" }) | (components["schemas"]["UnifiedAnyInput"] & { type: "ANY" })>;
  type: "ANY";
};

export type UnifiedConditionEvidence = {
  bar_ids?: Array<string>;
  basis_id?: (string) | (null);
  children?: Array<components["schemas"]["UnifiedConditionEvidence"]>;
  condition: (components["schemas"]["UnifiedPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRoute"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRoute"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGte"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAll"] & { type: "ALL" }) | (components["schemas"]["UnifiedAny"] & { type: "ANY" });
  execution_expires_at?: (string) | (null);
  fact_ids?: Array<string>;
  operands?: Array<string>;
  outcome: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  reason?: (string) | (null);
  session_dates?: Array<unknown>;
};

export type UnifiedConditionEvidenceInput = {
  bar_ids?: Array<string>;
  basis_id?: (string) | (null);
  children?: Array<components["schemas"]["UnifiedConditionEvidenceInput"]>;
  condition: (components["schemas"]["UnifiedPriceCompareInput"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatioInput"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatioInput"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompareInput"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequenceInput"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRouteInput"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRouteInput"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGteInput"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAllInput"] & { type: "ALL" }) | (components["schemas"]["UnifiedAnyInput"] & { type: "ANY" });
  execution_expires_at?: (string) | (null);
  fact_ids?: Array<string>;
  operands?: Array<string>;
  outcome: "SATISFIED" | "UNSATISFIED" | "MISSING_INPUT";
  reason?: (string) | (null);
  session_dates?: Array<unknown>;
};

export type UnifiedDraftAlertRule = {
  condition: ((components["schemas"]["UnifiedPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRoute"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRoute"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGte"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAll"] & { type: "ALL" }) | (components["schemas"]["UnifiedAny"] & { type: "ANY" })) | (components["schemas"]["MinutePriceThreshold"]) | (null);
  confirmation: ((components["schemas"]["OfficialDailyConfirmation"] & { kind: "OFFICIAL_DAILY_CLOSE" }) | (components["schemas"]["CompletedMinuteConfirmation"] & { kind: "COMPLETED_BAR_CLOSE" })) | (components["schemas"]["OneMinuteConfirmation"]) | (null);
  kind: ("RISK_ALERT") | (null);
  rule_id: (string) | (null);
};

export type UnifiedDraftAlertRuleInput = {
  condition: ((components["schemas"]["UnifiedPriceCompareInput"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatioInput"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatioInput"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompareInput"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequenceInput"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRouteInput"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRouteInput"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGteInput"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAllInput"] & { type: "ALL" }) | (components["schemas"]["UnifiedAnyInput"] & { type: "ANY" })) | (components["schemas"]["MinutePriceThreshold"]) | (null);
  confirmation: ((components["schemas"]["OfficialDailyConfirmation"] & { kind: "OFFICIAL_DAILY_CLOSE" }) | (components["schemas"]["CompletedMinuteConfirmation"] & { kind: "COMPLETED_BAR_CLOSE" })) | (components["schemas"]["OneMinuteConfirmation"]) | (null);
  kind: ("RISK_ALERT") | (null);
  rule_id: (string) | (null);
};

export type UnifiedDraftLevels = {
  low_buy: (components["schemas"]["DailyDraftZone"]) | (null);
  pressure: (components["schemas"]["DailyDraftZone"]) | (null);
  risk_comparison: ("LT" | "LTE") | (null);
  risk_line_fen: (number) | (null);
};

export type UnifiedDraftPosition = {
  allocation_evidence?: (string) | (null);
  allocation_provenance?: ("EXISTING_CONFIRMED" | "PROPOSED") | (null);
  core_target_qty?: (number) | (null);
  max_qty: (number) | (null);
  tactical_target_qty?: (number) | (null);
};

export type UnifiedDraftRisk = {
  condition: ((components["schemas"]["UnifiedPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRoute"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRoute"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGte"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAll"] & { type: "ALL" }) | (components["schemas"]["UnifiedAny"] & { type: "ANY" })) | (null);
  evidence_mode: ("TWO_OFFICIAL_CLOSES" | "STRUCTURE_AND_DETERIORATION") | (null);
  execution_window?: ("NEXT_EXCHANGE_SESSION_ONLY") | (null);
  holding_scope?: (components["schemas"]["RiskHoldingScope"]) | (null);
  involves_core: (boolean) | (null);
  kind: "ORDINARY_TECHNICAL" | "SEVERE_TECHNICAL";
  priority: (number) | (null);
  risk_comparison?: ("LT" | "LTE") | (null);
  risk_line_fen?: (number) | (null);
  rule_id?: (string) | (null);
  scope_evidence: (string) | (null);
  suspension_confirmation_policy: ("RESUME_FIRST_CLOSE" | "RESTART_ADJACENT_PAIR") | (null);
  target_core_qty: (number) | (null);
  target_tactical_qty: (number) | (null);
};

export type UnifiedDraftRiskInput = {
  condition: ((components["schemas"]["UnifiedPriceCompareInput"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatioInput"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatioInput"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompareInput"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequenceInput"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRouteInput"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRouteInput"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGteInput"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAllInput"] & { type: "ALL" }) | (components["schemas"]["UnifiedAnyInput"] & { type: "ANY" })) | (null);
  evidence_mode: ("TWO_OFFICIAL_CLOSES" | "STRUCTURE_AND_DETERIORATION") | (null);
  execution_window?: ("NEXT_EXCHANGE_SESSION_ONLY") | (null);
  holding_scope?: (components["schemas"]["RiskHoldingScope"]) | (null);
  involves_core: (boolean) | (null);
  kind: "ORDINARY_TECHNICAL" | "SEVERE_TECHNICAL";
  priority: (number) | (null);
  risk_comparison?: ("LT" | "LTE") | (null);
  risk_line_fen?: (number) | (null);
  rule_id?: (string) | (null);
  scope_evidence: (string) | (null);
  suspension_confirmation_policy: ("RESUME_FIRST_CLOSE" | "RESTART_ADJACENT_PAIR") | (null);
  target_core_qty: (number) | (null);
  target_tactical_qty: (number) | (null);
};

export type UnifiedDraftRule = {
  bucket: ("TACTICAL") | (null);
  condition: ((components["schemas"]["UnifiedPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRoute"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRoute"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGte"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAll"] & { type: "ALL" }) | (components["schemas"]["UnifiedAny"] & { type: "ANY" })) | (null);
  confirmation: ((components["schemas"]["OfficialDailyConfirmation"] & { kind: "OFFICIAL_DAILY_CLOSE" }) | (components["schemas"]["CompletedMinuteConfirmation"] & { kind: "COMPLETED_BAR_CLOSE" })) | (null);
  confirmation_index_gate?: (components["schemas"]["DailyConfirmationIndexGate"]) | (null);
  execution_open_max_fen?: (number) | (null);
  execution_window: ("NEXT_EXCHANGE_SESSION_ONLY" | "CURRENT_SESSION") | (null);
  independent_signal: ((components["schemas"]["DailyIndependentEvent"] & { mode: "REVIEWED_INDEPENDENT_EVENT" }) | (components["schemas"]["UnifiedResetPolicy"] & { mode: "LATER_CLOSE_RESET_THEN_CONFIRM" }) | (components["schemas"]["OncePerRule"] & { mode: "ONCE_PER_RULE" }) | (components["schemas"]["AfterRuleCompleted"] & { mode: "AFTER_RULE_COMPLETED" })) | (null);
  invalidation: ("RISK_OR_REVIEWED_INVALIDATION") | (null);
  quantity: (number) | (null);
  rule_id: (string) | (null);
  side: "BUY" | "SELL";
  status: ("ENABLED") | (null);
  validity: (components["schemas"]["PlanActiveValidity"]) | (components["schemas"]["DailyValidity"]) | (null);
  zone: ("LOW_BUY" | "PRESSURE") | (null);
};

export type UnifiedDraftRuleInput = {
  bucket: ("TACTICAL") | (null);
  condition: ((components["schemas"]["UnifiedPriceCompareInput"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatioInput"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatioInput"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompareInput"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequenceInput"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRouteInput"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRouteInput"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGteInput"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAllInput"] & { type: "ALL" }) | (components["schemas"]["UnifiedAnyInput"] & { type: "ANY" })) | (null);
  confirmation: ((components["schemas"]["OfficialDailyConfirmation"] & { kind: "OFFICIAL_DAILY_CLOSE" }) | (components["schemas"]["CompletedMinuteConfirmation"] & { kind: "COMPLETED_BAR_CLOSE" })) | (null);
  confirmation_index_gate?: (components["schemas"]["DailyConfirmationIndexGate"]) | (null);
  execution_open_max_fen?: (number) | (null);
  execution_window: ("NEXT_EXCHANGE_SESSION_ONLY" | "CURRENT_SESSION") | (null);
  independent_signal: ((components["schemas"]["DailyIndependentEvent"] & { mode: "REVIEWED_INDEPENDENT_EVENT" }) | (components["schemas"]["UnifiedResetPolicyInput"] & { mode: "LATER_CLOSE_RESET_THEN_CONFIRM" }) | (components["schemas"]["OncePerRule"] & { mode: "ONCE_PER_RULE" }) | (components["schemas"]["AfterRuleCompleted"] & { mode: "AFTER_RULE_COMPLETED" })) | (null);
  invalidation: ("RISK_OR_REVIEWED_INVALIDATION") | (null);
  quantity: (number) | (null);
  rule_id: (string) | (null);
  side: "BUY" | "SELL";
  status: ("ENABLED") | (null);
  validity: (components["schemas"]["PlanActiveValidity"]) | (components["schemas"]["DailyValidity"]) | (null);
  zone: ("LOW_BUY" | "PRESSURE") | (null);
};

export type UnifiedExecutionPolicy = {
  ordinary_conflict: "BLOCK_BOTH";
  risk_priority: "SEVERE_THEN_ORDINARY";
  same_signal: "ONE_PLANNED_QUANTITY";
};

export type UnifiedFixedReference = {
  as_of: (string) | (null);
  mode: "FIXED";
  source: string;
  unit: "FEN" | "INDICATOR";
  value: string;
};

export type UnifiedFixedReferenceInput = {
  as_of: (string) | (null);
  mode: "FIXED";
  source: string;
  unit: "FEN" | "INDICATOR";
  value: (number) | (string);
};

export type UnifiedFromDayActivation = {
  mode: "FROM_TRADING_DAY";
  trading_day: string;
};

export type UnifiedLevels = {
  low_buy: (components["schemas"]["DailyZone"]) | (null);
  pressure: (components["schemas"]["DailyZone"]) | (null);
  risk_comparison: ("LT" | "LTE") | (null);
  risk_line_fen: (number) | (null);
};

export type UnifiedMonitoring = {
  comparability_requirement: "CURRENT_QUOTE_BASIS";
  indicator_formula_version: "daily-ta-v2";
  macd_min_observations: number;
  price_basis: "QFQ";
  source_requirement: "ONE_VERIFIED_PROVIDER";
};

export type UnifiedPlanDraft = {
  activation: ((components["schemas"]["DailyManualActivation"] & { mode: "MANUAL" }) | (components["schemas"]["DailyDayActivation"] & { mode: "TRADING_DAY" }) | (components["schemas"]["DailyRangeActivation"] & { mode: "DATE_RANGE" }) | (components["schemas"]["UnifiedFromDayActivation"] & { mode: "FROM_TRADING_DAY" })) | (null);
  alert_rules?: Array<components["schemas"]["UnifiedDraftAlertRule"]>;
  buy_lifecycle?: (components["schemas"]["DailyBuyLifecycle"]) | (null);
  execution_mode?: "CONDITION_PLAN";
  execution_policy: (components["schemas"]["UnifiedExecutionPolicy"]) | (null);
  execution_version?: "condition-plan-v1";
  levels: (components["schemas"]["UnifiedDraftLevels"]) | (null);
  market: "SSE" | "SZSE" | "BSE";
  metadata: components["schemas"]["DailyMetadata"];
  monitoring: (components["schemas"]["UnifiedMonitoring"]) | (null);
  name: string;
  ordinary_rules: Array<components["schemas"]["UnifiedDraftRule"]>;
  plan_id: string;
  position: components["schemas"]["UnifiedDraftPosition"];
  risk_branches: Array<(components["schemas"]["UnifiedDraftRisk"]) | (components["schemas"]["FilledRouteRiskBranch"])>;
  schema_version?: 5;
  symbol: string;
  trading_rules?: components["schemas"]["DailyTradingRules"];
  version: number;
};

export type UnifiedPlanDraftInput = {
  activation: ((components["schemas"]["DailyManualActivation"] & { mode: "MANUAL" }) | (components["schemas"]["DailyDayActivation"] & { mode: "TRADING_DAY" }) | (components["schemas"]["DailyRangeActivation"] & { mode: "DATE_RANGE" }) | (components["schemas"]["UnifiedFromDayActivation"] & { mode: "FROM_TRADING_DAY" })) | (null);
  alert_rules?: Array<components["schemas"]["UnifiedDraftAlertRuleInput"]>;
  buy_lifecycle?: (components["schemas"]["DailyBuyLifecycle"]) | (null);
  execution_mode?: "CONDITION_PLAN";
  execution_policy: (components["schemas"]["UnifiedExecutionPolicy"]) | (null);
  execution_version?: "condition-plan-v1";
  levels: (components["schemas"]["UnifiedDraftLevels"]) | (null);
  market: "SSE" | "SZSE" | "BSE";
  metadata: components["schemas"]["DailyMetadata"];
  monitoring: (components["schemas"]["UnifiedMonitoring"]) | (null);
  name: string;
  ordinary_rules: Array<components["schemas"]["UnifiedDraftRuleInput"]>;
  plan_id: string;
  position: components["schemas"]["UnifiedDraftPosition"];
  risk_branches: Array<(components["schemas"]["UnifiedDraftRiskInput"]) | (components["schemas"]["FilledRouteRiskBranch"])>;
  schema_version?: 5;
  symbol: string;
  trading_rules?: components["schemas"]["DailyTradingRules"];
  version: number;
};

export type UnifiedPositionPolicy = {
  allocation_evidence?: (string) | (null);
  allocation_provenance?: ("EXISTING_CONFIRMED" | "PROPOSED") | (null);
  core_target_qty?: (number) | (null);
  max_qty: number;
  tactical_target_qty?: (number) | (null);
};

export type UnifiedPriceCompare = {
  comparator: "LT" | "LTE" | "EQ" | "GTE" | "GT";
  field: "open" | "high" | "low" | "close";
  offset: number;
  reference: (components["schemas"]["UnifiedFixedReference"] & { mode: "FIXED" }) | (components["schemas"]["DynamicDailyReference"] & { mode: "DYNAMIC" });
  type: "DAILY_PRICE_COMPARE";
};

export type UnifiedPriceCompareInput = {
  comparator: "LT" | "LTE" | "EQ" | "GTE" | "GT";
  field: "open" | "high" | "low" | "close";
  offset: number;
  reference: (components["schemas"]["UnifiedFixedReferenceInput"] & { mode: "FIXED" }) | (components["schemas"]["DynamicDailyReference"] & { mode: "DYNAMIC" });
  type: "DAILY_PRICE_COMPARE";
};

export type UnifiedResearchInput = {
  adjustment_proofs?: Array<components["schemas"]["ResearchAdjustmentProof"]>;
  calendar_extension?: Array<components["schemas"]["TradingDay"]>;
  inventory_known: boolean;
  operations?: Array<(components["schemas"]["ResearchFact"] & { kind: "FACT" }) | (components["schemas"]["ResearchDeactivate"] & { kind: "DEACTIVATE" }) | (components["schemas"]["ResearchReplace"] & { kind: "REPLACE" }) | (components["schemas"]["ResearchSimulation"] & { kind: "SIMULATE" }) | (components["schemas"]["ResearchReassessment"] & { kind: "REASSESS" })>;
  review: components["schemas"]["ResearchReview"];
  schema_version?: "unified-research-input-v1";
  started_at: string;
};

export type UnifiedResetPolicy = {
  mode: "LATER_CLOSE_RESET_THEN_CONFIRM";
  reset_condition: (components["schemas"]["UnifiedPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRoute"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRoute"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGte"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAll"] & { type: "ALL" }) | (components["schemas"]["UnifiedAny"] & { type: "ANY" });
};

export type UnifiedResetPolicyInput = {
  mode: "LATER_CLOSE_RESET_THEN_CONFIRM";
  reset_condition: (components["schemas"]["UnifiedPriceCompareInput"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatioInput"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatioInput"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompareInput"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequenceInput"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRouteInput"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRouteInput"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGteInput"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAllInput"] & { type: "ALL" }) | (components["schemas"]["UnifiedAnyInput"] & { type: "ANY" });
};

export type UnifiedRiskBranch = {
  condition: ((components["schemas"]["UnifiedPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRoute"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRoute"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGte"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAll"] & { type: "ALL" }) | (components["schemas"]["UnifiedAny"] & { type: "ANY" })) | (null);
  evidence_mode: "TWO_OFFICIAL_CLOSES" | "STRUCTURE_AND_DETERIORATION";
  execution_window?: ("NEXT_EXCHANGE_SESSION_ONLY") | (null);
  holding_scope?: (components["schemas"]["RiskHoldingScope"]) | (null);
  involves_core: boolean;
  kind: "ORDINARY_TECHNICAL" | "SEVERE_TECHNICAL";
  priority: number;
  risk_comparison?: ("LT" | "LTE") | (null);
  risk_line_fen?: (number) | (null);
  rule_id?: (string) | (null);
  scope_evidence: string;
  suspension_confirmation_policy?: ("RESUME_FIRST_CLOSE" | "RESTART_ADJACENT_PAIR") | (null);
  target_core_qty: number;
  target_tactical_qty: number;
};

export type UnifiedRule = {
  bucket: "TACTICAL";
  condition: (components["schemas"]["UnifiedPriceCompare"] & { type: "DAILY_PRICE_COMPARE" }) | (components["schemas"]["DailyPriceInRange"] & { type: "DAILY_PRICE_IN_RANGE" }) | (components["schemas"]["DailyVolumeRatio"] & { type: "DAILY_VOLUME_RATIO" }) | (components["schemas"]["DailyCandleRatio"] & { type: "DAILY_CANDLE_RATIO" }) | (components["schemas"]["DailyIndicatorCompare"] & { type: "DAILY_INDICATOR_COMPARE" }) | (components["schemas"]["DailyCloseSequence"] & { type: "DAILY_CLOSE_SEQUENCE" }) | (components["schemas"]["DailyPriorClose"] & { type: "DAILY_PRIOR_CLOSE" }) | (components["schemas"]["DailyPullbackRoute"] & { type: "DAILY_PULLBACK_ROUTE" }) | (components["schemas"]["DailyBreakoutRetestRoute"] & { type: "DAILY_BREAKOUT_RETEST_ROUTE" }) | (components["schemas"]["ReviewedDailyFact"] & { type: "REVIEWED_FACT" }) | (components["schemas"]["MinuteCloseInRange"] & { type: "MINUTE_CLOSE_IN_RANGE" }) | (components["schemas"]["MinuteCloseBelow"] & { type: "MINUTE_CLOSE_BELOW" }) | (components["schemas"]["MinuteVolumeToMeanGte"] & { type: "MINUTE_VOLUME_TO_MEAN_GTE" }) | (components["schemas"]["UnifiedAll"] & { type: "ALL" }) | (components["schemas"]["UnifiedAny"] & { type: "ANY" });
  confirmation: (components["schemas"]["OfficialDailyConfirmation"] & { kind: "OFFICIAL_DAILY_CLOSE" }) | (components["schemas"]["CompletedMinuteConfirmation"] & { kind: "COMPLETED_BAR_CLOSE" });
  confirmation_index_gate?: (components["schemas"]["DailyConfirmationIndexGate"]) | (null);
  execution_open_max_fen?: (number) | (null);
  execution_window: "NEXT_EXCHANGE_SESSION_ONLY" | "CURRENT_SESSION";
  independent_signal: (components["schemas"]["DailyIndependentEvent"] & { mode: "REVIEWED_INDEPENDENT_EVENT" }) | (components["schemas"]["UnifiedResetPolicy"] & { mode: "LATER_CLOSE_RESET_THEN_CONFIRM" }) | (components["schemas"]["OncePerRule"] & { mode: "ONCE_PER_RULE" }) | (components["schemas"]["AfterRuleCompleted"] & { mode: "AFTER_RULE_COMPLETED" });
  invalidation: "RISK_OR_REVIEWED_INVALIDATION";
  quantity: number;
  rule_id: string;
  side: "BUY" | "SELL";
  status: "ENABLED";
  validity: (components["schemas"]["PlanActiveValidity"]) | (components["schemas"]["DailyValidity"]);
  zone: ("LOW_BUY" | "PRESSURE") | (null);
};

export type UnifiedTradePlan = {
  activation: (components["schemas"]["DailyManualActivation"] & { mode: "MANUAL" }) | (components["schemas"]["DailyDayActivation"] & { mode: "TRADING_DAY" }) | (components["schemas"]["DailyRangeActivation"] & { mode: "DATE_RANGE" }) | (components["schemas"]["UnifiedFromDayActivation"] & { mode: "FROM_TRADING_DAY" });
  alert_rules?: Array<components["schemas"]["UnifiedAlertRule"]>;
  buy_lifecycle?: (components["schemas"]["DailyBuyLifecycle"]) | (null);
  execution_mode?: "CONDITION_PLAN";
  execution_policy: components["schemas"]["UnifiedExecutionPolicy"];
  execution_version?: "condition-plan-v1";
  levels: (components["schemas"]["UnifiedLevels"]) | (null);
  market: "SSE" | "SZSE" | "BSE";
  metadata: components["schemas"]["DailyMetadata"];
  monitoring: (components["schemas"]["UnifiedMonitoring"]) | (null);
  name: string;
  ordinary_rules: Array<components["schemas"]["UnifiedRule"]>;
  plan_id: string;
  position: components["schemas"]["UnifiedPositionPolicy"];
  risk_branches: Array<(components["schemas"]["UnifiedRiskBranch"]) | (components["schemas"]["FilledRouteRiskBranch"])>;
  schema_version?: 5;
  symbol: string;
  trading_rules: components["schemas"]["DailyTradingRules"];
  version: number;
};

export type UnknownCapacity = {
  mode?: "UNKNOWN";
};

export type UnknownLoopCash = {
  kind?: "UNKNOWN";
};

export type UnmappedText = {
  end?: (number) | (null);
  excerpt: string;
  material: boolean;
  path: string;
  reason: string;
  start?: (number) | (null);
};

export type UpdateAccountContext = {
  core_qty?: (components["schemas"]["OpeningFact_Annotated_int__FieldInfo_annotation_NoneType__required_True__metadata__Ge_ge_0___Le_le_9007199254740991___MultipleOf_multiple_of_100_____"]) | (null);
  dependency_clause_ids?: Array<string>;
  dependent_rule_ids?: Array<string>;
  tactical_qty?: (components["schemas"]["OpeningFact_Annotated_int__FieldInfo_annotation_NoneType__required_True__metadata__Ge_ge_0___Le_le_9007199254740991___MultipleOf_multiple_of_100_____"]) | (null);
};

export type UserSupplementView = {
  label: "human_confirmed_test_supplement" | "human_confirmed_supplement";
  path: string;
  supplementId: string;
  suppliedAt: string;
  unit: components["schemas"]["BindingUnit"];
  value: (boolean) | (number) | (string) | (null);
};

export type ValidationIssue = {
  activationBlocking: boolean;
  code: string;
  message: string;
  path: string;
  severity: components["schemas"]["ValidationSeverity"];
};

export type ValidationSeverity = "ERROR" | "WARNING";

export type VolatilityTier = {
  lower: string;
  multiplier: string;
  upper: (string) | (null);
};

export type VolatilityTierInput = {
  lower: (number) | (string);
  multiplier: (number) | (string);
  upper: ((number) | (string)) | (null);
};

export type WorkbenchBacktestDataView = {
  blockers: Array<string>;
  endDate: string;
  ready: boolean;
  selectionHash: string;
  selectionId: string;
  syncScope: (components["schemas"]["BacktestDatasetScopeInput"]) | (null);
};

export type WorkbenchBacktestRunCommand = {
  capitalProgram?: (components["schemas"]["CapitalReplayProgram"]) | (null);
  costs: components["schemas"]["BacktestLoopCostsInput"];
  endDate?: (string) | (null);
  exceptionProgram?: (components["schemas"]["CapitalExceptionReplayProgram"]) | (components["schemas"]["ExceptionReplayProgram"]) | (null);
  response: components["schemas"]["BacktestLoopResponseInput"];
  schemaVersion: "workbench-loop-selection-v1";
  selectionHash: string;
  selectionId: string;
};

export type WorkbenchBacktestRunView = {
  availability: components["schemas"]["BacktestResultAvailabilityView"];
  completedAt: string;
  costs: components["schemas"]["LoopCosts"];
  datasetHash: string;
  eventEnd: string;
  eventStart: string;
  fillCount: number;
  frozenPlan: components["schemas"]["LoopPlanVersion"];
  metrics: components["schemas"]["LoopMetrics"];
  openingAccount: components["schemas"]["LoopAccountInput"];
  pinned: boolean;
  planDiagnostics?: (components["schemas"]["LoopDiagnostics"]) | (null);
  planHash: string;
  planVersionId: null;
  provenance: components["schemas"]["WorkbenchLoopProvenanceView"];
  report: components["schemas"]["MonitorLoopReport"];
  reportHash: string;
  response: components["schemas"]["LoopResponsePolicy"];
  revision: number;
  runId: string;
  schemaVersion?: "monitor-loop-result-workbench-v1";
  status: "COMPLETED";
  symbol: string;
};

export type WorkbenchLoopProvenanceView = {
  confirmedAt: string;
  inputHash: string;
  planVersionId: string;
  reviewId: string;
  reviewRevision: number;
  selectionHash: string;
  selectionId: string;
};

export type WorkbenchPlanReference = {
  contentHash: string;
  origin: "WORKBENCH";
  planHash: string;
  planVersionId: string;
  reviewEvidenceHash: string;
  reviewId: string;
  reviewRevision: number;
  sourceHash: string;
};

export type WorkbenchPlanSelection = {
  confirmed_at: string;
  context: components["schemas"]["WorkbenchReplayContext"];
  reviewed: components["schemas"]["WorkbenchReviewedPlan"];
  schema_version?: "workbench-loop-selection-v1";
  selection_id: string;
  version: components["schemas"]["LoopPlanVersion"];
};

export type WorkbenchReplayContext = {
  availableAt?: (string) | (null);
  confirmed: true;
  effectiveTradeDate: string;
  evidence: string;
  informationCutoff: string;
  initialAccount: components["schemas"]["LoopAccountInput"];
};

export type WorkbenchReviewedPlan = {
  draft_json: string;
  mapping_json: string;
  reference: components["schemas"]["WorkbenchPlanReference"];
  source_text: string;
  version: components["schemas"]["LoopPlanVersion"];
};

export type WorkbenchSelectionCommand = {
  context: components["schemas"]["WorkbenchReplayContext"];
  plan: components["schemas"]["WorkbenchPlanReference"];
  schemaVersion: "workbench-loop-selection-v1";
};

export type WorkbenchSelectionView = {
  frozen: components["schemas"]["WorkbenchPlanSelection"];
  schemaVersion?: "workbench-loop-selection-v1";
  selectionHash: string;
  selectionId: string;
};

export type trade_plan_monitor__web__routers__positions__PositionLotView = {
  acquiredTradeDate: string;
  bucket: "CORE" | "TACTICAL";
  closedAt?: (string) | (null);
  costFen: number;
  lotId: string;
  quantity: number;
  relatedAlertId?: (string) | (null);
  remainingQuantity: number;
  revision: number;
  sellableQuantity: number;
  symbol: string;
};

export type trade_plan_monitor__web__routers__symbols__PositionLotView = {
  acquiredTradeDate: string;
  bucket: "CORE" | "TACTICAL";
  costFen: number;
  lotId: string;
  quantity: number;
  remainingQuantity: number;
  sellableQuantity: number;
};

export interface components {
  schemas: {
    AIProviderConfiguration: AIProviderConfiguration;
    AIProviderPage: AIProviderPage;
    AIProviderType: AIProviderType;
    AIProviderView: AIProviderView;
    AIUsageView: AIUsageView;
    ActionableSignalType: ActionableSignalType;
    ActivePlanView: ActivePlanView;
    AfterRuleCompleted: AfterRuleCompleted;
    AlertAcknowledgementCommand: AlertAcknowledgementCommand;
    AlertPage: AlertPage;
    AlertPriceZoneView: AlertPriceZoneView;
    AlertSeverity: AlertSeverity;
    AlertView: AlertView;
    ApiErrorCode: ApiErrorCode;
    AuthoritativeDecisionView: AuthoritativeDecisionView;
    AxisReadiness: AxisReadiness;
    BacktestAssumptionsView: BacktestAssumptionsView;
    BacktestAuthoritativeDecisionView: BacktestAuthoritativeDecisionView;
    BacktestDataHealthView: BacktestDataHealthView;
    BacktestDataSyncCommand: BacktestDataSyncCommand;
    BacktestDataSyncJobResultView: BacktestDataSyncJobResultView;
    BacktestDatasetCoverageView: BacktestDatasetCoverageView;
    BacktestDatasetFiltersView: BacktestDatasetFiltersView;
    BacktestDatasetPage: BacktestDatasetPage;
    BacktestDatasetScopeInput: BacktestDatasetScopeInput;
    BacktestDatasetScopeView: BacktestDatasetScopeView;
    BacktestDatasetVerificationCommand: BacktestDatasetVerificationCommand;
    BacktestDatasetVerificationJobResultView: BacktestDatasetVerificationJobResultView;
    BacktestDatasetView: BacktestDatasetView;
    BacktestDecisionEvidenceView: BacktestDecisionEvidenceView;
    BacktestDecisionReferenceMarketView: BacktestDecisionReferenceMarketView;
    BacktestDecisionView: BacktestDecisionView;
    BacktestDetailFiltersView: BacktestDetailFiltersView;
    BacktestDetailPage: BacktestDetailPage;
    BacktestDetailView: BacktestDetailView;
    BacktestEquityPointView: BacktestEquityPointView;
    BacktestEquitySeries: BacktestEquitySeries;
    BacktestEvidenceFactView: BacktestEvidenceFactView;
    BacktestEvidenceScalar: BacktestEvidenceScalar;
    BacktestExecutionConfigInput: BacktestExecutionConfigInput;
    BacktestExecutionConfigView: BacktestExecutionConfigView;
    BacktestExecutionOutcomeView: BacktestExecutionOutcomeView;
    BacktestFeeBreakdownView: BacktestFeeBreakdownView;
    BacktestFillFiltersView: BacktestFillFiltersView;
    BacktestFillPage: BacktestFillPage;
    BacktestFillView: BacktestFillView;
    BacktestFormulaVersionsView: BacktestFormulaVersionsView;
    BacktestIndexConditionSummaryView: BacktestIndexConditionSummaryView;
    BacktestIndexMaLookbackParametersView: BacktestIndexMaLookbackParametersView;
    BacktestIndexMaParametersView: BacktestIndexMaParametersView;
    BacktestIndexReturnParametersView: BacktestIndexReturnParametersView;
    BacktestInitialLotInput: BacktestInitialLotInput;
    BacktestJobCancellationCommand: BacktestJobCancellationCommand;
    BacktestJobFiltersView: BacktestJobFiltersView;
    BacktestJobPage: BacktestJobPage;
    BacktestJobProgressView: BacktestJobProgressView;
    BacktestJobReceipt: BacktestJobReceipt;
    BacktestJobResultView: BacktestJobResultView;
    BacktestJobView: BacktestJobView;
    BacktestLoopCostsInput: BacktestLoopCostsInput;
    BacktestLoopEventView: BacktestLoopEventView;
    BacktestLoopFillView: BacktestLoopFillView;
    BacktestLoopProvenanceView: BacktestLoopProvenanceView;
    BacktestLoopResponseInput: BacktestLoopResponseInput;
    BacktestLoopRunSummaryView: BacktestLoopRunSummaryView;
    BacktestLoopRunView: BacktestLoopRunView;
    BacktestMarketIndexHealthPointView: BacktestMarketIndexHealthPointView;
    BacktestMarketIndexPointView: BacktestMarketIndexPointView;
    BacktestMarketIndexSeriesView: BacktestMarketIndexSeriesView;
    BacktestMetricsView: BacktestMetricsView;
    BacktestNextStepView: BacktestNextStepView;
    BacktestPositionSummaryView: BacktestPositionSummaryView;
    BacktestReferenceMarketBindingView: BacktestReferenceMarketBindingView;
    BacktestReferenceMarketCoverageView: BacktestReferenceMarketCoverageView;
    BacktestReferenceMarketView: BacktestReferenceMarketView;
    BacktestResultAvailabilityView: BacktestResultAvailabilityView;
    BacktestReviewContext: BacktestReviewContext;
    BacktestReviewEvidence: BacktestReviewEvidence;
    BacktestReviewSelector: BacktestReviewSelector;
    BacktestRuleChangesView: BacktestRuleChangesView;
    BacktestRunCommand: BacktestRunCommand;
    BacktestRunCoverageView: BacktestRunCoverageView;
    BacktestRunFiltersView: BacktestRunFiltersView;
    BacktestRunJobResultView: BacktestRunJobResultView;
    BacktestRunPage: BacktestRunPage;
    BacktestRunPinCommand: BacktestRunPinCommand;
    BacktestRunSummaryView: BacktestRunSummaryView;
    BacktestRunView: BacktestRunView;
    BacktestScheduledEventView: BacktestScheduledEventView;
    BacktestScheduledProvenanceView: BacktestScheduledProvenanceView;
    BacktestScheduledReportHeader: BacktestScheduledReportHeader;
    BacktestScheduledRunSummaryView: BacktestScheduledRunSummaryView;
    BacktestScheduledRunView: BacktestScheduledRunView;
    BacktestScheduledSourceView: BacktestScheduledSourceView;
    BacktestServiceControlReceipt: BacktestServiceControlReceipt;
    BacktestServiceRecoveryCommand: BacktestServiceRecoveryCommand;
    BacktestServiceState: BacktestServiceState;
    BacktestServiceStopCommand: BacktestServiceStopCommand;
    BacktestServiceView: BacktestServiceView;
    BacktestSignalView: BacktestSignalView;
    BarInterval: BarInterval;
    BarPage: BarPage;
    BarView: BarView;
    BindingKind: BindingKind;
    BindingOrigin: BindingOrigin;
    BindingUnit: BindingUnit;
    Board: Board;
    BoundedCapacity: BoundedCapacity;
    BuyDebitResult: BuyDebitResult;
    BuySignalLotReference: BuySignalLotReference;
    BuySuspensionCoverage: BuySuspensionCoverage;
    BuySuspensionDefinition: BuySuspensionDefinition;
    BuySuspensionDraftDefinition: BuySuspensionDraftDefinition;
    BuySuspensionPriceBasis: BuySuspensionPriceBasis;
    BuySuspensionReplacementBinding: BuySuspensionReplacementBinding;
    BuySuspensionReplacementIntent: BuySuspensionReplacementIntent;
    BuySuspensionTrigger: BuySuspensionTrigger;
    CalendarScopeView: CalendarScopeView;
    CapitalAssessment: CapitalAssessment;
    CapitalAuthorityContext: CapitalAuthorityContext;
    CapitalBook: CapitalBook;
    CapitalBookEvent: CapitalBookEvent;
    CapitalBookView: CapitalBookView;
    CapitalCalculation: CapitalCalculation;
    CapitalExceptionReplayProgram: CapitalExceptionReplayProgram;
    CapitalInventoryLot: CapitalInventoryLot;
    CapitalLinkageReference: CapitalLinkageReference;
    CapitalLot: CapitalLot;
    CapitalMarketDecision: CapitalMarketDecision;
    CapitalMarketDecisionInput: CapitalMarketDecisionInput;
    CapitalOnlyLimit: CapitalOnlyLimit;
    CapitalOpeningApiCommand: CapitalOpeningApiCommand;
    CapitalOpeningLot: CapitalOpeningLot;
    CapitalOpeningReceipt: CapitalOpeningReceipt;
    CapitalPreviewCommand: CapitalPreviewCommand;
    CapitalPreviewView: CapitalPreviewView;
    CapitalReplayOutcome: CapitalReplayOutcome;
    CapitalReplayProgram: CapitalReplayProgram;
    CapitalResearchInput: CapitalResearchInput;
    CapitalSignalReference: CapitalSignalReference;
    CapturedReminder: CapturedReminder;
    CertifiedDailyBar: CertifiedDailyBar;
    ChannelErrorCode: ChannelErrorCode;
    ChartCapabilities: ChartCapabilities;
    ChartGap: ChartGap;
    ChartSeriesItem: ChartSeriesItem;
    ChartSeriesView: ChartSeriesView;
    ClauseDisposition: ClauseDisposition;
    CloseHistoryResponse: CloseHistoryResponse;
    CloseHistoryRow: CloseHistoryRow;
    CloseOverviewView: CloseOverviewView;
    CloseScheduleView: CloseScheduleView;
    CollectionAttemptView: CollectionAttemptView;
    CollectionCandidateView: CollectionCandidateView;
    CollectionChainReviewDeclaration: CollectionChainReviewDeclaration;
    CollectionCorrectionDeclaration: CollectionCorrectionDeclaration;
    CollectionExtractionCommand: CollectionExtractionCommand;
    CollectionItemCorrectionInput: CollectionItemCorrectionInput;
    CollectionItemReviewDeclaration: CollectionItemReviewDeclaration;
    CollectionItemSummary: CollectionItemSummary;
    CollectionItemView: CollectionItemView;
    CollectionItemsPage: CollectionItemsPage;
    CollectionPreparationCreateInput: CollectionPreparationCreateInput;
    CollectionPreparationFrozenView: CollectionPreparationFrozenView;
    CollectionPreparationView: CollectionPreparationView;
    CollectionRecoveryCommand: CollectionRecoveryCommand;
    CollectionReviewInput: CollectionReviewInput;
    CollectionRevisionCommand: CollectionRevisionCommand;
    CollectionSourceCommand: CollectionSourceCommand;
    CollectionVersionView: CollectionVersionView;
    CombinedCapitalLimit: CombinedCapitalLimit;
    CompanyIn: CompanyIn;
    CompletedMinuteConfirmation: CompletedMinuteConfirmation;
    ConditionOutcome: ConditionOutcome;
    ConditionPlanEntryView: ConditionPlanEntryView;
    ConditionReadiness: ConditionReadiness;
    ConfiguredAIProviderRuntimeView: ConfiguredAIProviderRuntimeView;
    ConfiguredAIRuntimeView: ConfiguredAIRuntimeView;
    ConfirmationSelection: ConfirmationSelection;
    CoordinatorStatusView: CoordinatorStatusView;
    DailyAlertCenterView: DailyAlertCenterView;
    DailyAlertEvent: DailyAlertEvent;
    DailyAll: DailyAll;
    DailyAny: DailyAny;
    DailyBreakoutRetestRoute: DailyBreakoutRetestRoute;
    DailyBreakoutRetestRouteInput: DailyBreakoutRetestRouteInput;
    DailyBuyLifecycle: DailyBuyLifecycle;
    DailyBuySuspensionState: DailyBuySuspensionState;
    DailyCandleRatio: DailyCandleRatio;
    DailyCandleRatioInput: DailyCandleRatioInput;
    DailyClause: DailyClause;
    DailyCloseSequence: DailyCloseSequence;
    DailyCloseSequenceInput: DailyCloseSequenceInput;
    DailyConditionEvidence: DailyConditionEvidence;
    DailyConfirmationIndexGate: DailyConfirmationIndexGate;
    DailyDayActivation: DailyDayActivation;
    DailyDraftZone: DailyDraftZone;
    DailyEditorSchemaView: DailyEditorSchemaView;
    DailyEvaluationApiView: DailyEvaluationApiView;
    DailyExecutionQuote: DailyExecutionQuote;
    DailyFactCommand: DailyFactCommand;
    DailyFactConditionSelection: DailyFactConditionSelection;
    DailyFactRevision: DailyFactRevision;
    DailyFieldBinding: DailyFieldBinding;
    DailyIndependentEvent: DailyIndependentEvent;
    DailyIndicatorCompare: DailyIndicatorCompare;
    DailyIndicatorCompareInput: DailyIndicatorCompareInput;
    DailyInventoryApiView: DailyInventoryApiView;
    DailyInventoryResource: DailyInventoryResource;
    DailyInventoryView: DailyInventoryView;
    DailyManualActivation: DailyManualActivation;
    DailyMapping: DailyMapping;
    DailyMetadata: DailyMetadata;
    DailyMutationReceipt: DailyMutationReceipt;
    DailyObsoleteRiskApiView: DailyObsoleteRiskApiView;
    DailyOfficialEvidence: DailyOfficialEvidence;
    DailyOfficialProof: DailyOfficialProof;
    DailyPositionCommand: DailyPositionCommand;
    DailyPriceCompare: DailyPriceCompare;
    DailyPriceInRange: DailyPriceInRange;
    DailyPriorClose: DailyPriorClose;
    DailyPullbackRoute: DailyPullbackRoute;
    DailyPullbackRouteInput: DailyPullbackRouteInput;
    DailyRangeActivation: DailyRangeActivation;
    DailyReviewIssue: DailyReviewIssue;
    DailyReviewPreview: DailyReviewPreview;
    DailyReviewPreviewCommand: DailyReviewPreviewCommand;
    DailyReviewSnapshot: DailyReviewSnapshot;
    DailyRiskAction: DailyRiskAction;
    DailyRiskActionApiView: DailyRiskActionApiView;
    DailyRiskApiView: DailyRiskApiView;
    DailyRiskBirth: DailyRiskBirth;
    DailyRiskEvaluation: DailyRiskEvaluation;
    DailyRiskReassessmentCommand: DailyRiskReassessmentCommand;
    DailyRiskState: DailyRiskState;
    DailyRuleReminderState: DailyRuleReminderState;
    DailySeries: DailySeries;
    DailySignalApiView: DailySignalApiView;
    DailySignalState: DailySignalState;
    DailySimulationCommand: DailySimulationCommand;
    DailySimulationReceipt: DailySimulationReceipt;
    DailySourceExclusion: DailySourceExclusion;
    DailyStateView: DailyStateView;
    DailySupplement: DailySupplement;
    DailySupplementCommand: DailySupplementCommand;
    DailyTechnicalRemainder: DailyTechnicalRemainder;
    DailyTradingRules: DailyTradingRules;
    DailyValidity: DailyValidity;
    DailyVolumeRatio: DailyVolumeRatio;
    DailyVolumeRatioInput: DailyVolumeRatioInput;
    DailyZone: DailyZone;
    DashboardCounts: DashboardCounts;
    DataHealthStatus: DataHealthStatus;
    DataHealthView: DataHealthView;
    DatabaseHealthView: DatabaseHealthView;
    DecisionEvidenceView: DecisionEvidenceView;
    DecisionZone: DecisionZone;
    DeliveryAttemptStatus: DeliveryAttemptStatus;
    DeliveryChannel: DeliveryChannel;
    DeliveryHealthView: DeliveryHealthView;
    DerivedQuantityPolicy: DerivedQuantityPolicy;
    DiagnosticEvaluationCommand: DiagnosticEvaluationCommand;
    DiagnosticEvaluationView: DiagnosticEvaluationView;
    DraftCapitalOnlyLimit: DraftCapitalOnlyLimit;
    DraftCapitalOnlyLimitInput: DraftCapitalOnlyLimitInput;
    DraftCombinedCapitalLimit: DraftCombinedCapitalLimit;
    DraftCombinedCapitalLimitInput: DraftCombinedCapitalLimitInput;
    DraftDerivedQuantityPolicy: DraftDerivedQuantityPolicy;
    DraftEconomicsGates: DraftEconomicsGates;
    DraftEconomicsGatesInput: DraftEconomicsGatesInput;
    DraftEconomicsPreview: DraftEconomicsPreview;
    DraftEconomicsPreviewInput: DraftEconomicsPreviewInput;
    DraftExceptionPolicy: DraftExceptionPolicy;
    DraftExceptionRoutes: DraftExceptionRoutes;
    DraftFeeComponent: DraftFeeComponent;
    DraftFeeComponentInput: DraftFeeComponentInput;
    DraftFeeSchedule: DraftFeeSchedule;
    DraftFeeScheduleInput: DraftFeeScheduleInput;
    DraftLevelEvidence: DraftLevelEvidence;
    DraftMarketPolicy: DraftMarketPolicy;
    DraftMarketValueCap: DraftMarketValueCap;
    DraftOpenCostCap: DraftOpenCostCap;
    DraftOpenCostCapInput: DraftOpenCostCapInput;
    DraftP3Position: DraftP3Position;
    DraftP3PositionInput: DraftP3PositionInput;
    DraftPretradePolicy: DraftPretradePolicy;
    DraftPretradePolicyInput: DraftPretradePolicyInput;
    DraftProvenance: DraftProvenance;
    DraftQuantityPolicy: DraftQuantityPolicy;
    DraftRequiredEconomics: DraftRequiredEconomics;
    DraftRequiredEconomicsInput: DraftRequiredEconomicsInput;
    DraftReviewIssue: DraftReviewIssue;
    DraftTierSizing: DraftTierSizing;
    DraftTierSizingInput: DraftTierSizingInput;
    DraftVolatilityTier: DraftVolatilityTier;
    DraftVolatilityTierInput: DraftVolatilityTierInput;
    DynamicDailyReference: DynamicDailyReference;
    EconomicsGates: EconomicsGates;
    EconomicsGatesInput: EconomicsGatesInput;
    EconomicsPreview: EconomicsPreview;
    EconomicsPreviewInput: EconomicsPreviewInput;
    EconomicsResult: EconomicsResult;
    EpisodeStatus: EpisodeStatus;
    ErrorDetail: ErrorDetail;
    ErrorPayload: ErrorPayload;
    ErrorResponse: ErrorResponse;
    EvaluationKind: EvaluationKind;
    EvidenceFactView: EvidenceFactView;
    EvidenceKind: EvidenceKind;
    EvidenceUnit: EvidenceUnit;
    ExceptionAuthorityContext: ExceptionAuthorityContext;
    ExceptionBinding: ExceptionBinding;
    ExceptionCalculation: ExceptionCalculation;
    ExceptionCandidate: ExceptionCandidate;
    ExceptionCandidateInput: ExceptionCandidateInput;
    ExceptionCandidateResource: ExceptionCandidateResource;
    ExceptionDecisionApiCommand: ExceptionDecisionApiCommand;
    ExceptionEvent: ExceptionEvent;
    ExceptionExecutionRequestOutcome: ExceptionExecutionRequestOutcome;
    ExceptionPreviewApiCommand: ExceptionPreviewApiCommand;
    ExceptionPreviewApiView: ExceptionPreviewApiView;
    ExceptionReceiptApiView: ExceptionReceiptApiView;
    ExceptionReplayOutcome: ExceptionReplayOutcome;
    ExceptionReplayProgram: ExceptionReplayProgram;
    ExceptionResearchInput: ExceptionResearchInput;
    ExceptionRevocationApiCommand: ExceptionRevocationApiCommand;
    ExceptionRoutes: ExceptionRoutes;
    ExceptionSignalSeed: ExceptionSignalSeed;
    ExceptionSignalSeedInput: ExceptionSignalSeedInput;
    ExecutionStatus: ExecutionStatus;
    ExecutorHealthView: ExecutorHealthView;
    ExpectedConfirmation: ExpectedConfirmation;
    ExplicitAlertView: ExplicitAlertView;
    ExplicitConditionEvidenceView: ExplicitConditionEvidenceView;
    ExplicitPlanCapabilityView: ExplicitPlanCapabilityView;
    ExplicitPlanEntryView: ExplicitPlanEntryView;
    ExplicitPlanRuntimeView: ExplicitPlanRuntimeView;
    ExplicitRuleOutcomeView: ExplicitRuleOutcomeView;
    ExternalAttemptView: ExternalAttemptView;
    ExternalDeliveryPage: ExternalDeliveryPage;
    ExternalDeliveryView: ExternalDeliveryView;
    ExtractionIssue: ExtractionIssue;
    FeeComponent: FeeComponent;
    FeeComponentInput: FeeComponentInput;
    FeeSchedule: FeeSchedule;
    FeeScheduleInput: FeeScheduleInput;
    FieldBindingView: FieldBindingView;
    FieldEvidence: FieldEvidence;
    FilledRouteRiskBranch: FilledRouteRiskBranch;
    FilledRouteStop: FilledRouteStop;
    FinancialIn: FinancialIn;
    FiveMinuteBar: FiveMinuteBar;
    FixedDailyReference: FixedDailyReference;
    FixedDailyReferenceInput: FixedDailyReferenceInput;
    FixedSizing: FixedSizing;
    FrozenCapitalExceptionEvent: FrozenCapitalExceptionEvent;
    FrozenCapitalLot: FrozenCapitalLot;
    FrozenCapitalOpening: FrozenCapitalOpening;
    FrozenExceptionEvent: FrozenExceptionEvent;
    FrozenPretrade: FrozenPretrade;
    FrozenPretradeInput: FrozenPretradeInput;
    IndexConditionEvidenceView: IndexConditionEvidenceView;
    IndexConditionProgressView: IndexConditionProgressView;
    IndexScopeView: IndexScopeView;
    InterruptionReviewCommand: InterruptionReviewCommand;
    InterruptionReviewResponse: InterruptionReviewResponse;
    InterruptionReviewResult: InterruptionReviewResult;
    IntradayDiagnosticIdentityView: IntradayDiagnosticIdentityView;
    IntradayEvaluationTarget: IntradayEvaluationTarget;
    IntradayTargetView: IntradayTargetView;
    InventoryRequirements: InventoryRequirements;
    InventoryReviewCommand: InventoryReviewCommand;
    InventoryReviewView: InventoryReviewView;
    InventorySourceTreatmentView: InventorySourceTreatmentView;
    JsonValue: JsonValue;
    KnownLoopCash: KnownLoopCash;
    LegacyPlanEntryView: LegacyPlanEntryView;
    LegacyPlanInvalidateCommand: LegacyPlanInvalidateCommand;
    LegacyPlanInvalidateResult: LegacyPlanInvalidateResult;
    LegacyPlanItemView: LegacyPlanItemView;
    LegacyPlanPreviewResponse: LegacyPlanPreviewResponse;
    LevelEvidence: LevelEvidence;
    LinkedDraftRisk: LinkedDraftRisk;
    LinkedDraftRiskInput: LinkedDraftRiskInput;
    LinkedIndexFacts: LinkedIndexFacts;
    LinkedIndexFactsInput: LinkedIndexFactsInput;
    LoopAccountContext: LoopAccountContext;
    LoopAccountDiscrepancy: LoopAccountDiscrepancy;
    LoopAccountInput: LoopAccountInput;
    LoopAccountReceipt: LoopAccountReceipt;
    LoopAccountState: LoopAccountState;
    LoopAttempt: LoopAttempt;
    LoopAuditEvent: LoopAuditEvent;
    LoopAuditPayload: LoopAuditPayload;
    LoopCosts: LoopCosts;
    LoopCycleSummary: LoopCycleSummary;
    LoopDiagnosticExample: LoopDiagnosticExample;
    LoopDiagnostics: LoopDiagnostics;
    LoopEndBoundary: LoopEndBoundary;
    LoopEvaluation: LoopEvaluation;
    LoopExecution: LoopExecution;
    LoopFillCosts: LoopFillCosts;
    LoopInitialLot: LoopInitialLot;
    LoopLedgerLot: LoopLedgerLot;
    LoopMetrics: LoopMetrics;
    LoopOpeningMark: LoopOpeningMark;
    LoopPlanDiagnostic: LoopPlanDiagnostic;
    LoopPlanReview: LoopPlanReview;
    LoopPlanTransition: LoopPlanTransition;
    LoopPlanVersion: LoopPlanVersion;
    LoopReminder: LoopReminder;
    LoopRequest: LoopRequest;
    LoopResponsePolicy: LoopResponsePolicy;
    LoopResultingState: LoopResultingState;
    LoopValuation: LoopValuation;
    LoopValuationEvent: LoopValuationEvent;
    ManualEventRiskUnknownReason: ManualEventRiskUnknownReason;
    ManualEventRiskView: ManualEventRiskView;
    ManualEventRiskViewStatus: ManualEventRiskViewStatus;
    MarketExceptionDecision: MarketExceptionDecision;
    MarketExceptionDecisionInput: MarketExceptionDecisionInput;
    MarketExceptionDraftRule: MarketExceptionDraftRule;
    MarketExceptionDraftRuleInput: MarketExceptionDraftRuleInput;
    MarketExceptionPlanDraft: MarketExceptionPlanDraft;
    MarketExceptionPlanDraftInput: MarketExceptionPlanDraftInput;
    MarketExceptionPolicy: MarketExceptionPolicy;
    MarketExceptionRule: MarketExceptionRule;
    MarketExceptionTradePlan: MarketExceptionTradePlan;
    MarketIndexBar: MarketIndexBar;
    MarketIndexBarPage: MarketIndexBarPage;
    MarketIndexBarView: MarketIndexBarView;
    MarketIndexCode: MarketIndexCode;
    MarketIndexFactUnit: MarketIndexFactUnit;
    MarketIndexHealth: MarketIndexHealth;
    MarketIndexIndicatorFact: MarketIndexIndicatorFact;
    MarketIndexInterval: MarketIndexInterval;
    MarketIndexIssueCode: MarketIndexIssueCode;
    MarketIndexLatestAcquisition: MarketIndexLatestAcquisition;
    MarketIndexOverviewData: MarketIndexOverviewData;
    MarketIndexOverviewItem: MarketIndexOverviewItem;
    MarketIndexOverviewResponse: MarketIndexOverviewResponse;
    MarketIndexSnapshot: MarketIndexSnapshot;
    MarketIndexSnapshotView: MarketIndexSnapshotView;
    MarketIndexSourceKind: MarketIndexSourceKind;
    MarketLinkageDecision: MarketLinkageDecision;
    MarketLinkedDraftRule: MarketLinkedDraftRule;
    MarketLinkedDraftRuleInput: MarketLinkedDraftRuleInput;
    MarketLinkedPlanDraft: MarketLinkedPlanDraft;
    MarketLinkedPlanDraftInput: MarketLinkedPlanDraftInput;
    MarketLinkedRule: MarketLinkedRule;
    MarketLinkedTradePlan: MarketLinkedTradePlan;
    MarketPolicy: MarketPolicy;
    MarketQuantityRules: MarketQuantityRules;
    MarketRegimeEvidence: MarketRegimeEvidence;
    MarketRegimeEvidenceInput: MarketRegimeEvidenceInput;
    MarketSessionView: MarketSessionView;
    MarketTurnoverSummaryView: MarketTurnoverSummaryView;
    MarketValueCap: MarketValueCap;
    MinuteBar: MinuteBar;
    MinuteCloseBelow: MinuteCloseBelow;
    MinuteCloseInRange: MinuteCloseInRange;
    MinutePriceThreshold: MinutePriceThreshold;
    MinuteVolumeToMeanGte: MinuteVolumeToMeanGte;
    MinuteVolumeToMeanGteInput: MinuteVolumeToMeanGteInput;
    MissingInputCode: MissingInputCode;
    MonitorLoopReport: MonitorLoopReport;
    NewsIn: NewsIn;
    NextStepCode: NextStepCode;
    NextStepView: NextStepView;
    NoEconomics: NoEconomics;
    NotificationConfirmation: NotificationConfirmation;
    NotificationDestinationView: NotificationDestinationView;
    NotificationTargetCreate: NotificationTargetCreate;
    NotificationTargetPage: NotificationTargetPage;
    NotificationTargetUpdate: NotificationTargetUpdate;
    NotificationTargetView: NotificationTargetView;
    NotificationTestResult: NotificationTestResult;
    ObsoleteDailyAlertView: ObsoleteDailyAlertView;
    OfficialCloseDiagnosticIdentityView: OfficialCloseDiagnosticIdentityView;
    OfficialCloseEvaluationTarget: OfficialCloseEvaluationTarget;
    OfficialCloseTargetView: OfficialCloseTargetView;
    OfficialCloseView: OfficialCloseView;
    OfficialDailyConfirmation: OfficialDailyConfirmation;
    OncePerRule: OncePerRule;
    OneMinuteConfirmation: OneMinuteConfirmation;
    OpenCostCap: OpenCostCap;
    OpeningAccountFacts: OpeningAccountFacts;
    OpeningFact_Annotated_Decimal__BeforeValidator__FieldInfo_annotation_NoneType__required_True__metadata__Ge_ge_0___Le_le_9007199254740991____PydanticGeneralMetadata_allow_inf_nan_False_____: OpeningFact_Annotated_Decimal__BeforeValidator__FieldInfo_annotation_NoneType__required_True__metadata__Ge_ge_0___Le_le_9007199254740991____PydanticGeneralMetadata_allow_inf_nan_False_____;
    OpeningFact_Annotated_datetime__BeforeValidator__AfterValidator__: OpeningFact_Annotated_datetime__BeforeValidator__AfterValidator__;
    OpeningFact_Annotated_int__FieldInfo_annotation_NoneType__required_True__metadata__Ge_ge_0___Le_le_9007199254740991___MultipleOf_multiple_of_100_____: OpeningFact_Annotated_int__FieldInfo_annotation_NoneType__required_True__metadata__Ge_ge_0___Le_le_9007199254740991___MultipleOf_multiple_of_100_____;
    OpeningFact_Annotated_int__FieldInfo_annotation_NoneType__required_True__metadata__Ge_ge_0___Le_le_9007199254740991_____: OpeningFact_Annotated_int__FieldInfo_annotation_NoneType__required_True__metadata__Ge_ge_0___Le_le_9007199254740991_____;
    OpeningFact_Annotated_int__FieldInfo_annotation_NoneType__required_True__metadata__Gt_gt_0___Le_le_9007199254740991___MultipleOf_multiple_of_100_____: OpeningFact_Annotated_int__FieldInfo_annotation_NoneType__required_True__metadata__Gt_gt_0___Le_le_9007199254740991___MultipleOf_multiple_of_100_____;
    OpeningFact_Literal__CORE____TACTICAL___: OpeningFact_Literal__CORE____TACTICAL___;
    OpeningFact_date_: OpeningFact_date_;
    OpeningLotFacts: OpeningLotFacts;
    OpeningLotReference: OpeningLotReference;
    OperationKind: OperationKind;
    OperationReceipt: OperationReceipt;
    OrdinaryRiskCloseObservation: OrdinaryRiskCloseObservation;
    P2DraftRule: P2DraftRule;
    P2DraftRuleInput: P2DraftRuleInput;
    P2EconomicsContext: P2EconomicsContext;
    P2PlanDraft: P2PlanDraft;
    P2PlanDraftInput: P2PlanDraftInput;
    P2PreviewCommand: P2PreviewCommand;
    P2PreviewView: P2PreviewView;
    P2Rule: P2Rule;
    P2TradePlan: P2TradePlan;
    P3PlanDraft: P3PlanDraft;
    P3PlanDraftInput: P3PlanDraftInput;
    P3Position: P3Position;
    P3TradePlan: P3TradePlan;
    PlanActivationCommand: PlanActivationCommand;
    PlanActiveValidity: PlanActiveValidity;
    PlanCalendarCommand: PlanCalendarCommand;
    PlanCalendarReceipt: PlanCalendarReceipt;
    PlanCandidateReview: PlanCandidateReview;
    PlanChange: PlanChange;
    PlanDeactivationCommand: PlanDeactivationCommand;
    PlanDraftCommand: PlanDraftCommand;
    PlanExtractionCommand: PlanExtractionCommand;
    PlanExtractionOperationStatus: PlanExtractionOperationStatus;
    PlanExtractionView: PlanExtractionView;
    PlanInputCommand: PlanInputCommand;
    PlanMappingView: PlanMappingView;
    PlanReviewConfirmationCommand: PlanReviewConfirmationCommand;
    PlanReviewConfirmationView: PlanReviewConfirmationView;
    PlanReviewResolution: PlanReviewResolution;
    PlanScopeView: PlanScopeView;
    PlanUpdateExtractionOutput: PlanUpdateExtractionOutput;
    PlanUpdateExtractionOutputInput: PlanUpdateExtractionOutputInput;
    PlanUpdateOperation: PlanUpdateOperation;
    PlanVersionPage: PlanVersionPage;
    PlanVersionStatus: PlanVersionStatus;
    PlanVersionSummary: PlanVersionSummary;
    PlanVersionView: PlanVersionView;
    PositionInventoryView: PositionInventoryView;
    PositionLimitFunding: PositionLimitFunding;
    PositionLotPage: PositionLotPage;
    PositionOpeningBalanceView: PositionOpeningBalanceView;
    PositionPrefillAction: PositionPrefillAction;
    PositionPrefillView: PositionPrefillView;
    PositionSummaryView: PositionSummaryView;
    PreparationAttemptView: PreparationAttemptView;
    PreparationConfirmationSummary: PreparationConfirmationSummary;
    PreparationCreateCommand: PreparationCreateCommand;
    PreparationExtractionCandidate: PreparationExtractionCandidate;
    PreparationFrozenCandidate: PreparationFrozenCandidate;
    PreparationFrozenManifest: PreparationFrozenManifest;
    PreparationFrozenView: PreparationFrozenView;
    PreparationQuestion: PreparationQuestion;
    PreparationRecoveryCommand: PreparationRecoveryCommand;
    PreparationReviewDeclaration: PreparationReviewDeclaration;
    PreparationReviewInput: PreparationReviewInput;
    PreparationRevisionCommand: PreparationRevisionCommand;
    PreparationSource: PreparationSource;
    PreparationSourceCommand: PreparationSourceCommand;
    PreparationUnavailableCandidate: PreparationUnavailableCandidate;
    PreparationView: PreparationView;
    PreparedBacktestDataView: PreparedBacktestDataView;
    PreparedBacktestRunCommand: PreparedBacktestRunCommand;
    PreparedPlanCompositionInput: PreparedPlanCompositionInput;
    PretradePolicy: PretradePolicy;
    PretradePolicyInput: PretradePolicyInput;
    ProductSourceTreatmentView: ProductSourceTreatmentView;
    Provenance: Provenance;
    ProviderCapabilityStatus: ProviderCapabilityStatus;
    ProviderHealthView: ProviderHealthView;
    ProviderScopeView: ProviderScopeView;
    QuantityCalculation: QuantityCalculation;
    QuantityPolicy: QuantityPolicy;
    ReadinessAssessment: ReadinessAssessment;
    ReadinessBuySuspension: ReadinessBuySuspension;
    ReadinessContext: ReadinessContext;
    ReadinessDeliveryAttempt: ReadinessDeliveryAttempt;
    ReadinessExecutionState: ReadinessExecutionState;
    ReadinessMoneyFacts: ReadinessMoneyFacts;
    ReadinessNotificationChannel: ReadinessNotificationChannel;
    ReadinessNotificationFacts: ReadinessNotificationFacts;
    ReadinessObservation: ReadinessObservation;
    ReadinessRiskFacts: ReadinessRiskFacts;
    ReadinessRiskObligation: ReadinessRiskObligation;
    ReadinessRiskOrigin: ReadinessRiskOrigin;
    ReadinessSnapshot: ReadinessSnapshot;
    RecoveryDeliveryStatus: RecoveryDeliveryStatus;
    ReferenceMarketBinding: ReferenceMarketBinding;
    RelativeStrengthEvidence: RelativeStrengthEvidence;
    RelativeStrengthEvidenceInput: RelativeStrengthEvidenceInput;
    RequiredEconomics: RequiredEconomics;
    RequiredEconomicsInput: RequiredEconomicsInput;
    RequiredReviewIssueView: RequiredReviewIssueView;
    ResearchAdjustmentProof: ResearchAdjustmentProof;
    ResearchAnalysis: ResearchAnalysis;
    ResearchCapabilities: ResearchCapabilities;
    ResearchClaim: ResearchClaim;
    ResearchConditionEvidence: ResearchConditionEvidence;
    ResearchConfirmation: ResearchConfirmation;
    ResearchDeactivate: ResearchDeactivate;
    ResearchDecisionEvent: ResearchDecisionEvent;
    ResearchDecisionView: ResearchDecisionView;
    ResearchEquityView: ResearchEquityView;
    ResearchFact: ResearchFact;
    ResearchFactor: ResearchFactor;
    ResearchImportCommand: ResearchImportCommand;
    ResearchImportSource: ResearchImportSource;
    ResearchJobView: ResearchJobView;
    ResearchMetricsView: ResearchMetricsView;
    ResearchModelCapability: ResearchModelCapability;
    ResearchOperationOutcome: ResearchOperationOutcome;
    ResearchOperationValuation: ResearchOperationValuation;
    ResearchOperationView: ResearchOperationView;
    ResearchPlanInput: ResearchPlanInput;
    ResearchPreviewCommand: ResearchPreviewCommand;
    ResearchProposal: ResearchProposal;
    ResearchProposalCommand: ResearchProposalCommand;
    ResearchReassessment: ResearchReassessment;
    ResearchReceipt: ResearchReceipt;
    ResearchReminder: ResearchReminder;
    ResearchReplace: ResearchReplace;
    ResearchReport: ResearchReport;
    ResearchReportCommand: ResearchReportCommand;
    ResearchReportPage: ResearchReportPage;
    ResearchReportPreview: ResearchReportPreview;
    ResearchReportSummary: ResearchReportSummary;
    ResearchReview: ResearchReview;
    ResearchRuleEvidence: ResearchRuleEvidence;
    ResearchSelection: ResearchSelection;
    ResearchSignalReference: ResearchSignalReference;
    ResearchSimulation: ResearchSimulation;
    ResearchSnapshotCommand: ResearchSnapshotCommand;
    ResearchSnapshotView: ResearchSnapshotView;
    ReturnFactRequest: ReturnFactRequest;
    ReturnIndicatorFactView: ReturnIndicatorFactView;
    ReturnWindow: ReturnWindow;
    ReviewIssueKind: ReviewIssueKind;
    ReviewResolutionKind: ReviewResolutionKind;
    ReviewedDailyFact: ReviewedDailyFact;
    ReviewedPlanLibraryIdentity: ReviewedPlanLibraryIdentity;
    ReviewedPlanLibraryItem: ReviewedPlanLibraryItem;
    ReviewedPlanLibraryPage: ReviewedPlanLibraryPage;
    ReviewedPlanReference: ReviewedPlanReference;
    RiskHoldingScope: RiskHoldingScope;
    RiskLotAllocation: RiskLotAllocation;
    RiskStatus: RiskStatus;
    RuleEligibilityView: RuleEligibilityView;
    RuleReadiness: RuleReadiness;
    RuleReadinessFacts: RuleReadinessFacts;
    RuntimeDashboardResponse: RuntimeDashboardResponse;
    RuntimeGapView: RuntimeGapView;
    RuntimeHealthV2Response: RuntimeHealthV2Response;
    RuntimeHeartbeatFrame: RuntimeHeartbeatFrame;
    RuntimeInactiveSymbolResponse: RuntimeInactiveSymbolResponse;
    RuntimeLegacyDetailsView: RuntimeLegacyDetailsView;
    RuntimeResourceStatus: RuntimeResourceStatus;
    RuntimeSnapshotRequiredFrame: RuntimeSnapshotRequiredFrame;
    RuntimeStatusView: RuntimeStatusView;
    RuntimeSymbolCollectionResponse: RuntimeSymbolCollectionResponse;
    RuntimeSymbolDetailResponse: RuntimeSymbolDetailResponse;
    RuntimeSymbolHealthResponse: RuntimeSymbolHealthResponse;
    ScheduledLoopAuditEvent: ScheduledLoopAuditEvent;
    ScheduledPreparedBacktestRunCommand: ScheduledPreparedBacktestRunCommand;
    ScopeProgressView: ScopeProgressView;
    SecretReferenceView: SecretReferenceView;
    SecretSource: SecretSource;
    SecretStatusView: SecretStatusView;
    SignalType: SignalType;
    SimulationCommand: SimulationCommand;
    SimulationReceipt: SimulationReceipt;
    SinglePlanPreparationInput: SinglePlanPreparationInput;
    SingleSourcePreparationInput: SingleSourcePreparationInput;
    SizingResult: SizingResult;
    SizingResultInput: SizingResultInput;
    SmaFactRequest: SmaFactRequest;
    SmaIndicatorFactView: SmaIndicatorFactView;
    SmaLookbackFactRequest: SmaLookbackFactRequest;
    SmaLookbackIndicatorFactView: SmaLookbackIndicatorFactView;
    SourceAlertView: SourceAlertView;
    SourceBoundField: SourceBoundField;
    SourceClauseView: SourceClauseView;
    SourceCoverageIssueView: SourceCoverageIssueView;
    SourceCoveragePage: SourceCoveragePage;
    SourceCoverageSummaryView: SourceCoverageSummaryView;
    SourceHumanSupplementLinkView: SourceHumanSupplementLinkView;
    SourceIssueRow: SourceIssueRow;
    SourceMappingProposalView: SourceMappingProposalView;
    SourceNormalizationChangeView: SourceNormalizationChangeView;
    SourceNormalizationRow: SourceNormalizationRow;
    SourceObligationRow: SourceObligationRow;
    SourceObligationView: SourceObligationView;
    SourceProcessingView: SourceProcessingView;
    SourceSpanView: SourceSpanView;
    SupplementIn: SupplementIn;
    SymbolEventPage: SymbolEventPage;
    SymbolEventType: SymbolEventType;
    SymbolEventView: SymbolEventView;
    SymbolReferenceMarketView: SymbolReferenceMarketView;
    TierSizing: TierSizing;
    TierSizingInput: TierSizingInput;
    TradeReconciliationCommand: TradeReconciliationCommand;
    TradeReconciliationOption: TradeReconciliationOption;
    TradeReconciliationReceipt: TradeReconciliationReceipt;
    TradingDay: TradingDay;
    UnavailablePlanEntryView: UnavailablePlanEntryView;
    UnboundedCapacity: UnboundedCapacity;
    UnfilledReason: UnfilledReason;
    UnifiedAlertRule: UnifiedAlertRule;
    UnifiedAll: UnifiedAll;
    UnifiedAllInput: UnifiedAllInput;
    UnifiedAny: UnifiedAny;
    UnifiedAnyInput: UnifiedAnyInput;
    UnifiedConditionEvidence: UnifiedConditionEvidence;
    UnifiedConditionEvidenceInput: UnifiedConditionEvidenceInput;
    UnifiedDraftAlertRule: UnifiedDraftAlertRule;
    UnifiedDraftAlertRuleInput: UnifiedDraftAlertRuleInput;
    UnifiedDraftLevels: UnifiedDraftLevels;
    UnifiedDraftPosition: UnifiedDraftPosition;
    UnifiedDraftRisk: UnifiedDraftRisk;
    UnifiedDraftRiskInput: UnifiedDraftRiskInput;
    UnifiedDraftRule: UnifiedDraftRule;
    UnifiedDraftRuleInput: UnifiedDraftRuleInput;
    UnifiedExecutionPolicy: UnifiedExecutionPolicy;
    UnifiedFixedReference: UnifiedFixedReference;
    UnifiedFixedReferenceInput: UnifiedFixedReferenceInput;
    UnifiedFromDayActivation: UnifiedFromDayActivation;
    UnifiedLevels: UnifiedLevels;
    UnifiedMonitoring: UnifiedMonitoring;
    UnifiedPlanDraft: UnifiedPlanDraft;
    UnifiedPlanDraftInput: UnifiedPlanDraftInput;
    UnifiedPositionPolicy: UnifiedPositionPolicy;
    UnifiedPriceCompare: UnifiedPriceCompare;
    UnifiedPriceCompareInput: UnifiedPriceCompareInput;
    UnifiedResearchInput: UnifiedResearchInput;
    UnifiedResetPolicy: UnifiedResetPolicy;
    UnifiedResetPolicyInput: UnifiedResetPolicyInput;
    UnifiedRiskBranch: UnifiedRiskBranch;
    UnifiedRule: UnifiedRule;
    UnifiedTradePlan: UnifiedTradePlan;
    UnknownCapacity: UnknownCapacity;
    UnknownLoopCash: UnknownLoopCash;
    UnmappedText: UnmappedText;
    UpdateAccountContext: UpdateAccountContext;
    UserSupplementView: UserSupplementView;
    ValidationIssue: ValidationIssue;
    ValidationSeverity: ValidationSeverity;
    VolatilityTier: VolatilityTier;
    VolatilityTierInput: VolatilityTierInput;
    WorkbenchBacktestDataView: WorkbenchBacktestDataView;
    WorkbenchBacktestRunCommand: WorkbenchBacktestRunCommand;
    WorkbenchBacktestRunView: WorkbenchBacktestRunView;
    WorkbenchLoopProvenanceView: WorkbenchLoopProvenanceView;
    WorkbenchPlanReference: WorkbenchPlanReference;
    WorkbenchPlanSelection: WorkbenchPlanSelection;
    WorkbenchReplayContext: WorkbenchReplayContext;
    WorkbenchReviewedPlan: WorkbenchReviewedPlan;
    WorkbenchSelectionCommand: WorkbenchSelectionCommand;
    WorkbenchSelectionView: WorkbenchSelectionView;
    trade_plan_monitor__web__routers__positions__PositionLotView: trade_plan_monitor__web__routers__positions__PositionLotView;
    trade_plan_monitor__web__routers__symbols__PositionLotView: trade_plan_monitor__web__routers__symbols__PositionLotView;
  };
}

export interface paths {
  "/api/v1/ai-providers": {
    get: {
      parameters: {
        query?: {
          limit?: number;
          offset?: number;
        };
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["AIProviderPage"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/ai-runtime": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ConfiguredAIRuntimeView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/alert-acknowledgements": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
          "X-Monitor-Contract-Version": "2";
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["AlertAcknowledgementCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": (components["schemas"]["AlertView"]) | (components["schemas"]["ExplicitAlertView"]) | (components["schemas"]["DailyAlertCenterView"]) | (components["schemas"]["ObsoleteDailyAlertView"]);
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/alerts": {
    get: {
      parameters: {
        query?: {
          acknowledged?: (boolean) | (null);
          endAt?: (string) | (null);
          limit?: number;
          offset?: number;
          signalType?: (components["schemas"]["ActionableSignalType"]) | ("BUY" | "SELL" | "RISK_ALERT" | "RISK_EXIT") | (null);
          startAt?: (string) | (null);
          symbol?: (string) | (null);
        };
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["AlertPage"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-data-syncs": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["BacktestDataSyncCommand"];
        };
      };
      responses: {
        "202": {
          content: {
            "application/json": components["schemas"]["BacktestJobReceipt"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-dataset-verifications": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["BacktestDatasetVerificationCommand"];
        };
      };
      responses: {
        "202": {
          content: {
            "application/json": components["schemas"]["BacktestJobReceipt"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-datasets": {
    get: {
      parameters: {
        query?: {
          adjustmentPolicy?: ("NONE") | (null);
          cursor?: (string) | (null);
          endOnOrBefore?: (string) | (null);
          historicalProfile?: ("TUSHARE_STK_MINS_241_END_V1") | (null);
          limit?: number;
          startOnOrAfter?: (string) | (null);
          symbol?: (string) | (null);
        };
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["BacktestDatasetPage"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-datasets/{dataset_hash}": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          dataset_hash: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["BacktestDatasetView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-datasets/{dataset_hash}/reference-market-coverage": {
    get: {
      parameters: {
        query: {
          planVersionId: string;
        };
        header?: never;
        path: {
          dataset_hash: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["BacktestReferenceMarketCoverageView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-job-cancellations": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["BacktestJobCancellationCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["BacktestJobView"];
          };
        };
        "202": {
          content: {
            "application/json": components["schemas"]["BacktestJobView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-jobs": {
    get: {
      parameters: {
        query?: {
          createdFrom?: (string) | (null);
          createdTo?: (string) | (null);
          cursor?: (string) | (null);
          datasetHash?: (string) | (null);
          kind?: (Array<"DATA_SYNC" | "DATASET_VERIFY" | "BACKTEST_RUN">) | (null);
          limit?: number;
          runId?: (string) | (null);
          status?: (Array<"QUEUED" | "RUNNING" | "CANCEL_REQUESTED" | "COMPLETED" | "FAILED" | "CANCELLED">) | (null);
        };
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["BacktestJobPage"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-jobs/{job_id}": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          job_id: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["BacktestJobView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-plan-library": {
    get: {
      parameters: {
        query?: {
          limit?: number;
          offset?: number;
        };
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ReviewedPlanLibraryPage"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-plan-library/compositions": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["PreparedPlanCompositionInput"];
        };
      };
      responses: {
        "201": {
          content: {
            "application/json": components["schemas"]["CollectionPreparationFrozenView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-plan-library/preparations": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SingleSourcePreparationInput"];
        };
      };
      responses: {
        "201": {
          content: {
            "application/json": components["schemas"]["CollectionPreparationView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-plan-selections": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["WorkbenchSelectionCommand"];
        };
      };
      responses: {
        "201": {
          content: {
            "application/json": components["schemas"]["WorkbenchSelectionView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-plan-selections/{selection_id}": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          selection_id: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["WorkbenchSelectionView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-preparations": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["PreparationCreateCommand"];
        };
      };
      responses: {
        "201": {
          content: {
            "application/json": (components["schemas"]["PreparationView"]) | (components["schemas"]["CollectionPreparationView"]) | (components["schemas"]["PreparationView"]) | (components["schemas"]["CollectionPreparationView"]);
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-preparations/{preparation_id}": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          preparation_id: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": (components["schemas"]["PreparationView"]) | (components["schemas"]["CollectionPreparationView"]) | (components["schemas"]["PreparationView"]) | (components["schemas"]["CollectionPreparationView"]);
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-preparations/{preparation_id}/cancellations": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path: {
          preparation_id: string;
        };
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": (components["schemas"]["PreparationRevisionCommand"]) | (components["schemas"]["CollectionRevisionCommand"]);
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": (components["schemas"]["PreparationView"]) | (components["schemas"]["CollectionPreparationView"]) | (components["schemas"]["PreparationView"]) | (components["schemas"]["CollectionPreparationView"]);
          };
        };
        "202": {
          content: {
            "application/json": (components["schemas"]["PreparationView"]) | (components["schemas"]["CollectionPreparationView"]);
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-preparations/{preparation_id}/extractions": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path: {
          preparation_id: string;
        };
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": (components["schemas"]["PreparationRevisionCommand"]) | (components["schemas"]["CollectionExtractionCommand"]);
        };
      };
      responses: {
        "202": {
          content: {
            "application/json": (components["schemas"]["PreparationView"]) | (components["schemas"]["CollectionPreparationView"]) | (components["schemas"]["PreparationView"]) | (components["schemas"]["CollectionPreparationView"]);
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-preparations/{preparation_id}/items": {
    get: {
      parameters: {
        query: {
          expectedRevision: number;
          limit?: number;
          offset?: number;
        };
        header?: never;
        path: {
          preparation_id: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["CollectionItemsPage"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-preparations/{preparation_id}/recoveries": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path: {
          preparation_id: string;
        };
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": (components["schemas"]["PreparationRecoveryCommand"]) | (components["schemas"]["CollectionRecoveryCommand"]);
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": (components["schemas"]["PreparationView"]) | (components["schemas"]["CollectionPreparationView"]) | (components["schemas"]["PreparationView"]) | (components["schemas"]["CollectionPreparationView"]);
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-preparations/{preparation_id}/reviews": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path: {
          preparation_id: string;
        };
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": (components["schemas"]["PreparationReviewInput"]) | (components["schemas"]["CollectionReviewInput"]) | (components["schemas"]["CollectionItemCorrectionInput"]);
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": (components["schemas"]["PreparationFrozenView"]) | (components["schemas"]["CollectionPreparationFrozenView"]) | (components["schemas"]["CollectionPreparationView"]);
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-preparations/{preparation_id}/source": {
    put: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path: {
          preparation_id: string;
        };
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": (components["schemas"]["PreparationSourceCommand"]) | (components["schemas"]["CollectionSourceCommand"]);
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": (components["schemas"]["PreparationView"]) | (components["schemas"]["CollectionPreparationView"]) | (components["schemas"]["PreparationView"]) | (components["schemas"]["CollectionPreparationView"]);
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-run-data": {
    get: {
      parameters: {
        query?: {
          endDate?: (string) | (null);
          manifestHash?: (string) | (null);
          preparationId?: (string) | (null);
          selectionHash?: (string) | (null);
          selectionId?: (string) | (null);
        };
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": (components["schemas"]["PreparedBacktestDataView"]) | (components["schemas"]["WorkbenchBacktestDataView"]);
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-runs": {
    get: {
      parameters: {
        query?: {
          completedFrom?: (string) | (null);
          completedTo?: (string) | (null);
          cursor?: (string) | (null);
          datasetHash?: (string) | (null);
          eventEndFrom?: (string) | (null);
          eventEndTo?: (string) | (null);
          limit?: number;
          pinned?: ("true" | "false") | (null);
          planVersionId?: (string) | (null);
          symbol?: (string) | (null);
        };
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["BacktestRunPage"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": (components["schemas"]["BacktestRunCommand"]) | (components["schemas"]["PreparedBacktestRunCommand"]) | (components["schemas"]["ScheduledPreparedBacktestRunCommand"]) | (components["schemas"]["WorkbenchBacktestRunCommand"]);
        };
      };
      responses: {
        "202": {
          content: {
            "application/json": components["schemas"]["BacktestJobReceipt"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-runs/{run_id}": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          run_id: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": (components["schemas"]["BacktestRunView"]) | (components["schemas"]["BacktestLoopRunView"]) | (components["schemas"]["BacktestScheduledRunView"]) | (components["schemas"]["WorkbenchBacktestRunView"]);
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    patch: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path: {
          run_id: string;
        };
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["BacktestRunPinCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": (components["schemas"]["BacktestRunView"]) | (components["schemas"]["BacktestLoopRunView"]) | (components["schemas"]["BacktestScheduledRunView"]) | (components["schemas"]["WorkbenchBacktestRunView"]);
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-runs/{run_id}/details": {
    get: {
      parameters: {
        query: {
          cursor?: (string) | (null);
          kind: "DECISION" | "SIGNAL" | "EXECUTION_OUTCOME";
          limit?: number;
        };
        header?: never;
        path: {
          run_id: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["BacktestDetailPage"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-runs/{run_id}/equity-series": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          run_id: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["BacktestEquitySeries"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-runs/{run_id}/exports/{export_kind}": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          export_kind: "SUMMARY_JSON" | "FILLS_CSV";
          run_id: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": string;
            "text/csv": string;
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-runs/{run_id}/fills": {
    get: {
      parameters: {
        query?: {
          cursor?: (string) | (null);
          limit?: number;
        };
        header?: never;
        path: {
          run_id: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["BacktestFillPage"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-runs/{run_id}/market-index-series": {
    get: {
      parameters: {
        query?: {
          endOn?: (string) | (null);
          limit?: number;
          startOn?: (string) | (null);
        };
        header?: never;
        path: {
          run_id: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["BacktestMarketIndexSeriesView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-runs/{run_id}/review-context": {
    get: {
      parameters: {
        query?: {
          cursor?: (string) | (null);
          eventId?: (string) | (null);
          fillId?: (string) | (null);
          limit?: number;
          relation?: "CAUSES" | "EFFECTS";
          sequence?: (number) | (null);
        };
        header?: never;
        path: {
          run_id: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["BacktestReviewContext"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-runs/{run_id}/rule-changes/{source_id}": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          run_id: string;
          source_id: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["BacktestRuleChangesView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-service": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["BacktestServiceView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-service/recovery-requests": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["BacktestServiceRecoveryCommand"];
        };
      };
      responses: {
        "202": {
          content: {
            "application/json": components["schemas"]["BacktestServiceControlReceipt"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/backtest-service/stop-requests": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["BacktestServiceStopCommand"];
        };
      };
      responses: {
        "202": {
          content: {
            "application/json": components["schemas"]["BacktestServiceControlReceipt"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/charts/capabilities": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ChartCapabilities"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/dashboard": {
    get: {
      parameters: {
        query?: never;
        header: {
          "X-Monitor-Contract-Version": "2";
        };
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["RuntimeDashboardResponse"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/diagnostic-evaluations": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
          "X-Monitor-Contract-Version": "2";
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["DiagnosticEvaluationCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["DiagnosticEvaluationView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/health": {
    get: {
      parameters: {
        query?: never;
        header: {
          "X-Monitor-Contract-Version": "2";
        };
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["RuntimeHealthV2Response"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/health/symbols/{symbol}": {
    get: {
      parameters: {
        query?: never;
        header: {
          "X-Monitor-Contract-Version": "2";
        };
        path: {
          symbol: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["RuntimeSymbolHealthResponse"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/inventory-reviews": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["InventoryReviewCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["InventoryReviewView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/inventory-reviews/{plan_version_id}": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          plan_version_id: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["InventoryReviewView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/manual-event-risk": {
    get: {
      parameters: {
        query: {
          symbol: string;
        };
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ManualEventRiskView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/market-indexes/overview": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["MarketIndexOverviewResponse"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/market-indexes/{indexCode}/bars": {
    get: {
      parameters: {
        query: {
          cursor?: (string) | (null);
          endAt: string;
          interval: components["schemas"]["MarketIndexInterval"];
          limit: number;
          startAt: string;
        };
        header?: never;
        path: {
          indexCode: components["schemas"]["MarketIndexCode"];
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["MarketIndexBarPage"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/notification-deliveries": {
    get: {
      parameters: {
        query: {
          eventId: string;
        };
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ExternalDeliveryPage"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/notification-deliveries/{deliveryId}/retry": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path: {
          deliveryId: string;
        };
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["NotificationConfirmation"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ExternalDeliveryView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/notification-targets": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["NotificationTargetPage"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["NotificationTargetCreate"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["NotificationTargetView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/notification-targets/{targetId}": {
    put: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path: {
          targetId: string;
        };
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["NotificationTargetUpdate"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["NotificationTargetView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/notification-targets/{targetId}/test": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path: {
          targetId: string;
        };
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["NotificationConfirmation"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["NotificationTestResult"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-activation-states/{symbol}": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          symbol: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ActivePlanView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-activations": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
          "X-Monitor-Contract-Version": "2";
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["PlanActivationCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ActivePlanView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-calendar-preparations": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["PlanCalendarCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["PlanCalendarReceipt"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-capabilities": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ExplicitPlanCapabilityView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-capital-previews": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["CapitalPreviewCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["CapitalPreviewView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-deactivations": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
          "X-Monitor-Contract-Version": "2";
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["PlanDeactivationCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ActivePlanView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-drafts": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["PlanDraftCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["PlanVersionView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-economics-previews": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["P2PreviewCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["P2PreviewView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-editor-schema": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["DailyEditorSchemaView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-exception-decisions": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ExceptionDecisionApiCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ExceptionReceiptApiView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-exception-previews": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ExceptionPreviewApiCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ExceptionPreviewApiView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-exception-revocations": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ExceptionRevocationApiCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ExceptionReceiptApiView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-extractions": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["PlanExtractionCommand"];
        };
      };
      responses: {
        "202": {
          content: {
            "application/json": components["schemas"]["OperationReceipt"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-extractions/{operation_id}": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          operation_id: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["PlanExtractionView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-facts": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["DailyFactCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["DailyMutationReceipt"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-review-confirmations": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["PlanReviewConfirmationCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["PlanReviewConfirmationView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-review-previews": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["DailyReviewPreviewCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["DailyReviewPreview"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-review-supplements": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["DailySupplementCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["DailyMutationReceipt"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-risk-reassessments": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["DailyRiskReassessmentCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["DailyMutationReceipt"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-runtime/{symbol}": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          symbol: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["DailyStateView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-versions": {
    get: {
      parameters: {
        query?: {
          canActivate?: ("true" | "false") | (null);
          limit?: number;
          offset?: number;
          status?: (components["schemas"]["PlanVersionStatus"]) | (null);
          symbol?: (string) | (null);
        };
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["PlanVersionPage"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-versions/{version_id}": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          version_id: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["PlanVersionView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-versions/{version_id}/monitor-readiness": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          version_id: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ReadinessAssessment"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/plan-versions/{version_id}/source-coverage": {
    get: {
      parameters: {
        query?: {
          cursor?: (string) | (null);
          limit?: number;
        };
        header?: never;
        path: {
          version_id: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["SourceCoveragePage"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/position-inventory": {
    get: {
      parameters: {
        query: {
          asOfTradeDate: string;
          symbol: string;
        };
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["PositionInventoryView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/position-lots": {
    get: {
      parameters: {
        query: {
          asOfTradeDate: string;
          limit?: number;
          offset?: number;
          symbol: string;
        };
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["PositionLotPage"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/research/capabilities": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ResearchCapabilities"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/research/jobs/{jobId}": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          jobId: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ResearchJobView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/research/plan-inputs": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["PlanInputCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ResearchPlanInput"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/research/plan-inputs/{inputId}/confirm": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path: {
          inputId: string;
        };
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ResearchConfirmation"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ResearchPlanInput"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/research/proposals": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ResearchProposalCommand"];
        };
      };
      responses: {
        "202": {
          content: {
            "application/json": components["schemas"]["ResearchReceipt"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/research/proposals/{proposalId}": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          proposalId: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ResearchProposal"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/research/proposals/{proposalId}/prepare-import": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path: {
          proposalId: string;
        };
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ResearchImportCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ResearchImportSource"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/research/report-previews": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ResearchPreviewCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ResearchReportPreview"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/research/reports": {
    get: {
      parameters: {
        query: {
          cursor?: (string) | (null);
          limit?: number;
          symbol: string;
        };
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ResearchReportPage"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ResearchReportCommand"];
        };
      };
      responses: {
        "202": {
          content: {
            "application/json": components["schemas"]["ResearchReceipt"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/research/reports/{reportId}": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          reportId: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ResearchReport"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/research/snapshots": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ResearchSnapshotCommand"];
        };
      };
      responses: {
        "202": {
          content: {
            "application/json": components["schemas"]["ResearchReceipt"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/research/snapshots/{snapshotId}": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          snapshotId: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ResearchSnapshotView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/simulated-trades": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["DailySimulationCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["DailySimulationReceipt"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/simulation-capital-books/{symbol}": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          symbol: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["CapitalBookView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/simulation-capital-openings": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["CapitalOpeningApiCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["CapitalOpeningReceipt"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/simulation-position-confirmations": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["DailyPositionCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["DailyMutationReceipt"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/simulation-position-inventory": {
    get: {
      parameters: {
        query: {
          asOfTradeDate: string;
          symbol: string;
        };
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["DailyInventoryResource"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/symbols": {
    get: {
      parameters: {
        query?: {
          limit?: number;
          offset?: number;
        };
        header: {
          "X-Monitor-Contract-Version": "2";
        };
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["RuntimeSymbolCollectionResponse"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/symbols/{symbol}": {
    get: {
      parameters: {
        query?: never;
        header: {
          "X-Monitor-Contract-Version": "2";
        };
        path: {
          symbol: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": (components["schemas"]["RuntimeSymbolDetailResponse"]) | (components["schemas"]["RuntimeInactiveSymbolResponse"]);
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/symbols/{symbol}/bars": {
    get: {
      parameters: {
        query: {
          endAt: string;
          interval?: components["schemas"]["BarInterval"];
          limit?: number;
          offset?: number;
          startAt: string;
        };
        header?: never;
        path: {
          symbol: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["BarPage"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/symbols/{symbol}/chart-series": {
    get: {
      parameters: {
        query: {
          endAt: string;
          interval: "DAILY" | "FIVE_MINUTES" | "ONE_MINUTE";
          snapshotId?: (string) | (null);
          startAt: string;
        };
        header?: never;
        path: {
          symbol: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["ChartSeriesView"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/symbols/{symbol}/events": {
    get: {
      parameters: {
        query: {
          endAt: string;
          limit?: number;
          offset?: number;
          startAt: string;
        };
        header?: never;
        path: {
          symbol: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["SymbolEventPage"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/system/close-history": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["CloseHistoryResponse"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/system/interruption-review": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["InterruptionReviewResponse"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        query?: never;
        header: {
          "X-Monitor-Contract-Version": "2";
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["InterruptionReviewCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["InterruptionReviewResult"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/system/legacy-plan-invalidation": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path?: never;
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["LegacyPlanPreviewResponse"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        query?: never;
        header: {
          "X-Monitor-Contract-Version": "2";
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["LegacyPlanInvalidateCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["LegacyPlanInvalidateResult"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/trade-reconciliations": {
    post: {
      parameters: {
        query?: never;
        header: {
          "Idempotency-Key": string;
        };
        path?: never;
        cookie?: never;
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["TradeReconciliationCommand"];
        };
      };
      responses: {
        "200": {
          content: {
            "application/json": components["schemas"]["TradeReconciliationReceipt"];
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/v1/trade-reconciliations/{plan_version_id}": {
    get: {
      parameters: {
        query?: never;
        header?: never;
        path: {
          plan_version_id: string;
        };
        cookie?: never;
      };
      requestBody?: never;
      responses: {
        "200": {
          content: {
            "application/json": Array<components["schemas"]["TradeReconciliationOption"]>;
          };
        };
        "400": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "401": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "403": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "404": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "405": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "409": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "413": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "422": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "429": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "500": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        "503": {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
}
