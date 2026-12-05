import type { DeepReadonly } from "vue";
import type { DailyFieldBinding, SourceCoverageIssueView, SourceObligationView } from "../../api/generated";

export interface AiReviewSummaryData {
  notMonitored: { excerpt: string; reason: string }[];
  aiSupplements: { path: string; value: unknown; reason: string }[];
  blockers: { excerpt: string; code: string }[];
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
): AiReviewSummaryData {
  const result: AiReviewSummaryData = { notMonitored: [], aiSupplements: [], blockers: [] };
  const reasons = new Map<string, string>();
  const blocked = new Map<string, { excerpt: string; codes: Set<string> }>();
  const blockedPaths = new Map<string, string>();

  function addBlocker(key: string, excerpt: string, code: string) {
    const entry = blocked.get(key);
    if (entry) entry.codes.add(code);
    else blocked.set(key, { excerpt, codes: new Set([code]) });
  }

  for (const row of obligations) {
    const semantics = treatmentOf(row.semanticsJson);
    const reason = semantics?.reason || row.mappingProposal?.reason;
    if (reason) reasons.set(row.clauseId, reason);
    if (semantics?.treatment === "AI_ACCEPTED_CONTEXT") {
      result.notMonitored.push({ excerpt: row.excerpt, reason: reason ?? "" });
    }
    if (row.serverState === "CONFLICT" || row.serverState === "UNRESOLVED" || row.serverState === "UNSUPPORTED") {
      const key = `span:${row.start}:${row.end}`;
      addBlocker(key, row.excerpt, row.serverState);
      for (const path of [`source.${row.clauseId}`, ...row.paths]) blockedPaths.set(path, key);
    }
  }
  for (const binding of bindings) {
    if (binding.origin !== "AI_PROPOSED") continue;
    const citedReasons = binding.clause_ids.map(id => reasons.get(id)).filter(reason => reason !== undefined);
    result.aiSupplements.push({ path: binding.path, value: binding.value, reason: [...new Set(citedReasons)].join("；") });
  }
  for (const issue of issues) {
    const key = issue.start !== null && issue.end !== null ? `span:${issue.start}:${issue.end}`
      : blockedPaths.get(issue.path) ?? `issue:${issue.path}:${issue.code}:${issue.message}`;
    addBlocker(key, issue.message, issue.code);
  }
  result.blockers = Array.from(blocked.values(), ({ excerpt, codes }) => ({ excerpt, code: [...codes].join(" · ") }));
  return result;
}
