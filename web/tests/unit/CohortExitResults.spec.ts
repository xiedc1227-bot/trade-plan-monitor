import { readFileSync } from "node:fs";
import { mount } from "@vue/test-utils";
import { expect, it } from "vitest";
import type { BacktestLoopEventView, BacktestLoopFillView } from "../../src/api/generated";
import { validLoopFill } from "../../src/api/monitorLoopValues";
import Timeline from "../../src/components/backtests/MonitorLoopTimeline.vue";
import RiskScopeSummary from "../../src/components/backtests/RiskScopeSummary.vue";
import PlanRuleChanges from "../../src/components/backtests/PlanRuleChanges.vue";

const fixture = JSON.parse(readFileSync("tests/fixtures/monitor-loop-results.json", "utf8")) as {
  fills: { items: BacktestLoopFillView[] }; details: { items: BacktestLoopEventView[] };
};

it("keeps legacy fills readable and accepts exact scoped-exit allocations", () => {
  const fill = structuredClone(fixture.fills.items[0]!);
  expect(validLoopFill(fill)).toBe(true);
  fill.receipt.authority_receipt.side = "SELL";
  fill.receipt.settlement.side = "SELL";
  fill.receipt.authority_receipt.lot_allocations = [{ id: "old-position", bucket: "TACTICAL",
    quantity: fill.receipt.authority_receipt.quantity }];
  expect(validLoopFill(fill)).toBe(true);
  fill.receipt.authority_receipt.lot_allocations[0]!.quantity += 100;
  expect(validLoopFill(fill)).toBe(false);
});

it("shows the actual exited lot separately from holdings outside its scope", () => {
  const item = structuredClone(fixture.details.items.find(row => row.event.payload.kind === "EXECUTED")!);
  const payload = item.event.payload;
  if (payload.kind !== "EXECUTED" || !payload.attempt.receipt) throw new Error("filled fixture required");
  const authority = payload.attempt.receipt.authority_receipt;
  authority.side = "SELL";
  authority.lot_allocations = [{ id: "old-position", bucket: "TACTICAL", quantity: authority.quantity }];
  const wrapper = mount(Timeline, { props: { items: [item] } });
  expect(wrapper.text()).toContain("实际退出批次 old-position");
  expect(wrapper.text()).toContain("范围外持仓按各自规则处理");
  wrapper.unmount();
});

it("does not describe a tactical-only severe exit as a full-position price stop", () => {
  const wrapper = mount(RiskScopeSummary, { props: { changes: [
    { target: "levels", rule_id: null, after: { risk_line_fen: 2599 } },
    { target: "risk_branches", rule_id: "severe-old", after: { kind: "SEVERE_TECHNICAL",
      involves_core: false, target_core_qty: 0, target_tactical_qty: 0,
      holding_scope: { mode: "BEFORE_TRADE_DATE", trade_date: "2026-10-09" } } },
  ] } });
  expect(wrapper.text()).toContain("不涉及核心仓");
  expect(wrapper.text()).not.toContain("范围内持仓全部退出");
  expect(wrapper.text()).not.toContain("风险线 25.99");
  wrapper.unmount();
});

function routedRisk(eitherAfterRule?: string) {
  return { target: "risk_branches", rule_id: "tactical-stop", action: "ADD" as const, before: null, clause_ids: [],
    after: { rule_id: "tactical-stop", kind: "ORDINARY_TECHNICAL", evidence_mode: "ONE_OFFICIAL_CLOSE",
      involves_core: false, target_core_qty: 100, target_tactical_qty: 0,
      route_stop: { entry_rule_id: "first-buy", lines_fen: [1970, 1855],
        ...(eitherAfterRule ? { either_after_rule_id: eitherAfterRule } : {}) } } };
}

it.each([undefined, "follow-up-buy"])("explains the filled routes in reviewed order and the optional second holding (%s)", secondRule => {
  const wrapper = mount(RiskScopeSummary, { props: { changes: [
    { target: "levels", rule_id: null, after: { risk_line_fen: 2599 } }, routedRisk(secondRule),
  ] } });
  const text = wrapper.text();
  expect(text).toContain("普通技术风险退出");
  expect(text).toContain("tactical-stop");
  expect(text).toContain("first-buy 实际成交");
  expect(text).toMatch(/第 1 条路径[^。]*19\.70 元.*第 2 条路径[^。]*18\.55 元/);
  expect(text).toContain("一次正式收盘价低于");
  expect(text).toContain("下一交易日退出机动仓");
  expect(text).toContain("保留核心仓 100 股");
  if (secondRule) expect(text).toMatch(/first-buy 与 follow-up-buy.*仍持有.*任一条风险线/);
  else expect(text).not.toContain("任一条风险线");
  expect(text).not.toMatch(/25\.99|严重风险条件|整类持仓/);
  wrapper.unmount();
});

it("shows the two frozen route prices in yuan alongside the reviewed rule identifiers", () => {
  const wrapper = mount(PlanRuleChanges, { props: { resultMode: true, changes: [routedRisk("follow-up-buy")] } });
  const rows = wrapper.findAll("tbody tr").map(row => row.text());
  expect(rows).toEqual(expect.arrayContaining([
    expect.stringMatching(/成交路径止损.*入场规则.*first-buy/),
    expect.stringMatching(/成交路径止损.*路径风险线.*第 1 项.*19\.70 元/),
    expect.stringMatching(/成交路径止损.*路径风险线.*第 2 项.*18\.55 元/),
    expect.stringMatching(/成交路径止损.*后续买入规则.*follow-up-buy/),
    expect.stringMatching(/证据口径.*一次正式收盘/),
  ]));
  wrapper.unmount();
});

it("keeps authored route rule IDs verbatim when they also spell enum values", () => {
  const risk = routedRisk("ANY");
  risk.after.route_stop.entry_rule_id = "LT";
  const wrapper = mount(PlanRuleChanges, { props: { resultMode: true, changes: [risk] } });
  const rows = wrapper.findAll("tbody tr").map(row => row.text());
  expect(rows).toEqual(expect.arrayContaining([
    expect.stringMatching(/入场规则.*LT$/), expect.stringMatching(/后续买入规则.*ANY$/),
  ]));
  wrapper.unmount();
});
