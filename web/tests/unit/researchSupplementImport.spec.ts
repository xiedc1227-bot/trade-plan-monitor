import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { apiFetchKey } from "../../src/api/context";
import { createResearchApi } from "../../src/api/research";
import ResearchPanel from "../../src/components/plans/ResearchPanel.vue";
import { checkSupplement } from "../../src/components/plans/researchSupplement";

const id = (n: number) => "615807c8-5584-4276-a274-a7d70a9f832" + n;
const symbol = "001234.SZ";
const time = "2026-11-02T15:00:00+08:00";
const hash = "a".repeat(64);
const base = {
  symbol, snapshotHash: hash, seriesHash: hash, tradeDate: "2026-11-02", asOf: time, retrievedAt: time,
  basisId: hash, formulaVersion: "daily-ta-v2", evidence: { observations: [] }, levels: [], quality: {}, gaps: [],
};
// The vendor refused company and announcement access during the first preparation.
const denied = {
  ...base, snapshotId: id(1), identity: { symbol }, newsStatus: "fetch_failed",
  diagnostics: [{ field: "company", code: "SUPPLEMENT_DENIED" }],
};
const imported = {
  ...base, snapshotId: id(9), identity: { symbol, name: "本地样例", board: "主板", exchange: "SZSE" },
  newsStatus: "no_matches", diagnostics: [{ field: "financials[0].unit", code: "UNIT_MISMATCH" }],
};
const model = {
  operation: "RESEARCH_REPORT", providerId: id(2), modelBindingHash: hash, maxInputChars: 5000,
  model: "local-test", available: true, canImport: false, reasonCodes: [],
};
const supplement = {
  schemaVersion: "research-supplement-v1", symbol,
  company: { name: "本地样例", board: "主板", source: "公司年报", asOf: "2026-10-30", exchange: "SZSE" },
  financials: [{ metric: "roe", value: "12.5", unit: "CNY", period: "2026Q3", source: "季报", publishedOn: "2026-10-28" }],
  news: [],
};
const rejection = {
  error: {
    code: "VALIDATION_ERROR", message: "invalid", requestId: "0".repeat(32),
    details: [{ code: "LITERAL_ERROR", location: ["body", "supplement", "financials", 0, "unit"], message: "bad" }],
  },
};
const forbidden = {
  error: {
    code: "FORBIDDEN", message: "forbidden", requestId: "1".repeat(32),
    details: [{ code: "RESEARCH_IMPORT_DISABLED", location: ["research"], message: "Operation is disabled." }],
  },
};

// `allowImport` undefined mimics a server that predates the switch and omits the field.
function setup(options: { reject?: boolean; forbid?: boolean; allowImport?: boolean } = {}) {
  const posted: Array<{ path: string; body: Record<string, unknown>; key: string | null }> = [];
  const fetcher: typeof fetch = async (input, init) => {
    const path = String(input).split("/research/").at(-1)!;
    if (init?.method === "POST") {
      const body = JSON.parse(String(init.body));
      posted.push({ path, body, key: new Headers(init.headers).get("Idempotency-Key") });
      if (options.reject && body.supplement) return Response.json(rejection, { status: 422 });
      if (options.forbid && body.supplement) return Response.json(forbidden, { status: 403 });
      return Response.json({ jobId: body.supplement ? id(7) : id(5), status: "QUEUED" }, { status: 202 });
    }
    if (path === "capabilities") return Response.json({ enabled: true, operations: [model],
      ...(options.allowImport !== undefined && { allowSupplementImport: options.allowImport }) });
    if (path.startsWith("reports?")) return Response.json({ items: [], nextCursor: null });
    if (path.startsWith("jobs/")) {
      const jobId = path.split("/")[1]!;
      return Response.json({ jobId, status: "SUCCEEDED", stage: "COMPLETE", warnings: [], errorCode: null,
        resultId: jobId === id(7) ? imported.snapshotId : denied.snapshotId });
    }
    if (path === "snapshots/" + denied.snapshotId) return Response.json(denied);
    if (path === "snapshots/" + imported.snapshotId) return Response.json(imported);
    throw Error("Unexpected request " + path);
  };
  sessionStorage.setItem("trade-plan-monitor.research.v1", symbol);
  const wrapper = mount(ResearchPanel, {
    props: { providers: [], versions: [] },
    global: { provide: { [apiFetchKey]: fetcher } },
  });
  return { wrapper, posted };
}

function button(wrapper: VueWrapper, text: string) {
  const found = wrapper.findAll("button").find(item => item.text() === text);
  if (!found) throw Error("Missing button " + text);
  return found;
}

async function settle(check: () => void) {
  await vi.waitFor(async () => {
    await flushPromises();
    check();
  });
}

async function ready(wrapper: VueWrapper) {
  await settle(() => {
    const prepare = wrapper.findAll("button").find(item => item.text() === "准备资料");
    expect(prepare?.attributes("disabled")).toBeUndefined();
    expect(prepare).toBeDefined();
  });
}

async function deniedPreparation(wrapper: VueWrapper) {
  await ready(wrapper);
  await wrapper.find("input[type=checkbox]").setValue(true);
  await button(wrapper, "准备资料").trigger("click");
  await settle(() => expect(wrapper.text()).toContain("company · 无权限，可改用导入资料"));
  await ready(wrapper);
}

afterEach(() => {
  sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("research supplement import after vendor failure", () => {
  it("completes one local preparation from the original page after a permission denial", async () => {
    const { wrapper, posted } = setup();
    await deniedPreparation(wrapper);
    expect(posted.map(row => row.body)).toEqual([{ symbol, allowFetch: true }]);

    await wrapper.find("[data-testid=suggest-import]").trigger("click");
    const form = () => wrapper.find("[data-testid=research-supplement-import]");
    expect(form().exists()).toBe(true);
    const submit = () => button(wrapper, "导入并准备资料");
    expect(submit().attributes("disabled")).toBeDefined();
    expect(wrapper.find("[data-testid=supplement-reason]").text()).toContain("请粘贴或选择 JSON 资料");

    const area = wrapper.find("[data-testid=supplement-text]");
    await area.setValue(JSON.stringify({ ...supplement, symbol: "600000.SH" }));
    expect(wrapper.find("[data-testid=supplement-reason]").text()).toContain("与当前标的 001234.SZ 不一致");
    expect(submit().attributes("disabled")).toBeDefined();
    await area.setValue(JSON.stringify({ ...supplement, schemaVersion: "research-supplement-v0" }));
    expect(wrapper.find("[data-testid=supplement-reason]").text()).toContain("资料版本应为 research-supplement-v1");
    expect(submit().attributes("disabled")).toBeDefined();

    await area.setValue(JSON.stringify(supplement));
    expect(wrapper.find("[data-testid=supplement-summary]").text())
      .toBe("已核对 · 001234.SZ · research-supplement-v1 · 公司资料 1 项 · 财务 1 条 · 公告 0 条");
    expect(submit().attributes("disabled")).toBeUndefined();
    await submit().trigger("click");
    await settle(() => expect(wrapper.text()).toContain("本地样例"));

    expect(posted).toHaveLength(2);
    expect(posted[1]!.path).toBe("snapshots");
    expect(posted[1]!.body).toEqual({ symbol, allowFetch: false, supplement });
    expect(posted[1]!.key).not.toBe(posted[0]!.key);
    expect(form().exists()).toBe(false);
    expect(wrapper.text()).toContain("导入诊断 · financials[0].unit · 单位不符，未采用");
    expect(wrapper.find("[data-testid=suggest-import]").exists()).toBe(false);
    wrapper.unmount();
  });

  it("explains a disabled import while a preparation is running", async () => {
    const { wrapper } = setup();
    await settle(() => expect(wrapper.find("[data-testid=toggle-import]").exists()).toBe(true));
    await ready(wrapper);
    await wrapper.find("[data-testid=toggle-import]").trigger("click");
    await wrapper.find("[data-testid=supplement-text]").setValue(JSON.stringify(supplement));
    void button(wrapper, "准备资料").trigger("click");
    await wrapper.vm.$nextTick();
    expect(wrapper.find("[data-testid=supplement-reason]").text()).toContain("正在处理当前任务");
    expect(button(wrapper, "导入并准备资料").attributes("disabled")).toBeDefined();
    await settle(() => expect(wrapper.find("[data-testid=supplement-reason]").exists()).toBe(false));
    wrapper.unmount();
  });

  it("discards rejected material and keeps the form open for a corrected import", async () => {
    const { wrapper, posted } = setup({ reject: true });
    await deniedPreparation(wrapper);
    await wrapper.find("[data-testid=suggest-import]").trigger("click");
    await wrapper.find("[data-testid=supplement-text]").setValue(JSON.stringify(supplement));
    await button(wrapper, "导入并准备资料").trigger("click");
    await settle(() => expect(wrapper.find("[role=alert]").text())
      .toBe("导入资料未通过校验，请修正后重新导入：financials.0.unit。"));
    expect(posted.at(-1)!.body).toEqual({ symbol, allowFetch: false, supplement });
    expect(wrapper.find("[data-testid=research-supplement-import]").exists()).toBe(true);
    expect((wrapper.find("[data-testid=supplement-text]").element as HTMLTextAreaElement).value).toBe("");
    expect(wrapper.find("[data-testid=supplement-summary]").exists()).toBe(false);
    wrapper.unmount();
  });

  it("drops staged material when the symbol changes", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const { wrapper, posted } = setup();
    await settle(() => expect(wrapper.find("[data-testid=toggle-import]").exists()).toBe(true));
    await ready(wrapper);
    await wrapper.find("[data-testid=toggle-import]").trigger("click");
    await wrapper.find("[data-testid=supplement-text]").setValue(JSON.stringify(supplement));
    await wrapper.find("form input").setValue("600000.SH");
    expect(wrapper.find("[data-testid=research-supplement-import]").exists()).toBe(false);
    await wrapper.find("form").trigger("submit");
    await settle(() => expect(wrapper.find("[data-testid=toggle-import]").exists()).toBe(true));
    await ready(wrapper);
    await wrapper.find("[data-testid=toggle-import]").trigger("click");
    expect((wrapper.find("[data-testid=supplement-text]").element as HTMLTextAreaElement).value).toBe("");
    expect(wrapper.find("[data-testid=supplement-reason]").text()).toContain("请粘贴或选择 JSON 资料");
    expect(posted).toEqual([]);
    wrapper.unmount();
  });

  it("reads a chosen local JSON file into the same checks", async () => {
    const { wrapper } = setup();
    await settle(() => expect(wrapper.find("[data-testid=toggle-import]").exists()).toBe(true));
    await ready(wrapper);
    await wrapper.find("[data-testid=toggle-import]").trigger("click");
    const input = wrapper.find("[data-testid=supplement-file]");
    const file = new File([JSON.stringify({ ...supplement, symbol: "000001.SZ" })], "other.json", { type: "application/json" });
    Object.defineProperty(input.element, "files", { value: [file], configurable: true });
    await input.trigger("change");
    await settle(() => expect(wrapper.text()).toContain("已读取 other.json"));
    expect(wrapper.find("[data-testid=supplement-reason]").text()).toContain("资料标的 000001.SZ 与当前标的 001234.SZ 不一致");
    expect(button(wrapper, "导入并准备资料").attributes("disabled")).toBeDefined();
    wrapper.unmount();
  });

  it("completes a local preparation after SUPPLEMENT_DENIED when the server reports import enabled", async () => {
    const { wrapper, posted } = setup({ allowImport: true });
    await deniedPreparation(wrapper);
    expect(wrapper.find("[data-testid=import-disabled]").exists()).toBe(false);
    await wrapper.find("[data-testid=suggest-import]").trigger("click");
    expect(wrapper.find("[data-testid=research-supplement-import]").attributes("data-state")).toBe("ready");
    await wrapper.find("[data-testid=supplement-text]").setValue(JSON.stringify(supplement));
    await button(wrapper, "导入并准备资料").trigger("click");
    await settle(() => expect(wrapper.text()).toContain("本地样例"));
    expect(posted.map(row => row.body)).toEqual([{ symbol, allowFetch: true }, { symbol, allowFetch: false, supplement }]);
    wrapper.unmount();
  });

  it("explains a configuration-disabled import and never submits material", async () => {
    const { wrapper, posted } = setup({ allowImport: false });
    await ready(wrapper);
    await wrapper.find("input[type=checkbox]").setValue(true);
    await button(wrapper, "准备资料").trigger("click");
    await settle(() => expect(wrapper.text()).toContain("company · 无权限"));
    await ready(wrapper);

    // The vendor-failure hint must not promise an import the server refuses.
    expect(wrapper.text()).not.toContain("可改用导入资料");
    expect(wrapper.find("[data-testid=suggest-import]").exists()).toBe(false);
    expect(wrapper.find("[data-testid=import-unavailable]").text()).toContain("research.allow_supplement_import");
    expect(wrapper.find("[data-testid=import-disabled]").text()).toContain("资料导入已由本机配置关闭");

    await wrapper.find("[data-testid=toggle-import]").trigger("click");
    const form = wrapper.find("[data-testid=research-supplement-import]");
    expect(form.attributes("data-state")).toBe("disabled");
    expect(wrapper.find("[data-testid=supplement-text]").attributes("disabled")).toBeDefined();
    expect(wrapper.find("[data-testid=supplement-file]").attributes("disabled")).toBeDefined();
    expect(wrapper.find("[data-testid=supplement-reason]").text())
      .toContain("导入不可用 · 本机配置已关闭资料导入（research.allow_supplement_import），不能提交导入资料。");
    const submit = button(wrapper, "导入并准备资料");
    expect(submit.attributes("disabled")).toBeDefined();
    await submit.trigger("click");
    await flushPromises();
    expect(posted.map(row => row.body)).toEqual([{ symbol, allowFetch: true }]);
    // Ordinary preparation stays available.
    expect(button(wrapper, "准备资料").attributes("disabled")).toBeUndefined();
    wrapper.unmount();
  });

  it("translates a submit-time 403 RESEARCH_IMPORT_DISABLED and locks the form", async () => {
    const { wrapper, posted } = setup({ forbid: true });
    await deniedPreparation(wrapper);
    await wrapper.find("[data-testid=suggest-import]").trigger("click");
    await wrapper.find("[data-testid=supplement-text]").setValue(JSON.stringify(supplement));
    await button(wrapper, "导入并准备资料").trigger("click");
    await settle(() => expect(wrapper.find("[role=alert]").text())
      .toBe("本机配置已关闭资料导入（research.allow_supplement_import），本次未导入任何资料。"
        + "可改用“准备资料”，或由管理员开启该设置并重启服务后再导入。"));
    expect(wrapper.text()).not.toContain("操作未完成");
    expect(posted.map(row => row.body)).toEqual([{ symbol, allowFetch: true }, { symbol, allowFetch: false, supplement }]);
    const form = wrapper.find("[data-testid=research-supplement-import]");
    expect(form.exists()).toBe(true);
    expect(form.attributes("data-state")).toBe("disabled");
    expect((wrapper.find("[data-testid=supplement-text]").element as HTMLTextAreaElement).value).toBe("");
    expect(button(wrapper, "导入并准备资料").attributes("disabled")).toBeDefined();
    expect(wrapper.find("[data-testid=import-disabled]").exists()).toBe(true);
    wrapper.unmount();
  });
});

describe("research capabilities import switch", () => {
  const read = (body: object) => createResearchApi(async () => Response.json(body))
    .capabilities(new AbortController().signal);

  it("treats an omitted switch from an older server as allowed", async () => {
    await expect(read({ enabled: true, operations: [model] }))
      .resolves.toEqual({ enabled: true, operations: [model], allowSupplementImport: true });
  });

  it("passes an explicit switch through", async () => {
    await expect(read({ enabled: true, operations: [], allowSupplementImport: false }))
      .resolves.toEqual({ enabled: true, operations: [], allowSupplementImport: false });
  });

  it("rejects a malformed switch", async () => {
    await expect(read({ enabled: true, operations: [], allowSupplementImport: "false" })).rejects.toThrow();
  });
});

describe("checkSupplement", () => {
  it("passes the parsed object through unchanged, keeping absent news absent", () => {
    const { news: _news, ...withoutNews } = supplement;
    const result = checkSupplement(JSON.stringify(withoutNews), symbol);
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.supplement).toEqual(withoutNews);
    expect("news" in result.supplement).toBe(false);
    expect(result.summary).toContain("未含公告（不改变公告状态）");
  });

  it.each([
    ["", "请粘贴或选择 JSON 资料"],
    ["{", "不是有效的 JSON"],
    ["[]", "资料须为 JSON 对象"],
    [JSON.stringify({ ...supplement, extra: 1 }), "包含不支持的字段：extra"],
    [JSON.stringify({ ...supplement, company: { ...supplement.company, exchange: "SSE" } }), "公司交易所与标的 001234.SZ 不一致"],
    [JSON.stringify({ ...supplement, news: {} }), "news 须为对象列表"],
    [JSON.stringify({ ...supplement, financials: Array.from({ length: 101 }, () => ({})) }), "financials 最多 100 条"],
  ])("blocks %s with an explanation", (text, reason) => {
    const result = checkSupplement(text, symbol);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.reason).toContain(reason);
  });

  it("lists entries the server will not admit as diagnostics without blocking", () => {
    const result = checkSupplement(JSON.stringify({ ...supplement, news: [
      { symbol: "600000.SH", title: "他股公告", source: "交易所", publishedOn: "2026-10-01" },
      { symbol, title: "无日期", source: "交易所" },
    ] }), symbol);
    expect(result.ok && result.notes).toEqual(["news[0] 标的不符，将不予采用。", "news[1] 缺少发布时间，将不予采用。"]);
  });
});
