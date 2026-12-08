"""Chapter4 binding public sync cleanup."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_public_sync_commit_terminal(_owner, root, op_id, commit_intent_rel, commit_pending_rel, commit_intent_bytes, catalog_bytes):
    _owner._require(
        _owner._read_bytes(root, commit_intent_rel) == commit_intent_bytes,
        "unchanged complete commit intent before public-sync cleanup",
        commit_intent_rel,
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=op_id,
        resume_ref=commit_intent_rel,
        return_stage="4",
    )
    _owner._require(
        _owner._read_bytes(root, commit_pending_rel, optional=True) is None,
        "cleaned commit.pending.json before public-sync cleanup",
        commit_pending_rel,
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=op_id,
        resume_ref=commit_pending_rel,
        return_stage="4",
    )
    _owner._require(
        _owner._read_bytes(root, _owner.records.CATALOG_PATH) == catalog_bytes,
        "unchanged published catalog before public-sync cleanup",
        _owner.records.CATALOG_PATH,
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=op_id,
        resume_ref=_owner.records.CATALOG_PATH,
        return_stage="4",
    )


def _complete_public_sync_journal(_owner, root, op_id, journal_rel, j_doc, _recheck_commit_terminal):
    final_journal_raw: bytes | None = None
    if j_doc is not None and j_doc["phase"] != "complete":
        orig_journal_raw = _owner._read_bytes(root, journal_rel)
        complete_doc = _owner._seal_public_sync_journal({**j_doc, "phase": "complete"})
        complete_raw = _owner.projection.serialized(complete_doc)

        def _recheck_complete():
            _recheck_commit_terminal()
            _owner._require(
                _owner._read_bytes(root, journal_rel) == orig_journal_raw,
                "unchanged public-sync-journal.json before terminal completion",
                journal_rel,
                _owner.codec.ReasonCode.INPUT_STALE,
                entity_id=op_id,
                resume_ref=journal_rel,
                return_stage="4",
            )

        with _owner.op_scope.writer_boundary(root, recheck=_recheck_complete):
            _owner.commit._replace(root, journal_rel, complete_raw)
        final_journal_raw = complete_raw
    elif j_doc is not None:
        final_journal_raw = _owner._read_bytes(root, journal_rel)
    return final_journal_raw


def _remove_public_sync_marker(
    _owner,
    root,
    op_id,
    journal_rel,
    marker_path,
    expected_marker,
    pending_rel,
    final_journal_raw,
    _recheck_commit_terminal,
):
    if marker_path.exists():
        def _recheck_unlink():
            _recheck_commit_terminal()
            if final_journal_raw is not None:
                _owner._require(
                    _owner._read_bytes(root, journal_rel) == final_journal_raw,
                    "complete public-sync-journal.json before pending cleanup",
                    journal_rel,
                    _owner.codec.ReasonCode.INPUT_STALE,
                    entity_id=op_id,
                    resume_ref=journal_rel,
                    return_stage="4",
                )
            _owner._require(
                not marker_path.exists() or marker_path.read_bytes() == expected_marker,
                "exact owned public-sync.pending.json before cleanup",
                pending_rel,
            )

        with _owner.op_scope.writer_boundary(root, recheck=_recheck_unlink):
            if marker_path.exists():
                marker_path.unlink()


def finalize_public_sync_cleanup(_owner, root: Path, envelope: dict[str, Any]) -> None:
    """Mark public-sync-journal.json complete and unlink public-sync.pending.json after commit publication."""
    op_id = envelope["operation_id"]
    journal_rel, pending_rel = _owner.public_sync_paths(op_id)
    j_doc = _owner.validate_public_sync_local(root, envelope)
    marker_path = _owner.journal._operation_path(root, pending_rel)
    expected_marker = _owner.projection.serialized(
        {
            "schema_version": _owner.PUBLIC_SYNC_PENDING_SCHEMA,
            "operation_id": op_id,
            "frozen_digest": envelope["frozen_digest"],
        }
    )
    commit_intent_rel, commit_pending_rel = _owner.commit._paths(op_id)
    commit_intent_bytes = _owner._read_bytes(root, commit_intent_rel)
    catalog_bytes = _owner._read_bytes(root, _owner.records.CATALOG_PATH)

    def _recheck_commit_terminal() -> None:
        _verify_public_sync_commit_terminal(_owner,
            root, op_id, commit_intent_rel, commit_pending_rel, commit_intent_bytes, catalog_bytes,
        )

    final_journal_raw = _complete_public_sync_journal(_owner, root, op_id, journal_rel, j_doc, _recheck_commit_terminal)
    _remove_public_sync_marker(_owner,
        root, op_id, journal_rel, marker_path, expected_marker, pending_rel, final_journal_raw,
        _recheck_commit_terminal,
    )
