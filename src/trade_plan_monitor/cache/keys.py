"""Immutable identities for verified local reads and calculations."""

from dataclasses import dataclass, fields
from enum import StrEnum


class Namespace(StrEnum):
    SERIES = "series"
    INDICATORS = "indicators"
    DOCUMENT = "document"
    COMPANY = "company"
    FINANCIAL = "financial"
    NEWS = "news"


@dataclass(frozen=True, slots=True)
class CacheKey:
    """Use opaque IDs or hashes, never credentials, account data or prompt text.

    The domain supplies all applicable inputs. A missing trusted revision explicitly
    bypasses both memory and request sharing. Pinned data can use its hash as revision.
    """

    namespace: Namespace
    identity: str
    revision: str | int | None = None
    source: str = ""
    interval: str = ""
    cutoff: str = ""
    basis_id: str = ""
    series_hash: str = ""
    formula_version: str = ""
    parameters: tuple[tuple[str, str], ...] = ()
    warmup_start: str = ""
    document_type: str = ""
    schema_version: str = ""
    period: str = ""
    disclosed_at: str = ""
    access_scope: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.namespace, Namespace):
            raise ValueError("unsupported cache namespace")
        for field in fields(self):
            if field.type is str and not isinstance(getattr(self, field.name), str):
                raise ValueError("cache dimensions must be strings")
        if not isinstance(self.identity, str) or not self.identity.strip():
            raise ValueError("cache identity required")
        revision = self.revision
        if revision is not None and not (
            (type(revision) is int and revision >= 0)
            or (isinstance(revision, str) and revision.strip())
        ):
            raise ValueError("invalid cache revision")
        if not isinstance(self.parameters, tuple) or not all(
            isinstance(pair, tuple)
            and len(pair) == 2
            and all(isinstance(item, str) for item in pair)
            for pair in self.parameters
        ):
            raise ValueError("parameters must be immutable string pairs")
