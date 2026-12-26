import type { SupplementIn } from "../../api/generated";

export const supplementVersion = "research-supplement-v1";
export const supplementMaxChars = 256 * 1024;
const fields = new Set(["schemaVersion", "symbol", "company", "financials", "news"]);

export type SupplementCheck =
  | { ok: true; supplement: SupplementIn; summary: string; notes: string[] }
  | { ok: false; reason: string };

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function fail(reason: string): SupplementCheck {
  return { ok: false, reason };
}

/**
 * Check a pasted research supplement against the open symbol before any request.
 * The parsed object is passed on unchanged: an absent `news` key and an empty
 * list carry different meanings on the server.
 */
export function checkSupplement(text: string, symbol: string): SupplementCheck {
  if (!text.trim()) return fail("请粘贴或选择 JSON 资料。");
  if (text.length > supplementMaxChars) return fail("资料超过 256 KB，请精简后再导入。");
  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch {
    return fail("不是有效的 JSON，请检查括号、引号和逗号。");
  }
  if (!record(data)) return fail("资料须为 JSON 对象。");
  if (data.schemaVersion !== supplementVersion) {
    return fail("资料版本应为 " + supplementVersion + "，当前为 "
      + (typeof data.schemaVersion === "string" && data.schemaVersion ? data.schemaVersion : "空") + "。");
  }
  if (typeof data.symbol !== "string" || data.symbol !== symbol) {
    return fail("资料标的 " + (typeof data.symbol === "string" && data.symbol ? data.symbol : "空")
      + " 与当前标的 " + symbol + " 不一致。");
  }
  const extra = Object.keys(data).filter(name => !fields.has(name));
  if (extra.length) return fail("包含不支持的字段：" + extra.join("、") + "。");
  const exchange = symbol.endsWith(".SH") ? "SSE" : "SZSE";
  const company = data.company;
  if (company !== undefined && company !== null) {
    if (!record(company)) return fail("company 须为对象。");
    if (company.exchange !== undefined && company.exchange !== null && company.exchange !== exchange) {
      return fail("公司交易所与标的 " + symbol + " 不一致。");
    }
  }
  for (const name of ["financials", "news"] as const) {
    const rows = data[name];
    if (rows === undefined) continue;
    if (!Array.isArray(rows) || !rows.every(record)) return fail(name + " 须为对象列表。");
    if (rows.length > 100) return fail(name + " 最多 100 条。");
  }
  const notes: string[] = [];
  const financials = (data.financials ?? []) as Record<string, unknown>[];
  const news = data.news as Record<string, unknown>[] | undefined;
  news?.forEach((row, i) => {
    const label = "news[" + i + "]";
    if (row.symbol !== symbol) notes.push(label + " 标的不符，将不予采用。");
    else if (!row.publishedAt && !row.publishedOn) notes.push(label + " 缺少发布时间，将不予采用。");
  });
  financials.forEach((row, i) => {
    if (row.value === undefined || row.value === null) notes.push("financials[" + i + "] 缺少数值，将不予采用。");
  });
  const summary = [
    "公司资料 " + (record(company) ? 1 : 0) + " 项",
    "财务 " + financials.length + " 条",
    news === undefined ? "未含公告（不改变公告状态）" : "公告 " + news.length + " 条",
  ].join(" · ");
  return { ok: true, supplement: data as SupplementIn, summary, notes };
}

export function readTextFile(file: Blob): Promise<string> {
  if (typeof file.text === "function") return file.text();
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result ?? ""));
    reader.onerror = () => reject(reader.error);
    reader.readAsText(file);
  });
}
