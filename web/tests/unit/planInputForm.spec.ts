import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { apiFetchKey } from "../../src/api/context";
import type { StockReport } from "../../src/api/research";
import { requestJson } from "../../src/api/transport";
import PlanInputForm from "../../src/components/plans/PlanInputForm.vue";

const id = (n: number) => "615807c8-5584-4276-a274-a7d70a9f832" + n;
const symbol = "001234.SZ";
const hash = "a".repeat(64);
const report = {
  symbol, reportId: id(1), reportHash: hash, seriesHash: hash, asOf: "2026-11-02T15:00:00+08:00",
  tradeDate: "2026-11-02", snapshot: { evidence: { observations: [{ metric: "quote.price", value: "12.32" }] } },
} as unknown as StockReport;
const model = {
  operation: "PLAN_PROPOSAL", providerId: id(2), modelBindingHash: hash, maxInputChars: 5000,
  model: "local-test", available: true, canImport: false, reasonCodes: [],
} as const;
const ledger = { symbol, known: true, totalQty: 500, coreQty: 200, tacticalQty: 300, revision: 4, sellableCore: 200, sellableTactical: 100 };
const selected = {
  candidateId: "c1", levelId: "level1", priceFen: 1188, purpose: "SEVERE_EXIT", evidenceRefs: ["s", "m"],
};
const first = {
  ...selected, support: { name: "MA20", valueYuan: "11.89" }, quantity: 500, rationale: "结构价与 MA20 相差不到 1%",
  rawPriceFen: "1187.6", roundingDeltaFen: "0.4", direction: "LT", volumeMultiple: null,
};
const other = { ...first, candidateId: "c2", purpose: "REMINDER", quantity: 0 };
const pending = {
  ...report, ...model, inputId: id(3), inputHash: hash, status: "PENDING", templateHash: hash, templateVersion: "cn-daily-plan-v1",
  position: { currentQty: 500, coreQty: 200, tacticalQty: 300, maxQty: 900 }, candidates: [first, other],
};
const requestBody = { model: model.model, max_tokens: 123, messages: [
  { role: "system", content: "审核内容" }, { role: "user", content: JSON.stringify({ position: pending.position, candidates: [first] }) },
] };
const confirmed = {
  ...pending, inputId: id(4), inputHash: "b".repeat(64), status: "CONFIRMED", selectedCandidates: [selected],
  excludedCandidateIds: ["c2"], previewHash: "c".repeat(64), requestBody,
};
const proposal = {
  ...confirmed, requestBody: undefined, proposalId: id(5), proposalHash: "d".repeat(64), sectionA: "原文 A", sectionB: "意见 B",
  importable: true, reasonCodes: [], issues: [], warnings: [], rules: [{ ...first, number: 1 }], requiredInputChars: 3000,
};

function setup() {
  const options = {
    ledger: { ...ledger }, binding: hash, candidates: pending.candidates,
    confirmation: confirmed, output: proposal, delay: false, unknown: false, unsupported: false, jobReads: 0,
  };
  const posted: { path: string; body: unknown }[] = [];
  let release!: () => void;
  const waiting = new Promise<void>(resolve => { release = resolve; });
  const models = [{ ...model, reasonCodes: [] }, { ...model, providerId: id(7), reasonCodes: [] }];
  const extractor = { ...model, operation: "EXTRACT_PLAN" as const, providerId: id(8), canImport: true, reasonCodes: [] };
  const capabilities = { enabled: true, operations: [...models, extractor] };
  const fetcher: typeof fetch = async (url, init) => {
    const path = String(url).split("/research/").at(-1)!;
    if (init?.method === "POST") {
      posted.push({ path, body: JSON.parse(String(init.body)) });
      if (path === "plan-inputs") return Response.json({ ...pending, candidates: options.candidates });
      if (path.endsWith("/confirm")) {
        if (options.delay) await waiting;
        return Response.json(options.confirmation);
      }
      return Response.json({ jobId: id(6), status: "QUEUED" }, { status: 202 });
    }
    if (path === "capabilities") return Response.json({ enabled: true, operations: [{ ...model, modelBindingHash: options.binding }, extractor] });
    if (options.unsupported && path.startsWith("/api/v1/simulation-position-inventory?"))
      return Response.json({ symbol, status: "UNSUPPORTED", snapshot: null });
    if (path.startsWith("/api/v1/simulation-position-inventory?")) return Response.json({
      status: "CURRENT", symbol, snapshot: options.unknown ? { symbol, known: false, sellableCore: null, sellableTactical: null,
        coreQty: null, tacticalQty: null, totalQty: null, revision: 0 } : options.ledger,
    });
    if (path === "jobs/" + id(6)) {
      options.jobReads++;
      return Response.json({
        jobId: id(6), status: "SUCCEEDED", stage: "COMPLETE", resultId: id(5), errorCode: null, warnings: [],
      });
    }
    if (path === "proposals/" + id(5)) return Response.json(options.output);
    throw new Error(path);
  };
  const start = () => mount(PlanInputForm, { props: { report, capabilities, extractorId: extractor.providerId, active: true },
    global: { provide: { [apiFetchKey]: fetcher } } });
  const view = start();
  async function choose() {
    await view.get("select").setValue(model.providerId);
    await flushPromises();
    await view.get("[data-testid=max-qty]").setValue(900);
  }
  async function preview() {
    await choose();
    if (options.unknown) {
      await view.get("[data-testid=current-qty]").setValue(500);
      await view.get("[data-testid=core-qty]").setValue(200);
    }
    await view.get("[data-testid=prepare-candidates]").trigger("click");
    await flushPromises();
    await view.get("[data-testid=plan-candidate]").setValue(true);
    await view.get("[data-testid=confirm-candidates]").trigger("click");
    await flushPromises();
  }
  async function generate() {
    await preview();
    await view.get("[data-testid=approve-proposal]").setValue(true);
    await view.get("[data-testid=generate-proposal]").trigger("click");
    await flushPromises();
  }
  return { view, start, posted, options, choose, preview, generate, release };
}

afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
});

describe("plan proposal preparation", () => {
  it("binds an exact retained/excluded partition to a reviewed outbound request and restores it without replay", async () => {
    const { view, start, posted, preview, options } = setup();
    expect(view.find("[data-testid=max-qty]").exists()).toBe(false);
    await preview();
    expect(view.text()).toContain("12.32");
    expect(view.text()).toContain("MA20");
    expect(view.text()).toContain("1188");
    expect(view.text()).toContain("审核内容");
    expect(posted[0]?.body).toMatchObject({ ...pending.position, inventoryRevision: 4, positionSource: "REGISTERED" });
    expect(posted[1]?.body).toEqual({ selectedCandidates: [selected], excludedCandidateIds: ["c2"], inputHash: hash, modelBindingHash: hash });
    const generate = view.get("[data-testid=generate-proposal]");
    expect(generate.attributes("disabled")).toBeDefined();
    await view.get("[data-testid=approve-proposal]").setValue(true);
    await generate.trigger("click");
    await flushPromises();
    expect(posted[2]).toEqual({ path: "proposals", body: {
      inputId: id(4), inputHash: confirmed.inputHash, previewHash: confirmed.previewHash, providerId: id(2), modelBindingHash: hash,
    } });
    expect(view.text()).toContain("原文 A");
    view.unmount();
    const restored = start();
    await flushPromises();
    expect(restored.text()).toContain("意见 B");
    const transfer = restored.get(".review button");
    expect(transfer.attributes("disabled")).toBeUndefined();
    await restored.get("select").setValue(model.providerId);
    await flushPromises();
    expect(transfer.attributes("disabled")).toBeUndefined();
    expect(restored.find("[data-testid=approve-proposal]").exists()).toBe(false);
    expect(options.jobReads).toBe(1);
    expect(posted).toHaveLength(3);
    expect(JSON.stringify(sessionStorage)).not.toMatch(/原文|审核内容|currentQty/);
  });

  it.each(["current-qty", "core-qty", "max-qty"])("keeps a proposal read-only across reload after manual changes to %s", async field => {
    const { view, options, generate, start, posted } = setup();
    options.unknown = true;
    await generate();
    const transfer = view.get(".review button");
    expect(transfer.attributes("disabled")).toBeUndefined();
    const edited = view.get(`[data-testid=${field}]`);
    await edited.setValue(field === "max-qty" ? 1000 : 0);
    expect(transfer.attributes("disabled")).toBeDefined();
    expect(view.text()).toContain("仅供查阅");
    view.unmount();
    const restored = start();
    await flushPromises();
    expect(restored.get("[data-testid=proposal-a]").text()).toBe("原文 A");
    expect(restored.get(".review button").attributes("disabled")).toBeDefined();
    expect(restored.text()).toContain("仅供查阅");
    expect(posted).toHaveLength(3);
    expect(options.jobReads).toBe(1);
    expect(JSON.stringify(sessionStorage)).not.toMatch(/原文|审核内容|currentQty/);
  });

  it.each(["current-qty", "max-qty"])("reports the invalidated proposal identity to the workspace after %s changes", async field => {
    const { view, options, generate, start } = setup();
    options.unknown = true;
    await generate();
    expect(view.emitted("invalidateSource")).toBeUndefined();
    await view.get(`[data-testid=${field}]`).setValue(field === "max-qty" ? 1000 : 0);
    expect(view.emitted("invalidateSource")).toEqual([[{ inputId: id(4), proposalId: id(5) }]]);
    await view.get(`[data-testid=${field}]`).setValue(900);
    expect(view.emitted("invalidateSource")).toHaveLength(1);
    view.unmount();
    const restored = start();
    await flushPromises();
    expect(restored.emitted("invalidateSource")).toEqual([[{ inputId: id(4), proposalId: id(5) }]]);
  });

  it("invalidates a completed proposal on a revised ledger even if the quantities stayed unchanged", async () => {
    const { view, options, generate } = setup();
    await generate();
    const refresh = view.findAll("button").find(button => button.text() === "刷新模拟持仓")!;
    await refresh.trigger("click");
    await flushPromises();
    expect(view.get(".review button").attributes("disabled")).toBeUndefined();
    options.ledger.revision++;
    await refresh.trigger("click");
    await flushPromises();
    expect(view.get(".review button").attributes("disabled")).toBeDefined();
    expect(view.text()).toContain("仅供查阅");
  });

  it.each(["ledger", "binding"])("rechecks %s before generation", async field => {
    const { view, preview, options, posted } = setup();
    await preview();
    await view.get("[data-testid=approve-proposal]").setValue(true);
    if (field === "ledger") options.ledger.revision++;
    else options.binding = "f".repeat(64);
    await view.get("[data-testid=generate-proposal]").trigger("click");
    await flushPromises();
    expect(posted).toHaveLength(2);
    expect(view.find("[data-testid=approve-proposal]").exists()).toBe(false);
    expect(view.find("[role=alert]").exists()).toBe(true);
  });

  it("clears approval on changes to selection, position, model and symbol", async () => {
    for (const change of ["selection", "position", "model", "symbol"]) {
      const { view, preview } = setup();
      await preview();
      await view.get("[data-testid=approve-proposal]").setValue(true);
      if (change === "selection") await view.get("[data-testid=plan-candidate]").setValue(false);
      if (change === "position") await view.get("[data-testid=max-qty]").setValue(800);
      if (change === "model") await view.get("select").setValue(id(7));
      if (change === "symbol") await view.setProps({ active: false });
      expect(view.find("[data-testid=generate-proposal]").exists()).toBe(false);
      view.unmount();
    }
  });

  it("rejects late confirmations and preserves holdings on cancellation", async () => {
    const { options, preview, view, release } = setup();
    options.delay = true;
    await preview();
    await view.setProps({ active: false });
    release();
    await flushPromises();
    await view.setProps({ active: true });
    expect(view.find("[data-testid=approve-proposal]").exists()).toBe(false);
    expect((view.get("[data-testid=max-qty]").element as HTMLInputElement).value).toBe("900");
  });

  it("blocks a stale or malformed confirmation", async () => {
    const { options, preview, view } = setup();
    options.confirmation = { ...confirmed, selectedCandidates: [{ ...selected, priceFen: 100 }] };
    await preview();
    expect(view.find("[data-testid=approve-proposal]").exists()).toBe(false);
    expect(view.find("[role=alert]").exists()).toBe(true);
  });

  it("blocks an outbound request with excluded candidates even if the echoed selection is valid", async () => {
    const { options, preview, view } = setup();
    const content = JSON.stringify({ position: pending.position, candidates: [first, other] });
    options.confirmation = { ...confirmed, requestBody: {
      ...requestBody, messages: [requestBody.messages[0]!, { role: "user", content }],
    } };
    await preview();
    expect(view.find("[data-testid=approve-proposal]").exists()).toBe(false);
    expect(view.find("[role=alert]").exists()).toBe(true);
  });

  it("cancels only the preview and reconfirms from the latest input with no consent carried forward", async () => {
    const { options, preview, view, posted } = setup();
    await preview();
    await view.get("[data-testid=approve-proposal]").setValue(true);
    await view.findAll("button").find(button => button.text() === "取消预览")!.trigger("click");
    expect((view.get("[data-testid=plan-candidate]").element as HTMLInputElement).checked).toBe(true);
    options.confirmation = { ...confirmed, inputId: id(9), inputHash: "f".repeat(64) };
    await view.get("[data-testid=confirm-candidates]").trigger("click");
    await flushPromises();
    expect(posted[2]?.path).toBe("plan-inputs/" + confirmed.inputId + "/confirm");
    expect(posted[2]?.body).toMatchObject({ inputHash: confirmed.inputHash });
    expect(view.get("[data-testid=generate-proposal]").attributes("disabled")).toBeDefined();
  });

  it("keeps registered zero holdings read-only and rejects incompatible ledgers", async () => {
    const { options, view, choose, posted } = setup();
    options.ledger = { ...ledger, totalQty: 0, coreQty: 0, tacticalQty: 0, sellableCore: 0, sellableTactical: 0 };
    await choose();
    const current = view.get("[data-testid=current-qty]").element as HTMLInputElement;
    expect(current.readOnly).toBe(true);
    expect(current.value).toBe("0");
    expect(view.get("[data-testid=prepare-candidates]").attributes("disabled")).toBeUndefined();
    options.unsupported = true;
    await view.findAll("button").find(button => button.text() === "刷新模拟持仓")!.trigger("click");
    await flushPromises();
    expect(view.text()).toContain("不支持");
    expect(view.find("[data-testid=current-qty]").exists()).toBe(false);
    expect(posted).toHaveLength(0);
  });

  it("binds the second buy to the first fill and drops both on deselection", async () => {
    const { options, view, choose } = setup();
    options.candidates = ["A1", "A2"].map(purpose => ({
      ...first, purpose, candidateId: purpose, quantity: 100, direction: "GTE", openingMaxFen: first.priceFen,
      requiresFirstFill: purpose === "A2", priorFillConfirmed: false,
    }));
    await choose();
    await view.get("[data-testid=prepare-candidates]").trigger("click");
    await flushPromises();
    const [one, two] = view.findAll("[data-testid=plan-candidate]");
    expect(view.text()).toContain("开盘上限 1188 分");
    expect(two!.attributes("disabled")).toBeDefined();
    await one!.setValue(true);
    await two!.setValue(true);
    expect(view.text()).toContain("保留 2 条");
    await one!.setValue(false);
    expect(two!.attributes("disabled")).toBeDefined();
    expect((two!.element as HTMLInputElement).checked).toBe(false);
    expect(view.get("[data-testid=confirm-candidates]").attributes("disabled")).toBeDefined();
  });

  it("permits manual review only on an unknown ledger and never assumes zero holdings", async () => {
    const { view, choose, options, posted } = setup();
    options.unknown = true;
    await choose();
    const button = view.get("[data-testid=prepare-candidates]");
    expect(button.attributes("disabled")).toBeDefined();
    await view.get("[data-testid=current-qty]").setValue(500);
    await view.get("[data-testid=core-qty]").setValue(200);
    await button.trigger("click");
    await flushPromises();
    expect(posted[0]?.body).toMatchObject({ ...pending.position, inventoryRevision: null, positionSource: "MANUAL" });
  });

  it("does not extend the outbound token exception to other routes or nested values", async () => {
    const path = "/api/v1/research/plan-inputs/" + id(3) + "/confirm";
    for (const [url, method, body] of [
      [path, "GET", { requestBody }], [path + "/other", "POST", { requestBody }],
      [path, "POST", { requestBody: { model: "x", nested: { max_tokens: 3 } } }],
    ] as const) {
      await expect(requestJson(async () => Response.json(body), url, { method })).rejects.toThrow();
    }
  });
});
