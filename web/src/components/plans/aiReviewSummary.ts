import type { DeepReadonly } from "vue";
import type { DailyFieldBinding, SourceCoverageIssueView, SourceObligationView } from "../../api/generated";
import { sourceObligationStateLabel } from "./sourceCoveragePresentation";
import type { ReviewRule } from "./reviewRules";

export interface AiReviewSummaryData {
  rules: ReviewRule[];
  notMonitored: { excerpt: string; reason: string }[];
  aiSupplements: { path: string; value: unknown; reason: string }[];
  blockers: { excerpt: string; code: string; reason: string }[];
}

function treatmentOf(raw: string | null): { treatment?: string; reason?: string } | null {
  if (!raw) return null;
  try {
    const parsed: unknown = JSON.parse(raw);
    if (typeof parsed !== "object" || parsed === null || !("treatment" in parsed) ||
        typeof parsed.treatment !== "string") return null;
    return { treatment: parsed.treatment,
      ...("reason" in parsed && typeof parsed.reason === "string" ? { reason: parsed.reason } : {}) };
  } catch {
    return null;
  }
}

export function summarizeAiReview(
  obligations: readonly DeepReadonly<SourceObligationView>[],
  bindings: readonly DailyFieldBinding[],
  issues: readonly DeepReadonly<SourceCoverageIssueView>[] = [],
  rules: ReviewRule[] = [],
): AiReviewSummaryData {
  const result: AiReviewSummaryData = { rules, notMonitored: [], aiSupplements: [], blockers: [] };
  const reasons = new Map<string, string>();
  const blocked = new Map<string, { excerpt: string; codes: Set<string>; reasons: Set<string> }>();
  const spans = new Map<string, string>();
  const paths = new Map<string, string | null>();

  function addBlocker(key: string, excerpt: string, code: string, reason: string) {
    const entry = blocked.get(key);
    if (entry) { entry.codes.add(code); entry.reasons.add(reason); }
    else blocked.set(key, { excerpt, codes: new Set([code]), reasons: new Set([reason]) });
  }

  for (const row of obligations) {
    const key = `span:${row.start}:${row.end}`;
    spans.set(key, row.excerpt);
    // A field cited by several clauses cannot identify a unique source sentence.
    for (const path of [`source.${row.clauseId}`, ...row.paths]) {
      paths.set(path, !paths.has(path) || paths.get(path) === key ? key : null);
    }
    const semantics = treatmentOf(row.semanticsJson);
    const reason = semantics?.reason || row.mappingProposal?.reason;
    if (reason) reasons.set(row.clauseId, reason);
    if (semantics?.treatment === "AI_ACCEPTED_CONTEXT") {
      result.notMonitored.push({ excerpt: row.excerpt, reason: reason ?? "" });
    }
    if (row.serverState === "CONFLICT" || row.serverState === "UNRESOLVED" || row.serverState === "UNSUPPORTED") {
      addBlocker(key, row.excerpt, row.serverState, sourceObligationStateLabel(row.serverState));
    }
  }
  for (const binding of bindings) {
    if (binding.origin !== "AI_PROPOSED") continue;
    const citedReasons = binding.clause_ids.map(id => reasons.get(id)).filter(reason => reason !== undefined);
    result.aiSupplements.push({ path: binding.path, value: binding.value, reason: [...new Set(citedReasons)].join("；") });
  }
  for (const issue of issues) {
    const path = issue.path.replace(/\.(\d+)(?=\.|$)/g, "[$1]");
    const key = issue.start !== null && issue.end !== null ? `span:${issue.start}:${issue.end}`
      : paths.get(path) ?? `issue:${path}:${issue.code}:${issue.message}`;
    const reason = issue.code === "PLAN_PARAMETER_REQUIRED" ? `请补齐参数 ${path}，并核对来源。`
      : issue.code === "PLAN_PARAMETER_INVALID" ? `请修正参数 ${path}，并核对来源。`
      : issue.code === "DAILY_SOURCE_BINDING_REQUIRED" ? `请为 ${path} 提供原文依据或登记人工补充。`
      : issue.message;
    addBlocker(key, spans.get(key) ?? path, issue.code, reason);
  }
  result.blockers = Array.from(blocked.values(), ({ excerpt, codes, reasons }) =>
    ({ excerpt, code: [...codes].join(" · "), reason: [...reasons].join("；") }));
  return result;
}
