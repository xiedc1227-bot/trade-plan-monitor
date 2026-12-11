"""Private Schema10 SQLite registration and scoped semantic replays.

The caller owns one connection and its transaction. Reads perform no DDL. Every
read checks the reachable local registration graph, including historical operation
responses; this is storage integrity, not proof regeneration or recursive legacy
leaf authentication. No path, service, provider or production admission is opened.
"""

import sqlite3
from dataclasses import dataclass
from uuid import uuid4

from pydantic import TypeAdapter

from trade_plan_monitor.ai.source_candidate_models import (
    CandidateBinding,
    PrefixAssuranceRef,
    SourceCandidateAssurance,
)
from trade_plan_monitor.ai.source_human_initial_assurance import (
    _assess_schema10_human_initial_current,
)
from trade_plan_monitor.ai.source_reuse_assurance import build_reuse_alias
from trade_plan_monitor.backtest import schema10_preparation_codec as codec
from trade_plan_monitor.backtest import schema10_preparation_models as models
from trade_plan_monitor.backtest.models import StableIdentifier
from trade_plan_monitor.backtest.preparation_assurance_store import PreparationInputEvidence
from trade_plan_monitor.backtest.schema10_initial_derivation import (
    InitialDerivationCheckpoint,
    InitialDerivationVerification,
    _regenerate_initial_assurance,
    verify_schema10_initial_derivation,
)
from trade_plan_monitor.backtest.schema10_update_derivation import (
    UpdateDerivationCheckpoint,
    UpdateDerivationVerification,
    _regenerate_update_assurance,
    verify_schema10_update_derivation,
)
from trade_plan_monitor.domain.daily_hash import daily_hash

_IDENTIFIER = TypeAdapter(StableIdentifier)
_DOMAIN = "schema10-preparation-store-v1"
_META = "schema10_preparation_metadata"
_RECORD = "schema10_preparation"
_OPERATION = "schema10_preparation_idempotency"
_EVIDENCE = "schema10_preparation_evidence"
_SCHEMA = {
    _META: f"CREATE TABLE {_META} (singleton INTEGER PRIMARY KEY CHECK(singleton=1),"
    "domain TEXT NOT NULL,schema_version INTEGER NOT NULL)",
    _RECORD: f"CREATE TABLE {_RECORD} (preparation_id TEXT PRIMARY KEY NOT NULL,"
    "document_json TEXT NOT NULL)",
    _OPERATION: f"CREATE TABLE {_OPERATION} (command_id TEXT PRIMARY KEY NOT NULL,"
    "request_hash TEXT NOT NULL,command_json TEXT NOT NULL,"
    "response_json TEXT NOT NULL) WITHOUT ROWID",
    _EVIDENCE: f"CREATE TABLE {_EVIDENCE} (evidence_key TEXT PRIMARY KEY NOT NULL,"
    "preparation_id TEXT NOT NULL,kind TEXT NOT NULL,payload_json TEXT NOT NULL,"
    "evidence_hash TEXT NOT NULL) WITHOUT ROWID",
}
_COMMANDS = {
    "schema10-preparation-create-v1": models.Schema10CreateCommand,
    "schema10-preparation-candidate-command-v1": models.Schema10CandidateCommand,
    "schema10-preparation-correct-v1": models.Schema10CorrectCommand,
    "schema10-preparation-review-command-v1": models.Schema10ReviewCommand,
    "schema10-preparation-compose-v1": models.Schema10ComposeCommand,
}
_KINDS = {
    "INPUT": PreparationInputEvidence,
    "HUMAN_OPERATION": models.Schema10HumanOperation,
    "REVIEW": models.Schema10ReviewReceipt,
    "LINEAGE": models.Schema10Lineage,
}
Schema10Command = (
    models.Schema10CreateCommand | models.Schema10CandidateCommand
    | models.Schema10CorrectCommand | models.Schema10ReviewCommand | models.Schema10ComposeCommand
)


def _guards():
    result = {}
    for table, key in ((_META, "singleton"), (_OPERATION, "command_id"),
                       (_EVIDENCE, "evidence_key")):
        for action in ("INSERT", "UPDATE", "DELETE"):
            name = f"{table}_{action.lower()}_immutable"
            condition = ""
            if action == "INSERT" and table != _META:
                condition = f" WHEN EXISTS(SELECT 1 FROM {table} WHERE {key}=NEW.{key})"
            result[name] = (
                f"CREATE TRIGGER {name} BEFORE {action} ON {table}{condition} "
                "BEGIN SELECT RAISE(ABORT,'Schema10 registration is immutable'); END"
            )
    return result


_GUARDS = _guards()


class Schema10StoreIntegrityError(ValueError):
    """The isolated store cannot establish its local storage relationships."""


@dataclass(frozen=True)
class SyntheticPredecessor:
    """Transaction-local registered evidence for an exact selected owner.

    The record includes its exact manifest; the review includes its complete
    stored proofs. The caller must use the explicit semantic read if proof
    regeneration is required; this value alone does not establish it.
    This bundle grants no ACTUAL_SOURCE or production admission.
    """

    record: models.Schema10PreparationRecord
    review: models.Schema10ReviewReceipt
    creation_lineage: models.Schema10Lineage | None
    review_command: models.Schema10ReviewCommand
    review_response: models.Schema10OperationResponse


@dataclass(frozen=True)
class SyntheticComposition:
    """An exact synthetic composition and its regenerated consumer proof aliases."""

    record: models.Schema10PreparationRecord
    lineage: models.Schema10Lineage
    proofs: tuple[SourceCandidateAssurance, ...]


def _fail(message):
    raise Schema10StoreIntegrityError(message)


def initialize_schema10_store(connection: sqlite3.Connection) -> None:
    """Explicitly initialize only an empty caller-owned disposable SQLite store.

    Initialization owns its short transaction; it never upgrades an existing DB.
    Registration and reads subsequently require a transaction owned by the caller.
    """
    if connection.in_transaction:
        raise ValueError("initialization requires no active transaction")
    connection.execute("BEGIN IMMEDIATE")
    try:
        if connection.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone():
            _fail("initialization requires an empty isolated store")
        for sql in _SCHEMA.values():
            connection.execute(sql)
        connection.execute(f"INSERT INTO {_META} VALUES (1,?,1)", (_DOMAIN,))
        for sql in _GUARDS.values():
            connection.execute(sql)
        _schema(connection)
        connection.execute("COMMIT")
    except BaseException:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise


def _schema(connection):
    if any(row[0].casefold() in _SCHEMA for row in connection.execute(
        "SELECT name FROM temp.sqlite_schema"
    )):
        _fail("temporary object shadows a fixed store table")
    objects = {(row[0], row[1]): row[2] for row in connection.execute(
        "SELECT type,name,sql FROM main.sqlite_schema WHERE name NOT LIKE 'sqlite_%'"
    )}
    expected = {("table", key): value for key, value in _SCHEMA.items()}
    expected.update({("trigger", key): value for key, value in _GUARDS.items()})
    if objects != expected or [tuple(row) for row in connection.execute(
        f"SELECT singleton,domain,schema_version FROM {_META}"
    )] != [(1, _DOMAIN, 1)]:
        _fail("unsupported or damaged Schema10 store schema/tag/guards")


def _typed(text, model):
    if type(text) is not str:
        _fail("SQL JSON projection must be TEXT")
    models._parse_document(text, limit=models.FILE_BYTES)
    value = model.model_validate_json(text)
    # model_validate_json just cloned and fully validated the persisted bytes.
    # No caller can mutate this transaction-local value before this comparison.
    if _validated_bytes(value) != text.encode("utf-8"):
        _fail("stored JSON is not canonical typed bytes")
    return value


def _validated_bytes(value):
    """Serialize only fresh private SQL clones, never mutable caller inputs."""
    return models.canonical_json(value).encode("utf-8")


def _key(kind, **values):
    domains = {
        "INPUT": "preparation-input-evidence-key-v1",
        "HUMAN_OPERATION": "schema10-preparation-human-key-v1",
        "REVIEW": "schema10-preparation-review-key-v1",
        "LINEAGE": "schema10-preparation-lineage-key-v1",
    }
    return daily_hash(domains[kind], values)


def _preserve_parent_manifest(parent, child):
    for field in ("account", "account_origin", "opening_evidence"):
        if models.canonical_json(getattr(child, field)) != models.canonical_json(
            getattr(parent, field)
        ):
            _fail("dependent manifest changed exact parent account")
    continuity = {entry.id: entry for entry in child.continuity}
    if any(entry.id not in continuity or _validated_bytes(entry) != (
        _validated_bytes(continuity[entry.id])
    ) for entry in parent.continuity):
        _fail("dependent manifest dropped or changed parent continuity")


def _verify_prefix_aliases(proofs, lineage, parent_review, parent_manifest_hash):
    if len(proofs) <= len(lineage.placements):
        _fail("dependent review lacks new tail proof")
    for proof, placement in zip(proofs, lineage.placements, strict=False):
        alias = proof.reuse_ref
        if alias is None or (
            alias.original_owner_binding, alias.original_assurance_hash,
            alias.original_current_review_hash, alias.original_manifest_hash,
            alias.lineage_hash,
        ) != (
            placement.leaf_owner_binding, placement.leaf_assurance_hash,
            placement.leaf_current_review_hash, placement.leaf_manifest_hash,
            lineage.evidence_hash,
        ):
            _fail("dependent prefix proof changed registered creation leaf")
        original = parent_review.proofs[placement.owner_binding.item_index]
        expected = build_reuse_alias(
            original, binding=proof.binding, prefix=proof.prefix,
            lineage_hash=lineage.evidence_hash, current_review_hash=parent_review.evidence_hash,
            manifest_hash=parent_manifest_hash,
        )
        if _validated_bytes(expected) != _validated_bytes(proof):
            _fail("dependent prefix proof changed selected owner's native proof")


class _Snapshot:
    """One transaction-local check; no persistent cache or selected trust roots."""

    def __init__(self, connection, preparation_id, *, command_id=None, evidence_key=None,
                 actual_initial=False):
        _schema(connection)
        evidence_class = "ACTUAL_SOURCE" if actual_initial else "SYNTHETIC_CONTRACT"
        admission = "actual initial" if actual_initial else "synthetic"
        encode_response = (codec._encode_actual_initial_response if actual_initial
                           else codec.encode_synthetic_response)
        self.records, self.operations, self.history, self.evidence = {}, {}, {}, {}
        self.review_floors, self.latest_review_revisions = {}, {}
        self.verified_review_proofs = {}
        pending, queue, seen = [], [preparation_id], set()
        while queue:
            target = queue.pop()
            if target in seen:
                continue
            seen.add(target)
            if len(seen - {None}) > 512:
                _fail("reachable preparation node limit")
            row = connection.execute(
                f"SELECT preparation_id,document_json FROM {_RECORD} WHERE preparation_id=?",
                (target,),
            ).fetchone()
            if row is not None:
                record = _typed(row[1], models.Schema10PreparationRecord)
                if row[0] != record.preparation_id or (
                    record.evidence_class != evidence_class
                ):
                    _fail(f"record SQL identity or {admission} admission differs")
                self.records[target] = record
                queue.extend(entry.preparation_id for entry in record.inputs)
            # The frozen operation table has no preparation_id projection. Safe
            # JSON predicates discover this owner's slots without decoding any
            # unrelated documents; exact command-id lookup also checks damaged
            # slots whose owner JSON no longer resolves.
            rows = connection.execute(
                f"SELECT command_id,request_hash,command_json,response_json FROM {_OPERATION} "
                "WHERE CASE WHEN json_valid(command_json) THEN "
                "json_extract(command_json,'$.preparation_id') END=? OR "
                "CASE WHEN json_valid(response_json) THEN "
                "json_extract(response_json,'$.record.preparation_id') END=? OR command_id=? OR "
                "CASE WHEN json_valid(response_json) THEN "
                "json_extract(response_json,'$.command_id') END=?",
                (target, target, command_id, command_id),
            )
            for identifier, request_hash, command_json, response_json in rows:
                if identifier in self.operations:
                    continue
                if type(command_json) is not str:
                    _fail("command SQL projection must be TEXT")
                raw = models._parse_document(command_json, limit=models.DOCUMENT_BYTES)
                model = _COMMANDS.get(raw.get("schema_version")) if isinstance(raw, dict) else None
                if model is None:
                    _fail("unknown new command version")
                command = _typed(command_json, model)
                response = _typed(response_json, models.Schema10OperationResponse)
                if (identifier, request_hash) != (response.command_id, command.request_hash):
                    _fail("operation SQL identity/request hash differs")
                slot = (response.record.preparation_id, response.record.revision)
                if slot in self.history:
                    _fail("multiple operations claim the same record revision")
                self.history[slot] = response
                self.operations[identifier] = (command, response)
                pending.append((command, response))
                queue.extend((command.preparation_id, response.record.preparation_id))
                if isinstance(command, models.Schema10CreateCommand) and command.reviewed_base:
                    queue.append(command.reviewed_base.preparation_id)
                elif isinstance(command, models.Schema10ComposeCommand):
                    queue.extend(reference.preparation_id for reference in command.plans)
            for key, owner, kind, payload, evidence_hash in connection.execute(
                "SELECT evidence_key,preparation_id,kind,payload_json,evidence_hash "
                f"FROM {_EVIDENCE} "
                "WHERE preparation_id=? OR evidence_key=?", (target, evidence_key),
            ):
                if key in self.evidence:
                    continue
                if kind not in _KINDS:
                    _fail("unknown finite evidence kind")
                value = _typed(payload, _KINDS[kind])
                if (key, owner, kind, evidence_hash) != (
                    value.evidence_key, value.preparation_id, value.kind, value.evidence_hash
                ):
                    _fail("evidence SQL projection differs from signed payload")
                self.evidence[key] = value
                queue.append(owner)
        for command, response in sorted(pending, key=lambda pair: pair[1].record.revision):
            record = response.record
            before = None if record.revision == 1 else self.history.get(
                (record.preparation_id, record.revision - 1)
            )
            if record.revision > 1 and before is None:
                _fail("operation lacks its registered predecessor")
            before = None if before is None else before.record
            floor = None
            if response.operation == "REVIEW_AND_FREEZE":
                floor = self.latest_review_revisions.get(record.preparation_id, 0)
                self.review_floors[response.command_id] = floor
            encode_response(
                response, expected_hash=response.response_hash, command=command,
                context=before,
                expected_context_bytes=None if before is None else _validated_bytes(before),
                previous_review_revision=floor,
            )
            if floor is not None:
                receipt = self.evidence.get(_key(
                    "REVIEW", preparation_id=record.preparation_id,
                    review_revision=record.review_revision,
                ))
                if type(receipt) is not models.Schema10ReviewReceipt:
                    _fail("historical review lacks its registered immutable receipt")
                if (
                    receipt.preparation_id, receipt.command_id, receipt.command_request_hash,
                    receipt.response_hash, receipt.previous_revision, receipt.reviewed_revision,
                    receipt.review_revision,
                ) != (
                    record.preparation_id, response.command_id, command.request_hash,
                    response.response_hash, before.revision, record.revision,
                    record.review_revision,
                ):
                    _fail("historical review receipt differs from its registered operation")
                # Nonreviewed records intentionally reset their current marker to
                # zero; only this exact historical operation/receipt advances it.
                # Full linked sidecar checks below must pass before any snapshot
                # or derived floor is available to registration/public reads.
                self.latest_review_revisions[record.preparation_id] = record.review_revision
            current = self.records.get(record.preparation_id)
            if current is None or record.revision > current.revision:
                _fail("operation registration has no corresponding current record")
        for record in self.records.values():
            latest = self.history.get((record.preparation_id, record.revision))
            if latest is None or (
                _validated_bytes(record) != _validated_bytes(latest.record)
            ):
                _fail("current record differs from its registered operation response")
        self._relationships()

    def _response(self, value):
        pair = self.operations.get(value.command_id)
        if pair is None:
            _fail("sidecar lacks registered operation")
        command, response = pair
        before = self.history.get((value.preparation_id, response.record.revision - 1))
        return command, response, None if before is None else before.record

    def _selected_owner(self, preparation_id):
        """Resolve own current evidence; the snapshot authenticates all links.

        The caller checks its contextual manifest reference. Lineage's codec also
        checks selection order, placements, timestamps and full selected proofs.
        """
        owner = self.records.get(preparation_id)
        if owner is None or owner.workflow != "SINGLE" or owner.status != "REVIEWED" or (
            owner.review is None or owner.manifest is None or owner.review_revision < 1
        ):
            _fail("selected owner is not the registered current reviewed SINGLE")
        receipt = self.evidence.get(_key(
            "REVIEW", preparation_id=owner.preparation_id,
            review_revision=owner.review_revision,
        ))
        if type(receipt) is not models.Schema10ReviewReceipt:
            _fail("selected owner lacks its own registered review")
        return owner, receipt

    def _dependent_review(self, response, receipt, lineage):
        """Check this historical response, even when the current record differs."""
        if lineage.operation != "CREATE_SINGLE":
            _fail("dependent review lacks SINGLE creation lineage")
        parent_id = lineage.command().reviewed_base.preparation_id
        parent = self.records.get(parent_id)
        if parent is None or parent.manifest is None:
            _fail("dependent review lacks registered selected parent manifest")
        parent_review = self.evidence.get(_key(
            "REVIEW", preparation_id=parent_id, review_revision=parent.review_revision,
        ))
        if type(parent_review) is not models.Schema10ReviewReceipt:
            _fail("dependent review lacks registered selected parent review")
        _preserve_parent_manifest(parent.manifest, response.record.manifest)
        _verify_prefix_aliases(
            receipt.proofs, lineage, parent_review, parent.manifest.manifest_hash,
        )

    def _selected_reference(self, reference):
        owner, receipt = self._selected_owner(reference.preparation_id)
        if owner.manifest.manifest_hash != reference.manifest_hash:
            _fail("selected predecessor reference differs from current manifest")
        return owner, receipt

    def _relationships(self):
        required = set()
        graph = {}
        for command, response in self.operations.values():
            record = response.record
            for entry in record.inputs:
                stored = self.evidence.get(entry.evidence_key)
                if stored is None or _validated_bytes(stored) != _validated_bytes(entry):
                    _fail("record input is absent or substituted in immutable registration")
            if isinstance(command, models.Schema10CandidateCommand) and command.input is not None:
                required.add(command.input.evidence_key)
            if response.operation == "CORRECT_ITEM":
                required.add(_key("HUMAN_OPERATION", preparation_id=record.preparation_id,
                                  item_index=command.item_index, after_revision=record.revision))
            if response.operation == "REVIEW_AND_FREEZE":
                required.add(_key("REVIEW", preparation_id=record.preparation_id,
                                  review_revision=record.review_revision))
            if response.operation == "COMPOSE_REVIEWED" or (
                response.operation == "CREATE_SINGLE" and command.reviewed_base is not None
            ):
                required.add(_key("LINEAGE", preparation_id=record.preparation_id))
        for value in self.evidence.values():
            if isinstance(value, models.Schema10InitialInput):
                if value.evidence_key not in required:
                    _fail("input has no owned producer command registration")
                continue
            command, response, before = self._response(value)
            arguments = dict(
                expected_key=value.evidence_key, expected_hash=value.evidence_hash,
                response=response, expected_response_hash=response.response_hash,
            )
            if isinstance(value, models.Schema10Lineage):
                references = (command.reviewed_base,) if value.operation == "CREATE_SINGLE" else (
                    command.plans
                )
                owners, reviews = [], []
                graph[value.preparation_id] = [ref.preparation_id for ref in references]
                for reference in references:
                    owner, receipt = self._selected_owner(reference.preparation_id)
                    owners.append(owner)
                    reviews.append(receipt)
                codec.encode_synthetic_lineage(
                    value, **arguments, selected_records=owners,
                    expected_selected_bytes=[_validated_bytes(owner) for owner in owners],
                    selected_reviews=reviews,
                    expected_selected_review_hashes=[review.evidence_hash for review in reviews],
                )
                current = self.records[value.preparation_id]
                if value.operation == "CREATE_SINGLE" and current.manifest is not None:
                    _preserve_parent_manifest(owners[0].manifest, current.manifest)
            else:
                arguments.update(context=before, expected_context_bytes=(
                    None if before is None else _validated_bytes(before)
                ), previous_review_revision=self.review_floors.get(response.command_id))
                if isinstance(value, models.Schema10HumanOperation):
                    checkpoints = [row for row in self.evidence.values() if (
                        type(row) is models.Schema10HumanOperation
                        and row.preparation_id == value.preparation_id
                        and row.item_index == value.item_index
                        and row.after_revision <= value.before_revision
                        and (row.after_candidate_revision, row.after_candidate_hash,
                             row.after_evidence_hash) == (
                            value.before_candidate_revision, value.before_candidate_hash,
                            value.before_evidence_hash,
                        )
                    )]
                    actual_previous = max(checkpoints, key=lambda row: row.after_revision,
                                          default=None)
                    if value.previous_human_ref != (
                        None if actual_previous is None else actual_previous.evidence_hash
                    ):
                        _fail("human operation changed its registered previous checkpoint")
                    prior = None
                    if value.previous_human_ref is not None:
                        matches = [row for row in self.evidence.values() if (
                            type(row) is models.Schema10HumanOperation
                            and row.evidence_hash == value.previous_human_ref
                        )]
                        if len(matches) != 1:
                            _fail("previous human operation is not uniquely registered")
                        prior = matches[0]
                    codec.encode_synthetic_human(
                        value, **arguments, previous_human=prior,
                        expected_previous_hash=value.previous_human_ref,
                    )
                else:
                    codec.encode_synthetic_review(value, **arguments, command=command)
                    if response.record.reviewed_base is not None:
                        lineage = self.evidence.get(_key(
                            "LINEAGE", preparation_id=value.preparation_id,
                        ))
                        if type(lineage) is not models.Schema10Lineage:
                            _fail("dependent review lacks creation lineage")
                        self._dependent_review(response, value, lineage)
                    for proof in value.proofs:
                        for owner in proof.owners:
                            if owner.origin != "HUMAN":
                                continue
                            matches = [row for row in self.evidence.values() if (
                                type(row) is models.Schema10HumanOperation
                                and row.evidence_hash == owner.human_receipt_hash
                                and row.source.source_id == owner.source_id
                                and row.source.binding_hash == owner.source_binding_hash
                            )]
                            if len(matches) != 1:
                                _fail("HUMAN proof owner lacks registered operation")
                            human = matches[0]
                            required.add(human.evidence_key)
                            if owner.source_id == proof.binding.source_id:
                                original = proof.reuse_ref
                                expected = proof.binding if original is None else (
                                    original.original_owner_binding
                                )
                                if human.assessment_binding != expected or (
                                    original is None and (human.prefix != proof.prefix
                                                         or human.parent_hash != proof.parent_hash)
                                ):
                                    _fail("HUMAN proof owner differs from registered checkpoint")
        if required != set(self.evidence):
            _fail("mandatory sidecar is absent or an unrelated sidecar was registered")
        # Bound local selected-owner traversal. Legacy reuse leaves remain unverified.
        def visit(identifier, active, seen):
            if identifier in active or len(active) >= 256:
                _fail("selected-owner cycle or depth limit")
            if identifier in seen:
                return
            seen.add(identifier)
            if len(seen) > 512:
                _fail("selected-owner node limit")
            for parent in graph.get(identifier, ()):
                visit(parent, active | {identifier}, seen)
        for identifier in graph:
            visit(identifier, set(), set())


class Schema10PreparationStore:
    """Typed local reads and atomic private synthetic registration.

    Structural reads check SQL projections, operation history, mandatory evidence
    and current owner relationships. Explicit regeneration replays native proofs
    against the same snapshot. Missing optional evidence is None; missing required
    data rejects.
    """

    def __init__(self, connection: sqlite3.Connection):
        self._connection = connection
        _schema(connection)

    def _snapshot(self, preparation_id, *, command_id=None, evidence_key=None,
                  actual_initial=False):
        if not self._connection.in_transaction:
            raise ValueError("caller-owned transaction required")
        try:
            return _Snapshot(self._connection, preparation_id, command_id=command_id,
                             evidence_key=evidence_key, actual_initial=actual_initial)
        except (ValueError, TypeError, sqlite3.DatabaseError) as error:
            if isinstance(error, Schema10StoreIntegrityError):
                raise
            raise Schema10StoreIntegrityError(
                "invalid Schema10 stored content/relationships"
            ) from error

    def read_schema10_record(self, preparation_id: str) -> models.Schema10PreparationRecord:
        preparation_id = _IDENTIFIER.validate_python(preparation_id)
        value = self._snapshot(preparation_id).records.get(preparation_id)
        if value is None:
            raise KeyError(preparation_id)
        return value

    def read_schema10_operation(
        self, command_id: str,
    ) -> tuple[Schema10Command, models.Schema10OperationResponse]:
        command_id = _IDENTIFIER.validate_python(command_id)
        value = self._snapshot(None, command_id=command_id).operations.get(command_id)
        if value is None:
            raise KeyError(command_id)
        return value

    def _read_evidence(self, kind, **identity):
        _IDENTIFIER.validate_python(identity["preparation_id"])
        for field in ("item_index", "after_revision", "review_revision"):
            if field in identity:
                adapter = TypeAdapter(models.Index if field == "item_index" else models.Rev)
                adapter.validate_python(identity[field])
        if "attempt_id" in identity:
            _IDENTIFIER.validate_python(identity["attempt_id"])
        key = _key(kind, **identity)
        value = self._snapshot(identity["preparation_id"], evidence_key=key).evidence.get(key)
        if value is not None and type(value) is not _KINDS[kind]:
            _fail("evidence key resolves to another finite kind")
        return value

    def read_schema10_input(
        self, preparation_id: str, item_index: int, attempt_id: str,
    ) -> PreparationInputEvidence | None:
        return self._read_evidence("INPUT", preparation_id=preparation_id,
                                   item_index=item_index, attempt_id=attempt_id)

    def read_actual_initial_input(
        self, preparation_id: str, *, checkpoint: InitialDerivationCheckpoint,
    ) -> models.Schema10InitialInput:
        """Read the current initial INPUT using independently retained capture pins."""
        item, evidence = self._actual_initial_input(preparation_id)
        self._verify_actual_initial_input(item, evidence, checkpoint=checkpoint)
        return evidence

    def _verify_actual_initial_input(self, item, evidence, *, checkpoint):
        verify_schema10_initial_derivation(item, evidence, checkpoint=checkpoint)

    def regenerate_actual_initial_assurance(
        self, preparation_id: str, *, checkpoint: InitialDerivationCheckpoint,
    ) -> SourceCandidateAssurance:
        """Rebuild initial source and ownership proof without admitting a review."""
        item, evidence = self._actual_initial_input(preparation_id)
        return _regenerate_initial_assurance(item, evidence, checkpoint=checkpoint)

    def _actual_initial_input(
        self, preparation_id: str,
    ) -> tuple[models.Schema10Item, models.Schema10InitialInput]:
        preparation_id = _IDENTIFIER.validate_python(preparation_id)
        snapshot = self._snapshot(preparation_id, actual_initial=True)
        _, item, evidence = self._registered_automatic_tail(snapshot, preparation_id)
        self._require_actual_attempt_owner(evidence)
        return item, evidence

    def _require_actual_attempt_owner(self, evidence):
        another_owner = self._connection.execute(
            f"SELECT 1 FROM {_EVIDENCE} e JOIN {_RECORD} r USING (preparation_id) "
            "WHERE e.preparation_id != ? AND e.kind='INPUT' "
            "AND json_extract(r.document_json,'$.evidence_class')='ACTUAL_SOURCE' "
            "AND json_extract(e.payload_json,'$.attempt_id')=? LIMIT 1",
            (evidence.preparation_id, evidence.attempt_id),
        ).fetchone()
        if another_owner is not None:
            _fail("actual initial attempt already belongs to another preparation")

    def read_schema10_human(
        self, preparation_id: str, item_index: int, after_revision: int,
    ) -> models.Schema10HumanOperation | None:
        return self._read_evidence("HUMAN_OPERATION", preparation_id=preparation_id,
                                   item_index=item_index, after_revision=after_revision)

    def read_schema10_review(
        self, preparation_id: str, review_revision: int,
    ) -> models.Schema10ReviewReceipt | None:
        return self._read_evidence("REVIEW", preparation_id=preparation_id,
                                   review_revision=review_revision)

    def read_schema10_lineage(self, preparation_id: str) -> models.Schema10Lineage | None:
        return self._read_evidence("LINEAGE", preparation_id=preparation_id)

    def reread_synthetic_predecessor(
        self, reference: models.ReviewedPlanReference,
    ) -> SyntheticPredecessor:
        """Read an exact current SINGLE selection from one authenticated snapshot.

        Requires the caller's active transaction; accepts no caller record or
        receipt and retains no snapshot across calls. All mandatory registered
        history/sidecars, including dependent creation lineage, must pass the
        existing structural checks. This is not SFP-06 semantic proof regeneration,
        recursive legacy authentication or an ACTUAL_SOURCE trusted reread.
        """
        _, selection = self._read_synthetic_selection(reference)
        return selection

    def reread_synthetic_initial_review(
        self, reference: models.ReviewedPlanReference,
    ) -> SyntheticPredecessor:
        """Verify registered initial review proofs in the caller's read transaction.

        Only a current, independent synthetic SINGLE without auxiliary sources
        is supported. The registered receipt and response and the regenerated
        proofs must agree in one snapshot. This grants no runtime authority.
        """
        snapshot, selection = self._read_synthetic_selection(reference)
        record = selection.record
        if record.reviewed_base is not None or selection.creation_lineage is not None:
            _fail("semantic reread requires an initial reviewed SINGLE without a predecessor")
        if record.auxiliary_sources:
            _fail("semantic reread does not resolve auxiliary sources")
        self._verify_reviewed_proofs(snapshot, record, selection.review, require_no_auxiliary=True)
        return selection

    def reread_synthetic_dependent_review(
        self, reference: models.ReviewedPlanReference,
    ) -> SyntheticPredecessor:
        """Verify a registered synthetic v2 successor in the caller's transaction.

        The current child and its selected ancestor chain must each match their
        reviews in one snapshot. Auxiliary sources require a separate resolver.
        This grants no runtime authority.
        """
        snapshot, selection = self._read_synthetic_selection(reference)
        record = selection.record
        lineage = selection.creation_lineage
        if record.reviewed_base is None or lineage is None or lineage.operation != "CREATE_SINGLE":
            _fail("semantic reread requires a dependent reviewed SINGLE with its own lineage")
        self._verify_reviewed_proofs(
            snapshot, record, selection.review, require_no_auxiliary=True,
        )
        return selection

    def reread_synthetic_composition_review(
        self, reference: models.ReviewedPlanReference,
    ) -> SyntheticComposition:
        """Rebuild an exact private synthetic composition in one caller-owned snapshot."""
        snapshot, record = self._read_synthetic_composition(reference)
        if record.auxiliary_sources:
            _fail("semantic reread does not resolve composition auxiliary sources")
        lineage, selections = self._composition_selections(snapshot, record)
        return self._rebuild_synthetic_composition(
            snapshot, record, lineage, selections, require_no_auxiliary=True,
        )

    def _read_synthetic_composition(self, reference):
        if type(reference) is not models.ReviewedPlanReference:
            raise ValueError("exact ReviewedPlanReference required")
        reference = models.ReviewedPlanReference(
            preparation_id=reference.preparation_id, manifest_hash=reference.manifest_hash,
        )
        snapshot = self._snapshot(reference.preparation_id)
        record = snapshot.records.get(reference.preparation_id)
        if record is None or record.workflow != "COMPOSITION" or record.status != "REVIEWED":
            _fail("selection is not the registered current reviewed COMPOSITION")
        if record.manifest.manifest_hash != reference.manifest_hash:
            _fail("selected composition reference differs from current manifest")
        return snapshot, record

    def _composition_selections(self, snapshot, record):
        if not record.items[0].independent:
            _fail("composition begins with a dependent item without its parent proof")
        lineage = snapshot.evidence.get(_key("LINEAGE", preparation_id=record.preparation_id))
        if type(lineage) is not models.Schema10Lineage or lineage.operation != "COMPOSE_REVIEWED":
            _fail("composition lacks registered COMPOSE_REVIEWED lineage")
        command, _ = snapshot.operations[lineage.command_id]
        selections = tuple(snapshot._selected_reference(command.plans[index])
                           for index in lineage.selection_order)
        return lineage, selections

    def _rebuild_synthetic_composition(
        self, snapshot, record, lineage, selections, *, require_no_auxiliary,
    ):
        proofs, prefix = [], []
        for item_index, (owner, receipt) in enumerate(selections):
            original = self._verify_reviewed_proofs(
                snapshot, owner, receipt, require_no_auxiliary=require_no_auxiliary,
            )[-1]
            alias = build_reuse_alias(
                original, binding=original.binding.model_copy(update={
                    "preparation_id": record.preparation_id, "item_index": item_index,
                }), prefix=tuple(prefix), lineage_hash=lineage.evidence_hash,
                current_review_hash=receipt.evidence_hash,
                manifest_hash=owner.manifest.manifest_hash,
            )
            proofs.append(alias)
            prefix.append(PrefixAssuranceRef(
                binding=alias.binding, assurance_hash=alias.evidence_hash,
            ))
        return SyntheticComposition(record, lineage, tuple(proofs))

    def _read_synthetic_selection(self, reference):
        if type(reference) is not models.ReviewedPlanReference:
            raise ValueError("exact ReviewedPlanReference required")
        reference = models.ReviewedPlanReference(
            preparation_id=reference.preparation_id, manifest_hash=reference.manifest_hash,
        )
        snapshot = self._snapshot(reference.preparation_id)
        record, review = snapshot._selected_reference(reference)
        command, response = snapshot.operations[review.command_id]
        lineage = snapshot.evidence.get(_key("LINEAGE", preparation_id=record.preparation_id))
        return snapshot, SyntheticPredecessor(record, review, lineage, command, response)

    def _registered_automatic_tail(self, snapshot, preparation_id):
        """Resolve only the current tail and its exact registered successful PUT input."""
        record = snapshot.records.get(preparation_id)
        if record is None:
            raise KeyError(preparation_id)
        if record.workflow != "SINGLE":
            _fail("semantic replay requires the current SINGLE")
        index = len(record.items) - 1
        tail = record.items[index]
        if (tail.status != "CANDIDATE" or tail.candidate is None or tail.mapping is None
                or tail.candidate.payload_kind == "HUMAN_REVIEW"
                or not tail.attempts or tail.attempts[-1].status != "SUCCEEDED"):
            _fail("semantic replay requires the current automatic successful tail")
        producers = [(command, response) for command, response in snapshot.operations.values()
                     if type(command) is models.Schema10CandidateCommand
                     and command.preparation_id == preparation_id and command.item_index == index]
        if not producers:
            _fail("semantic replay lacks its registered PUT_CANDIDATE")
        command, response = max(producers, key=lambda pair: pair[1].record.revision)
        attempt = tail.attempts[-1]
        key = _key("INPUT", preparation_id=preparation_id, item_index=index,
                   attempt_id=attempt.attempt_id)
        evidence = snapshot.evidence.get(key)
        if (not isinstance(evidence, models.Schema10InitialInput) or command.input is None
                or (command.attempt is not None
                    and _validated_bytes(command.attempt) != _validated_bytes(attempt))
                or _validated_bytes(command.input) != _validated_bytes(evidence)
                or _validated_bytes(response.record.items[index]) != _validated_bytes(tail)
                or not any(entry.evidence_key == key
                           and _validated_bytes(entry) == _validated_bytes(evidence)
                           for entry in record.inputs)):
            _fail("current tail lacks its exact owned registered successful input")
        item = models.Schema10Item.model_validate(
            tail.model_dump(mode="python", exclude={"status"})
        )
        return record, item, evidence

    def regenerate_synthetic_initial_assurance(
        self,
        preparation_id: str,
    ) -> SourceCandidateAssurance:
        """Regenerate initial automatic or native HUMAN proof from one current snapshot.

        Requires the caller's transaction and an independent initial index-zero
        tail. Automatic raw replay or exact native HUMAN evidence is mandatory;
        existing coverage/owner blockers remain mandatory. It grants no review,
        provider-origin, runtime or ACTUAL authority.
        """
        preparation_id = _IDENTIFIER.validate_python(preparation_id)
        snapshot = self._snapshot(preparation_id)
        record = snapshot.records.get(preparation_id)
        if record is None:
            raise KeyError(preparation_id)
        return self._initial_proof(snapshot, record)

    def _initial_proof(self, snapshot, record):
        preparation_id = record.preparation_id
        if (
            record.workflow != "SINGLE"
            or record.reviewed_base is not None
            or len(record.items) != 1
            or not record.items[0].independent
            or record.items[0].base_hash is not None
        ):
            _fail("initial proof requires exact independent index zero without base")
        human = self._registered_initial_human(snapshot, record)
        if human is not None:
            operation, binding = human
            return _assess_schema10_human_initial_current(
                record.items[0].source,
                record.items[0].mapping,
                operation.resolved_mapping,
                operation,
                binding=binding,
            )
        _, item, evidence = self._registered_automatic_tail(snapshot, preparation_id)
        return _regenerate_initial_assurance(
            item,
            evidence,
            checkpoint=InitialDerivationCheckpoint(
                preparation_id, 0, models.content_bytes(item), evidence.evidence_hash
            ),
        )

    def _registered_initial_human(self, snapshot, record):
        """Resolve the exact current correction or explicitly receipt-bound HUMAN owner."""
        item = record.items[0]
        if record.status == "REVIEWED":
            _, receipt = snapshot._selected_owner(record.preparation_id)
            proof = receipt.proofs[0]
            hashes = {owner.human_receipt_hash for owner in proof.owners if owner.origin == "HUMAN"}
            if not hashes and proof.source_assessment.origin != "HUMAN":
                return None
            if len(hashes) != 1 or None in hashes:
                _fail("current initial review lacks one explicit HUMAN owner")
            matches = [
                row
                for row in snapshot.evidence.values()
                if type(row) is models.Schema10HumanOperation
                and row.preparation_id == record.preparation_id
                and row.item_index == 0
                and row.evidence_hash in hashes
            ]
            if len(matches) != 1:
                _fail("current initial review lacks its exact registered HUMAN owner")
            operation = matches[0]
            if operation.assessment_binding != proof.binding:
                _fail("current HUMAN receipt owner differs from candidate binding")
        elif record.status == "CANDIDATE" and item.candidate.payload_kind == "HUMAN_REVIEW":
            operation = snapshot.evidence.get(
                _key(
                    "HUMAN_OPERATION",
                    preparation_id=record.preparation_id,
                    item_index=0,
                    after_revision=record.revision,
                )
            )
            if type(operation) is not models.Schema10HumanOperation or (
                operation.operation != "CORRECT_ITEM"
            ):
                _fail("current HUMAN candidate lacks its exact producing correction")
        else:
            return None
        _, response = snapshot.operations[operation.command_id]
        if (
            not operation.independent
            or operation.prefix
            or operation.parent_hash is not None
            or _validated_bytes(response.record.items[0]) != _validated_bytes(item)
        ):
            _fail("registered HUMAN operation differs from current independent initial item")
        evidence = None
        if operation.original_input_state == "PRESENT":
            evidence = snapshot.evidence.get(operation.original_input_key)
            if (
                type(evidence) is not PreparationInputEvidence
                or (
                    evidence.preparation_id,
                    evidence.item_index,
                    evidence.attempt_id,
                    evidence.evidence_hash,
                    evidence.source_binding_hash,
                    evidence.candidate_hash,
                    evidence.candidate_json,
                    evidence.inputs.evidence_hash,
                )
                != (
                    record.preparation_id,
                    0,
                    operation.attempt_id,
                    operation.original_input_hash,
                    item.source.binding_hash,
                    operation.original_candidate.candidate_hash,
                    operation.original_candidate.payload_json,
                    operation.assessment_binding.inputs_hash,
                )
                or not any(
                    _validated_bytes(row) == _validated_bytes(evidence) for row in record.inputs
                )
            ):
                _fail("HUMAN original observed input is absent or substituted")
        elif any(
            value is not None
            for value in (
                operation.original_input_key,
                operation.original_input_hash,
                operation.assessment_binding.inputs_hash,
            )
        ) or any(
            row.source_binding_hash == item.source.binding_hash
            and row.attempt_id == operation.attempt_id
            for row in record.inputs
        ):
            _fail("missing HUMAN input must retain null original input bindings")
        binding = CandidateBinding(
            preparation_id=record.preparation_id,
            item_index=0,
            source_id=item.source.source_id,
            source_revision=item.source_revision,
            source_binding_hash=item.source.binding_hash,
            candidate_revision=item.candidate_revision,
            candidate_hash=item.candidate.candidate_hash,
            review_evidence_hash=item.mapping.evidence_hash,
            attempt_id=operation.attempt_id,
            inputs_hash=None if evidence is None else evidence.inputs.evidence_hash,
            independent=True,
        )
        return operation, binding

    def regenerate_synthetic_update_assurance(
        self, preparation_id: str,
    ) -> SourceCandidateAssurance:
        """Rebuild the dependent v2 tail using exact, receipt-verified native ancestors.

        A candidate can be assessed before review. For a reviewed update the
        regenerated full proof tuple must match its own current registered receipt.
        The caller's active transaction supplies one read-only synthetic snapshot.
        """
        preparation_id = _IDENTIFIER.validate_python(preparation_id)
        snapshot = self._snapshot(preparation_id)
        record = snapshot.records.get(preparation_id)
        if record is None:
            raise KeyError(preparation_id)
        if record.reviewed_base is None or record.status not in {"CANDIDATE", "REVIEWED"}:
            _fail("update proof requires a dependent SINGLE candidate or review")
        if record.status == "REVIEWED":
            _, receipt = snapshot._selected_owner(preparation_id)
            return self._verify_reviewed_proofs(snapshot, record, receipt)[-1]
        return self._update_proofs(snapshot, record)[-1]

    def _verify_reviewed_proofs(self, snapshot, record, receipt, *, require_no_auxiliary=False):
        if require_no_auxiliary and record.auxiliary_sources:
            _fail("semantic reread does not resolve auxiliary sources in the review chain")
        key = (record.preparation_id, receipt.evidence_hash, require_no_auxiliary)
        verified = snapshot.verified_review_proofs.get(key)
        if verified is not None:
            return verified
        if record.reviewed_base is None:
            regenerated = (self._initial_proof(snapshot, record),)
        else:
            regenerated = self._update_proofs(
                snapshot, record, require_no_auxiliary=require_no_auxiliary,
            )
        if _validated_bytes(regenerated) != _validated_bytes(receipt.proofs):
            _fail("regenerated source proofs differ from the registered review receipt")
        snapshot.verified_review_proofs[key] = regenerated
        return regenerated

    def _update_proofs(self, snapshot, record, *, require_no_auxiliary=False):
        _, item, evidence = self._registered_automatic_tail(snapshot, record.preparation_id)
        owner, receipt, lineage, predecessor, checkpoint = self._registered_update_inputs(
            snapshot, record, item, evidence,
        )
        parent_proofs = self._verify_reviewed_proofs(
            snapshot, owner, receipt, require_no_auxiliary=require_no_auxiliary,
        )
        proofs, prefix = [], []
        for original in parent_proofs:
            alias = build_reuse_alias(
                original, binding=original.binding.model_copy(update={
                    "preparation_id": record.preparation_id,
                }), prefix=tuple(prefix), lineage_hash=lineage.evidence_hash,
                current_review_hash=receipt.evidence_hash,
                manifest_hash=owner.manifest.manifest_hash,
            )
            proofs.append(alias)
            prefix.append(PrefixAssuranceRef(
                binding=alias.binding, assurance_hash=alias.evidence_hash,
            ))
        tail = _regenerate_update_assurance(
            item, evidence, predecessor, checkpoint=checkpoint, verified_parent=proofs[-1],
        )
        return (*proofs, tail)

    def _registered_update_inputs(self, snapshot, record, item, evidence):
        preparation_id = record.preparation_id
        index = len(record.items) - 1
        lineage = snapshot.evidence.get(_key("LINEAGE", preparation_id=preparation_id))
        if (type(lineage) is not models.Schema10Lineage or lineage.operation != "CREATE_SINGLE"
                or lineage.command().reviewed_base != record.reviewed_base):
            _fail("update replay lacks its own exact SINGLE creation lineage")
        owner, receipt = snapshot._selected_reference(record.reviewed_base)
        if (index != len(owner.items) or item.independent
                or _validated_bytes(record.items[:index]) != _validated_bytes(owner.items)):
            _fail("update replay changed the selected current owner's complete copied prefix")
        predecessor = models.Schema10Item.model_validate(
            owner.items[-1].model_dump(mode="python", exclude={"status"})
        )
        checkpoint = UpdateDerivationCheckpoint(
            preparation_id, index, models.content_bytes(item), evidence.evidence_hash,
            models.content_bytes(predecessor),
        )
        return owner, receipt, lineage, predecessor, checkpoint

    def replay_synthetic_derivation(
        self, preparation_id: str,
    ) -> InitialDerivationVerification | UpdateDerivationVerification:
        """Replay the current automatic SINGLE tail from one registered snapshot.

        The caller owns the active transaction. No caller checkpoints or historical
        selection can replace the current record, successful PUT_CANDIDATE input,
        or exact current selected parent's own review/manifest. The result reports
        semantic correspondence only; review blockers remain blockers. This grants
        no current-review, recursive legacy-leaf, ACTUAL_SOURCE or provider authority.
        """
        preparation_id = _IDENTIFIER.validate_python(preparation_id)
        snapshot = self._snapshot(preparation_id)
        record, item, evidence = self._registered_automatic_tail(snapshot, preparation_id)
        index = len(record.items) - 1
        if record.reviewed_base is None:
            if index != 0 or not item.independent or item.base_hash is not None:
                _fail("initial replay requires exact independent index zero without base")
            return verify_schema10_initial_derivation(item, evidence, checkpoint=(
                InitialDerivationCheckpoint(preparation_id, index, models.content_bytes(item),
                                            evidence.evidence_hash)
            ))
        _, _, _, predecessor, checkpoint = self._registered_update_inputs(
            snapshot, record, item, evidence,
        )
        return verify_schema10_update_derivation(item, evidence, predecessor, checkpoint=checkpoint)

    def register_synthetic_operation(
        self, command: Schema10Command, response: models.Schema10OperationResponse, *,
        expected_request_hash: str, expected_response_hash: str, evidence=(),
    ) -> models.Schema10OperationResponse:
        """Register one pinned transition using stored predecessors and selected owners.

        An inner savepoint rolls back every write on failure, leaving the caller's
        transaction active. Exact replay returns its historic response even after
        later revisions; it never applies again. ACTUAL admission is unavailable.
        """
        return self._register_operation(
            command, response, expected_request_hash=expected_request_hash,
            expected_response_hash=expected_response_hash, evidence=evidence,
        )

    def register_actual_initial_operation(
        self, command: models.Schema10CreateCommand | models.Schema10CandidateCommand,
        response: models.Schema10OperationResponse, *, expected_request_hash: str,
        expected_response_hash: str, checkpoint: InitialDerivationCheckpoint | None = None,
    ) -> models.Schema10OperationResponse:
        """Register the isolated initial draft or its one independently pinned v13 INPUT."""
        if type(response) is not models.Schema10OperationResponse:
            raise ValueError("exact actual initial response required")
        if type(command) is models.Schema10CreateCommand:
            if checkpoint is not None:
                raise ValueError("actual initial creation does not accept an input checkpoint")
            evidence = ()
        elif type(command) is models.Schema10CandidateCommand:
            if command.input is None or type(checkpoint) is not InitialDerivationCheckpoint:
                raise ValueError("actual initial candidate requires its captured input checkpoint")
            item = models.Schema10Item.model_validate(
                response.record.items[0].model_dump(mode="python", exclude={"status"}),
            )
            self._verify_actual_initial_input(item, command.input, checkpoint=checkpoint)
            evidence = (command.input,)
        else:
            raise ValueError("actual initial input supports only CREATE_SINGLE and PUT_CANDIDATE")
        return self._register_operation(
            command, response, expected_request_hash=expected_request_hash,
            expected_response_hash=expected_response_hash, evidence=evidence, actual_initial=True,
        )

    def _register_operation(
        self, command, response, *, expected_request_hash, expected_response_hash,
        evidence, actual_initial=False,
    ):
        if type(command) not in models.COMMAND_TYPES or type(response) is not (
            models.Schema10OperationResponse
        ):
            raise ValueError("exact new command and response required")
        before = self._snapshot(command.preparation_id, command_id=response.command_id,
                                actual_initial=actual_initial)
        if actual_initial and evidence:
            self._require_actual_attempt_owner(evidence[0])
        if command.request_hash != expected_request_hash or response.response_hash != (
            expected_response_hash
        ):
            raise ValueError("independently pinned request/response identity differs")
        existing = before.operations.get(response.command_id)
        if existing is not None:
            if (models.content_bytes(existing[0]), models.content_bytes(existing[1])) != (
                models.content_bytes(command), models.content_bytes(response)
            ):
                raise ValueError("IDEMPOTENCY_CONFLICT")
            for entry in evidence:
                stored = before.evidence.get(entry.evidence_key)
                if stored is None or models.content_bytes(stored) != models.content_bytes(entry):
                    raise ValueError("IDEMPOTENCY_EVIDENCE_CONFLICT")
            return existing[1]
        previous = before.records.get(command.preparation_id)
        if response.record.revision == 1:
            if previous is not None:
                raise ValueError("PREPARATION_EXISTS")
        elif previous is None or response.record.revision != previous.revision + 1:
            raise ValueError("REVISION_CONFLICT")
        encode_response = (codec._encode_actual_initial_response if actual_initial
                           else codec.encode_synthetic_response)
        encode_response(
            response, expected_hash=expected_response_hash, command=command,
            context=previous,
            expected_context_bytes=None if previous is None else models.content_bytes(previous),
            previous_review_revision=(
                before.latest_review_revisions.get(command.preparation_id, 0)
                if type(command) is models.Schema10ReviewCommand else None
            ),
        )
        entries = tuple(evidence)
        if len({entry.evidence_key for entry in entries}) != len(entries):
            raise ValueError("duplicate evidence registration")
        for entry in entries:
            if type(entry) not in _KINDS.values() or entry.preparation_id != command.preparation_id:
                raise ValueError("new evidence must belong to this exact preparation")
            if entry.evidence_key in before.evidence:
                raise ValueError("immutable evidence already registered")
        savepoint = "schema10_" + uuid4().hex
        self._connection.execute(f"SAVEPOINT {savepoint}")
        try:
            self._connection.execute(
                f"INSERT INTO {_RECORD} VALUES (?,?) ON CONFLICT(preparation_id) "
                "DO UPDATE SET document_json=excluded.document_json",
                (command.preparation_id, models.content_bytes(response.record).decode()),
            )
            self._connection.execute(f"INSERT INTO {_OPERATION} VALUES (?,?,?,?)", (
                response.command_id, expected_request_hash, models.content_bytes(command).decode(),
                models.content_bytes(response).decode(),
            ))
            for entry in entries:
                self._connection.execute(f"INSERT INTO {_EVIDENCE} VALUES (?,?,?,?,?)", (
                    entry.evidence_key, entry.preparation_id, entry.kind,
                    models.content_bytes(entry).decode(), entry.evidence_hash,
                ))
            self._snapshot(command.preparation_id, command_id=response.command_id,
                           actual_initial=actual_initial)
        except BaseException:
            self._connection.execute(f"ROLLBACK TO {savepoint}")
            self._connection.execute(f"RELEASE {savepoint}")
            raise
        self._connection.execute(f"RELEASE {savepoint}")
        return response
