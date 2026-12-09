"""Stage5 obligations commit context."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def commit_context(_owner, root: Path, *, operation_id: str, _held_scopes: set[str] | None):
    """Initial apply admission context for shared _b_route_commit.execute."""
    root = Path(root).resolve()
    envelope = _owner.journal.read_operation(root, operation_id=operation_id)
    _owner._require(
        envelope["schema_version"] == _owner.OPERATION_SCHEMA and envelope["state"] == "reserved",
        "reserved stage5_obligations operation",
        operation_id,
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )
    saved_public_sync = None
    if envelope["frozen"]["binding_meta"]["has_public_changes"]:
        pub_doc = _owner.validate_public_sync_local(root, envelope)
        _owner._require(
            pub_doc is not None and pub_doc["phase"] in ("applied", "complete"),
            "applied public-sync-journal.json before formal commit freeze",
            None if pub_doc is None else pub_doc["phase"],
            _owner.codec.ReasonCode.UNPUBLISHED,
            entity_id=operation_id,
            resume_ref=_owner.public_sync_paths(operation_id)[0],
        )
        assert pub_doc is not None
        saved_public_sync = pub_doc["entries"]
    request = envelope["frozen"]["request"]
    snapshot, checked_frozen, _semantics = _owner.build(
        root,
        request,
        allocations=envelope["frozen"]["allocations"],
        read_operation_id=operation_id,
        saved_public_sync=saved_public_sync,
        _held_scopes=_held_scopes,
    )
    _owner._require(
        checked_frozen["allocations"] == envelope["frozen"]["allocations"]
        and checked_frozen["scope_ids"] == envelope["frozen"]["scope_ids"]
        and checked_frozen["binding_meta"] == envelope["frozen"]["binding_meta"],
        "unchanged reserved stage5_obligations semantics before apply freeze",
        operation_id,
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
    )
    for frozen_t, checked_t in zip(envelope["frozen"]["targets"], checked_frozen["targets"]):
        _owner._require(
            frozen_t["path"] == checked_t["path"]
            and frozen_t["before_raw_digest"] == checked_t["before_raw_digest"]
            and frozen_t["after_raw_digest"] == checked_t["after_raw_digest"],
            "unchanged immutable targets before apply freeze",
            frozen_t["path"],
            _owner.codec.ReasonCode.INPUT_STALE,
        )
    snapshot.verify()
    yield snapshot, envelope


def verify_saved(_owner, root: Path, envelope: dict[str, Any]) -> None:
    """Re-verify saved operation envelope and public-sync state during unfinished commit/recover."""
    root = Path(root).resolve()
    _owner.journal._operation_validate(root, envelope)
    _owner.op_scope._legacy_pending(root, None)
    if envelope["frozen"]["binding_meta"]["has_public_changes"]:
        pub_doc = _owner.validate_public_sync_local(root, envelope)
        _owner._require(
            pub_doc is not None and pub_doc["phase"] in ("applied", "complete"),
            "applied or complete public-sync-journal.json during commit step",
            None if pub_doc is None else pub_doc["phase"],
            _owner.codec.ReasonCode.PENDING,
            entity_id=envelope["operation_id"],
            resume_ref=_owner.public_sync_paths(envelope["operation_id"])[0],
        )
        assert pub_doc is not None
        for entry in pub_doc["entries"]:
            actual = _owner._read_bytes(root, entry["path"])
            assert actual is not None
            _owner._require(
                _owner.codec.raw_digest(actual) == entry["after_sha256"],
                entry["after_sha256"],
                _owner.codec.raw_digest(actual),
                _owner.codec.ReasonCode.INPUT_STALE,
                entity_id=entry["path"],
                resume_ref=entry["path"],
            )
