import type { DailyFactCommand, DailyFactConditionSelection, PlanVersionView } from "../../api/generated";

export interface ReviewedFactChoice {
  readonly key: string;
  readonly requirement: string;
  readonly kind: DailyFactCommand["kind"];
  readonly selection: Readonly<DailyFactConditionSelection>;
}
const kinds = ["PRICE_STRUCTURE", "VOLUME_OR_CANDLE", "TECHNICAL", "TRADE_VIABILITY",
  "SEVERE_STRUCTURE", "SEVERE_DETERIORATION"] as const;
function object(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

/** Display choices only; the existing registration endpoint authenticates the leaf. */
export function reviewedFactChoices(version: PlanVersionView): readonly ReviewedFactChoice[] {
  if (!version.contentHash || !/^[a-f0-9]{64}$/.test(version.contentHash) ||
      !version.planJson || version.planJson.length > 262_144) return [];
  try {
    const plan: unknown = JSON.parse(version.planJson);
    if (!object(plan) || (plan.schema_version !== 5 && plan.schema_version !== 10) ||
        plan.execution_mode !== "CONDITION_PLAN" ||
        !Array.isArray(plan.ordinary_rules) || plan.ordinary_rules.length > 2) return [];
    const schema10 = plan.schema_version === 10;
    const choices: ReviewedFactChoice[] = [], owners = new Set<string>();
    let leaves = 0;
    function walk(node: unknown, ownerId: string, path: string, depth: number,
                  selected: ReviewedFactChoice[]): boolean {
      if (!object(node) || depth > 4) throw new Error("Invalid native condition tree");
      if (node.type === "ALL" || node.type === "ANY") {
        if (!Array.isArray(node.conditions) || !node.conditions.length) throw new Error("Invalid native group");
        return node.conditions.map((child, index) =>
          walk(child, ownerId, `${path}.conditions[${index}]`, depth + 1, selected)).every(Boolean);
      }
      if (++leaves > 50) throw new Error("Native condition limit exceeded");
      if (node.type !== "REVIEWED_FACT") return true;
      const kind = kinds.find(value => value === node.fact_kind);
      if (node.validity_scope !== "TRADE_DATE" || !kind ||
          typeof node.evidence_requirement !== "string" || !node.evidence_requirement.trim()) return false;
      selected.push(Object.freeze({ key: JSON.stringify([version.id, version.contentHash, ownerId, path]),
        requirement: node.evidence_requirement, kind,
        selection: Object.freeze({ ownerKind: "ORDINARY_RULE", ownerId, conditionPath: path }) }));
      return true;
    }
    for (const rule of plan.ordinary_rules) {
      if (!object(rule) || rule.status !== "ENABLED") continue;
      if (typeof rule.rule_id !== "string" || !rule.rule_id || owners.has(rule.rule_id)) return [];
      owners.add(rule.rule_id);
      const selected: ReviewedFactChoice[] = [];
      const scopesSupported = walk(rule.condition, rule.rule_id, "condition", 1, selected);
      const officialClose = object(rule.confirmation) && rule.confirmation.kind === "OFFICIAL_DAILY_CLOSE";
      if (!schema10 || officialClose && scopesSupported) choices.push(...selected);
    }
    return Object.freeze(choices);
  } catch { return []; }
}
