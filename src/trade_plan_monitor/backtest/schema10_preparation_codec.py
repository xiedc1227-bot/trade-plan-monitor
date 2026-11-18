"""Canonical private synthetic codec; ACTUAL admission requires a later trusted path."""

from hashlib import sha256

from trade_plan_monitor.ai.update_review import build_initial_review, build_update_review
from trade_plan_monitor.backtest import schema10_preparation_models as _values
from trade_plan_monitor.backtest.canonical import canonical_json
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


# These local format checks neither resolve a selected owner nor run a command.
_COMMAND_MODELS = {
    "schema10-preparation-create-v1": _values.Schema10CreateCommand,
    "schema10-preparation-candidate-command-v1": _values.Schema10CandidateCommand,
    "schema10-preparation-correct-v1": _values.Schema10CorrectCommand,
    "schema10-preparation-review-command-v1": _values.Schema10ReviewCommand,
    "schema10-preparation-compose-v1": _values.Schema10ComposeCommand,
}


def _same(left, right):
    return canonical_json(left) == canonical_json(right)


def _synthetic_record(value):
    if type(value) is not _values.Schema10PreparationRecord:
        raise ValueError("exact new record context required")
    checked = type(value).model_validate(value)
    if checked.evidence_class != "SYNTHETIC_CONTRACT":
        raise ValueError("ACTUAL_SOURCE admission is not connected")
    return checked


def encode_synthetic_record(value, *, expected_bytes: bytes) -> bytes:
    """Record C bytes have no invented record-domain hash or authority meaning."""
    checked = _synthetic_record(value)
    if type(expected_bytes) is not bytes:
        raise ValueError("independent expected record bytes required")
    encoded = content_bytes(checked)
    if encoded != expected_bytes:
        raise ValueError("independent expected record bytes differ")
    return encoded


def decode_synthetic_record(encoded: bytes, *, expected_bytes: bytes):
    if type(encoded) is not bytes:
        raise ValueError("codec requires UTF-8 bytes")
    try:
        text = encoded.decode("utf-8")
    except UnicodeError as error:
        raise ValueError("invalid UTF-8") from error
    _parse_document(text, limit=FILE_BYTES)
    value = _values.Schema10PreparationRecord.model_validate_json(text)
    if encode_synthetic_record(value, expected_bytes=expected_bytes) != encoded:
        raise ValueError("noncanonical record bytes")
    return value


def _before_record(context, expected_context_bytes):
    if context is None:
        raise ValueError("explicit synthetic before-record context required")
    encode_synthetic_record(context, expected_bytes=expected_context_bytes)
    return _synthetic_record(context)


def _command_value(value, context, expected_context_bytes):
    if type(value) not in _values.COMMAND_TYPES:
        raise ValueError("exact new Schema10 command required; legacy fallback is forbidden")
    checked = type(value).model_validate(value)
    if type(checked) in {_values.Schema10CreateCommand, _values.Schema10ComposeCommand}:
        if checked.evidence_class != "SYNTHETIC_CONTRACT":
            raise ValueError("ACTUAL_SOURCE admission is not connected")
        if context is not None or expected_context_bytes is not None:
            raise ValueError("create/compose commands do not use a before-record context")
        return checked, None
    before = _before_record(context, expected_context_bytes)
    if (
        before.workflow != "SINGLE"
        or before.preparation_id != checked.preparation_id
        or before.revision != checked.expected_revision
    ):
        raise ValueError("command before-record identity/revision/workflow differs")
    if type(checked) in {_values.Schema10CandidateCommand, _values.Schema10CorrectCommand}:
        if checked.item_index != len(before.items) - 1:
            raise ValueError("only the new tail item can change")
        item = before.items[checked.item_index]
        if type(checked) is _values.Schema10CandidateCommand:
            _values.Schema10Item.model_validate(
                dict(
                    source=item.source,
                    source_revision=item.source_revision,
                    candidate_revision=item.candidate_revision + 1,
                    candidate=checked.candidate,
                    mapping=checked.mapping,
                    base_hash=item.base_hash,
                    independent=item.independent,
                    attempts=(),
                )
            )
        elif checked.binding != _values.item_review_binding(item):
            raise ValueError("correction binding differs from current checkpoint")
    else:
        if before.status not in {"CANDIDATE", "REVIEWED"} or checked.items != tuple(
            _values.item_review_binding(item) for item in before.items
        ):
            raise ValueError("review command item bindings differ")
        if any(
            item.candidate.validation != "VALID" or item.candidate.issues or item.mapping.issues
            for item in before.items
        ):
            raise ValueError("review requires valid issue-free local candidates")
        if checked.opening_evidence is not None:
            _values.validate_opening_evidence(checked.opening_evidence, before.items[0].source.text)
        if checked.account_origin == "SOURCE":
            from trade_plan_monitor.backtest.preparation_review import _source_account

            if checked.account != _source_account(
                checked.opening_evidence,
                before.items[0].source,
                position_limit_only=checked.account.cash.kind == "POSITION_LIMIT_ONLY",
            ):
                raise ValueError("review source account differs")
    return checked, before


def encode_synthetic_command(
    value, *, expected_hash: str, context=None, expected_context_bytes: bytes | None = None
) -> bytes:
    checked, _ = _command_value(value, context, expected_context_bytes)
    encoded = content_bytes(checked)
    if checked.request_hash != expected_hash:
        raise ValueError("independent expected command hash differs")
    return encoded


def decode_synthetic_command(
    encoded: bytes, *, expected_hash: str, context=None, expected_context_bytes: bytes | None = None
):
    if type(encoded) is not bytes:
        raise ValueError("codec requires UTF-8 bytes")
    try:
        text = encoded.decode("utf-8")
    except UnicodeError as error:
        raise ValueError("invalid UTF-8") from error
    raw = _parse_document(text, limit=_values.DOCUMENT_BYTES)
    if not isinstance(raw, dict) or raw.get("schema_version") not in _COMMAND_MODELS:
        raise ValueError("unknown or missing new command version")
    value = _COMMAND_MODELS[raw["schema_version"]].model_validate_json(text)
    if (
        encode_synthetic_command(
            value,
            expected_hash=expected_hash,
            context=context,
            expected_context_bytes=expected_context_bytes,
        )
        != encoded
    ):
        raise ValueError("noncanonical command bytes")
    return value


def _candidate_attempts(before, attempt):
    attempts = list(before.attempts)
    if attempt is None:
        return tuple(attempts)
    for index, prior in enumerate(attempts):
        if prior.attempt_id != attempt.attempt_id:
            continue
        if _same(prior, attempt):
            return tuple(attempts)
        if (
            index != len(attempts) - 1
            or prior.finished_at is not None
            or (
                prior.attempt_id,
                prior.source_revision,
                prior.source_hash,
                prior.base_hash,
                prior.started_at,
            )
            != (
                attempt.attempt_id,
                attempt.source_revision,
                attempt.source_hash,
                attempt.base_hash,
                attempt.started_at,
            )
        ):
            raise ValueError("completed or original attempt checkpoint cannot change")
        attempts[index] = attempt
        return tuple(attempts)
    return (*attempts, attempt)


def _response_pair(value, command, context, expected_context_bytes):
    if type(value) is not _values.Schema10OperationResponse:
        raise ValueError("exact new operation response required")
    checked = type(value).model_validate(value)
    after = _synthetic_record(checked.record)
    command, before = _command_value(command, context, expected_context_bytes)
    if (checked.operation, checked.request_hash, after.preparation_id) != (
        command.operation,
        command.request_hash,
        command.preparation_id,
    ):
        raise ValueError("response command identity differs")
    if type(command) is _values.Schema10CreateCommand:
        if (
            after.evidence_class != command.evidence_class
            or after.reviewed_base != command.reviewed_base
            or after.items[-1].source != command.source
        ):
            raise ValueError("create response source/base differs")
        if command.reviewed_base is None:
            if not _same(after.auxiliary_sources, command.auxiliary_sources):
                raise ValueError("create response auxiliary sources differ")
        elif any(
            not any(_same(aux, retained) for retained in after.auxiliary_sources)
            for aux in command.auxiliary_sources
        ):
            raise ValueError("create response lost supplied auxiliary source")
    elif type(command) is _values.Schema10ComposeCommand:
        if after.evidence_class != command.evidence_class or len(after.items) != len(command.plans):
            raise ValueError("compose response item selection count differs")
        # Referenced owners/selection permutation require detached lineage and
        # the later trusted resolver. This check grants no parent authenticity.
    else:
        if (
            after.revision != before.revision + 1
            or after.created_at != before.created_at
            or (
                after.updated_at < before.updated_at
                or after.reviewed_base != before.reviewed_base
                or not _same(after.auxiliary_sources, before.auxiliary_sources)
                or after.evidence_class != before.evidence_class
            )
        ):
            raise ValueError("response record transition changed preserved context")
        if type(command) is _values.Schema10ReviewCommand:
            if not _same(after.items, before.items) or not _same(after.inputs, before.inputs):
                raise ValueError("review cannot change candidate or original inputs")
            declaration, manifest = after.review, after.manifest
            if (
                declaration is None
                or manifest is None
                or (
                    declaration.items != command.items
                    or declaration.evidence != command.evidence
                    or not _same(manifest.account, command.account)
                    or manifest.account_origin != command.account_origin
                    or not _same(manifest.opening_evidence, command.opening_evidence)
                    or not _same(manifest.continuity, command.continuity)
                )
            ):
                raise ValueError("review response differs from explicit review command")
            if after.review_revision != before.review_revision + 1:
                raise ValueError("current reviewed revision must advance by one")
        else:
            index = command.item_index
            if len(after.items) != len(before.items) or not _same(
                after.items[:index], before.items[:index]
            ):
                raise ValueError("response changed copied prefix")
            prior, current = before.items[index], after.items[index]
            if (
                not _same(prior.source, current.source)
                or (
                    current.source_revision,
                    current.base_hash,
                    current.independent,
                    current.candidate_revision,
                )
                != (
                    prior.source_revision,
                    prior.base_hash,
                    prior.independent,
                    prior.candidate_revision + 1,
                )
                or after.status != "CANDIDATE"
            ):
                raise ValueError("response tail source/revision changed")
            expected_inputs = list(before.inputs)
            if type(command) is _values.Schema10CandidateCommand:
                if (
                    current.candidate != command.candidate
                    or current.mapping != command.mapping
                    or (not _same(current.attempts, _candidate_attempts(prior, command.attempt)))
                ):
                    raise ValueError("candidate response checkpoint differs")
                if command.input is not None:
                    same_key = [
                        entry
                        for entry in before.inputs
                        if entry.evidence_key == command.input.evidence_key
                    ]
                    if same_key and not _same(same_key[0], command.input):
                        raise ValueError("original input cannot be replaced")
                    if not same_key:
                        expected_inputs.append(command.input)
            else:
                if current.candidate.payload_kind != "HUMAN_REVIEW" or not _same(
                    current.attempts, prior.attempts
                ):
                    raise ValueError("correction must retain attempts and a human checkpoint")
                resolved = (
                    build_initial_review(command.draft, command.mapping, prior.source)
                    if command.draft is not None
                    else build_update_review(
                        before.items[index - 1].mapping, prior.source, command.update,
                        mapping=command.mapping,
                    )
                )
                if current.mapping != resolved:
                    raise ValueError("correction response differs from resolved command")
            if not _same(after.inputs, tuple(expected_inputs)):
                raise ValueError("response changed original captured inputs")
    return checked


def encode_synthetic_response(
    value, *, expected_hash: str, command, context=None, expected_context_bytes: bytes | None = None
) -> bytes:
    checked = _response_pair(value, command, context, expected_context_bytes)
    if checked.response_hash != expected_hash:
        raise ValueError("independent expected response hash differs")
    return content_bytes(checked)


def decode_synthetic_response(
    encoded: bytes,
    *,
    expected_hash: str,
    command,
    context=None,
    expected_context_bytes: bytes | None = None,
):
    if type(encoded) is not bytes:
        raise ValueError("codec requires UTF-8 bytes")
    try:
        text = encoded.decode("utf-8")
    except UnicodeError as error:
        raise ValueError("invalid UTF-8") from error
    _parse_document(text, limit=FILE_BYTES)
    value = _values.Schema10OperationResponse.model_validate_json(text)
    if (
        encode_synthetic_response(
            value,
            expected_hash=expected_hash,
            command=command,
            context=context,
            expected_context_bytes=expected_context_bytes,
        )
        != encoded
    ):
        raise ValueError("noncanonical response bytes")
    return value
