import type { FrozenSnapshot } from "../../api/research";

// Model prose is never trusted to state a value. Every price-like number is either
// rendered from a local fact (category, value and date) or masked. This mirrors the
// server gate and also covers reports stored before that gate existed.
export type ValueKind = "quote" | "low" | "high" | "atr";
export type QuoteField = "open" | "high" | "low" | "close";
export type ValueFact = {
  kind: ValueKind; value: string; label: string; date: string; evidenceId: string; field?: QuoteField;
};
export type ReportSegment = { text: string; fact?: ValueFact; masked?: boolean };

export const MASKED_VALUE = "〔未核验数值〕";
export const MASKED_INSTRUCTION = "〔已隐藏无法核验的交易表述〕";

const ACTION = "止损|止盈|目标|看至|看到|看向|上看|下看|买入|卖出|建仓|加仓|减仓|补仓|清仓|平仓|入场|进场|离场|出场|挂单|买点|卖点"
  + "|\\bstop(?:[\\s-]*loss)?\\b|\\btake[\\s-]*profit\\b|\\btargets?\\b|\\bentry\\b|\\bexit\\b";
const LABELS = `(?<action>${ACTION})|(?<low>交易日最低价|支撑|前低|下沿|\\bsupport\\b)`
  + "|(?<high>交易日最高价|压力|阻力|前高|上沿|\\bresistance\\b)"
  + "|(?<atr>ATR(?:\\s*(?:14|[(（]\\s*14\\s*[)）]))?)"
  + "|(?<open>开盘价?)|(?<barHigh>最高价)|(?<barLow>最低价)"
  + "|(?<quote>收盘价?|收于|报收|现价|最新价|股价|\\bclose\\b)";
const BEFORE = new RegExp(`(?:${LABELS})\\s*(?:位|价|线|值|区)?\\s*`
  + "(?:约为|位于|设为|设在|放在|看至|看到|在|为|是|至|到|于)?\\s*[:：=]?\\s*(?:约|大约)?\\s*[¥￥]?\\s*$", "i");
const AFTER = new RegExp("^\\s*(?:元|块)?\\s*(?:附近|一线|一带|左右|上下|上方|下方|之上|之下|处)?\\s*"
  + `(?:的|是|为|作为|即|形成|构成|设为)?\\s*(?:强|关键|重要|短期|中期|近期)?\\s*(?:${LABELS})`, "i");
const STRICT_ACTION = /止损|止盈|目标|看至|挂单|\bstop[\s-]*loss\b|\btake[\s-]*profit\b|\btargets?\b/i;
const SHORT_ENTRY = new RegExp("开空|做空|融券(?:卖出|做空)|建立空头|卖空|沽空|空单|空头(?:头寸|仓位|持仓)"
  + "|\\b(?:go|sell|open|add|enter)\\s+(?:a\\s+)?short\\b|\\bshort(?:ing|\\s+(?:position|sale|selling|entry))\\b", "i");
const SKIP = /ATR\s*(?:14(?!\d|\.\d)|[(（]\s*14\s*[)）])|\d{4}\s*[-/年]\s*\d{1,2}\s*[-/月]\s*\d{1,2}\s*日?|\d{1,2}:\d{2}(?::\d{2})?/gi;
const NUMBER = /(?<![A-Za-z0-9_.])[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:e[+-]?\d+)?(?![0-9])/gi;
const COUNT = /^\s*(?:[%％]|个|日|天|周|月|年|倍|只|家|次|期|分钟|小时|万|亿|手|股|条|项|季|bps?\b)/i;
const YUAN = /^\s*(?:元|块|\bcny\b|\brmb\b)/i;
const SENTENCE = /[^。；;！!？?\n]+[。；;！!？?\n]*|[。；;！!？?\n]+/g;

/** Reduce a plain decimal to one spelling so "5.50450" and "5.5045" are the same fact. */
export function canonicalDecimal(raw: unknown): string | null {
  if (typeof raw !== "string" && typeof raw !== "number") return null;
  const match = /^([+-]?)(\d*)(?:\.(\d*))?$/.exec(String(raw).trim());
  if (!match || (!match[2] && !match[3])) return null;
  const whole = (match[2] || "0").replace(/^0+(?=\d)/, "");
  const fraction = (match[3] ?? "").replace(/0+$/, "");
  const sign = match[1] === "-" && (whole !== "0" || fraction) ? "-" : "";
  return sign + whole + (fraction ? "." + fraction : "");
}

const STRUCTURE = /^structure\.prior_(low|high)\.(\d{4}-\d{2}-\d{2})$/;

export function reportFacts(snapshot: FrozenSnapshot): ValueFact[] {
  const facts: ValueFact[] = [];
  const add = (kind: ValueKind, raw: unknown, label: string, date: string, evidenceId: string, field?: QuoteField) => {
    const value = canonicalDecimal(raw);
    if (value === null || !date) return;
    facts.push({ kind, value, label, date: date.slice(0, 10), evidenceId, ...(field ? { field } : {}) });
  };
  // A structure price is dated by the bar that formed it, never by the collection time.
  const structure = new Map<string, { kind: "low" | "high"; value: string; date: string }>();
  for (const row of snapshot.evidence.observations) {
    const value = row.value as unknown;
    const dated = STRUCTURE.exec(row.metric);
    if (row.metric === "quote.price") add("quote", value, "收盘价", row.asOf, row.evidenceId, "close");
    else if (row.metric === "indicator.atr.value") add("atr", value, "ATR14", row.asOf, row.evidenceId);
    else if (dated) {
      const canonical = canonicalDecimal(value);
      const [, side, day] = dated;
      if (canonical !== null && side && day)
        structure.set(row.evidenceId, { kind: side as "low" | "high", value: canonical, date: day });
    } else if (row.metric === "ohlcv.latest_bar" && value && typeof value === "object") {
      const bar = value as Record<string, unknown>;
      for (const [key, label] of [["open", "开盘价"], ["high", "最高价"], ["low", "最低价"], ["close", "收盘价"]] as const)
        add("quote", bar[key], label, row.asOf, row.evidenceId, key);
    }
  }
  const labelled = new Map<string, string>();
  for (const level of snapshot.levels) {
    const kind = level.kind === "prior_low" ? "low" : "high";
    const value = canonicalDecimal(level.priceYuan);
    // Only bind a level to a reference of the same category, value and trade date.
    const ref = level.evidenceRefs.find(id => {
      const row = structure.get(id);
      return row !== undefined && row.kind === kind && row.value === value && row.date === level.tradeDate;
    });
    if (ref && !labelled.has(ref))
      labelled.set(ref, `前 ${level.windows.join(" / ")} 个交易日${kind === "low" ? "最低价" : "最高价"}`);
  }
  for (const [evidenceId, row] of structure)
    add(row.kind, row.value, labelled.get(evidenceId) ?? (row.kind === "low" ? "前低" : "前高"), row.date, evidenceId);
  return facts;
}

type Label = { kind: ValueKind | "action"; field?: QuoteField };
const FIELDS: Record<string, Label> = {
  action: { kind: "action" }, low: { kind: "low" }, high: { kind: "high" }, atr: { kind: "atr" },
  open: { kind: "quote", field: "open" }, barHigh: { kind: "quote", field: "high" },
  barLow: { kind: "quote", field: "low" }, quote: { kind: "quote", field: "close" },
};

function labelKind(match: RegExpExecArray | null): Label | null {
  if (!match?.groups) return null;
  const name = Object.entries(match.groups).find(([, value]) => value !== undefined)?.[0];
  return name ? FIELDS[name] ?? null : null;
}

function segmentSentence(text: string, facts: ValueFact[], out: ReportSegment[]) {
  const skipped = [...text.matchAll(SKIP)].map(m => [m.index ?? 0, (m.index ?? 0) + m[0].length] as const);
  const strict = STRICT_ACTION.test(text);
  let cursor = 0;
  for (const match of text.matchAll(NUMBER)) {
    const start = match.index ?? 0, end = start + match[0].length;
    if (skipped.some(([a, b]) => start >= a && end <= b)) continue;
    const tail = text.slice(end);
    if (COUNT.test(tail)) continue;
    const yuan = YUAN.test(tail) || /[¥￥]$/.test(text.slice(0, start).trimEnd());
    // Bounded, whitespace-collapsed windows keep the label patterns linear.
    const head = text.slice(Math.max(0, start - 32), start).replace(/\s+/g, " ");
    const near = tail.slice(0, 32).replace(/\s+/g, " ");
    const kinds = [labelKind(BEFORE.exec(head)), labelKind(AFTER.exec(near))]
      .filter((kind): kind is Label => kind !== null);
    if (!kinds.length && !yuan) continue;
    const value = canonicalDecimal(match[0]);
    // A value is shown only when every nearby label names the same category and field;
    // an unlabelled amount or conflicting labels cannot be tied to one cited fact.
    const label: Label | undefined = kinds[0];
    const agreed = label !== undefined && label.kind !== "action" && !(strict && yuan)
      && kinds.every(item => item.kind === label.kind && item.field === label.field);
    const fact = !agreed ? undefined
      : facts.find(item => item.value === value && item.kind === label?.kind && item.field === label?.field);
    if (start > cursor) out.push({ text: text.slice(cursor, start) });
    out.push(fact ? { text: fact.value, fact } : { text: MASKED_VALUE, masked: true });
    cursor = end;
  }
  if (cursor < text.length) out.push({ text: text.slice(cursor) });
}

/** Split prose into plain text, locally rendered facts and masked unverifiable parts. */
export function segmentReportText(text: string, facts: ValueFact[]): ReportSegment[] {
  const out: ReportSegment[] = [];
  for (const [sentence] of text.matchAll(SENTENCE)) {
    if (SHORT_ENTRY.test(sentence)) out.push({ text: MASKED_INSTRUCTION, masked: true });
    else segmentSentence(sentence, facts, out);
  }
  return out;
}
