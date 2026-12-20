import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { apiFetchKey } from "../../src/api/context";
import type { ResearchModelCapability } from "../../src/api/generated";
import type { PlanProposal, ResearchTransfer } from "../../src/api/research";
import PlanProposalReview from "../../src/components/plans/PlanProposalReview.vue";

const id = (n: number) => "615807c8-5584-4276-a274-a7d70a9f832" + n;
const hash = "a".repeat(64);
const extractor: ResearchModelCapability = {
  operation: "EXTRACT_PLAN", providerId: id(2), modelBindingHash: "e".repeat(64), maxInputChars: 3000,
  model: "extract-test", available: true, canImport: true, reasonCodes: [],
};
const second = { ...extractor, modelBindingHash: "f".repeat(64), providerId: id(7), model: "extract-2" };
const proposal: PlanProposal = {
  symbol: "001234.SZ", reportId: id(1), reportHash: hash, seriesHash: hash, asOf: "2026-11-02T15:00:00+08:00",
  tradeDate: "2026-11-02", createdAt: "2026-11-02T16:00:00+08:00", inputId: id(4), inputHash: hash,
  providerId: id(8), modelBindingHash: hash, previewHash: hash, choices: {}, templateHash: hash,
  proposalId: id(5), proposalHash: hash, sectionA: "只填 A", sectionB: "说明 B", model: "proposal",
  templateVersion: "cn-daily-plan-v1", requiredInputChars: 3000, importable: true, reasonCodes: [], issues: [], warnings: [],
  rules: [{
    number: 1, candidateId: "c1", levelId: "price1", priceFen: 1188, purpose: "SEVERE_EXIT", evidenceRefs: ["s1", "m1"],
    support: { name: "MA20", valueYuan: "11.89" }, quantity: 500, rationale: "结构价与 MA20 相差不到 1%",
    rawPriceFen: "1187.6", roundingDeltaFen: "0.4", direction: "LT", volumeMultiple: null,
  }],
};
const source = { importId: id(6), sourceHash: hash, sourceText: proposal.sectionA };

function setup(overrides: Partial<ResearchModelCapability> = {}, supplied: PlanProposal = proposal) {
  const model = { ...extractor, ...overrides };
  const capabilities = { enabled: true, operations: [model, second] };
  const options = { delay: false, response: source, live: capabilities };
  const sent: { url: string; command: unknown }[] = [];
  let release!: () => void;
  const waiting = new Promise<void>(resolve => { release = resolve; });
  const fetcher: typeof fetch = async (url, init) => {
    if (String(url).endsWith("/capabilities")) return Response.json(options.live);
    sent.push({ url: String(url), command: JSON.parse(String(init?.body)) });
    if (options.delay) await waiting;
    return Response.json(options.response);
  };
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
  const view = mount(PlanProposalReview, {
    props: { active: true, existingSource: "用户编辑的原文", sourceOwner: 0, proposal: supplied, capabilities, extractorId: model.providerId },
    global: { provide: { [apiFetchKey]: fetcher } },
  });
  async function transfer() {
    await view.get("button").trigger("click");
    await flushPromises();
  }
  return { transfer, sent, view, confirm, options, release };
}

afterEach(() => vi.restoreAllMocks());

describe("reviewing a research proposal", () => {
  it("keeps A, B and evidence separate, prompts before overwriting and prepares only the chosen extraction binding", async () => {
    const { transfer, sent, view, confirm } = setup();
    expect(view.get("[data-testid=proposal-a]").text()).toBe("只填 A");
    expect(view.get("[data-testid=proposal-b]").text()).toBe("说明 B");
    expect(view.get("ol").text()).toContain("s1、m1");
    confirm.mockReturnValueOnce(false);
    await transfer();
    expect(confirm).toHaveBeenCalledWith(expect.stringContaining("覆盖"));
    expect(sent).toHaveLength(0);
    expect(view.emitted("importSource")).toBeUndefined();
    await transfer();
    expect(sent).toEqual([{ url: "/api/v1/research/proposals/" + id(5) + "/prepare-import",
      command: { providerId: extractor.providerId, modelBindingHash: extractor.modelBindingHash, proposalHash: hash } }]);
    const [event] = view.emitted<ResearchTransfer[]>("importSource")![0]!;
    expect(event?.source).toEqual(source);
    expect(event?.source.sourceText).not.toContain("说明 B");
    await view.setProps({ extractorId: second.providerId });
    await transfer();
    expect(sent[1]?.command).toMatchObject({ providerId: second.providerId, modelBindingHash: second.modelBindingHash });
  });

  it.each([
    [{ reasonCodes: ["EXTRACTION_V14_REQUIRED"], canImport: false }, "plan-extract-v14"],
    [{ reasonCodes: ["CLAUSE_TREATMENTS_DISABLED"], canImport: false }, "尚未接受条款处理"],
    [{ maxInputChars: 2999 }, "超出模型输入上限"],
    [{ canImport: false }, "服务端未允许"],
  ] satisfies Array<[Partial<ResearchModelCapability>, string]>)("blocks imports without selected-model approval or full prompt capacity (%s)", async (changes, message) => {
    const { transfer, sent, view } = setup(changes);
    expect(view.text()).toContain(message);
    expect(view.get("button").attributes("disabled")).toBeDefined();
    await transfer();
    expect(sent).toHaveLength(0);
  });

  it("rejects stale or otherwise non-importable history even when the model is eligible", async () => {
    const { transfer, sent, view } = setup({}, { ...proposal, importable: false, reasonCodes: ["RESEARCH_INPUT_CHANGED"] });
    expect(view.text()).toContain("已变更");
    await transfer();
    expect(sent).toHaveLength(0);
  });

  it("verifies the live capability before prepare and rejects any returned text containing B", async () => {
    const { transfer, sent, options, view } = setup();
    options.live = { enabled: true, operations: [{ ...extractor, modelBindingHash: hash }] };
    await transfer();
    expect(sent).toHaveLength(0);
    expect(view.get("[role=alert]").text()).toContain("变化");
    options.live = { enabled: true, operations: [extractor] };
    options.response = { ...source, sourceText: proposal.sectionA + proposal.sectionB };
    await transfer();
    expect(sent).toHaveLength(1);
    expect(view.emitted("importSource")).toBeUndefined();
  });

  it.each([{ sourceOwner: 1 }, { existingSource: "较新的编辑" }, { extractorId: id(7) }, { active: false }])(
    "discards late import after context drift (%s)", async change => {
      const { transfer, sent, options, view, release } = setup();
      options.delay = true;
      await transfer();
      expect(sent).toHaveLength(1);
      await view.setProps(change);
      release();
      await flushPromises();
      expect(view.emitted("importSource")).toBeUndefined();
    },
  );
});
