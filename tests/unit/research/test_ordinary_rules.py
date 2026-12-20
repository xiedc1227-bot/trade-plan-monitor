"""M3-06 sandbox for ordinary terms, separate from the release and import paths."""

from dataclasses import replace

import pytest
from tests.unit.test_source_tranches import confirm, tranche_plan

from trade_plan_monitor.research.ordinary_rules import (
    ConfirmedLevel,
    OrdinaryInput,
    build_ordinary_rules,
    render_ordinary_rules,
    validate_ordinary_rules,
)


def _level(price):
    return ConfirmedLevel("fixture", f"L{price}", price, f"structure-{price}", f"band-{price}")


def _input(**overrides):
    data = OrdinaryInput(
        decision="BUY",
        directional_allowed=True,
        version_id="version-1",
        max_qty=1800,
        core_qty=600,
        tactical_qty=0,
        severe=_level(1125),
        stop=_level(1200),
        lower=_level(1230),
        upper=_level(1260),
        pressure=_level(1588),
        first_attempts=(),
        risk_exited=False,
        entry_allowed=True,
    )
    return replace(data, **overrides)


def _attempt(**changes):
    return (
        {
            "plan_version_id": "version-1",
            "rule_id": "A1",
            "bucket": "TACTICAL",
            "side": "BUY",
            "state": "SIMULATED",
            "planned_qty": 600,
            "simulated_qty": 600,
            **changes,
        },
    )


def _terms(data):
    return [(row.kind, row.quantity) for row in build_ordinary_rules(data)]


def test_empty_tactical_has_two_separate_lots_both_capped_for_next_session_only():
    data = _input()
    rules = build_ordinary_rules(data)
    assert _terms(data) == [("SEVERE_EXIT", 600), ("A1", 600), ("A2", 600)]
    assert [r.opening_max.price_fen for r in rules[1:]] == [1260, 1260]
    assert [r.requires_first_fill for r in rules[1:]] == [False, True]
    text = render_ordinary_rules(data, rules)
    assert text.count("执行日开盘价高于12.60元则不买") == 2
    assert text.count("首笔整单模拟成交后生效") == 1
    assert text.count("仅执行日有效，不顺延。") == len(rules)
    assert text.count("正式收盘确认") == len(rules)
    assert text.count("下一交易日买入600股机动仓") == 2
    assert "风险退出后本版计划不再买入" in text


def test_actual_engine_requires_one_full_first_entry_on_its_version():
    # Reuse the native two-tranche signal fixture. Generation remains separate from import.
    data = _input(max_qty=800)
    plan = tranche_plan()
    payload = plan.model_dump(mode="json")
    first, second = payload["ordinary_rules"]
    first["rule_id"] = "A1"
    second["independent_signal"]["prior_rule_id"] = "A1"
    plan = type(plan).model_validate(payload)
    first = confirm(plan, 0)
    assert first["planned_qty"] == build_ordinary_rules(data)[1].quantity
    assert confirm(plan, 1, day=2, previous=(first,)) is None
    ready = replace(data, tactical_qty=100, first_attempts=(first,))
    assert not any(rule.kind == "A2" for rule in build_ordinary_rules(ready))
    filled = ({**first, "state": "SIMULATED", "simulated_qty": 100},)
    second = confirm(plan, 1, day=2, previous=filled)
    now = replace(ready, first_attempts=filled)
    assert _terms(now)[2] == ("A2", second["planned_qty"])


def test_half_full_tactical_honours_both_rule_limits_and_core_protection():
    data = _input(tactical_qty=600, first_attempts=_attempt())
    assert _terms(data) == [
        ("SEVERE_EXIT", 1200),
        ("ORDINARY_EXIT", 600),
        ("A2", 600),
        ("REDUCE", 600),
    ]
    text = render_ordinary_rules(data, build_ordinary_rules(data))
    assert text.index("严重风险") < text.index("普通风险") < text.index("减仓")
    assert "卖出全部机动仓，保留核心仓" in text and "卖出600股机动仓" in text
    assert "收盘价＜11.25元" in text and "收盘价＜12.00元" in text
    assert "风险优先于买卖" in text


@pytest.mark.parametrize(
    "history",
    [
        None,
        (),
        _attempt(state="READY"),
        _attempt(simulated_qty=100),
        _attempt(side="SELL"),
        _attempt(bucket="CORE"),
        _attempt(rule_id="other"),
        _attempt(plan_version_id="previous"),
        _attempt(planned_qty=700),
        _attempt() * 2,
    ],
)
def test_do_not_deduce_a_first_fill_from_holding_quantity(history):
    data = _input(tactical_qty=600, first_attempts=history)
    assert _terms(data) == [("SEVERE_EXIT", 1200), ("ORDINARY_EXIT", 600), ("REDUCE", 600)]


@pytest.mark.parametrize(
    "changes",
    [
        {"risk_exited": True},
        {"risk_exited": None},
        {"entry_allowed": False},
        {"decision": "HOLD"},
        {"decision": "SELL"},
    ],
)
def test_no_buys_on_risk_exit_breakout_or_non_buy_view(changes):
    assert _terms(_input(**changes)) == [("SEVERE_EXIT", 600)]
    half = _input(**changes, first_attempts=_attempt(), tactical_qty=600)
    assert [kind for kind, _ in _terms(half)] == ["SEVERE_EXIT", "ORDINARY_EXIT", "REDUCE"]


def test_known_zero_and_downgraded_view_have_no_exit_actions():
    assert _terms(_input(core_qty=0)) == [("A1", 900), ("A2", 900)]
    blocked = _input(directional_allowed=False, tactical_qty=600)
    assert not build_ordinary_rules(blocked)
    assert render_ordinary_rules(blocked, ()) == "暂不提供可导入正文。"


def test_full_tactical_uses_only_reductions_and_protection():
    assert _terms(_input(tactical_qty=1200, first_attempts=_attempt())) == [
        ("SEVERE_EXIT", 1800),
        ("ORDINARY_EXIT", 1200),
        ("REDUCE", 1200),
    ]
    assert _terms(_input(max_qty=700)) == [("SEVERE_EXIT", 600), ("A1", 100)]
    assert _terms(_input(max_qty=900)) == [("SEVERE_EXIT", 600), ("A1", 100), ("A2", 200)]


@pytest.mark.parametrize(
    "changes",
    [
        {"lower": _level(1190)},
        {"upper": _level(1600)},
        {"stop": _level(1110)},
        {"lower": _level(1270)},
        {"upper": replace(_level(1260), snapshot_id="other")},
        {"max_qty": 650},
        {"tactical_qty": 1300},
        {"core_qty": -100},
    ],
)
def test_inconsistent_confirmations_cannot_generate_rules(changes):
    with pytest.raises(ValueError):
        _input(**changes)


def test_missing_evidence_or_reusing_structure_as_support_rejected():
    with pytest.raises(ValueError):
        replace(_level(1125), supporting_ref="structure-1125")
    with pytest.raises(ValueError):
        replace(_level(1125), supporting_ref="")


def test_render_rejects_changes_to_priority_quantities_open_cap_or_dependency():
    data = _input(tactical_qty=600, first_attempts=_attempt())
    severe, stop, second, reduce = build_ordinary_rules(data)
    for changed in [
        (severe, stop, second, reduce, reduce),
        (severe, stop, severe, second, reduce),
        (severe, stop, replace(second, opening_max=None), reduce),
        (severe, stop, replace(second, opening_max=data.pressure), reduce),
        (severe, stop, replace(second, requires_first_fill=False), reduce),
        (severe, stop, replace(second, quantity=700), reduce),
        (severe, replace(stop, quantity=1200), second, reduce),
        (severe, stop, second, replace(reduce, quantity=1200)),
        (stop, severe, second, reduce),
        (severe, second, reduce),
    ]:
        with pytest.raises(ValueError):
            validate_ordinary_rules(data, changed)
        with pytest.raises(ValueError):
            render_ordinary_rules(data, changed)
