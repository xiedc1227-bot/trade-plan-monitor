import type { DailyReviewPreview, PlanExtractionView } from "../api/generated";
import type { ResearchTransfer } from "../api/research";
import type { Json } from "../components/plans/planSchema";

export interface ResearchDifference {
  path: string;
  expected: string;
  actual: string;
}

export interface ResearchReview {
  originalHash: string;
  submittedHash: string;
  edited: boolean;
  blocks: ResearchDifference[];
  changes: ResearchDifference[];
}

export async function sourceDigest(text: string): Promise<string> {
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, "0")).join("");
}

// Use the same paths as the source bindings and the workbench field editor.
export function semanticValues(value: Json, path = ""): Record<string, Json> {
  if (Array.isArray(value)) return value.length ? Object.assign({}, ...value.map((v, i) => semanticValues(v, `${path}[${i}]`))) : { [path]: [] };
  if (value !== null && typeof value === "object") {
    const result: Record<string, Json> = {};
    if (value.type === "ALL" || value.type === "ANY") result[path] = value.type;
    for (const [key, child] of Object.entries(value)) {
      if (!path && ["plan_id", "version", "name", "metadata"].includes(key)) continue;
      Object.assign(result, semanticValues(child, path ? `${path}.${key}` : key));
    }
    return result;
  }
  return value === null ? {} : { [path]: value };
}

/** Compare complete JSON values; this does not recompute a server semantic hash. */
export function sameJson(left: unknown, right: unknown): boolean {
  const pending: [unknown, unknown][] = [[left, right]];
  try {
    while (pending.length) {
      const [a, b] = pending.pop()!;
      if (a === null || b === null || typeof a !== "object" || typeof b !== "object") {
        if (typeof a === "number" && !Number.isFinite(a) || typeof b === "number" && !Number.isFinite(b) ||
          !["string", "number", "boolean"].includes(typeof a) && a !== null || !Object.is(a, b)) return false;
        continue;
      }
      if (Array.isArray(a) !== Array.isArray(b)) return false;
      if (!Array.isArray(a) && ![Object.prototype, null].includes(Object.getPrototypeOf(a)) ||
        !Array.isArray(b) && ![Object.prototype, null].includes(Object.getPrototypeOf(b))) return false;
      const keys = Object.keys(a), other = Object.keys(b);
      if (keys.length !== other.length || Array.isArray(a) && a.length !== (b as unknown[]).length) return false;
      for (const key of keys) {
        if (!Object.hasOwn(b, key)) return false;
        pending.push([(a as Record<string, unknown>)[key], (b as Record<string, unknown>)[key]]);
      }
    }
    return true;
  } catch { return false; }
}

function compare(out: ResearchDifference[], path: string, expected: unknown, actual: unknown) {
  // Leaves are primitives or the sentinel for an empty array.
  if (expected === actual || (Array.isArray(expected) && !expected.length && Array.isArray(actual) && !actual.length)) return;
  const show = (value: unknown) => JSON.stringify(value) ?? "缺失";
  out.push({ path, expected: show(expected), actual: show(actual) });
}

function compareFields(out: ResearchDifference[], expected: Record<string, Json>, actual: Record<string, Json>) {
  for (const key of new Set([...Object.keys(expected), ...Object.keys(actual)])) {
    compare(out, key, expected[key], actual[key]);
  }
}

// Ordinary proposals carry the server's full, literal path = JSON projection.
// Treat paths strictly as lookup keys. Never apply them to a plan object.
function ordinaryFields(source: string): Record<string, Json> {
  const fields: Record<string, Json> = Object.create(null);
  for (const line of source.split("\n")) {
    const split = line.indexOf(" = ");
    const path = line.slice(0, split);
    if (split < 1 || Object.hasOwn(fields, path)) throw new Error("无法逐项读取普通交易建议，请重新带入。");
    fields[path] = JSON.parse(line.slice(split + 3)) as Json;
  }
  return fields;
}

function checkHoldings(transfer: ResearchTransfer, fields: Record<string, Json>, ordinary: Record<string, Json> | null,
  blocks: ResearchDifference[]) {
  const line = /^持仓上限：(\d+)股；当前持仓：(\d+)股（核心仓(\d+)股、机动仓(\d+)股）$/m.exec(transfer.source.sourceText);
  const position = transfer.position ?? (line ? { maxQty: Number(line[1]), currentQty: Number(line[2]),
    coreQty: Number(line[3]), tacticalQty: Number(line[4]) } : null);
  const core = fields["position.core_target_qty"], tactical = fields["position.tactical_target_qty"];
  compare(blocks, "symbol", transfer.proposal.symbol, fields.symbol);
  for (const [path, quantity] of [["position.max_qty", position?.maxQty],
    ["position.core_target_qty", position?.coreQty], ["position.tactical_target_qty", position?.tacticalQty]] as const) {
    const expected = quantity ?? ordinary?.[path];
    if (typeof expected !== "number") compare(blocks, path, "已确认的股数", expected);
    else compare(blocks, path, expected, fields[path]);
  }
  const total = typeof core === "number" && typeof tactical === "number" ? core + tactical : null;
  if (position) compare(blocks, "position.current_qty", position.currentQty, total);
  return total;
}

type CloseProposal = Pick<ResearchTransfer["proposal"], "rules" | "tradeDate">;

// Read user-edited thresholds independently from the extraction. The server
// owns validation of the complete wording, actions, and their clause evidence.
function editedCloseRules(text: string, shares: number | null): CloseProposal | null {
  const tradeDate = /计划生效日[：:]\s*(\d{4}-\d{2}-\d{2})/.exec(text)?.[1];
  const clause = /规则(\d+)（(提醒|严重风险)）[：:]收盘价([＜<＞>])(\d{1,9})(?:\.(\d{1,2}))?元(?:且成交量(?:≥|>=)前(\d+)日均量[×*](\d+(?:\.\d+)?))?[，,；;]/g;
  const rules = Array.from(text.matchAll(clause), ([, number, role, op, yuan, fraction, window, multiple]) => ({
    number: Number(number), purpose: role === "提醒" ? "REMINDER" : "SEVERE_EXIT",
    direction: op === "＜" || op === "<" ? "LT" : "GT",
    priceFen: Number(yuan) * 100 + Number((fraction ?? "").padEnd(2, "0")),
    quantity: role === "提醒" ? 0 : shares,
    volumeMultiple: multiple ? String(Number(multiple)) : null, volumeWindow: window ? Number(window) : null,
  }));
  return tradeDate && rules.length && rules.length === text.match(/规则\d+/g)?.length ? { tradeDate, rules } : null;
}

function checkCloseRules(proposal: CloseProposal, document: Record<string, Json>, fields: Record<string, Json>, shares: number | null,
  differences: ResearchDifference[]) {
  const check = (path: string, expected: unknown) => compare(differences, path, expected, fields[path]);
  const { rules, tradeDate } = proposal;
  check("schema_version", 5);
  check("activation.mode", "FROM_TRADING_DAY");
  check("activation.trading_day", tradeDate);
  let risks = 0, alerts = 0;
  for (const rule of rules) {
    const exit = rule.purpose === "SEVERE_EXIT";
    const root = exit ? `risk_branches[${risks++}]` : `alert_rules[${alerts++}]`;
    const condition = root + ".condition";
    const price = rule.volumeMultiple ? condition + ".conditions[0]" : condition;
    check(root + ".rule_id", `rule-${rule.number}-${exit ? "severe-risk" : "alert"}`);
    check(root + ".kind", exit ? "SEVERE_TECHNICAL" : "RISK_ALERT");
    check(price + ".type", "DAILY_PRICE_COMPARE");
    check(price + ".field", "close");
    check(price + ".offset", 0);
    check(price + ".comparator", rule.direction);
    check(price + ".reference.mode", "FIXED");
    check(price + ".reference.unit", "FEN");
    check(price + ".reference.value", String(rule.priceFen));
    check(price + ".reference.as_of", tradeDate);
    compare(differences, root + ".quantity", rule.quantity, exit ? shares : 0);
    if (exit) {
      check(root + ".involves_core", true);
      check(root + ".evidence_mode", "STRUCTURE_AND_DETERIORATION");
      check(root + ".target_core_qty", 0);
      check(root + ".target_tactical_qty", 0);
      check(root + ".execution_window", "NEXT_EXCHANGE_SESSION_ONLY");
    } else check(root + ".confirmation.kind", "OFFICIAL_DAILY_CLOSE");
    if (rule.volumeMultiple) {
      check(condition + ".type", "ALL");
      const volume = condition + ".conditions[1]";
      check(volume + ".type", "DAILY_VOLUME_RATIO");
      check(volume + ".offset", 0);
      check(volume + ".baseline", "MEAN");
      check(volume + ".window", rule.volumeWindow ?? 5);
      check(volume + ".comparator", "GTE");
      check(volume + ".ratio", rule.volumeMultiple);
    }
    const children = Object.keys(fields).filter(path => path.startsWith(condition + ".conditions[") && path.endsWith("].type"));
    compare(differences, condition + ".conditions.length", rule.volumeMultiple ? 2 : 0, children.length);
  }
  for (const [name, count] of [["risk_branches", risks], ["alert_rules", alerts], ["ordinary_rules", 0]] as const) {
    const rows = document[name];
    compare(differences, name + ".length", count, Array.isArray(rows) ? rows.length : undefined);
  }
}

export function compareResearchRules(transfer: ResearchTransfer, sourceText: string, submittedHash: string,
  extraction: PlanExtractionView, preview: DailyReviewPreview): ResearchReview {
  const { source, proposal } = transfer;
  const edited = sourceText !== source.sourceText;
  const blocks: ResearchDifference[] = [], changes: ResearchDifference[] = [];
  const check = (path: string, expected: unknown, actual: unknown) => compare(blocks, path, expected, actual);
  check("providerId", transfer.providerId, extraction.providerId);
  check("promptVersion", "plan-extract-v14", extraction.promptVersion);
  check("sourceTextSha256", submittedHash, extraction.sourceTextSha256);
  check("review.source_hash", submittedHash, preview.review.source_hash);
  check("review.content_hash", extraction.dailyMapping?.candidate_content_hash, preview.review.content_hash);
  check("review.mapping.candidate_content_hash", preview.review.content_hash, preview.review.mapping.candidate_content_hash);
  for (const key of ["bindings", "clauses", "supplements"] as const) {
    if (!sameJson(extraction.dailyMapping?.[key], preview.review.mapping[key])) {
      check("review.mapping." + key, "与本次提取一致", "预览的来源映射已变化");
    }
  }
  if (edited) {
    const before = source.sourceText.split("\n"), after = sourceText.split("\n");
    for (let i = 0; i < Math.max(before.length, after.length); i++) {
      compare(changes, `原文第 ${i + 1} 行`, before[i], after[i]);
    }
  } else check("sourceHash", source.sourceHash, submittedHash);

  const extracted = semanticValues(JSON.parse(extraction.draftPlanJson!) as Json);
  const document = JSON.parse(preview.candidateJson) as Record<string, Json>;
  const fields = semanticValues(document);
  compareFields(blocks, extracted, fields);
  const ordinary = proposal.rules.some(rule => !["SEVERE_EXIT", "REMINDER"].includes(String(rule.purpose)))
    ? ordinaryFields(source.sourceText) : null;
  const shares = checkHoldings(transfer, fields, ordinary, blocks);
  if (ordinary) {
    // The server also records explicit nulls for the two optional price bands.
    const levels = document.levels;
    if (levels && typeof levels === "object" && !Array.isArray(levels)) {
      for (const key of ["low_buy", "pressure"]) if (levels[key] === null) fields["levels." + key] = null;
    }
    if (edited) {
      // The declaration must repeat the same fields. Only the two types of price
      // are editable, and the extraction must reproduce their submitted values.
      try {
        const submitted = ordinaryFields(sourceText);
        compareFields(blocks, submitted, fields);
        const changed: ResearchDifference[] = [];
        compareFields(changed, ordinary, submitted);
        for (const item of changed) {
          const editable = /\.(reference\.value|execution_open_max_fen)$/.test(item.path)
            && Object.hasOwn(ordinary, item.path) && Object.hasOwn(submitted, item.path);
          (editable ? changes : blocks).push(item);
        }
      } catch {
        check("sourceText", "完整的普通规则声明", "声明缺失、重复或格式不正确");
      }
    } else compareFields(blocks, ordinary, fields);
  } else {
    checkCloseRules(proposal, document, fields, shares, edited ? changes : blocks);
    if (edited) {
      const declared = editedCloseRules(sourceText, shares);
      if (declared) checkCloseRules(declared, document, fields, shares, blocks);
      else check("sourceText", "正式收盘日期和完整规则", "无法核对编辑后的规则");
    }
  }
  return { originalHash: source.sourceHash, submittedHash, edited, blocks, changes };
}
