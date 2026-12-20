import { describe, expect, it } from "vitest";
import { compareResearchRules, semanticValues } from "../../src/composables/compareResearchRules";
import { extractionFixture, hash, ordinaryFixture, planFixture, sectionA, transferFixture } from "./researchImportFixture";

describe("research transfer verification", () => {
  it("matches strict close-only rules, including a restored proposal with no position object", () => {
    const transfer = transferFixture(), { extraction, preview } = extractionFixture();
    delete transfer.position;
    expect(compareResearchRules(transfer, sectionA, hash(sectionA), extraction, preview)).toEqual({
      edited: false, originalHash: hash(sectionA), submittedHash: hash(sectionA), blocks: [], changes: [],
    });
  });

  type Plan = ReturnType<typeof planFixture>;
  const cases: [string, (plan: Plan) => void][] = [
    ["risk_branches[0].condition.comparator", p => { p.risk_branches[0]!.condition.comparator = "LTE"; }],
    ["alert_rules[0].condition.conditions[0].comparator", p => { p.alert_rules[0]!.condition.conditions[0]!.comparator = "GTE"; }],
    ["risk_branches[0].condition.reference.value", p => { p.risk_branches[0]!.condition.reference.value = "112500"; }],
    ["risk_branches[0].execution_window", p => { p.risk_branches[0]!.execution_window = "UNTIL_CANCELLED"; }],
    ["risk_branches[0].target_core_qty", p => { p.risk_branches[0]!.target_core_qty = 700; }],
    ["position.core_target_qty", p => { p.position.core_target_qty *= 100; }],
    ["alert_rules[0].condition.type", p => { p.alert_rules[0]!.condition.type = "ANY"; }],
    ["alert_rules[0].condition.conditions[1].window", p => { p.alert_rules[0]!.condition.conditions.pop(); }],
    ["alert_rules.length", p => { p.alert_rules.splice(0); }],
    ["risk_branches.length", p => { p.risk_branches.push(p.risk_branches[0]!); }],
  ];
  it.each(cases)("locates a mismatched %s even when extraction and preview agree", (path, mutate) => {
    const plan = planFixture();
    mutate(plan);
    const { extraction, preview } = extractionFixture(undefined, sectionA, plan);
    const review = compareResearchRules(transferFixture(), sectionA, hash(sectionA), extraction, preview);
    expect(review.blocks.map(item => item.path)).toContain(path);
  });

  it("blocks a mismatched extraction even when the preview agrees with the original", () => {
    const { extraction, preview } = extractionFixture();
    const plan = planFixture();
    plan.risk_branches[0]!.condition.comparator = "LTE";
    extraction.draftPlanJson = JSON.stringify(plan);
    extraction.sourceTextSha256 = hash(sectionA.trimEnd() + "\n");
    extraction.promptVersion = "plan-extract-v12";
    preview.review.source_hash = hash("obsolete");
    const review = compareResearchRules(transferFixture(), sectionA, hash(sectionA), extraction, preview);
    expect(review.blocks.map(item => item.path)).toEqual(["promptVersion", "sourceTextSha256",
      "review.source_hash", "risk_branches[0].condition.comparator"]);
  });

  it("retains both source digests and field changes, while an edited symbol or position is still blocked", () => {
    const source = sectionA.replace("11.25", "11.24"), plan = planFixture();
    plan.risk_branches[0]!.condition.reference.value = "1124";
    plan.position.max_qty *= 100;
    plan.symbol = "600000.SH";
    const { extraction, preview } = extractionFixture(undefined, source, plan);
    const review = compareResearchRules(transferFixture(), source, hash(source), extraction, preview);
    expect(review.edited).toBe(true);
    expect(review.originalHash).toBe(hash(sectionA));
    expect(review.submittedHash).toBe(hash(source));
    expect(review.changes.map(item => item.path)).toEqual(["原文第 6 行", "risk_branches[0].condition.reference.value"]);
    expect(review.blocks.map(item => item.path)).toEqual(["symbol", "position.max_qty"]);
  });

  it("compares every ordinary A line, including quantity, dependent fills and opening caps", () => {
    const transfer = transferFixture();
    const plan = { ...planFixture(), ordinary_rules: [{ rule_id: "A2", quantity: 300, execution_open_max_fen: 1150,
      independent_signal: { mode: "AFTER_RULE_COMPLETED", prior_rule_id: "A1" } }] };
    const text = Object.entries(semanticValues(plan)).map(([path, value]) => path + " = " + JSON.stringify(value)).join("\n");
    transfer.source = { ...transfer.source, sourceText: text, sourceHash: hash(text) };
    transfer.proposal.sectionA = text;
    transfer.proposal.rules.push({ purpose: "A2" });
    delete transfer.position;
    const check = () => {
      const { extraction, preview } = extractionFixture(undefined, text, plan);
      return compareResearchRules(transfer, text, hash(text), extraction, preview).blocks.map(item => item.path);
    };
    expect(check()).toEqual([]);
    const buy = plan.ordinary_rules[0]!;
    buy.quantity *= 100; buy.execution_open_max_fen += 1; buy.independent_signal.mode = "ONCE_PER_RULE";
    expect(check()).toEqual(["ordinary_rules[0].quantity", "ordinary_rules[0].execution_open_max_fen",
      "ordinary_rules[0].independent_signal.mode"]);
  });

  it("allows only declared price and open-cap edits in ordinary rules and requires them to match the new extraction", () => {
    const { plan, transfer } = ordinaryFixture();
    // Independent digest from the offline Python proposal with a 600-share core and no tactical shares.
    expect(transfer.source.sourceHash).toBe("ce5605faff6b7215ac0a131ff0b0c3438984e032c91c834e3523cf7e0af6aaad");
    const buy = plan.ordinary_rules[1]!;
    buy.execution_open_max_fen = 951;
    buy.condition.conditions[0]!.reference.value = "951";
    const source = Object.entries(semanticValues(plan)).map(([path, value]) => path + " = " + JSON.stringify(value)).join("\n");
    const check = (text: string) => {
      const { extraction, preview } = extractionFixture(undefined, text, plan);
      return compareResearchRules(transfer, text, hash(text), extraction, preview);
    };
    expect(check(source)).toMatchObject({ edited: true, blocks: [] });
    const stale = source.replace("execution_open_max_fen = 951", "execution_open_max_fen = 952");
    expect(check(stale).blocks[0]?.path).toBe("ordinary_rules[1].execution_open_max_fen");
    buy.quantity = 500;
    const unsafe = source.replace("ordinary_rules[1].quantity = 600", "ordinary_rules[1].quantity = 500");
    expect(check(unsafe).blocks[0]?.path).toBe("ordinary_rules[1].quantity");
  });

  it("does not allow a manual edit to hide stale or inclusive comparisons", () => {
    const edited = sectionA.replace("11.25", "11.24");
    const plan = planFixture();
    plan.risk_branches[0]!.condition.comparator = "LTE";
    const { extraction, preview } = extractionFixture(undefined, edited, plan);
    const review = compareResearchRules(transferFixture(), edited, hash(edited), extraction, preview);
    expect(review.blocks.map(item => item.path)).toEqual([
      "risk_branches[0].condition.comparator", "risk_branches[0].condition.reference.value",
    ]);
  });
});
