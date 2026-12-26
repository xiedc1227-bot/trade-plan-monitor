import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { FrozenSnapshot } from "../../src/api/research";
import ResearchSnapshotFacts from "../../src/components/plans/ResearchSnapshotFacts.vue";

const boards: Record<string, string> = {
  "600519.SH": "沪市主板", "001234.SZ": "深市主板", "300001.SZ": "创业板", "688001.SH": "科创板",
};

function snapshot(symbol: string, identity: Record<string, string>, diagnostics: Record<string, string>[] = []) {
  return {
    symbol,
    identity: { symbol, ...identity },
    asOf: "2026-11-06T15:00:00+08:00",
    retrievedAt: "2026-11-09T09:00:00+08:00",
    quality: { coverageRatio: 1, freshnessRatio: 1, conflictRatio: 0, directionalConclusionAllowed: true },
    evidence: { observations: [] },
    newsStatus: "not_configured",
    gaps: [],
    levels: [],
    diagnostics,
  } as unknown as FrozenSnapshot;
}

const identityLine = (value: FrozenSnapshot) =>
  mount(ResearchSnapshotFacts, { props: { snapshot: value } }).findAll(".identity span")[0]!.text();

describe("research snapshot board identity (F13)", () => {
  for (const [symbol, expected] of Object.entries(boards)) {
    const exchange = symbol.endsWith(".SH") ? "上交所" : "深交所";
    for (const label of Object.values(boards)) {
      it(`${symbol} labelled ${label}`, () => {
        const shown = identityLine(snapshot(symbol, { board: label }));
        expect(shown).toBe(label === expected ? `${exchange} · ${label}` : `${exchange} · 板块与代码不符，待核验`);
      });
    }
  }

  it("never shows Shenzhen main board as STAR market", () => {
    const shown = identityLine(snapshot("001234.SZ", { exchange: "SZSE", board: "科创板" }));
    expect(shown).not.toContain("科创板");
    expect(shown).toContain("板块与代码不符");
  });

  it("derives the exchange from the code and flags a contradicting exchange", () => {
    expect(identityLine(snapshot("600519.SH", { board: "沪市主板" }))).toBe("上交所 · 沪市主板");
    expect(identityLine(snapshot("600519.SH", { exchange: "SZSE", board: "沪市主板" })))
      .toBe("交易所与代码不符 · 沪市主板");
  });

  it("shows an explicit gap for a missing or unverifiable board", () => {
    const value = snapshot("001234.SZ", {}, [{ field: "company.board", code: "BOARD_UNVERIFIED" }]);
    const wrapper = mount(ResearchSnapshotFacts, { props: { snapshot: value } });
    expect(wrapper.find(".identity").text()).toContain("深交所 · 板块待核验");
    expect(wrapper.text()).toContain("company.board · 板块名称无法识别，未采用");
  });
});
