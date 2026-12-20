"""Validate the closed first-release rule set and model references to that set."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.alias_generators import to_camel

PROPOSAL_SCHEMA_VERSION = "proposal-choices-v1"
# Free-form notes could reintroduce an excluded price, order or date in words.
RESEARCH_NOTES = (
    "",
    "仅供人工核对",
    "仅演示严重风险与观察提醒",
    "仅保留观察提醒",
    "依据不足，暂不选择",
)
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
    purpose: Literal["SEVERE_EXIT", "REMINDER"]
    direction: Literal["LT", "GT"]
    volume_multiple: Literal["1.5"] | None
    quantity: _Shares

    @model_validator(mode="after")
    def close_only(self):
        if (self.direction == "GT") != (self.volume_multiple == "1.5"):
            raise ValueError("invalid volume condition")
        if self.purpose == "SEVERE_EXIT":
            if self.direction != "LT" or not self.quantity:
                raise ValueError("invalid severe exit")
        elif self.quantity:
            raise ValueError("reminders cannot trade")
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
    for item in allowed.values():
        if item.purpose == "SEVERE_EXIT" and (
            not excerpt.directional_allowed
            or report.get("rawDecision", excerpt.decision) != excerpt.decision
            or item.quantity != holdings.current_qty
        ):
            raise ValueError("exit conflicts with report or inventory")
    return {
        "report": excerpt.model_dump(by_alias=True),
        "position": holdings.model_dump(by_alias=True),
        "candidates": [item.model_dump(by_alias=True) for item in allowed.values()],
    }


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
    for candidate_id in result.deferred:
        if candidate_id in seen or candidate_id not in allowed:
            raise ValueError("invalid deferred selection")
        seen.add(candidate_id)
    return result.model_dump(by_alias=True)
