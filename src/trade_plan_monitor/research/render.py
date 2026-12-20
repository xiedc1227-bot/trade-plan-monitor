"""Deterministic A/B rendering with separate official-close and standard v14 proofs."""

import re

from trade_plan_monitor.ai.source_close_plan import close_plan_proof, declared_position
from trade_plan_monitor.ai.source_ordinary_plan import matches_ordinary_plan, ordinary_source
from trade_plan_monitor.market_index.identity import Board, resolve_board_reference

from .candidates import TEMPLATE_TEXT
from .ordinary_rules import ORDINARY_PURPOSES, ordinary_draft
from .validation import consistent_note, plan_projection, validate_choices

# The same versioned resource is hashed into the confirmation and renders both sections.
_FORMATS = {
    name: text.strip()
    for name, text in re.findall(r"(?ms)^\[([a-z_]+)\]\n(.*?)(?=^\[|\Z)", TEMPLATE_TEXT)
}
_EMPTY = "暂不提供可导入正文。"
_BOARD = {
    Board.SSE_MAIN: "沪市主板",
    Board.SZSE_MAIN: "深市主板",
    Board.CHINEXT: "创业板",
    Board.STAR_MARKET: "科创板",
}


def _yuan(fen: int) -> str:
    if type(fen) is not int or fen < 0:
        raise ValueError("invalid fen")
    return f"{fen // 100}.{fen % 100:02d}元"


def _rule_text(rule: dict) -> str:
    if rule["purpose"] == "SEVERE_EXIT":
        template = "severe_exit"
    else:
        template = "volume_reminder" if rule["volumeMultiple"] else "lower_reminder"
    return _FORMATS[template].format(number=rule["number"], price=_yuan(rule["priceFen"]))


def _verify(source: str, report: dict, position: dict, rules: list[dict]) -> list[str]:
    """Read A back independently and compare it to the selected local values."""
    proof = close_plan_proof(source)
    if proof is None:
        # A failed proof has no structured error. Isolate any malformed line
        # without ever treating an isolated pass as approval for the whole plan.
        lines = source.splitlines()
        header = "\n".join(lines[:5])
        if not declared_position(header):
            return ["证券信息、生效日或持仓未通过本机格式校验。"]
        rejected = [
            f"规则{i}的条件或动作不符合正式收盘格式。"
            for i, line in enumerate(lines[5:], 1)
            if not close_plan_proof(header + "\n" + line)
        ]
        return rejected or ["正式收盘规则组合未通过本机格式校验。"]
    fields = proof.values
    allocation = proof.position
    if (
        fields["symbol"] != report["symbol"]
        or fields["activation.trading_day"] != report["tradeDate"]
        or allocation.max_qty != position["maxQty"]
        or allocation.current_qty != position["currentQty"]
        or allocation.core_qty != position["coreQty"]
        or allocation.tactical_qty != position["tacticalQty"]
    ):
        return ["标的、生效日或持仓与已确认输入不一致。"]
    issues = []
    reminders = 0
    for rule in rules:
        severe = rule["purpose"] == "SEVERE_EXIT"
        root = "risk_branches[0]" if severe else f"alert_rules[{reminders}]"
        if not severe:
            reminders += 1
        key = root + ".condition"
        volume = rule["volumeMultiple"]
        price = key + ".conditions[0]" if volume else key
        expected = {
            root + ".rule_id": f"rule-{rule['number']}-{'severe-risk' if severe else 'alert'}",
            root + ".kind": "SEVERE_TECHNICAL" if severe else "RISK_ALERT",
            key + ".type": "ALL" if volume else "DAILY_PRICE_COMPARE",
            price + ".reference.value": str(rule["priceFen"]),
            price + ".comparator": rule["direction"],
        }
        if volume:
            second = key + ".conditions[1]"
            expected.update(
                {
                    second + ".type": "DAILY_VOLUME_RATIO",
                    second + ".window": 5,
                    second + ".baseline": "MEAN",
                    second + ".comparator": "GTE",
                    second + ".ratio": volume,
                }
            )
        if any(fields.get(k) != v for k, v in expected.items()):
            issues.append(f"规则{rule['number']}的编号、价格、方向、放量条件或动作不匹配。")
    if sum(k.endswith(".rule_id") for k in fields) != len(rules):
        issues.append("规则数量与已选择的候选不一致。")
    return issues


def _section_a(report: dict, position: dict, rules: list[dict]) -> tuple[str, list[str]]:
    if not rules:
        return _EMPTY, ["未选择具备完整依据的规则。"]
    snapshot = report["snapshot"]
    identity = snapshot["identity"]
    symbol, day = report["symbol"], report["tradeDate"]
    name, board = identity.get("name"), identity.get("board")
    if (
        not name
        or not re.fullmatch(r"[A-Za-z0-9*一-龥]{1,16}", name)
        or identity.get("symbol") != symbol
        or snapshot["tradeDate"] != day
        or _BOARD[resolve_board_reference(symbol).board] != board
    ):
        return _EMPTY, ["正式收盘日期、证券名称或板块缺失或不匹配。"]
    if any(item["purpose"] in ORDINARY_PURPOSES for item in rules):
        try:
            draft = ordinary_draft(report, position, rules)
            source = ordinary_source(draft)
            if matches_ordinary_plan(draft, source):
                return source, []
        except ValueError:
            pass
        return _EMPTY, ["普通交易的仓位、价格或依赖关系未通过标准 v14 校验。"]
    source = _FORMATS["section_a"].format(
        name=name,
        symbol=symbol,
        board=board,
        day=day,
        rules="\n".join(_rule_text(rule) for rule in rules),
        **{key: position[key] for key in ("maxQty", "currentQty", "coreQty", "tacticalQty")},
    )
    issues = _verify(source, report, position, rules)
    return (_EMPTY if issues else source), issues


def _section_b(
    position: dict, note: str, rules: list[dict], deferred: int, issues: list[str]
) -> str:
    cost = position.get("costFen")
    details = []
    for rule in rules:
        if rule["purpose"] == "SEVERE_EXIT":
            action = "严重风险退出"
        elif rule["purpose"] == "ORDINARY_EXIT":
            action = "连续两个正式收盘跌破风险线后退出机动仓并保留核心仓"
        elif rule["purpose"] == "REDUCE":
            action = f"收盘达到{_yuan(rule['priceFen'])}后减仓{rule['quantity']}股"
        elif rule["purpose"] in ("A1", "A2"):
            action = (
                f"{rule['purpose']} 低吸{rule['quantity']}股，收盘价为{_yuan(rule['priceFen'])}，"
                f"开盘价不得高于{_yuan(rule['openingMaxFen'])}"
            )
            if rule["requiresFirstFill"]:
                action += (
                    "，首笔已整单模拟成交" if rule["priorFillConfirmed"] else "，须首笔整单模拟成交"
                )
        else:
            action = "放量突破提醒" if rule["volumeMultiple"] else "下方提醒"
        details.append(f"规则{rule['number']}为{action}")
    summary = "，".join(details) + "。" if details else ""
    if any(item["purpose"] in ORDINARY_PURPOSES for item in rules):
        # Close-only notes cannot describe a plan that also grants trade authority.
        if note != "仅供人工核对":
            note = ""
        summary += "正式收盘确认，仅下一交易日有效。严重风险优先于普通风险，退出后本版禁买。"
    else:
        # A scoped note must agree with the actual selection shown in A.
        note = consistent_note(note, rules)
    if issues:
        summary = "".join(issues)
    pending = f"{deferred} 条未采用的候选" if deferred else "无"
    return _FORMATS["section_b"].format(
        note=note.rstrip("。") + "。" if note else "",
        summary=summary,
        pending=pending,
        cost=_yuan(cost) if cost is not None else "无",
    )


def render_proposal(report: dict, position: dict, candidates: list[dict], choices: dict) -> dict:
    """Resolve references again on transfer. Preserve local order and never copy prose to A."""
    plan_projection(report, position, candidates)
    choice = validate_choices(choices, candidates)
    selected = {item["candidateId"] for item in choice["choices"]}
    items = [item for item in candidates if item["candidateId"] in selected]
    rules = [{**item, "number": i} for i, item in enumerate(items, 1)]
    section_a, issues = _section_a(report, position, rules)
    section_b = _section_b(
        position, choice["researchNote"], rules, len(candidates) - len(rules), issues
    )
    return {
        "sectionA": section_a,
        "sectionB": section_b,
        "importable": not issues,
        "rules": rules,
        "issues": issues,
    }
