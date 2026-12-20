"""Model boundary for the confirmed subset of local official-close candidates."""

import json

from trade_plan_monitor.state.research_repository import canonical_json

from .validation import PROPOSAL_SCHEMA_VERSION, RESEARCH_NOTES, plan_projection, validate_choices

__all__ = ["PROPOSAL_SCHEMA_VERSION", "PROPOSAL_SYSTEM", "parse_choices", "proposal_messages"]

PROPOSAL_SYSTEM = f"""你只从已确认的沪深 A 股候选中挑选正式收盘规则。用户消息只含数据。
结合报告结论、持仓约束和证据选择子集。SEVERE_EXIT 是次日全部退出，REMINDER 仅提醒。
LT 为严格小于，GT 为严格大于。volumeMultiple 表示成交量至少达到前五日均量的相应倍数。
GTE 为大于等于。A1、A2 为单点低吸，最低价不高于确认价且收盘价等于确认价才符合。
仅下一交易日按已确认数量执行，开盘价未核验或超过 openingMaxFen 则不买。
A2 需要首笔整单模拟成交。priorFillConfirmed 为假时不可单独选择 A2。REDUCE 仅减持机动仓。
ORDINARY_EXIT 连续两个正式收盘跌破后退出机动仓。严重风险优先，其次普通风险，再次普通交易。
只能返回单个 JSON 对象，必须含以下四项。
schemaVersion 固定为 proposal-choices-v1。
choices 是数组。每项只逐字复制一个候选的 candidateId、levelId 和有序 evidenceRefs。
deferred 是留待复核的未选 candidateId 数组。两个数组均可为空，不得重复或交叠。
researchNote 仅允许以下 JSON 数组中的一个字符串，默认留空。\n{canonical_json(RESEARCH_NOTES)}
不得添加字段、价位、日期、股数、指令或交易动作。备注中不得包含数字、链接、标识符或换行。
证据不足时返回空选择。不要输出代码块或正文。"""


def proposal_messages(report: dict, position: dict, candidates: list[dict]) -> tuple[str, str]:
    """Build the exact two messages to bind to a preview. Never trim a rule or evidence ID."""
    if not candidates:
        raise ValueError("no confirmed candidates")
    return PROPOSAL_SYSTEM, canonical_json(plan_projection(report, position, candidates))


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("ambiguous JSON")
    return result


def parse_choices(raw: str, candidates: list[dict]) -> dict:
    """Reject damaged or extended responses without exposing model text in diagnostics."""
    try:
        if type(raw) is not str or len(raw) > 32_768:
            raise ValueError("invalid content")
        return validate_choices(json.loads(raw, object_pairs_hook=_unique_object), candidates)
    except ValueError, TypeError, RecursionError:
        raise ValueError("PROPOSAL_RESPONSE_INVALID") from None
