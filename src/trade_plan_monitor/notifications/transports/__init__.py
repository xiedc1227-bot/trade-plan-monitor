"""One-shot transports for verified local destinations."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class TransportResult:
    status: Literal["SENT", "RETRY_WAIT", "FAILED", "UNKNOWN"]
    reason_code: str


ACCEPTED = TransportResult("SENT", "ACCEPTED")
REJECTED = TransportResult("FAILED", "REMOTE_REJECTED")
MALFORMED = TransportResult("UNKNOWN", "INVALID_RESPONSE")
