import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { defineComponent } from "vue";
import { requestJson } from "../../src/api/transport";
import { apiFetchKey } from "../../src/api/context";
import { createResearchApi } from "../../src/api/research";
import { useResearchWorkspace } from "../../src/composables/useResearchWorkspace";

const id = (n: number) => "615807c8-5584-4276-a274-a7d70a9f832" + n;
const symbol = "001234.SZ";
const endpoint = "/api/v1/research/report-previews";
const time = "2026-11-02T15:00:00+08:00";
const hash = "a".repeat(64);
const snapshot = {
  symbol, snapshotId: id(1), snapshotHash: hash, seriesHash: hash, tradeDate: "2026-11-02", asOf: time,
  retrievedAt: time, basisId: hash, formulaVersion: "daily-ta-v2", identity: { symbol },
  evidence: { observations: [] }, levels: [], quality: {}, gaps: ["company.name"],
};
const model = {
  operation: "RESEARCH_REPORT", providerId: id(2), modelBindingHash: hash, maxInputChars: 5000,
  model: "local-test", available: true, canImport: false, reasonCodes: [],
};
const preview = {
  previewId: id(3), previewHash: "b".repeat(64), ...snapshot, ...model,
  requestBody: { model: model.model, max_tokens: 123, messages: [{ role: "system", content: "CN" },
    { role: "user", content: "frozen" }] }, omissions: ["news.abstract"],
};
const report = {
  symbol, snapshot, snapshotId: snapshot.snapshotId, reportId: id(4), reportHash: hash, seriesHash: hash, model: model.model,
  decision: "HOLD", rawDecision: "BUY", confidence: 35, rawConfidence: 90, tradeDate: snapshot.tradeDate, asOf: time, createdAt: time,
  status: "SUCCEEDED", directionalAllowed: false, summary: "待核对", analysis: { technical: "", fundamental: "", sentiment: "" },
  gateReasons: ["stale_data"], warnings: [], risks: [], evidenceClaims: [],
};

function setup() {
  const controls = { binding: hash, status: "SUCCEEDED", lost: false, enabled: true, hold: false };
  const posted: Array<{ path: string; body: unknown; key: string | null }> = [];
  let release: () => void = () => {};
  const pending = new Promise<void>(resolve => { release = resolve; });
  const fetcher: typeof fetch = async (input, init) => {
    const path = String(input).split("/research/").at(-1)!;
    if (init?.method === "POST") {
      const body = JSON.parse(String(init.body));
      posted.push({ path, body, key: new Headers(init.headers).get("Idempotency-Key") });
      if (path === "report-previews") return Response.json({ ...preview, ...body });
      if (controls.lost) throw Error("lost receipt");
      return Response.json({ jobId: path === "snapshots" ? id(5) : id(6), status: "QUEUED" }, { status: 202 });
    }
    if (path === "capabilities") return Response.json({ enabled: controls.enabled, operations: [
      { ...model, operation: "EXTRACT_PLAN" }, { ...model, modelBindingHash: controls.binding }, { ...model, providerId: id(8) },
    ] });
    if (path.startsWith("reports?")) return Response.json({ items: [], nextCursor: null });
    if (path === "snapshots/" + snapshot.snapshotId) {
      if (controls.hold) await pending;
      return Response.json(snapshot);
    }
    if (path.startsWith("jobs/")) {
      const preparing = path.endsWith(id(5));
      if (!preparing && controls.hold) await pending;
      return Response.json({ status: preparing ? "SUCCEEDED" : controls.status, stage: "COMPLETE", warnings: [],
        resultId: preparing ? snapshot.snapshotId : report.reportId, errorCode: null, jobId: path.split("/")[1] });
    }
    if (path === "reports/" + report.reportId) return Response.json(report);
    throw Error("Unexpected request");
  };
  function start() {
    return mount(defineComponent({ setup: useResearchWorkspace, template: "<div></div>" }),
      { global: { provide: { [apiFetchKey]: fetcher } } });
  }
  const wrapper = start();
  const work = wrapper.vm;

  async function prepare() {
    await work.selectSymbol(symbol);
    await work.prepare(false);
    work.providerId = model.providerId;
    await work.previewReport();
    expect(work.preview?.previewId).toBe(preview.previewId);
  }
  return { wrapper, work, controls, posted, start, prepare, release };
}

afterEach(() => {
  sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("read-only stock research", () => {
  it("requires a selected model and explicit consent, submitting just the frozen identifiers", async () => {
    const { work, posted, wrapper } = setup();
    await work.selectSymbol(symbol);
    await work.prepare(false);
    await work.previewReport();
    expect(posted.map(row => row.body)).toEqual([{ symbol, allowFetch: false }]);
    expect(work.models).toHaveLength(2);
    work.providerId = model.providerId;
    await work.previewReport();
    await work.submitReport();
    expect(work.preview?.requestBody).toEqual(preview.requestBody);
    expect(posted.map(row => row.path)).toEqual(["snapshots", "report-previews"]);
    work.confirmed = true;
    await Promise.all([work.submitReport(), work.submitReport()]);
    expect(posted).toHaveLength(3);
    expect(posted.at(-1)!.body).toEqual({ previewId: preview.previewId, previewHash: preview.previewHash,
      modelBindingHash: hash, providerId: model.providerId });
    expect(posted.every(row => row.key)).toBe(true);
    expect(work.report?.reportId).toBe(report.reportId);
    expect(JSON.stringify(sessionStorage)).not.toContain("frozen");
    wrapper.unmount();
  });

  it("invalidates approval on provider switch and same-ID binding changes before submission", async () => {
    const { work, controls, posted, prepare, wrapper } = setup();
    await prepare();
    work.confirmed = true;
    work.providerId = id(8);
    expect(work.confirmed).toBe(false);
    expect(work.preview).toBeNull();
    await work.previewReport();
    work.confirmed = true;
    work.providerId = id(2);
    await work.previewReport();
    work.confirmed = true;
    controls.binding = "f".repeat(64);
    await work.submitReport();
    expect(work.preview).toBeNull();
    expect(work.confirmed).toBe(false);
    expect(work.error).toContain("变更");
    expect(posted.filter(row => row.path === "reports")).toEqual([]);
    wrapper.unmount();
  });

  it("discards a late snapshot after a symbol switch even when abort is ignored", async () => {
    const { work, release, controls, wrapper } = setup();
    await work.selectSymbol(symbol);
    controls.hold = true;
    const pending = work.prepare(true);
    await flushPromises();
    expect(work.job?.id).toBe(id(5));
    await work.selectSymbol("600000.SH");
    release();
    await pending;
    expect(work.symbol).toBe("600000.SH");
    expect(work.snapshot).toBeNull();
    expect(work.error).toBe("");
    wrapper.unmount();
  });

  it("restores an interrupted job by ID without replaying any POST", async () => {
    const { work, prepare, controls, posted, start, wrapper, release } = setup();
    await prepare();
    controls.hold = true;
    work.confirmed = true;
    const pending = work.submitReport();
    await flushPromises();
    expect(work.job?.id).toBe(id(6));
    wrapper.unmount();
    controls.hold = false;
    const next = start();
    await next.vm.selectSymbol(next.vm.symbol);
    release();
    await pending;
    expect(next.vm.report?.reportId).toBe(report.reportId);
    expect(next.vm.preview).toBeNull();
    expect(posted).toHaveLength(3);
    next.unmount();
  });

  it.each(["UNKNOWN", "RECONFIRM_REQUIRED", "FAILED"])("never resubmits after %s", async status => {
    const { work, prepare, controls, posted, wrapper } = setup();
    await prepare();
    controls.status = status;
    work.confirmed = true;
    await work.submitReport();
    expect(work.error.length).toBeGreaterThan(0);
    expect(work.job).toBeNull();
    expect(work.preview).toBeNull();
    expect(work.canSubmit).toBe(false);
    expect(posted).toHaveLength(3);
    wrapper.unmount();
  });

  it("reuses the idempotency key only after renewed consent on a lost receipt", async () => {
    const { work, controls, posted, prepare, wrapper } = setup();
    await prepare();
    work.confirmed = true;
    controls.lost = true;
    await work.submitReport();
    expect(work.confirmed).toBe(false);
    controls.lost = false;
    work.confirmed = true;
    await work.submitReport();
    expect(posted).toHaveLength(4);
    expect(posted[3]?.key).toBe(posted[2]?.key);
    wrapper.unmount();
  });

  it("preserves an interrupted job without blocking history while research is disabled", async () => {
    const { work, controls, posted, wrapper } = setup();
    const storageKey = "trade-plan-monitor.research.v1." + symbol;
    const job = { kind: "report", id: id(6) };
    sessionStorage.setItem(storageKey, JSON.stringify({ job, reportId: report.reportId }));
    controls.enabled = false;
    await work.selectSymbol(symbol);
    expect(work.job).toBeNull();
    expect(work.report?.reportId).toBe(report.reportId);
    expect(JSON.parse(sessionStorage.getItem(storageKey)!).job).toEqual(job);
    controls.enabled = true;
    await work.refreshModels();
    expect(work.report?.reportId).toBe(report.reportId);
    expect(JSON.parse(sessionStorage.getItem(storageKey)!).job).toBeUndefined();
    expect(posted).toEqual([]);
    wrapper.unmount();
  });

  it("keeps old reports readable when research is disabled and never prepares data", async () => {
    const { work, controls, posted, wrapper } = setup();
    controls.enabled = false;
    await work.selectSymbol(symbol);
    await work.prepare(true);
    const item = await createResearchApi(async () => Response.json(report)).report(report.reportId, symbol, new AbortController().signal);
    await work.openReport(item);
    expect(work.report?.summary).toBe(report.summary);
    expect(posted).toEqual([]);
    wrapper.unmount();
  });

  it.each([{ symbol: "600000.SH" }, { seriesHash: "c".repeat(64) }, { snapshotId: id(8) },
    { evidenceClaims: [{ text: "无依据", evidenceRefs: ["unknown"] }] }])("rejects mixed history or evidence %o", async patch => {
    const api = createResearchApi(async () => Response.json({ ...report, ...patch }));
    await expect(api.report(report.reportId, symbol, new AbortController().signal)).rejects.toMatchObject({ code: "INVALID_RESPONSE" });
  });
});

describe("preview transport boundaries", () => {
  it.each(["max_tokens", "max_completion_tokens"])("only admits a numeric requestBody.%s on the preview route", async field => {
    const count = { [field]: 100 };
    const fetcher = async () => Response.json({ requestBody: count });
    const post = { method: "POST" };
    expect((await requestJson(fetcher, endpoint, post)).body).toEqual({ requestBody: count });
    await expect(requestJson(fetcher, endpoint)).rejects.toMatchObject({ code: "INVALID_RESPONSE" });
    await expect(requestJson(fetcher, endpoint + "/other", post)).rejects.toMatchObject({ code: "INVALID_RESPONSE" });
    for (const body of [count, { requestBody: { child: count } }, { requestBody: { ...count, apiKey: "secret" } },
      ...[1.2, 0, 16385, "100"].map(value => ({ requestBody: { [field]: value } }))]) {
      await expect(requestJson(async () => Response.json(body), endpoint, post)).rejects.toMatchObject({ code: "INVALID_RESPONSE" });
    }
  });
});
