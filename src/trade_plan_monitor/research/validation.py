"""Validate the closed first-release rule set and model references to that set."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.alias_generators import to_camel

from .ordinary_rules import ORDINARY_PURPOSES, entry_quantities
from .report import instructs_trade

PROPOSAL_SCHEMA_VERSION = "proposal-choices-v1"
# Free-form notes could reintroduce an excluded price, order or date in words.
RESEARCH_NOTES = (
    "",
    "仅供人工核对",
    "仅演示严重风险与观察提醒",
    "仅保留观察提醒",
    "依据不足，暂不选择",
)
# Scoped notes describe the selection, so each one is only true for one action mix.
# The unscoped notes ("" and manual review) remain valid for every selection.
_EMPTY, _REMINDERS, _EXITS, _MIXED = "EMPTY", "REMINDERS", "EXITS", "MIXED"
_NOTE_SCOPE = {
    "仅演示严重风险与观察提醒": _MIXED,
    "仅保留观察提醒": _REMINDERS,
    "依据不足，暂不选择": _EMPTY,
}
_SCOPE_NOTE = {
    _EMPTY: "依据不足，暂不选择",
    _REMINDERS: "仅保留观察提醒",
    _EXITS: "仅供人工核对",
    _MIXED: "仅演示严重风险与观察提醒",
}
_Id = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_.:-]{1,128}$")]
_Shares = Annotated[int, Field(ge=0, le=999_999_999, multiple_of=100)]


class _Wire(BaseModel):
    model_config = ConfigDict(
        strict=True, alias_generator=to_camel, extra="forbid", hide_input_in_errors=True
    )


class _Reference(_Wire):
    candidate_id: _Id
    level_id: _Id
    evidence_refs: list[_Id] = Field(min_length=2, max_length=10)

    @field_validator("evidence_refs")
    @classmethod
    def unique_refs(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("duplicate evidence")
        return value


class _Choices(_Wire):
    schema_version: Literal["proposal-choices-v1"]
    choices: list[_Reference] = Field(max_length=11)
    deferred: list[_Id] = Field(max_length=11)
    research_note: str

    @field_validator("research_note")
    @classmethod
    def qualitative_only(cls, value: str) -> str:
        if value not in RESEARCH_NOTES:
            raise ValueError("unsupported model note")
        return value


class _Candidate(_Reference):
    # Raw level precision, basis metadata and rationale remain local.
    model_config = ConfigDict(extra="ignore")

    price_fen: int = Field(gt=0, le=99_999_999_999)
    purpose: Literal["SEVERE_EXIT", "REMINDER", "ORDINARY_EXIT", "A1", "A2", "REDUCE"]
    direction: Literal["LT", "GT", "GTE"]
    volume_multiple: Literal["1.5"] | None
    quantity: _Shares
    opening_max_fen: int | None = Field(default=None, gt=0)
    requires_first_fill: bool | None = None
    prior_fill_confirmed: bool | None = None

    @model_validator(mode="after")
    def reviewed_action(self):
        if (self.direction == "GT") != (self.volume_multiple == "1.5"):
            raise ValueError("invalid volume condition")
        if (self.quantity == 0) != (self.purpose == "REMINDER"):
            raise ValueError("an actionable rule requires a positive quantity")
        if (self.direction == "GTE") != (self.purpose in ("A1", "A2", "REDUCE")):
            raise ValueError("invalid trade comparator")
        if self.direction == "GT" and self.purpose != "REMINDER":
            raise ValueError("volume breakout can only be a reminder")
        if self.purpose in ("A1", "A2"):
            if (
                self.opening_max_fen != self.price_fen
                or self.requires_first_fill is not (self.purpose == "A2")
                or self.prior_fill_confirmed is None
                or (self.purpose == "A1" and self.prior_fill_confirmed)
            ):
                raise ValueError("inconsistent pullback terms")
        elif self.model_fields_set & {
            "opening_max_fen",
            "requires_first_fill",
            "prior_fill_confirmed",
        }:
            raise ValueError("only buys may specify opening terms")
        return self


class _ReportExcerpt(_Wire):
    model_config = ConfigDict(extra="ignore")
    symbol: str = Field(pattern=r"^[0-9]{6}\.(SH|SZ)$")
    trade_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    decision: Literal["BUY", "SELL", "HOLD"]
    confidence: float = Field(ge=0, le=100)
    directional_allowed: bool


class _Position(_Wire):
    model_config = ConfigDict(extra="ignore")
    current_qty: _Shares
    core_qty: _Shares
    tactical_qty: _Shares
    max_qty: _Shares

    @model_validator(mode="after")
    def balanced(self):
        if (
            self.core_qty + self.tactical_qty != self.current_qty
            or not self.max_qty
            or self.current_qty > self.max_qty
        ):
            raise ValueError("invalid position")
        return self


def _allowed(candidates: list[dict]) -> dict[str, _Candidate]:
    items = [_Candidate.model_validate(c) for c in candidates]
    by_id = {item.candidate_id: item for item in items}
    kinds = [item.purpose for item in items]
    if ORDINARY_PURPOSES.intersection(kinds):
        order = ["SEVERE_EXIT", "ORDINARY_EXIT", "A1", "A2", "REDUCE"]
        if (
            len(items) != len(by_id)
            or kinds != [k for k in order if k in kinds]
            or len(set(kinds) & {"A1", "A2", "REDUCE"}) > 2
        ):
            raise ValueError("invalid ordinary rule order")
        a1 = next((i for i in items if i.purpose == "A1"), None)
        unique = []
        for item in items:
            if item.purpose == "A2":
                if item.prior_fill_confirmed != (a1 is None):
                    raise ValueError("second entry needs its exact predecessor")
                if a1:
                    if (item.level_id, item.price_fen, item.evidence_refs) != (
                        a1.level_id,
                        a1.price_fen,
                        a1.evidence_refs,
                    ):
                        raise ValueError("two entries must use the same approved level")
                    continue
            unique.append(item)
        prices = [item.price_fen for item in unique]
        if prices != sorted(set(prices)) or len({i.level_id for i in unique}) != len(unique):
            raise ValueError("overlapping risk, entry or reduction levels")
        return by_id
    risks = sum(item.purpose == "SEVERE_EXIT" for item in items)
    if (
        len(items) != len(by_id)
        or len({item.level_id for item in items}) != len(items)
        or len({item.price_fen for item in items}) != len(items)
        or risks > 1
        or len(items) - risks > 10
    ):
        raise ValueError("ambiguous or unsupported candidate set")
    return by_id


def plan_projection(report: dict, position: dict, candidates: list[dict]) -> dict:
    """Whitelist structured fields. Even report prose can quote an excluded level."""
    excerpt = _ReportExcerpt.model_validate(report)
    holdings = _Position.model_validate(position)
    allowed = _allowed(candidates)
    # A stored report whose prose states a stop, target, order or short entry never
    # authorizes an actionable rule; only the structured candidates below can.
    directional = excerpt.directional_allowed and not instructs_trade(report)
    for item in allowed.values():
        if item.purpose != "REMINDER" and (
            not directional
            or report.get("rawDecision", excerpt.decision) != excerpt.decision
            or (item.purpose == "SEVERE_EXIT" and item.quantity != holdings.current_qty)
        ):
            raise ValueError("exit conflicts with report or inventory")
        if item.purpose in ORDINARY_PURPOSES:
            if not position.get("ordinary"):
                raise ValueError("ordinary rules disabled")
            if item.purpose in ("A1", "A2"):
                if (
                    excerpt.decision != "BUY"
                    or entry_quantities(position).get(item.purpose) != item.quantity
                    or item.prior_fill_confirmed
                    != (position["ordinary"]["firstFill"] == "COMPLETE")
                ):
                    raise ValueError("buy conflicts with report or inventory")
            elif item.quantity != holdings.tactical_qty:
                raise ValueError("reduction must preserve core holdings")
    return {
        "report": excerpt.model_dump(by_alias=True),
        "position": holdings.model_dump(by_alias=True),
        "candidates": [
            item.model_dump(by_alias=True, exclude_unset=True) for item in allowed.values()
        ],
    }


def _selection_scope(purposes: set[str]) -> str:
    reminders = "REMINDER" in purposes
    exits = bool(purposes - {"REMINDER"})
    if reminders and exits:
        return _MIXED
    if exits:
        return _EXITS
    return _REMINDERS if reminders else _EMPTY


def consistent_note(note: str, rules: list[dict]) -> str:
    """Keep a whitelisted note only when it matches the actual selected actions.

    A conflicting scoped note is replaced locally by the note for the real
    selection, so section B never calls a severe exit a reminder-only plan.
    """
    if note not in RESEARCH_NOTES:
        raise ValueError("unsupported model note")
    scope = _selection_scope({rule["purpose"] for rule in rules})
    expected = _NOTE_SCOPE.get(note)
    if expected is None or expected == scope:
        return note
    return _SCOPE_NOTE[scope]


def validate_choices(value: object, candidates: list[dict]) -> dict:
    """Require exact evidence and reject the whole answer on any unconfirmed reference."""
    result = _Choices.model_validate(value)
    allowed = _allowed(candidates)
    seen = set()
    for choice in result.choices:
        item = allowed.get(choice.candidate_id)
        if (
            item is None
            or item.candidate_id in seen
            or item.level_id != choice.level_id
            or item.evidence_refs != choice.evidence_refs
        ):
            raise ValueError("invalid rule selection")
        seen.add(item.candidate_id)
    _allowed([item for item in candidates if item["candidateId"] in seen])
    for candidate_id in result.deferred:
        if candidate_id in seen or candidate_id not in allowed:
            raise ValueError("invalid deferred selection")
        seen.add(candidate_id)
    return result.model_dump(by_alias=True)
