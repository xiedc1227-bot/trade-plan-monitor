import type {
  ActivePlanView,
  DraftReviewIssue,
  PlanActivationCommand,
  PlanDeactivationCommand,
  PlanDraftCommand,
  PlanReviewConfirmationCommand,
  PlanReviewConfirmationView,
  PlanVersionPage,
  PlanVersionStatus,
  PlanVersionSummary,
  PlanVersionView,
  ValidationIssue,
} from "./generated";
import { isCalendarDate, isShanghaiDateTime } from "./shanghaiTime";
import { ApiClientError, invalidResponse, requestJson } from "./transport";
import { resolveApiFetch } from "./context";
import { createSourceCoverageApi, isSourceCoverageSummary, type SourceCoverageApi } from "./sourceCoverage";

export { ApiClientError };

export interface PlanRequestOptions {
  readonly signal?: AbortSignal;
}

export interface PlanVersionListRequest {
  readonly canActivate?: boolean;
  readonly limit: number;
  readonly offset: number;
  readonly status?: PlanVersionStatus;
  readonly symbol?: string;
}

export interface PlanApi extends SourceCoverageApi {
  activatePlan(
    command: PlanActivationCommand,
    idempotencyKey: string,
    options?: PlanRequestOptions,
  ): Promise<ActivePlanView>;
  deactivatePlan(
    command: PlanDeactivationCommand,
    idempotencyKey: string,
    options?: PlanRequestOptions,
  ): Promise<ActivePlanView>;
  getPlanActivationState(
    symbol: string,
    options?: PlanRequestOptions,
  ): Promise<ActivePlanView>;
  getPlanVersion(
    versionId: string,
    options?: PlanRequestOptions,
  ): Promise<PlanVersionView>;
  listPlanVersions(
    request: PlanVersionListRequest,
    options?: PlanRequestOptions,
  ): Promise<PlanVersionPage>;
  confirmPlanReview(
    command: PlanReviewConfirmationCommand,
    idempotencyKey: string,
    options?: PlanRequestOptions,
  ): Promise<PlanReviewConfirmationView>;
  savePlanDraft(
    command: PlanDraftCommand,
    idempotencyKey: string,
    options?: PlanRequestOptions,
  ): Promise<PlanVersionView>;
}

export function createPlanApi(
  fetchImplementation: typeof fetch = resolveApiFetch(),
): PlanApi {
  return Object.freeze({
    getSourceCoverage: createSourceCoverageApi(fetchImplementation).getSourceCoverage,
    async listPlanVersions(
      request: PlanVersionListRequest,
      options?: PlanRequestOptions,
    ) {
      const search = new URLSearchParams();
      search.set("offset", String(request.offset));
      search.set("limit", String(request.limit));
      if (request.symbol !== undefined) search.set("symbol", request.symbol);
      if (request.status !== undefined) search.set("status", request.status);
      if (request.canActivate !== undefined) {
        search.set("canActivate", String(request.canActivate));
      }
      const { body, status } = await requestJson(
        fetchImplementation,
        `/api/v1/plan-versions?${search.toString()}`,
        readRequest(options),
      );
      if (!isPlanVersionPage(body, request)) throw invalidResponse(status);
      return body;
    },

    async getPlanVersion(versionId: string, options?: PlanRequestOptions) {
      if (!isUuid(versionId)) throw invalidResponse(0);
      const { body, status } = await requestJson(
        fetchImplementation,
        `/api/v1/plan-versions/${encodeURIComponent(versionId)}`,
        readRequest(options),
      );
      if (!isPlanVersion(body) || body.id !== versionId) throw invalidResponse(status);
      return body;
    },

    async confirmPlanReview(
      command: PlanReviewConfirmationCommand,
      idempotencyKey: string,
      options?: PlanRequestOptions,
    ) {
      const { body, status } = await requestJson(
        fetchImplementation,
        "/api/v1/plan-review-confirmations",
        mutationRequest(command, idempotencyKey, options),
      );
      if (!isPlanReviewConfirmation(body, command)) throw invalidResponse(status);
      return body;
    },

    async getPlanActivationState(symbol: string, options?: PlanRequestOptions) {
      if (!isShareSymbol(symbol)) throw invalidResponse(0);
      const { body, status } = await requestJson(
        fetchImplementation,
        `/api/v1/plan-activation-states/${encodeURIComponent(symbol)}`,
        readRequest(options),
      );
      if (!isActivePlan(body) || body.symbol !== symbol) throw invalidResponse(status);
      return body;
    },

    async savePlanDraft(
      command: PlanDraftCommand,
      idempotencyKey: string,
      options?: PlanRequestOptions,
    ) {
      const { body, status } = await requestJson(
        fetchImplementation,
        "/api/v1/plan-drafts",
        mutationRequest(command, idempotencyKey, options),
      );
      if (
        !isPlanVersion(body) ||
        body.status !== "DRAFT" ||
        body.sourceText !== command.sourceText ||
        (command.basePlanVersionId !== undefined &&
          body.id === command.basePlanVersionId) ||
        !sameReviewIssues(body.reviewIssues ?? [], command.reviewIssues ?? [])
      ) {
        throw invalidResponse(status);
      }
      return body;
    },


    async activatePlan(
      command: PlanActivationCommand,
      idempotencyKey: string,
      options?: PlanRequestOptions,
    ) {
      const { body, status } = await requestJson(
        fetchImplementation,
        "/api/v1/plan-activations",
        mutationRequest(command, idempotencyKey, options),
      );
      if (
        !isActivePlan(body) ||
        !body.active ||
        body.planVersionId !== command.planVersionId ||
        body.revision !== command.expectedRevision + 1
      ) {
        throw invalidResponse(status);
      }
      return body;
    },

    async deactivatePlan(
      command: PlanDeactivationCommand,
      idempotencyKey: string,
      options?: PlanRequestOptions,
    ) {
      const { body, status } = await requestJson(
        fetchImplementation,
        "/api/v1/plan-deactivations",
        mutationRequest(command, idempotencyKey, options),
      );
      if (
        !isActivePlan(body) ||
        body.active ||
        body.symbol !== command.symbol ||
        body.revision !== command.expectedRevision + 1
      ) {
        throw invalidResponse(status);
      }
      return body;
    },
  });
}

function readRequest(options?: PlanRequestOptions): RequestInit {
  const request: RequestInit = {
    headers: { Accept: "application/json" },
    method: "GET",
  };
  if (options?.signal !== undefined) request.signal = options.signal;
  return request;
}

function mutationRequest(
  command: object,
  idempotencyKey: string,
  options?: PlanRequestOptions,
): RequestInit {
  const request: RequestInit = {
    body: JSON.stringify(command),
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
      "Idempotency-Key": idempotencyKey,
    },
    method: "POST",
  };
  if (options?.signal !== undefined) request.signal = options.signal;
  return request;
}

function isPlanVersionPage(
  value: unknown,
  request: PlanVersionListRequest,
): value is PlanVersionPage {
  if (
    !isRecord(value) ||
    !hasOnlyKeys(value, ["items", "limit", "offset", "total"]) ||
    !hasRequiredKeys(value, ["limit", "offset", "total"]) ||
    !isIntegerWithin(value.limit, 1, 100) ||
    !isIntegerWithin(value.offset, 0, 10_000) ||
    !isIntegerWithin(value.total, 0, 10_000) ||
    value.limit !== request.limit ||
    value.offset !== request.offset ||
    (value.items !== undefined &&
      (!Array.isArray(value.items) ||
        value.items.length > request.limit ||
        !value.items.every(isPlanVersionSummary)))
  ) {
    return false;
  }
  const items = (value.items ?? []) as PlanVersionSummary[];
  return (
    (items.length === 0 || request.offset + items.length <= value.total) &&
    new Set(items.map((item) => item.id)).size === items.length &&
    items.every(
      (item) =>
        (request.symbol === undefined || item.symbol === request.symbol) &&
        (request.status === undefined || item.status === request.status) &&
        (request.canActivate === undefined || item.canActivate === request.canActivate),
    )
  );
}

function isOptionalPlanActivation(value: unknown): boolean {
  if (value == null) return true;
  if (!isRecord(value)) return false;
  switch (value.mode) {
    case "MANUAL":
      return hasExactKeys(value, ["mode"]);
    case "TRADING_DAY":
    case "FROM_TRADING_DAY":
      return hasExactKeys(value, ["mode", "trading_day"]) && isCalendarDate(value.trading_day);
    case "DATE_RANGE":
      return hasExactKeys(value, ["mode", "start_date", "end_date"]) &&
        isCalendarDate(value.start_date) && isCalendarDate(value.end_date) && value.start_date <= value.end_date;
    default:
      return false;
  }
}

function isPlanVersionSummary(value: unknown): value is PlanVersionSummary {
  return (
    isRecord(value) &&
    hasOnlyKeys(value, [
      "activation",
      "canActivate",
      "createdAt",
      "id",
      "obsoleteReason",
      "planHash",
      "planId",
      "revision",
      "sourceCoverage",
      "status",
      "symbol",
      "version",
    ]) &&
    hasRequiredKeys(value, ["canActivate", "createdAt", "id", "planHash", "planId", "revision", "status", "symbol", "version"]) &&
    isOptionalPlanActivation(value.activation) &&
    isOptionalObsoleteReason(value.obsoleteReason) &&
    sourceMatchesPlan(value) &&
    (value.obsoleteReason == null || value.canActivate === false) &&
    typeof value.canActivate === "boolean" &&
    isShanghaiDateTime(value.createdAt) &&
    isUuid(value.id) &&
    isSha256(value.planHash) &&
    isBoundedText(value.planId, 128) &&
    isNonnegativeInteger(value.revision) &&
    (value.status === "DRAFT" ||
      value.status === "ACTIVE" ||
      value.status === "SUPERSEDED") &&
    (value.status !== "ACTIVE" || value.canActivate || value.obsoleteReason != null ||
      isSourceCoverageSummary(value.sourceCoverage) && !value.sourceCoverage.currentReviewBound) &&
    isShareSymbol(value.symbol) &&
    isPositiveInteger(value.version)
  );
}

function isPlanVersion(value: unknown): value is PlanVersionView {
  if (
    !isRecord(value) ||
    !hasOnlyKeys(value, [
      "canActivate",
      "contentHash",
      "createdAt",
      "dailyIssues",
      "dailyMapping",
      "executionReadiness",
      "id",
      "mapping",
      "obsoleteReason",
      "planHash",
      "planId",
      "planJson",
      "requiredReviewIssues",
      "resolvedIssueIds",
      "reviewEvidenceHash",
      "reviewId",
      "reviewIssues",
      "reviewRevision",
      "revision",
      "sourceText",
      "sourceHash",
      "sourceCoverage",
      "status",
      "symbol",
      "unresolvedReviewIssues",
      "validationIssues",
      "version",
    ]) ||
    !hasRequiredKeys(value, [
      "canActivate",
      "createdAt",
      "id",
      "planHash",
      "planId",
      "planJson",
      "revision",
      "sourceText",
      "status",
      "symbol",
      "version",
    ]) ||
    typeof value.canActivate !== "boolean" ||
    !sourceMatchesPlan(value) ||
    !isOptionalObsoleteReason(value.obsoleteReason) ||
    !(value.dailyMapping === undefined || value.dailyMapping === null || isRecord(value.dailyMapping)) ||
    !(value.dailyIssues === undefined || (Array.isArray(value.dailyIssues) &&
      value.dailyIssues.length <= 512 && value.dailyIssues.every(isDailyReviewIssue))) ||
    !isShanghaiDateTime(value.createdAt) ||
    !isUuid(value.id) ||
    !isSha256(value.planHash) ||
    !isBoundedText(value.planId, 128) ||
    !isBoundedText(value.planJson, 262_144, 2) ||
    (value.reviewIssues !== undefined &&
      (!Array.isArray(value.reviewIssues) ||
        value.reviewIssues.length > 512 ||
        !value.reviewIssues.every(isReviewIssue))) ||
    !isOptionalHash(value.contentHash) ||
    !isOptionalHash(value.sourceHash) ||
    !isOptionalHash(value.reviewEvidenceHash) ||
    !isOptionalUuid(value.reviewId) ||
    !isOptionalNonnegativeInteger(value.reviewRevision) ||
    !(value.executionReadiness === undefined ||
      value.executionReadiness === null ||
      value.executionReadiness === "NOT_EVALUATED") ||
    !(value.mapping === undefined || value.mapping === null || isRecord(value.mapping)) ||
    !(value.requiredReviewIssues === undefined ||
      (Array.isArray(value.requiredReviewIssues) && value.requiredReviewIssues.every(isReviewIssueRecord))) ||
    !(value.resolvedIssueIds === undefined ||
      (Array.isArray(value.resolvedIssueIds) && value.resolvedIssueIds.every((item) => isBoundedText(item, 128)))) ||
    !(value.unresolvedReviewIssues === undefined ||
      (Array.isArray(value.unresolvedReviewIssues) && value.unresolvedReviewIssues.every(isReviewIssueRecord))) ||
    !isNonnegativeInteger(value.revision) ||
    !isBoundedText(value.sourceText, 262_144) ||
    (value.status !== "DRAFT" && value.status !== "ACTIVE" && value.status !== "SUPERSEDED") ||
    !isShareSymbol(value.symbol) ||
    (value.validationIssues !== undefined &&
      (!Array.isArray(value.validationIssues) ||
        value.validationIssues.length > 512 ||
        !value.validationIssues.every(isValidationIssue))) ||
    !isPositiveInteger(value.version)
  ) {
    return false;
  }
  const reviewIssues = (value.reviewIssues ?? []) as DraftReviewIssue[];
  const validationIssues = (value.validationIssues ?? []) as ValidationIssue[];
  const canActivate =
    !reviewIssues.some((issue) => issue.resolved !== true) &&
    !validationIssues.some((issue) => issue.activationBlocking);
  const source = isSourceCoverageSummary(value.sourceCoverage) ? value.sourceCoverage : null;
  const historicalSourceOnly = source === null || (!source.currentReviewBound && !source.canConfirmReview &&
    !source.automaticFidelityVerified && source.status !== "COMPLETE");
  const obsoleteIssue = Array.isArray(value.dailyIssues) &&
    value.dailyIssues.some((issue) => isRecord(issue) && issue.code === "DAILY_DRAFT_OBSOLETE");
  if (value.obsoleteReason === "DAILY_DRAFT_OBSOLETE") {
    return value.canActivate === false && obsoleteIssue && historicalSourceOnly;
  }
  let document: unknown;
  try {
    document = JSON.parse(value.planJson);
  } catch {
    document = null;
  }
  if (value.obsoleteReason === "LEGACY_PLANS_REQUIRE_REVIEW") {
    return value.canActivate === false && historicalSourceOnly && isRecord(document) &&
      [1, 2, 3, 4].includes(document.schema_version as number) &&
      document.plan_id === value.planId && document.version === value.version && document.symbol === value.symbol &&
      validationIssues.some((issue) => issue.code === "LEGACY_PLANS_REQUIRE_REVIEW" && issue.activationBlocking);
  }
  if (isRecord(document) && isIntegerWithin(document.schema_version, 1, 4) && !historicalSourceOnly) return false;
  if (isRecord(document) && (document.execution_mode === "CONDITION_PLAN" ||
      typeof document.execution_version === "string" && document.execution_version.startsWith("condition-plan-")) &&
      (!isIntegerWithin(document.schema_version, 5, 10) || document.execution_mode !== "CONDITION_PLAN" ||
       document.execution_version !== `condition-plan-v${Number(document.schema_version) - 4}`)) return false;
  if (isRecord(document) && (document.schema_version === 4 || document.schema_version === 5 || document.schema_version === 10 ||
    source !== null && isIntegerWithin(document.schema_version, 6, 9))) {
    const mode = document.schema_version === 4 ? "DAILY_CLOSE_PLAN" : "CONDITION_PLAN";
    const executionVersion = document.schema_version === 4 ? "daily-close-v1" :
      `condition-plan-v${Number(document.schema_version) - 4}`;
    if (document.execution_mode !== mode || document.execution_version !== executionVersion ||
      document.plan_id !== value.planId || document.version !== value.version || document.symbol !== value.symbol ||
      !isRecord(value.dailyMapping) || value.dailyMapping.mapping_version !== "daily-mapping-v1" ||
      value.dailyMapping.candidate_content_hash !== value.contentHash ||
      !isSha256(value.contentHash) || !isSha256(value.sourceHash) || !isSha256(value.reviewEvidenceHash) ||
      !isNonnegativeInteger(value.reviewRevision) || !Array.isArray(value.dailyIssues)) return false;
    if (source != null && (!isSourceCoverageSummary(source) ||
      source.sourceHash !== value.sourceHash || source.contentHash !== value.contentHash ||
      source.originalReviewEvidenceHash !== value.reviewEvidenceHash || source.reviewId !== value.reviewId ||
      source.reviewRevision !== value.reviewRevision ||
      source.canConfirmReview && (!canActivate || value.dailyIssues.length !== 0))) return false;
    const dailyCanActivate = canActivate && value.dailyIssues.length === 0 && isUuid(value.reviewId) &&
      (source == null || source.currentReviewBound);
    return !obsoleteIssue && value.canActivate === dailyCanActivate &&
      (value.status !== "ACTIVE" || dailyCanActivate || source != null && !source.currentReviewBound);
  }
  return !obsoleteIssue && value.canActivate === canActivate && (value.status !== "ACTIVE" || canActivate);
}

function sourceMatchesPlan(value: Record<string, unknown>): boolean {
  const source = value.sourceCoverage;
  return source == null || isSourceCoverageSummary(source) && source.candidatePlanHash === value.planHash &&
    (!source.canConfirmReview || value.status === "DRAFT") && (!value.canActivate || source.currentReviewBound);
}

function isOptionalObsoleteReason(value: unknown): boolean {
  return value === undefined || value === null || value === "DAILY_DRAFT_OBSOLETE" ||
    value === "LEGACY_PLANS_REQUIRE_REVIEW";
}

function isDailyReviewIssue(value: unknown): boolean {
  return isRecord(value) && hasExactKeys(value, ["code", "issue_id", "path", "reason"]) &&
    isValidationCode(value.code) && isBoundedText(value.issue_id, 128) &&
    isPlanPath(value.path) && isBoundedText(value.reason, 512);
}

function isPlanReviewConfirmation(
  value: unknown,
  command: PlanReviewConfirmationCommand,
): value is PlanReviewConfirmationView {
  return isRecord(value) &&
    hasOnlyKeys(value, [
      "canActivate",
      "confirmedAt",
      "contentHash",
      "planVersionId",
      "reviewEvidenceHash",
      "reviewId",
      "revision",
      "sourceHash",
      "unresolvedIssues",
    ]) &&
    hasRequiredKeys(value, [
      "canActivate",
      "confirmedAt",
      "contentHash",
      "planVersionId",
      "reviewEvidenceHash",
      "reviewId",
      "revision",
      "sourceHash",
    ]) &&
    typeof value.canActivate === "boolean" &&
    (value.confirmedAt === null || isShanghaiDateTime(value.confirmedAt)) &&
    value.contentHash === command.contentHash &&
    value.planVersionId === command.planVersionId &&
    value.reviewEvidenceHash === command.reviewEvidenceHash &&
    value.sourceHash === command.sourceHash &&
    (value.reviewId === null || isUuid(value.reviewId)) &&
    isNonnegativeInteger(value.revision) &&
    (value.unresolvedIssues === undefined ||
      (Array.isArray(value.unresolvedIssues) && value.unresolvedIssues.every(isReviewIssueRecord)));
}

function isReviewIssueRecord(value: unknown): boolean {
  return isRecord(value) &&
    hasOnlyKeys(value, ["allowedResolutions", "bindingPath", "clauseId", "code", "issueId", "path", "reason"]) &&
    hasRequiredKeys(value, ["allowedResolutions", "code", "issueId", "path", "reason"]) &&
    Array.isArray(value.allowedResolutions) &&
    value.allowedResolutions.every((item) =>
      item === "CONFIRM_MAPPING" || item === "CONFIRM_POLICY" ||
      item === "CONFIRM_SOURCE_TREATMENT" || item === "REPLACED_BY_REVIEWED_CONTENT") &&
    isBoundedText(value.code, 100) && isBoundedText(value.issueId, 128) &&
    isPlanPath(value.path) && isBoundedText(value.reason, 512) &&
    (value.bindingPath === undefined || value.bindingPath === null || isPlanPath(value.bindingPath)) &&
    (value.clauseId === undefined || value.clauseId === null || isBoundedText(value.clauseId, 128));
}

function isOptionalHash(value: unknown): boolean {
  return value === undefined || value === null || isSha256(value);
}

function isOptionalUuid(value: unknown): boolean {
  return value === undefined || value === null || isUuid(value);
}

function isOptionalNonnegativeInteger(value: unknown): boolean {
  return value === undefined || value === null || isNonnegativeInteger(value);
}

function isReviewIssue(value: unknown): value is DraftReviewIssue {
  return (
    isRecord(value) &&
    hasOnlyKeys(value, ["kind", "material", "path", "resolved"]) &&
    hasRequiredKeys(value, ["kind", "material", "path"]) &&
    (value.kind === "ASSUMPTION" ||
      value.kind === "WARNING" ||
      value.kind === "UNMAPPED_TEXT" ||
      value.kind === "MISSING_EVIDENCE") &&
    typeof value.material === "boolean" &&
    isPlanPath(value.path) &&
    (value.resolved === undefined || typeof value.resolved === "boolean")
  );
}

function isValidationIssue(value: unknown): value is ValidationIssue {
  return (
    isRecord(value) &&
    hasExactKeys(value, ["activationBlocking", "code", "message", "path", "severity"]) &&
    typeof value.activationBlocking === "boolean" &&
    isValidationCode(value.code) &&
    isBoundedText(value.message, 512) &&
    isPlanPath(value.path) &&
    (value.severity === "ERROR" || value.severity === "WARNING")
  );
}

function isActivePlan(value: unknown): value is ActivePlanView {
  return (
    isRecord(value) &&
    hasExactKeys(value, ["active", "changedAt", "planVersionId", "revision", "symbol"]) &&
    typeof value.active === "boolean" &&
    isShanghaiDateTime(value.changedAt) &&
    (value.planVersionId === null || isUuid(value.planVersionId)) &&
    value.active === (value.planVersionId !== null) &&
    isNonnegativeInteger(value.revision) &&
    isShareSymbol(value.symbol)
  );
}

function sameReviewIssues(
  left: readonly DraftReviewIssue[],
  right: readonly DraftReviewIssue[],
): boolean {
  return JSON.stringify(left.map(normalizeReviewIssue)) ===
    JSON.stringify(right.map(normalizeReviewIssue));
}

function normalizeReviewIssue(issue: DraftReviewIssue): Required<DraftReviewIssue> {
  return { ...issue, resolved: issue.resolved ?? false };
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function hasExactKeys(value: Record<string, unknown>, keys: readonly string[]): boolean {
  return Object.keys(value).length === keys.length && keys.every((key) => Object.hasOwn(value, key));
}

function hasOnlyKeys(value: Record<string, unknown>, keys: readonly string[]): boolean {
  const allowed = new Set(keys);
  return Object.keys(value).every((key) => allowed.has(key));
}

function hasRequiredKeys(value: Record<string, unknown>, keys: readonly string[]): boolean {
  return keys.every((key) => Object.hasOwn(value, key));
}

function isUuid(value: unknown): value is string {
  return (
    typeof value === "string" &&
    /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(
      value,
    )
  );
}

function isShareSymbol(value: unknown): value is string {
  return typeof value === "string" && /^\d{6}\.(?:BJ|SH|SZ)$/.test(value);
}

function isSha256(value: unknown): value is string {
  return typeof value === "string" && /^[0-9a-f]{64}$/.test(value);
}

function isValidationCode(value: unknown): value is string {
  return typeof value === "string" && /^[A-Z][A-Z0-9_]{0,99}$/.test(value);
}

function isPlanPath(value: unknown): value is string {
  return (
    typeof value === "string" &&
    value.length <= 256 &&
    /^[A-Za-z0-9_.\[\]-]+$/.test(value)
  );
}

function isBoundedText(value: unknown, maximum: number, minimum = 1): value is string {
  return typeof value === "string" && value.length >= minimum && value.length <= maximum;
}

function isNonnegativeInteger(value: unknown): value is number {
  return typeof value === "number" && Number.isSafeInteger(value) && value >= 0;
}

function isPositiveInteger(value: unknown): value is number {
  return typeof value === "number" && Number.isSafeInteger(value) && value > 0;
}

function isIntegerWithin(value: unknown, minimum: number, maximum: number): value is number {
  return (
    typeof value === "number" &&
    Number.isSafeInteger(value) &&
    value >= minimum &&
    value <= maximum
  );
}
