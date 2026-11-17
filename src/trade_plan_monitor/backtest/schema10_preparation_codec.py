"""Canonical private synthetic codec; ACTUAL admission requires a later trusted path."""

from hashlib import sha256

from trade_plan_monitor.backtest.schema10_preparation_models import (
    FILE_BYTES,
    Schema10Candidate,
    Schema10PreparationManifest,
    Schema10PreparedVersion,
    _parse_document,
    content_bytes,
)


def _encode(value, model, domain, expected_hash):
    if type(value) is not model:
        raise ValueError("wrong codec content type")
    if (
        isinstance(value, Schema10PreparationManifest)
        and value.evidence_class != "SYNTHETIC_CONTRACT"
    ):
        raise ValueError("ACTUAL_SOURCE admission is not connected")
    encoded = content_bytes(value)
    actual = sha256(domain.encode() + b"\0" + encoded).hexdigest()
    if actual != expected_hash:
        raise ValueError("independent expected hash differs")
    return encoded


def _decode(encoded, model, domain, expected_hash):
    if type(encoded) is not bytes:
        raise ValueError("codec requires UTF-8 bytes")
    try:
        text = encoded.decode("utf-8")
    except UnicodeError as error:
        raise ValueError("invalid UTF-8") from error
    _parse_document(text, limit=FILE_BYTES)
    value = model.model_validate_json(text)
    if _encode(value, model, domain, expected_hash) != encoded:
        raise ValueError("noncanonical content bytes")
    return value


def encode_synthetic_candidate(value: Schema10Candidate, *, expected_hash: str) -> bytes:
    return _encode(value, Schema10Candidate, "schema10-preparation-candidate-v1", expected_hash)


def decode_synthetic_candidate(encoded: bytes, *, expected_hash: str) -> Schema10Candidate:
    return _decode(encoded, Schema10Candidate, "schema10-preparation-candidate-v1", expected_hash)


def encode_synthetic_version(value: Schema10PreparedVersion, *, expected_hash: str) -> bytes:
    return _encode(value, Schema10PreparedVersion, "schema10-prepared-version-v1", expected_hash)


def decode_synthetic_version(encoded: bytes, *, expected_hash: str) -> Schema10PreparedVersion:
    return _decode(encoded, Schema10PreparedVersion, "schema10-prepared-version-v1", expected_hash)


def encode_synthetic_manifest(value: Schema10PreparationManifest, *, expected_hash: str) -> bytes:
    return _encode(
        value, Schema10PreparationManifest, "schema10-preparation-manifest-v1", expected_hash
    )


def decode_synthetic_manifest(encoded: bytes, *, expected_hash: str) -> Schema10PreparationManifest:
    return _decode(
        encoded, Schema10PreparationManifest, "schema10-preparation-manifest-v1", expected_hash
    )
