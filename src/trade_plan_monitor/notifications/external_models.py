"""Immutable snapshots shared by external notification storage, workers and the API."""

import re
from dataclasses import dataclass, field
from datetime import datetime

CHANNELS = frozenset({"WEBHOOK", "FEISHU", "DINGTALK", "WECOM", "EMAIL", "TELEGRAM", "DISCORD"})
CATEGORIES = frozenset({"TRADE", "RISK", "REMINDER"})
SYMBOL = re.compile(r"[0-9]{6}\.(?:SH|SZ|BJ)")
_ALIAS = re.compile(r"[A-Za-z0-9_-]{1,128}")


@dataclass(frozen=True, slots=True)
class Target:
    target_id: str
    channel: str
    alias: str
    enabled: bool
    categories: tuple[str, ...]
    symbols: tuple[str, ...]
    revision: int
    destination_id: str
    destination_revision: int
    credential_ref: str = field(repr=False)
    cursor: int
    active: bool

    def __post_init__(self) -> None:
        if (
            self.channel not in CHANNELS
            or not _ALIAS.fullmatch(self.alias)
            or not _ALIAS.fullmatch(self.destination_id)
            or not re.fullmatch(r"notifications/[A-Za-z0-9_-]{1,128}", self.credential_ref)
            or self.destination_revision < 1
            or not self.categories
            or not set(self.categories) <= CATEGORIES
            or any(not SYMBOL.fullmatch(symbol) for symbol in self.symbols)
        ):
            raise ValueError("invalid target configuration")


@dataclass(frozen=True, slots=True)
class Delivery:
    delivery_id: str
    event_id: str
    target_id: str
    target_revision: int
    destination_id: str
    destination_revision: int
    status: str
    reason: str
    revision: int
    attempts: int
    next_attempt_at: datetime | None
    lease_id: str | None
    lease_until: datetime | None
    started_at: datetime | None
    channel: str
    alias: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class Attempt:
    number: int
    status: str
    reason: str
    started_at: datetime
    finished_at: datetime | None
    destination_id: str
    destination_revision: int
