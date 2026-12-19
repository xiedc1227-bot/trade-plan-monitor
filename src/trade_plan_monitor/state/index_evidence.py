"""Immutable literal index inputs, independent of sessions, clocks and owners."""

import zlib
from dataclasses import dataclass
from sys import getsizeof
from types import SimpleNamespace

HEAD_FIELDS = (
    "mapping_version", "index_code", "decision_cutoff", "request_set_hash",
    "provider_content_revision", "snapshot_hash", "updated_at",
)
PAYLOAD_FIELDS = (
    "snapshot_hash", "mapping_version", "index_code", "decision_cutoff",
    "request_set_hash", "provider_content_revision", "revision", "bar_set_hash",
    "formula_definition_hash", "snapshot_json", "observed_at", "schema_version",
)
_JSON = PAYLOAD_FIELDS.index("snapshot_json")


def _retained_size(row):
    # Conservatively count repeated scalar references and both collection vectors.
    return getsizeof(row) + 32 + sum(
        getsizeof(values) + sum(getsizeof(value) for value in values)
        for values in (row.head, row.payload) if values is not None
    )


@dataclass(frozen=True, slots=True)
class RawIndexCandidate:
    head: tuple
    payload: tuple | None
    json_is_text: bool

    @classmethod
    def capture(cls, head, payload):
        values = None if payload is None else tuple(getattr(payload, key) for key in PAYLOAD_FIELDS)
        return cls.from_values(tuple(getattr(head, key) for key in HEAD_FIELDS), values)

    @classmethod
    def from_values(cls, head, values):
        """Capture raw scalar SQL columns without constructing session-bound ORM entities."""
        text = values is not None and type(values[_JSON]) is str
        if text:
            values = _replace_json(values, values[_JSON].encode("utf-8"))
        return cls(head, values, text)

    def decoded(self):
        head = SimpleNamespace(**dict(zip(HEAD_FIELDS, self.head, strict=True)))
        if self.payload is None:
            return head, None
        values = self.payload
        if self.json_is_text:
            values = _replace_json(values, values[_JSON].decode("utf-8"))
        return head, SimpleNamespace(**dict(zip(PAYLOAD_FIELDS, values, strict=True)))

    def exact(self, other):
        if type(other) is not RawIndexCandidate or self.json_is_text != other.json_is_text:
            return False
        for left, right in ((self.head, other.head), (self.payload, other.payload)):
            if left is None or right is None:
                if left is not right:
                    return False
            elif len(left) != len(right) or any(
                type(a) is not type(b) or a != b for a, b in zip(left, right, strict=True)
            ):
                return False
        return True

    def retained_size(self):
        return _retained_size(self)

    def compact(self):
        """Pack only SQL TEXT bytes. Keep BLOBs, missing rows and all metadata literal."""
        if self.json_is_text and self.payload is not None:
            data = self.payload[_JSON]
            if type(data) is bytes and len(data) >= 1024:
                packed = zlib.compress(data, level=1)
                if len(packed) < len(data):
                    return _PackedText(self.head, _replace_json(self.payload, packed))
        return self

    def original(self):
        return self


def _replace_json(payload, value):
    return (*payload[:_JSON], value, *payload[_JSON + 1:])


@dataclass(frozen=True, slots=True)
class _PackedText:
    """Private in-flight representation. Only internally encoded rows can reach unpacking."""

    head: tuple
    payload: tuple

    def retained_size(self):
        return _retained_size(self)

    def original(self):
        data = zlib.decompress(self.payload[_JSON])
        return RawIndexCandidate(self.head, _replace_json(self.payload, data), True)
