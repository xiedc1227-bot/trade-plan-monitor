import { webcrypto } from "node:crypto";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { defineComponent, h } from "vue";
import { afterEach, describe, expect, it, vi } from "vitest";
import { apiFetchKey } from "../../src/api/context";
import type { ResearchCapabilities } from "../../src/api/generated";
import type { StockReport } from "../../src/api/research";
import PlanInputForm from "../../src/components/plans/PlanInputForm.vue";
import { usePlanWorkspace } from "../../src/composables/usePlanWorkspace";
import { extractionFixture, hash, planFixture, sectionA, transferFixture, uid } from "./researchImportFixture";

// Wires the real proposal card to the real workspace composable. These are
// mocked HTTP requests: they prove what the browser would send, not what a
// database stored or activated.
const runtime = { providerId: uid(9), configured: true, enabled: true, displayName: "UI wire",
  baseUrl: "https://example.test/v1", model: "wire", revision: 0, maxInputChars: 50000, maxOutputTokens: 4096 };
const transfer = transferFixture(runtime.providerId);
const { proposal } = transfer;
const report = {
  symbol: proposal.symbol, reportId: proposal.reportId, reportHash: proposal.reportHash, seriesHash: proposal.seriesHash,
  asOf: proposal.asOf, tradeDate: proposal.tradeDate, snapshot: { evidence: { observations: [] } },
} as unknown as StockReport;
const planModel = { operation: "PLAN_PROPOSAL", providerId: uid(21), modelBindingHash: hash("plan-model"),
  maxInputChars: 50000, model: "plan-test", available: true, canImport: false, reasonCodes: [] } as const;
const extractor = { operation: "EXTRACT_PLAN", providerId: runtime.providerId, modelBindingHash: transfer.modelBindingHash,
  maxInputChars: 50000, model: "wire", available: true, canImport: true, reasonCodes: [] } as const;
const capabilities = { enabled: true, operations: [planModel, extractor] } as unknown as ResearchCapabilities;
const submit = { providerId: runtime.providerId, expectedRevision: 0, sourceText: sectionA };
const operationId = uid(8);

interface Call { url: string; method: string; body: Record<string, any> }
const wrappers: VueWrapper[] = [];
afterEach(() => {
  wrappers.splice(0).forEach(w => w.unmount());
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

async function setup(options: { extractionWait?: Promise<void> } = {}) {
  vi.stubGlobal("crypto", webcrypto);
  vi.spyOn(window, "confirm").mockReturnValue(true);
  sessionStorage.setItem("trade-plan-monitor.proposal.v1." + report.reportId,
    JSON.stringify({ jobId: uid(20), inputId: proposal.inputId, proposalId: proposal.proposalId }));
  const calls: Call[] = [];
  const fetcher: typeof fetch = async (input, init) => {
    const url = String(input), method = init?.method ?? "GET";
    const body = JSON.parse(String(init?.body ?? "{}"));
    calls.push({ url, method, body });
    if (url.endsWith("/research/capabilities")) return Response.json(capabilities);
    if (url.endsWith("/research/proposals/" + proposal.proposalId)) return Response.json(proposal);
    if (url.endsWith("/research/proposals/" + proposal.proposalId + "/prepare-import")) return Response.json(transfer.source);
    if (url.includes("/simulation-position-inventory?")) return Response.json({ status: "CURRENT", symbol: report.symbol,
      snapshot: { symbol: report.symbol, known: false, revision: 0, totalQty: null, coreQty: null, tacticalQty: null,
        sellableCore: null, sellableTactical: null } });
    if (url.endsWith("/plan-editor-schema")) return Response.json({ candidateSchema: {}, operationSchemas: {} });
    if (url.endsWith("/ai-runtime")) return Response.json(runtime);
    if (url.includes("/plan-versions?")) return Response.json({ items: [], total: 0, offset: 0, limit: 100 });
    if (url.includes("/plan-activation-states/")) return Response.json({ active: false,
      changedAt: "2026-10-28T10:00:00+08:00", planVersionId: null, revision: 0, symbol: report.symbol });
    if (url.endsWith("/plan-review-previews")) return Response.json({ candidateJson: body.candidateJson,
      supplementRevision: 0, review: { content_hash: hash(body.candidateJson), source_hash: hash(body.sourceText),
        evidence_hash: hash("wire-preview"),
        // Mirrors usePlanWorkspaceConcurrency: a stale import clears the mapping, so a
        // manual preview posts mapping=null and a valid response still carries one.
        mapping: body.mapping ?? { mapping_version: "daily-mapping-v1", candidate_content_hash: hash(body.candidateJson),
          clauses: [], bindings: [], supplements: [] },
        issues: [] } });
    if (url.endsWith("/plan-extractions")) return Response.json({ kind: "PLAN_EXTRACTION", operationId, status: "QUEUED",
      submittedAt: "2026-10-28T10:00:00+08:00" }, { status: 202 });
    if (url.endsWith("/plan-extractions/" + operationId)) {
      await options.extractionWait;
      return Response.json(extractionFixture(runtime.providerId, sectionA, planFixture()).extraction);
    }
    if (url.endsWith("/plan-drafts") || url.includes("/plan-versions/")) {
      const raw = JSON.parse(body.planJson ?? JSON.stringify(planFixture()));
      return Response.json({ id: uid(30), planId: raw.plan_id, version: raw.version, symbol: raw.symbol,
        planJson: body.planJson ?? JSON.stringify(raw), sourceText: body.sourceText ?? sectionA,
        planHash: hash(JSON.stringify(raw)), contentHash: body.dailyMapping?.candidate_content_hash ?? hash(JSON.stringify(raw)),
        sourceHash: hash(body.sourceText ?? sectionA), reviewEvidenceHash: hash("review"), reviewId: null, reviewRevision: 0,
        dailyMapping: body.dailyMapping ?? null, dailyIssues: [], status: "DRAFT", canActivate: false, revision: 0,
        createdAt: "2026-10-28T10:00:00+08:00" });
    }
    throw new Error(`Unexpected request ${method} ${url}`);
  };
  let work!: ReturnType<typeof usePlanWorkspace>;
  const Host = defineComponent({
    setup() {
      work = usePlanWorkspace();
      return () => h(PlanInputForm, {
        report, active: true, capabilities, extractorId: work.provider.value?.providerId ?? null,
        existingSource: work.source.value, sourceBusy: work.busy.value, sourceOwner: work.ownerGeneration.value,
        onImportSource: work.importSource, onInvalidateSource: work.invalidateSource,
      });
    },
  });
  const view = mount(Host, { global: { provide: { [apiFetchKey as symbol]: fetcher } } });
  wrappers.push(view);
  await work.load();
  await flushPromises();
  await view.get("select").setValue(planModel.providerId);
  await flushPromises();
  expect(view.find("[data-testid=max-qty]").exists()).toBe(true);
  const button = view.get(".review button");
  expect(button.attributes("disabled")).toBeUndefined();
  await button.trigger("click");
  await vi.waitFor(() => expect(work.source.value).toBe(sectionA));
  await flushPromises();
  expect(work.researchSource.value).toMatchObject({ stale: false, edited: false });
  const drafts = () => calls.filter(c => c.method === "POST" && c.url.endsWith("/plan-drafts"));
  const extractions = () => calls.filter(c => c.method === "POST" && c.url.endsWith("/plan-extractions"));
  return { view, work, calls, drafts, extractions };
}

const changes = [["max-qty", 1000], ["current-qty", 600]] as const;

describe("workspace import after a proposal's position changes", () => {
  it("saves exactly one inactive draft with the proposal's holdings when nothing changed", async () => {
    const { work, drafts } = await setup();
    await work.extract(submit);
    expect(work.error.value).toBe("");
    expect(work.saved.value?.status).toBe("DRAFT");
    expect(drafts()).toHaveLength(1);
    expect(drafts()[0]!.body.researchImportId).toBe(transfer.source.importId);
    expect(JSON.parse(drafts()[0]!.body.planJson).position.max_qty).toBe(1800);
  });

  it.each(changes)("sends no old draft after %s changes following the import", async (field, value) => {
    const { view, work, drafts, extractions } = await setup();
    await view.get(`[data-testid=${field}]`).setValue(value);
    await flushPromises();
    expect(view.text()).toContain("仅供查阅");
    expect(view.get(".review button").attributes("disabled")).toBeDefined();
    expect(work.researchSource.value).toMatchObject({ stale: true, edited: false });
    expect(work.source.value).toBe(sectionA);
    await work.extract(submit);
    await work.save();
    work.edit(planFixture());
    await work.refreshPreview();
    await work.save();
    expect(extractions()).toEqual([]);
    expect(drafts()).toEqual([]);
  });

  it.each(changes)("cancels the waiting extraction consumer after %s changes", async (field, value) => {
    let release!: () => void;
    const extractionWait = new Promise<void>(resolve => { release = resolve; });
    const { view, work, calls, drafts, extractions } = await setup({ extractionWait });
    const operation = work.extract(submit);
    await vi.waitFor(() => expect(calls.some(c => c.url.endsWith("/plan-extractions/" + operationId))).toBe(true));
    await view.get(`[data-testid=${field}]`).setValue(value);
    release();
    await operation;
    await flushPromises();
    expect(work.researchSource.value?.stale).toBe(true);
    expect(work.source.value).toBe(sectionA);
    expect(work.candidate.value).toBeNull();
    await work.save();
    await work.extract(submit);
    expect(extractions()).toHaveLength(1);
    expect(drafts()).toEqual([]);
  });
});
