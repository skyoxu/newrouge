"""Chapter4 binding commit context."""

from __future__ import annotations

from pathlib import Path


def commit_context(_owner, root: Path, *, operation_id: str, _held_scopes: set[str] | None):
    """Initial apply admission context for shared _b_route_commit.execute."""
    root = Path(root).resolve()
    envelope = _owner.journal.read_operation(root, operation_id=operation_id)
    _owner._require(
        envelope["schema_version"] == _owner.OPERATION_SCHEMA and envelope["state"] == "reserved",
        "reserved chapter4_binding operation",
        operation_id,
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )
    saved_public_sync = None
    if envelope["frozen"]["refinement"]["has_public_changes"]:
        pub_doc = _owner.validate_public_sync_local(root, envelope)
        _owner._require(
            pub_doc is not None and pub_doc["phase"] in ("applied", "complete"),
            "applied public-sync-journal.json before formal commit freeze",
            None if pub_doc is None else pub_doc["phase"],
            _owner.codec.ReasonCode.UNPUBLISHED,
            entity_id=operation_id,
            resume_ref=_owner.public_sync_paths(operation_id)[0],
        )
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
        and checked_frozen["refinement"] == envelope["frozen"]["refinement"],
        "unchanged reserved chapter4_binding semantics before apply freeze",
        operation_id,
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
    )
    for frozen_t, checked_t in zip(envelope["frozen"]["targets"], checked_frozen["targets"]):
        _owner._require(
            frozen_t["path"] == checked_t["path"]
            and frozen_t["verification_mode"] == checked_t["verification_mode"],
            "same target sequence before apply freeze",
            frozen_t["path"],
            _owner.codec.ReasonCode.INPUT_STALE,
        )
        if frozen_t["verification_mode"] == "immutable_bytes":
            _owner._require(
                frozen_t["before_raw_digest"] == checked_t["before_raw_digest"]
                and frozen_t["after_raw_digest"] == checked_t["after_raw_digest"],
                "unchanged immutable targets before apply freeze",
                frozen_t["path"],
                _owner.codec.ReasonCode.INPUT_STALE,
            )
        else:
            _owner._require(
                frozen_t["before_projection_digest"] == checked_t["before_projection_digest"]
                and frozen_t["after_projection_digest"] == checked_t["after_projection_digest"],
                "unchanged triplet definition projection before apply freeze",
                frozen_t["path"],
                _owner.codec.ReasonCode.INPUT_STALE,
            )
    snapshot.verify()
    yield snapshot, envelope
