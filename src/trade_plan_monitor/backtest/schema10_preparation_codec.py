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


def _checked_record(value, evidence_class="SYNTHETIC_CONTRACT"):
    if type(value) is not _values.Schema10PreparationRecord:
        raise ValueError("exact new record context required")
    checked = type(value).model_validate(value)
    if checked.evidence_class != evidence_class:
        if evidence_class == "ACTUAL_SOURCE":
            raise ValueError("actual initial input requires an ACTUAL_SOURCE record")
        raise ValueError("ACTUAL_SOURCE admission is not connected")
    return checked


def encode_synthetic_record(value, *, expected_bytes: bytes) -> bytes:
    """Record C bytes have no invented record-domain hash or authority meaning."""
    return _record_bytes(_checked_record(value), expected_bytes)


def _record_bytes(checked, expected_bytes):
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


def _before_record(context, expected_context_bytes, evidence_class):
    if context is None:
        raise ValueError("explicit synthetic before-record context required")
    checked = _checked_record(context, evidence_class)
    _record_bytes(checked, expected_context_bytes)
    return checked


def _command_value(value, context, expected_context_bytes, evidence_class="SYNTHETIC_CONTRACT"):
    if type(value) not in _values.COMMAND_TYPES:
        raise ValueError("exact new Schema10 command required; legacy fallback is forbidden")
    checked = type(value).model_validate(value)
    if type(checked) in {_values.Schema10CreateCommand, _values.Schema10ComposeCommand}:
        if checked.evidence_class != evidence_class:
            raise ValueError("ACTUAL_SOURCE admission is not connected")
        if context is not None or expected_context_bytes is not None:
            raise ValueError("create/compose commands do not use a before-record context")
        return checked, None
    before = _before_record(context, expected_context_bytes, evidence_class)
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
        for item in before.items:
            issues = item.mapping.issues or item.candidate.issues
            if item.candidate.validation != "VALID" or issues:
                reason = "review requires valid issue-free local candidates"
                if evidence_class == "ACTUAL_SOURCE":
                    reason += f" ({item.source.source_id}, {item.candidate.validation})"
                    if issues:
                        reason += f" — {issues[0]}"
                raise ValueError(reason)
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


def _response_pair(
    value, command, context, expected_context_bytes, previous_review_revision,
    evidence_class="SYNTHETIC_CONTRACT",
):
    if type(value) is not _values.Schema10OperationResponse:
        raise ValueError("exact new operation response required")
    checked = type(value).model_validate(value)
    after = _checked_record(checked.record, evidence_class)
    command, before = _command_value(command, context, expected_context_bytes, evidence_class)
    if previous_review_revision is not None:
        if type(command) is not _values.Schema10ReviewCommand or (
            type(previous_review_revision) is not int
            or not before.review_revision <= previous_review_revision < before.revision
            or (before.review_revision > 0 and previous_review_revision != before.review_revision)
        ):
            raise ValueError("invalid previous review revision context")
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
            floor = before.review_revision if previous_review_revision is None else (
                previous_review_revision
            )
            if after.review_revision != floor + 1:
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
    value, *, expected_hash: str, command, context=None,
    expected_context_bytes: bytes | None = None,
    previous_review_revision: int | None = None,
) -> bytes:
    checked = _response_pair(
        value, command, context, expected_context_bytes, previous_review_revision
    )
    if checked.response_hash != expected_hash:
        raise ValueError("independent expected response hash differs")
    return content_bytes(checked)


def _encode_actual_initial_response(
    value, *, expected_hash: str, command, context=None,
    expected_context_bytes: bytes | None = None,
    previous_review_revision: None = None,
) -> bytes:
    if type(command) not in {_values.Schema10CreateCommand, _values.Schema10CandidateCommand}:
        raise ValueError("actual initial input supports only CREATE_SINGLE and PUT_CANDIDATE")
    checked = _response_pair(
        value, command, context, expected_context_bytes, previous_review_revision,
        evidence_class="ACTUAL_SOURCE",
    )
    record = checked.record
    item = record.items[0]
    if (record.reviewed_base is not None or record.auxiliary_sources or len(record.items) != 1
            or not item.independent or item.source_revision != 1):
        raise ValueError("actual initial input requires one independent source without a base")
    if type(command) is _values.Schema10CreateCommand:
        if item.status != "DRAFT" or item.attempts or record.inputs:
            raise ValueError("actual initial creation requires an empty draft")
    elif (record.revision != 2 or item.candidate_revision != 1 or len(item.attempts) != 1
            or command.input is None or command.attempt is None
            or command.attempt.status != "SUCCEEDED" or len(record.inputs) != 1
            or command.input.inputs.initial_coverage is None
            or command.attempt.started_at < record.created_at
            or command.input.created_at < command.attempt.finished_at):
        raise ValueError("actual initial registration requires one successful captured input")
    elif item.candidate.validation == "VALID" and (
        not command.input.inputs.initial_coverage.coverage_complete
        or command.input.inputs.derivation_issues
    ):
        raise ValueError("actual initial candidate with blocked coverage cannot be labeled VALID")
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
    previous_review_revision: int | None = None,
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
            previous_review_revision=previous_review_revision,
        )
        != encoded
    ):
        raise ValueError("noncanonical response bytes")
    return value


def _pinned_sidecar(value, model, expected_key, expected_hash):
    if type(value) is not model:
        raise ValueError("exact new detached Schema10 sidecar required")
    checked = model.model_validate(value)
    if (checked.evidence_key, checked.evidence_hash) != (expected_key, expected_hash):
        raise ValueError("independent expected sidecar key/hash differs")
    return checked


def _linked_response(value, response, command, expected_response_hash,
                     context, expected_context_bytes, previous_review_revision=None):
    encode_synthetic_response(
        response, expected_hash=expected_response_hash, command=command,
        context=context, expected_context_bytes=expected_context_bytes,
        previous_review_revision=previous_review_revision,
    )
    response = _values.Schema10OperationResponse.model_validate(response)
    if (value.preparation_id, value.command_id, value.command_request_hash) != (
        response.record.preparation_id, response.command_id, response.request_hash,
    ) or value.created_at != response.record.updated_at:
        raise ValueError("sidecar concrete operation identity/time differs")
    return response


def _binding_item(binding, record, index):
    _values._consumer_binding(binding, len(record.items))
    item = record.items[index]
    if (
        item.candidate is None
        or item.mapping is None
        or (
            binding.preparation_id,
            binding.item_index,
            binding.source_id,
            binding.source_revision,
            binding.source_binding_hash,
            binding.candidate_revision,
            binding.candidate_hash,
            binding.review_evidence_hash,
            binding.independent,
        )
        != (
            record.preparation_id,
            index,
            item.source.source_id,
            item.source_revision,
            item.source.binding_hash,
            item.candidate_revision,
            item.candidate.candidate_hash,
            item.mapping.evidence_hash,
            item.independent,
        )
    ):
        raise ValueError("sidecar proof/binding differs from concrete record item")
    inputs = [row for row in record.inputs if row.source_binding_hash == item.source.binding_hash]
    if item.attempts:
        expected_attempt = item.attempts[-1].attempt_id
    else:
        attempts = {row.attempt_id for row in inputs}
        if len(attempts) > 1:
            raise ValueError("ambiguous original input checkpoint requires explicit attempt")
        expected_attempt = next(iter(attempts), None)
    if binding.attempt_id != expected_attempt:
        raise ValueError("sidecar attempt differs from original local checkpoint")
    return item


def _original_input(value, record):
    slot = [
        entry
        for entry in record.inputs
        if (
            entry.source_binding_hash == value.source.binding_hash
            and entry.attempt_id == value.attempt_id
        )
    ]
    if value.original_input_state == "MISSING":
        if slot or value.assessment_binding.inputs_hash is not None:
            raise ValueError("captured original input cannot become missing")
        return
    matches = [
        entry
        for entry in slot
        if (
            entry.candidate_hash == value.original_candidate.candidate_hash
            and entry.candidate_json == value.original_candidate.payload_json
        )
        and (entry.evidence_key, entry.evidence_hash, entry.inputs.evidence_hash)
        == (
            value.original_input_key,
            value.original_input_hash,
            value.assessment_binding.inputs_hash,
        )
    ]
    if len(matches) != 1:
        raise ValueError("human operation original input is absent or substituted")
    if matches[0].created_at > value.created_at:
        raise ValueError("human operation predates original captured input")


def encode_synthetic_human(
    value,
    *,
    expected_key: str,
    expected_hash: str,
    response,
    expected_response_hash: str,
    context,
    expected_context_bytes: bytes,
    previous_human=None,
    expected_previous_hash: str | None = None,
    previous_review_revision: int | None = None,
) -> bytes:
    """Check a pinned local operation; registration/semantic authority remains absent."""
    value = _pinned_sidecar(value, _values.Schema10HumanOperation, expected_key, expected_hash)
    command = value.command()
    response = _linked_response(
        value, response, command, expected_response_hash, context, expected_context_bytes,
        previous_review_revision,
    )
    before, after = _checked_record(context), response.record
    if (
        value.after_record_hash != response.response_hash
        or (value.before_revision, value.after_revision) != (before.revision, after.revision)
        or value.operation != response.operation
    ):
        raise ValueError("human operation response/revision differs")
    prior = _binding_item(value.assessment_binding, after, value.item_index)
    old = before.items[value.item_index]
    if (
        value.source,
        value.source_revision,
        value.before_candidate_revision,
        value.before_candidate_hash,
        value.before_evidence_hash,
    ) != (
        old.source,
        old.source_revision,
        old.candidate_revision,
        old.candidate.candidate_hash,
        old.mapping.evidence_hash,
    ) or value.resolved_review != prior.mapping:
        raise ValueError("human operation before/resolved checkpoint differs")
    if value.operation == "REVIEW_AND_FREEZE" and (
        value.final_frozen_hash != after.manifest.manifest_hash
        or value.created_at > after.manifest.reviewed_at
    ):
        raise ValueError("human review final manifest differs")
    for index, row in enumerate(value.prefix):
        _binding_item(row.binding, after, index)
    resolved = (
        build_initial_review(value.resolved_draft, value.resolved_mapping, value.source)
        if value.independent
        else build_update_review(
            before.items[value.item_index - 1].mapping,
            value.source,
            value.resolved_update,
            mapping=value.resolved_mapping,
        )
    )
    if resolved != value.resolved_review:
        raise ValueError("human resolved review differs from complete local source mapping")
    _original_input(value, before)
    if value.previous_human_ref is None:
        if previous_human is not None or expected_previous_hash is not None:
            raise ValueError("first human operation cannot supply a prior operation")
    else:
        if type(previous_human) is not _values.Schema10HumanOperation:
            raise ValueError("exact separately pinned previous human checkpoint required")
        previous = _values.Schema10HumanOperation.model_validate(previous_human)
        if previous.evidence_hash != expected_previous_hash or (
            value.previous_human_ref != previous.evidence_hash
            or previous.created_at > value.created_at
            or previous.after_revision > value.before_revision
            or (
                previous.preparation_id,
                previous.item_index,
                previous.source,
                previous.source_revision,
                previous.after_candidate_revision,
                previous.after_candidate_hash,
                previous.after_evidence_hash,
                previous.original_candidate,
                previous.original_candidate_revision,
                previous.attempt_id,
                previous.original_input_state,
                previous.original_input_key,
                previous.original_input_hash,
                previous.prefix,
                previous.parent_hash,
                previous.independent,
            )
            != (
                value.preparation_id,
                value.item_index,
                value.source,
                value.source_revision,
                value.before_candidate_revision,
                value.before_candidate_hash,
                value.before_evidence_hash,
                value.original_candidate,
                value.original_candidate_revision,
                value.attempt_id,
                value.original_input_state,
                value.original_input_key,
                value.original_input_hash,
                value.prefix,
                value.parent_hash,
                value.independent,
            )
        ):
            raise ValueError("human operation changed original or previous checkpoint")
    return content_bytes(value)


def _review_record(value, record):
    if (
        record.workflow != "SINGLE"
        or record.status != "REVIEWED"
        or (record.review is None or record.manifest is None or record.review_revision < 1)
    ):
        raise ValueError("review receipt requires own reviewed SINGLE declaration")
    if (
        value.preparation_id,
        value.reviewed_revision,
        value.review_revision,
        value.original_review_hash,
        value.frozen_manifest_hash,
        value.created_at,
    ) != (
        record.preparation_id,
        record.revision,
        record.review_revision,
        _values.content_hash("schema10-preparation-original-review-v1", record.review),
        record.manifest.manifest_hash,
        record.updated_at,
    ) or len(value.proofs) != len(record.items):
        raise ValueError("review receipt differs from original review/new manifest/record")
    if value.created_at > record.manifest.reviewed_at:
        raise ValueError("review receipt after preparation evidence cutoff")
    for index, proof in enumerate(value.proofs):
        item = _binding_item(proof.binding, record, index)
        if proof.content_hash != _values.daily_draft_content_sha256(item.mapping.draft):
            raise ValueError("review proof content differs")
        if proof.source_assessment.source_hash != item.source.source_hash:
            raise ValueError("review proof raw source identity differs")
        captured_inputs = tuple(
            entry
            for entry in record.inputs
            if (entry.source_binding_hash, entry.attempt_id, entry.inputs.evidence_hash)
            == (item.source.binding_hash, proof.binding.attempt_id, proof.binding.inputs_hash)
        )
        if proof.binding.inputs_hash is not None:
            if not captured_inputs:
                raise ValueError("review proof lacks original captured inputs")
        elif any(
            entry.source_binding_hash == item.source.binding_hash
            and entry.attempt_id == proof.binding.attempt_id
            for entry in record.inputs
        ):
            raise ValueError("review proof omitted original captured inputs")
        if proof.current_automatic_fidelity_verified and not any(
            entry.inputs.derivation is not None for entry in captured_inputs
        ):
            raise ValueError("automatic fidelity requires original raw capture")


def encode_synthetic_review(
    value,
    *,
    expected_key: str,
    expected_hash: str,
    command,
    response,
    expected_response_hash: str,
    context,
    expected_context_bytes: bytes,
    previous_review_revision: int | None = None,
) -> bytes:
    """Check linked native proofs without regenerating or registering their authority."""
    value = _pinned_sidecar(value, _values.Schema10ReviewReceipt, expected_key, expected_hash)
    if type(command) is not _values.Schema10ReviewCommand:
        raise ValueError("review receipt requires exact new review command")
    response = _linked_response(
        value, response, command, expected_response_hash, context, expected_context_bytes,
        previous_review_revision,
    )
    if response.operation != "REVIEW_AND_FREEZE" or (
        value.response_hash != response.response_hash or value.previous_revision != context.revision
    ):
        raise ValueError("review receipt operation/response differs")
    _review_record(value, response.record)
    return content_bytes(value)


def _encode_actual_initial_review(
    value,
    *,
    expected_key: str,
    expected_hash: str,
    command: _values.Schema10ReviewCommand,
    expected_request_hash: str,
    response: _values.Schema10OperationResponse,
    expected_response_hash: str,
    context: _values.Schema10PreparationRecord,
    expected_context_bytes: bytes,
    expected_proof_bytes: bytes,
) -> bytes:
    """Encode the first independent actual initial review against caller-held pins."""
    value = _pinned_sidecar(value, _values.Schema10ReviewReceipt, expected_key, expected_hash)
    if type(command) is not _values.Schema10ReviewCommand:
        raise ValueError("actual initial review requires exact new review command")
    response = _response_pair(
        response, command, context, expected_context_bytes, previous_review_revision=0,
        evidence_class="ACTUAL_SOURCE",
    )
    if response.request_hash != expected_request_hash:
        raise ValueError("independent expected review request hash differs")
    if response.response_hash != expected_response_hash:
        raise ValueError("independent expected response hash differs")
    record = response.record
    if ((context.status, context.revision, context.review_revision) != ("CANDIDATE", 2, 0)
            or record.reviewed_base is not None or record.auxiliary_sources
            or len(record.items) != 1 or len(record.inputs) != 1):
        raise ValueError("actual initial review requires the first independent captured candidate")
    item, captured = record.items[0], record.inputs[0]
    if (not item.independent or (item.source_revision, item.candidate_revision) != (1, 1)
            or item.candidate.payload_kind != "INITIAL_RESULT" or len(item.attempts) != 1):
        raise ValueError("actual initial review requires one independent automatic candidate")
    attempt = item.attempts[0]
    if (attempt.status != "SUCCEEDED" or attempt.started_at < record.created_at
            or captured.created_at < attempt.finished_at
            or (captured.preparation_id, captured.item_index, captured.attempt_id,
                captured.candidate_hash, captured.candidate_json) != (
                record.preparation_id, 0, attempt.attempt_id,
                item.candidate.candidate_hash, item.candidate.payload_json,
            )):
        raise ValueError("actual initial review requires its own successful captured input")
    coverage = captured.inputs.initial_coverage
    if coverage is None or not coverage.coverage_complete or captured.inputs.derivation_issues:
        raise ValueError("actual initial review requires recorded complete initial coverage")
    if (value.command_id, value.command_request_hash, value.response_hash,
            value.previous_revision) != (
        response.command_id, response.request_hash, expected_response_hash, context.revision,
    ):
        raise ValueError("review receipt operation/response differs")
    _review_record(value, record)
    proof = value.proofs[0]
    if proof.source_assessment != coverage:
        raise ValueError("review source assessment differs from registered initial coverage")
    if (proof.reuse_ref is not None or not proof.current_automatic_fidelity_verified
            or type(expected_proof_bytes) is not bytes
            or canonical_json(proof).encode("utf-8") != expected_proof_bytes):
        raise ValueError("independently regenerated complete automatic review proof differs")
    return content_bytes(value)


def encode_synthetic_lineage(
    value,
    *,
    expected_key: str,
    expected_hash: str,
    response,
    expected_response_hash: str,
    selected_records,
    expected_selected_bytes,
    selected_reviews,
    expected_selected_review_hashes,
) -> bytes:
    """Link explicit synthetic selected containers; never resolve or authenticate owners."""
    value = _pinned_sidecar(value, _values.Schema10Lineage, expected_key, expected_hash)
    command = value.command()
    response = _linked_response(value, response, command, expected_response_hash, None, None)
    after = response.record
    if (
        value.creation_response_hash != response.response_hash
        or response.operation != value.operation
        or after.revision != 1
        or after.created_at != value.created_at
    ):
        raise ValueError("lineage concrete creation response differs")
    references = (command.reviewed_base,) if value.operation == "CREATE_SINGLE" else command.plans
    if not all(
        len(rows) == len(references)
        for rows in (
            selected_records,
            expected_selected_bytes,
            selected_reviews,
            expected_selected_review_hashes,
        )
    ):
        raise ValueError("lineage needs one pinned selected SINGLE and own review per reference")
    owners = []
    for reference, owner, expected, review, review_hash in zip(
        references,
        selected_records,
        expected_selected_bytes,
        selected_reviews,
        expected_selected_review_hashes,
        strict=True,
    ):
        encode_synthetic_record(owner, expected_bytes=expected)
        owner = _checked_record(owner)
        review = _pinned_sidecar(
            review, _values.Schema10ReviewReceipt, review.identity(), review_hash
        )
        _review_record(review, owner)
        if (owner.preparation_id, owner.manifest.manifest_hash) != (
            reference.preparation_id,
            reference.manifest_hash,
        ) or owner.updated_at > value.created_at:
            raise ValueError("lineage selected container reference/time differs")
        owners.append((owner, review))
    if value.operation == "CREATE_SINGLE":
        owner, _ = owners[0]
        if (
            len(after.items) != len(owner.items) + 1
            or not _same(after.items[:-1], owner.items)
            or not _same(after.inputs, owner.inputs)
        ):
            raise ValueError("single creation changed selected complete prefix/inputs")
        selected = [owners[0]] * len(value.placements)
    else:
        if value.created_at > after.manifest.reviewed_at:
            raise ValueError("composition lineage after preparation evidence cutoff")
        selected = [owners[index] for index in value.selection_order]
        for index, (owner, _) in enumerate(selected):
            if not _same(after.items[index], owner.items[-1]) or not _same(
                after.manifest.items[index], owner.manifest.items[-1]
            ):
                raise ValueError("composition changed selected last item/original version review")
            if index and owner.reviewed_base != _values.ReviewedPlanReference(
                preparation_id=selected[index - 1][0].preparation_id,
                manifest_hash=selected[index - 1][0].manifest.manifest_hash,
            ):
                raise ValueError("composition selected predecessor chain differs")
        first = selected[0][0].manifest
        if not all(
            _same(getattr(after.manifest, field), getattr(first, field))
            for field in ("account", "account_origin", "opening_evidence")
        ):
            raise ValueError("composition changed first account")
        expected_continuity = {}
        for owner, _ in selected:
            for row in owner.manifest.continuity:
                if row.id in expected_continuity and not _same(expected_continuity[row.id], row):
                    raise ValueError("selected continuity conflicts")
                expected_continuity[row.id] = row
        if not _same({row.id: row for row in after.manifest.continuity}, expected_continuity):
            raise ValueError("composition reset represented continuity")
    for index, (placement, (owner, review)) in enumerate(
        zip(
            value.placements,
            selected,
            strict=True,
        )
    ):
        owner_index = index if value.operation == "CREATE_SINGLE" else len(owner.items) - 1
        proof = review.proofs[owner_index]
        if (
            placement.owner_binding,
            placement.owner_revision,
            placement.owner_review_revision,
            placement.owner_review_hash,
            placement.owner_manifest_hash,
            placement.owner_proof_hash,
        ) != (
            proof.binding,
            owner.revision,
            owner.review_revision,
            review.evidence_hash,
            owner.manifest.manifest_hash,
            proof.evidence_hash,
        ):
            raise ValueError("lineage placement differs from selected container own review/proof")
        leaf = proof.reuse_ref
        expected_leaf = (
            (proof.binding, proof.evidence_hash, review.evidence_hash, owner.manifest.manifest_hash)
            if leaf is None
            else (
                leaf.original_owner_binding,
                leaf.original_assurance_hash,
                leaf.original_current_review_hash,
                leaf.original_manifest_hash,
            )
        )
        if (
            placement.leaf_owner_binding,
            placement.leaf_assurance_hash,
            placement.leaf_current_review_hash,
            placement.leaf_manifest_hash,
        ) != expected_leaf:
            raise ValueError("lineage changed selected proof original leaf identities")
        item = after.items[index]
        binding = placement.owner_binding
        if (
            item.source.source_id,
            item.source.binding_hash,
            item.candidate_revision,
            item.candidate.candidate_hash,
            item.mapping.evidence_hash,
        ) != (
            binding.source_id,
            binding.source_binding_hash,
            binding.candidate_revision,
            binding.candidate_hash,
            binding.review_evidence_hash,
        ):
            raise ValueError("lineage output candidate differs from selected owner")
    expected_auxiliaries, expected_inputs = {}, {}
    for owner, _ in owners:
        for rows, expected, key in (
            (owner.auxiliary_sources, expected_auxiliaries, lambda row: row.source.source_id),
            (owner.inputs, expected_inputs, lambda row: row.evidence_key),
        ):
            for row in rows:
                identity = key(row)
                if identity in expected and not _same(expected[identity], row):
                    raise ValueError("selected original dependencies conflict")
                expected[identity] = row
    if value.operation == "CREATE_SINGLE":
        for row in command.auxiliary_sources:
            identity = row.source.source_id
            if identity in expected_auxiliaries and not _same(expected_auxiliaries[identity], row):
                raise ValueError("explicit auxiliary conflicts with selected parent")
            expected_auxiliaries[identity] = row
    if not _same(
        {row.source.source_id: row for row in after.auxiliary_sources}, expected_auxiliaries
    ) or not _same({row.evidence_key: row for row in after.inputs}, expected_inputs):
        raise ValueError("lineage changed exact original source/input dependencies")
    return content_bytes(value)


def _decode_sidecar(encoded, model, encode, arguments):
    if type(encoded) is not bytes:
        raise ValueError("codec requires UTF-8 bytes")
    try:
        text = encoded.decode("utf-8")
    except UnicodeError as error:
        raise ValueError("invalid UTF-8") from error
    _parse_document(text, limit=FILE_BYTES)
    value = model.model_validate_json(text)
    if encode(value, **arguments) != encoded:
        raise ValueError("noncanonical sidecar bytes")
    return value


def decode_synthetic_human(encoded: bytes, **arguments):
    return _decode_sidecar(
        encoded, _values.Schema10HumanOperation, encode_synthetic_human, arguments
    )


def decode_synthetic_review(encoded: bytes, **arguments):
    return _decode_sidecar(
        encoded, _values.Schema10ReviewReceipt, encode_synthetic_review, arguments
    )


def decode_synthetic_lineage(encoded: bytes, **arguments):
    return _decode_sidecar(encoded, _values.Schema10Lineage, encode_synthetic_lineage, arguments)
