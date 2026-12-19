import type {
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

function record(value: unknown): value is RecordValue {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function strings(value: unknown): value is string[] {
  return Array.isArray(value) && value.every(v => typeof v === "string");
}

function matches(value: unknown, pattern: RegExp): value is string {
  return typeof value === "string" && pattern.test(value);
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
    async capabilities(signal: AbortSignal): Promise<ResearchCapabilities> {
      const row = await call("capabilities", signal);
      if (typeof row.enabled !== "boolean" || !Array.isArray(row.operations)
        || !row.operations.every(capability)) throw invalidResponse(200);
      return { enabled: row.enabled, operations: row.operations };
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
        || !record(row.requestBody) || row.requestBody.model !== model || !Array.isArray(row.requestBody.messages)
        || row.requestBody.messages.length !== 2 || !row.requestBody.messages.every((msg, i) => record(msg)
          && msg.role === (i ? "user" : "system") && typeof msg.content === "string" && msg.content.length))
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
  };
}
