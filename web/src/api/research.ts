import type {
  DailyInventoryApiView, PlanInputCommand, ResearchConfirmation, ResearchImportCommand,
  ResearchImportSource, ResearchPlanInput, ResearchProposal, ResearchProposalCommand, ResearchSelection,
  ResearchCapabilities, ResearchJobView, ResearchModelCapability, ResearchPreviewCommand,
  ResearchReceipt, ResearchReport, ResearchReportCommand, ResearchReportPage, ResearchReportPreview,
  ResearchReportSummary, ResearchSnapshotCommand, ResearchSnapshotView,
} from "./generated";
import { isCalendarDate, isShanghaiDateTime } from "./shanghaiTime";
import { invalidResponse, requestJson } from "./transport";

export const researchSymbol = /^\d{6}\.(SH|SZ)$/;
export const researchId = /^[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12}$/i;
const digest = /^[a-f\d]{64}$/;

type RecordValue = Record<string, unknown>;
export interface Observation extends RecordValue {
  evidenceId: string;
  metric: string;
  source: string;
  asOf: string;
  retrievedAt: string;
}
export interface PriceLevel extends RecordValue {
  kind: "prior_low" | "prior_high";
  levelId: string;
  windows: number[];
  tradeDate: string;
  priceYuan: string;
  evidenceRefs: string[];
}
export type FrozenSnapshot = Omit<ResearchSnapshotView, "levels"> & {
  evidence: { observations: Observation[] };
  levels: PriceLevel[];
};
export type StockReport = Omit<ResearchReport, "snapshot"> & { snapshot: FrozenSnapshot };
/** Capabilities with the supplement import switch resolved; older servers default to allowed. */
export type ResearchFeatureCapabilities = ResearchCapabilities & { allowSupplementImport: boolean };
export type PlanPosition = { currentQty: number; coreQty: number; tacticalQty: number; maxQty: number };
export type ResearchTransfer = {
  source: ResearchImportSource;
  proposal: ResearchProposal;
  providerId: string;
  modelBindingHash: string;
  position?: PlanPosition;
};
export type PlanCandidate = ResearchSelection & {
  quantity: number;
  direction: string;
  support: { name: string; valueYuan: string; evidenceClass?: string };
  rationale: string;
  tradeDate?: string;
  volumeMultiple?: string | null;
  openingMaxFen?: number;
  priorFillConfirmed?: boolean;
  requiresFirstFill?: boolean;
  rawPriceFen: string;
  roundingDeltaFen: string;
};
export type ProposalInput = Omit<ResearchPlanInput, "candidates" | "position"> & {
  candidates: PlanCandidate[];
  position: PlanPosition;
};
export type PlanProposal = Omit<ResearchProposal, "rules"> & {
  rules: (PlanCandidate & ResearchProposal["rules"][number] & { number: number })[];
};

function record(value: unknown): value is RecordValue {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function strings(value: unknown): value is string[] {
  return Array.isArray(value) && value.every(v => typeof v === "string");
}

function matches(value: unknown, pattern: RegExp): value is string {
  return typeof value === "string" && pattern.test(value);
}

function quantity(value: unknown): value is number {
  return typeof value === "number" && Number.isSafeInteger(value) && value >= 0;
}

function candidate(value: unknown): boolean {
  return record(value) && typeof value.candidateId === "string" && !!value.candidateId
    && typeof value.levelId === "string" && strings(value.evidenceRefs) && value.evidenceRefs.length >= 2
    && new Set(value.evidenceRefs).size === value.evidenceRefs.length
    && typeof value.purpose === "string" && quantity(value.priceFen) && value.priceFen > 0
    && quantity(value.quantity) && typeof value.direction === "string" && typeof value.rationale === "string"
    && record(value.support) && typeof value.support.name === "string" && typeof value.support.valueYuan === "string"
    && typeof value.rawPriceFen === "string" && typeof value.roundingDeltaFen === "string"
    && (!(value.purpose === "A1" || value.purpose === "A2") || (value.openingMaxFen === value.priceFen
      && value.requiresFirstFill === (value.purpose === "A2") && typeof value.priorFillConfirmed === "boolean"));
}

function samePosition(value: unknown, position: PlanPosition) {
  return record(value) && value.currentQty === position.currentQty && value.maxQty === position.maxQty
    && value.coreQty === position.coreQty && value.tacticalQty === position.tacticalQty;
}

function planInput(row: RecordValue, expected: Pick<PlanInputCommand, "providerId" | "modelBindingHash"
  | "reportId" | "reportHash" | "templateVersion">, position: PlanPosition, symbol: string, tradeDate: string): row is ProposalInput {
  return matches(row.inputId, researchId) && matches(row.inputHash, digest) && matches(row.templateHash, digest)
    && row.symbol === symbol && row.tradeDate === tradeDate && row.templateVersion === expected.templateVersion
    && row.reportId === expected.reportId && row.reportHash === expected.reportHash
    && row.providerId === expected.providerId && row.modelBindingHash === expected.modelBindingHash
    && samePosition(row.position, position)
    && Array.isArray(row.candidates) && row.candidates.every(candidate)
    && new Set(row.candidates.map(c => c.candidateId)).size === row.candidates.length;
}

function matchesSelection(row: unknown, choice: ResearchSelection) {
  return record(row) && row.candidateId === choice.candidateId && row.levelId === choice.levelId
    && row.priceFen === choice.priceFen && row.purpose === choice.purpose
    && strings(row.evidenceRefs) && JSON.stringify(row.evidenceRefs) === JSON.stringify(choice.evidenceRefs);
}

function matchesTerms(row: unknown, choice: PlanCandidate) {
  return record(row) && matchesSelection(row, choice) && row.direction === choice.direction
    && row.quantity === choice.quantity && row.volumeMultiple === choice.volumeMultiple
    && row.openingMaxFen === choice.openingMaxFen && row.requiresFirstFill === choice.requiresFirstFill
    && row.priorFillConfirmed === choice.priorFillConfirmed;
}

function proposalRequest(body: unknown, model: string, input: ProposalInput, command: ResearchConfirmation) {
  if (!outboundRequest(body, model) || !record(body) || !Array.isArray(body.messages)) return false;
  try {
    const user: unknown = JSON.parse(body.messages[1].content);
    if (!record(user) || !record(user.position) || !samePosition(user.position, input.position)
      || Object.keys(user.position).length !== 4 || !Array.isArray(user.candidates)
      || user.candidates.length !== command.selectedCandidates.length) return false;
    const byId = new Map(input.candidates.map(c => [c.candidateId, c]));
    return user.candidates.every((row, i) => {
      const candidate = byId.get(command.selectedCandidates[i]!.candidateId);
      return !!candidate && matchesTerms(row, candidate);
    });
  } catch { return false; }
}

function outboundRequest(value: unknown, model: string) {
  return record(value) && value.model === model && Array.isArray(value.messages) && value.messages.length === 2
    && value.messages.every((msg, i) => record(msg) && msg.role === (i ? "user" : "system")
      && typeof msg.content === "string" && msg.content.length);
}

function capability(row: unknown): row is ResearchModelCapability {
  return record(row) && typeof row.operation === "string" && matches(row.providerId, researchId)
    && typeof row.model === "string" && matches(row.modelBindingHash, digest)
    && Number.isSafeInteger(row.maxInputChars) && typeof row.available === "boolean"
    && typeof row.canImport === "boolean" && strings(row.reasonCodes);
}

function snapshot(value: unknown, symbol: string): value is FrozenSnapshot {
  if (!record(value) || value.symbol !== symbol || !matches(value.snapshotId, researchId)
    || !matches(value.snapshotHash, digest) || !matches(value.seriesHash, digest)
    || typeof value.basisId !== "string" || value.formulaVersion !== "daily-ta-v2"
    || !isCalendarDate(value.tradeDate) || !isShanghaiDateTime(value.asOf) || value.asOf.slice(0, 10) !== value.tradeDate
    || !isShanghaiDateTime(value.retrievedAt) || !record(value.identity) || value.identity.symbol !== symbol
    || !record(value.quality) || !record(value.evidence) || !strings(value.gaps)
    || !Array.isArray(value.evidence.observations) || !Array.isArray(value.levels)) return false;
  const refs = new Set<string>();
  for (const row of value.evidence.observations) {
    if (!record(row) || typeof row.evidenceId !== "string" || refs.has(row.evidenceId)
      || typeof row.source !== "string" || typeof row.metric !== "string"
      || !isShanghaiDateTime(row.asOf) || !isShanghaiDateTime(row.retrievedAt)) return false;
    refs.add(row.evidenceId);
  }
  return value.levels.every(row => record(row) && row.basisId === value.basisId && typeof row.levelId === "string"
    && (row.kind === "prior_low" || row.kind === "prior_high") && typeof row.priceYuan === "string"
    && isCalendarDate(row.tradeDate) && Array.isArray(row.windows) && row.windows.every(Number.isSafeInteger)
    && strings(row.evidenceRefs) && row.evidenceRefs.length && row.evidenceRefs.every(id => refs.has(id)));
}

function summary(row: unknown, symbol: string): row is ResearchReportSummary & RecordValue {
  return record(row) && row.symbol === symbol && matches(row.reportId, researchId)
    && matches(row.reportHash, digest) && matches(row.snapshotId, researchId)
    && matches(row.seriesHash, digest) && typeof row.model === "string" && row.status === "SUCCEEDED"
    && isCalendarDate(row.tradeDate) && typeof row.createdAt === "string" && typeof row.decision === "string";
}

function validReport(row: unknown, symbol: string): row is StockReport {
  if (!record(row) || !summary(row, symbol) || !snapshot(row.snapshot, symbol)
    || row.snapshotId !== row.snapshot.snapshotId || row.tradeDate !== row.snapshot.tradeDate || row.asOf !== row.snapshot.asOf
    || row.seriesHash !== row.snapshot.seriesHash || typeof row.summary !== "string"
    || typeof row.rawDecision !== "string" || typeof row.rawConfidence !== "number"
    || typeof row.confidence !== "number" || typeof row.directionalAllowed !== "boolean"
    || !record(row.analysis) || typeof row.analysis.technical !== "string"
    || typeof row.analysis.fundamental !== "string" || typeof row.analysis.sentiment !== "string"
    || !strings(row.gateReasons) || !strings(row.warnings) || !strings(row.risks)
    || !Array.isArray(row.evidenceClaims)) return false;
  const refs = new Set(row.snapshot.evidence.observations.map(o => o.evidenceId));
  return row.evidenceClaims.every(claim => record(claim) && typeof claim.text === "string"
    && strings(claim.evidenceRefs) && claim.evidenceRefs.length && claim.evidenceRefs.every(id => refs.has(id)));
}

export function createResearchApi(fetcher: typeof fetch) {
  const base = "/api/v1/research/";
  async function call(path: string, signal: AbortSignal, post?: { body: object; key: string }, expected = 200) {
    const { body, status } = await requestJson(fetcher, base + path, post ? {
      method: "POST", signal, body: JSON.stringify(post.body),
      headers: { Accept: "application/json", "Content-Type": "application/json", "Idempotency-Key": post.key },
    } : { signal, headers: { Accept: "application/json" } });
    if (status !== expected || !record(body)) throw invalidResponse(status);
    return body;
  }

  async function queue(path: string, command: object, key: string, signal: AbortSignal): Promise<ResearchReceipt> {
    const body = await call(path, signal, { body: command, key }, 202);
    if (!matches(body.jobId, researchId) || body.status !== "QUEUED") throw invalidResponse(202);
    return { jobId: body.jobId, status: body.status };
  }

  return {
    async capabilities(signal: AbortSignal): Promise<ResearchFeatureCapabilities> {
      const row = await call("capabilities", signal);
      const flag: unknown = row.allowSupplementImport;
      if (typeof row.enabled !== "boolean" || !Array.isArray(row.operations)
        || !row.operations.every(capability) || !(flag === undefined || typeof flag === "boolean"))
        throw invalidResponse(200);
      // Servers predating the switch omit it; the submit-time 403 still guards those.
      return { enabled: row.enabled, operations: row.operations, allowSupplementImport: typeof flag === "boolean" ? flag : true };
    },
    prepare: (command: ResearchSnapshotCommand, key: string, signal: AbortSignal) => queue("snapshots", command, key, signal),
    submit: (command: ResearchReportCommand, key: string, signal: AbortSignal) => queue("reports", command, key, signal),
    async job(id: string, signal: AbortSignal): Promise<ResearchJobView> {
      if (!researchId.test(id)) throw invalidResponse(0);
      const row = await call("jobs/" + id, signal);
      if (row.jobId !== id || typeof row.status !== "string" || typeof row.stage !== "string"
        || !["QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "UNKNOWN", "RECONFIRM_REQUIRED"].includes(row.status)
        || !strings(row.warnings) || !(row.errorCode === null || typeof row.errorCode === "string")
        || (row.status === "SUCCEEDED" && !matches(row.resultId, researchId))) throw invalidResponse(200);
      return row as ResearchJobView;
    },
    async snapshot(id: string, symbol: string, signal: AbortSignal) {
      if (!researchId.test(id)) throw invalidResponse(0);
      const row = await call("snapshots/" + id, signal);
      if (row.snapshotId !== id || !snapshot(row, symbol)) throw invalidResponse(200);
      return row;
    },
    async preview(command: ResearchPreviewCommand, symbol: string, model: string, signal: AbortSignal): Promise<ResearchReportPreview> {
      const row = await call("report-previews", signal, { body: command, key: crypto.randomUUID() });
      if (row.symbol !== symbol || row.snapshotId !== command.snapshotId || row.snapshotHash !== command.snapshotHash
        || row.providerId !== command.providerId || row.modelBindingHash !== command.modelBindingHash
        || !matches(row.previewId, researchId) || !matches(row.previewHash, digest) || !strings(row.omissions)
        || !outboundRequest(row.requestBody, model))
        throw invalidResponse(200);
      return row as ResearchReportPreview;
    },
    async history(symbol: string, cursor: string | null, signal: AbortSignal): Promise<ResearchReportPage> {
      const params = new URLSearchParams({ symbol, limit: "20" });
      if (cursor) params.set("cursor", cursor);
      const row = await call("reports?" + params, signal);
      if (!Array.isArray(row.items) || !row.items.every(item => summary(item, symbol))
        || !(row.nextCursor === null || typeof row.nextCursor === "string")) throw invalidResponse(200);
      return { items: row.items, nextCursor: row.nextCursor };
    },
    async report(id: string, symbol: string, signal: AbortSignal) {
      if (!researchId.test(id)) throw invalidResponse(0);
      const row = await call("reports/" + id, signal);
      if (!validReport(row, symbol) || row.reportId !== id) throw invalidResponse(200);
      return row;
    },
    async inventory(symbol: string, asOfTradeDate: string, signal: AbortSignal): Promise<DailyInventoryApiView | null> {
      const params = new URLSearchParams({ symbol, asOfTradeDate });
      const { body, status } = await requestJson(fetcher, "/api/v1/simulation-position-inventory?" + params,
        { signal, headers: { Accept: "application/json" } });
      if (status !== 200 || !record(body) || body.symbol !== symbol) throw invalidResponse(status);
      if (body.status === "UNSUPPORTED") return null;
      const row = body.snapshot;
      if (body.status !== "CURRENT" || !record(row) || row.symbol !== symbol || !quantity(row.revision)
        || typeof row.known !== "boolean" || (row.known && (!quantity(row.totalQty) || !quantity(row.coreQty)
          || !quantity(row.tacticalQty) || row.totalQty !== row.coreQty + row.tacticalQty))
        || ![row.sellableCore, row.sellableTactical].every(v => v === null || quantity(v))) throw invalidResponse(status);
      return row as DailyInventoryApiView;
    },
    async planInput(command: PlanInputCommand & PlanPosition, report: StockReport, signal: AbortSignal) {
      const row = await call("plan-inputs", signal, { body: command, key: crypto.randomUUID() });
      if (!planInput(row, command, command, report.symbol, report.tradeDate) || row.status !== "PENDING")
        throw invalidResponse(200);
      return row;
    },
    async confirmInput(input: ProposalInput, command: ResearchConfirmation, model: string, key: string, signal: AbortSignal) {
      const row = await call("plan-inputs/" + input.inputId + "/confirm", signal, { body: command, key });
      if (!planInput(row, input, input.position, input.symbol, input.tradeDate) || row.status !== "CONFIRMED"
        || row.inputId === input.inputId || row.inputHash === input.inputHash || row.templateHash !== input.templateHash
        || !matches(row.previewHash, digest) || !proposalRequest(row.requestBody, model, input, command)
        || row.candidates.length !== input.candidates.length || !row.candidates.every((c, i) => matchesTerms(c, input.candidates[i]!))
        || !Array.isArray(row.selectedCandidates) || row.selectedCandidates.length !== command.selectedCandidates.length
        || !row.selectedCandidates.every((c, i) => matchesSelection(c, command.selectedCandidates[i]!))
        || !strings(row.excludedCandidateIds)
        || JSON.stringify([...row.excludedCandidateIds].sort()) !== JSON.stringify([...command.excludedCandidateIds].sort()))
        throw invalidResponse(200);
      return row;
    },
    submitProposal: (command: ResearchProposalCommand, key: string, signal: AbortSignal) => queue("proposals", command, key, signal),
    async proposal(id: string, report: StockReport, signal: AbortSignal): Promise<PlanProposal> {
      if (!researchId.test(id)) throw invalidResponse(0);
      const row = await call("proposals/" + id, signal);
      if (row.proposalId !== id || !matches(row.proposalHash, digest) || !matches(row.inputId, researchId)
        || !matches(row.inputHash, digest) || !matches(row.previewHash, digest) || !matches(row.templateHash, digest)
        || row.reportId !== report.reportId || row.reportHash !== report.reportHash || row.symbol !== report.symbol
        || row.tradeDate !== report.tradeDate || row.seriesHash !== report.seriesHash || row.asOf !== report.asOf
        || row.templateVersion !== "cn-daily-plan-v1" || !matches(row.providerId, researchId) || !quantity(row.requiredInputChars)
        || !matches(row.modelBindingHash, digest) || typeof row.model !== "string" || typeof row.importable !== "boolean"
        || typeof row.sectionA !== "string" || typeof row.sectionB !== "string" || !strings(row.reasonCodes)
        || !strings(row.warnings) || !strings(row.issues) || !Array.isArray(row.rules)
        || !row.rules.every((rule, i) => candidate(rule) && rule.number === i + 1)) throw invalidResponse(200);
      return row as PlanProposal;
    },
    async prepareImport(proposal: ResearchProposal, command: ResearchImportCommand, signal: AbortSignal): Promise<ResearchImportSource> {
      const row = await call("proposals/" + proposal.proposalId + "/prepare-import", signal, { body: command, key: crypto.randomUUID() });
      if (!matches(row.importId, researchId) || !matches(row.sourceHash, digest) || row.sourceText !== proposal.sectionA)
        throw invalidResponse(200);
      return { importId: row.importId, sourceHash: row.sourceHash, sourceText: row.sourceText };
    },
  };
}
