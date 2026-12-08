"""Chapter4 binding public sync apply."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _apply_guarded_public_sync(_owner, root_path, envelope, entries, operation_id, journal_rel, pending_rel, marker_raw):
    existing_journal = _owner.validate_public_sync_local(root_path, envelope)
    if existing_journal is not None and existing_journal["phase"] == "complete":
        for entry in entries:
            actual = _owner._read_bytes(root_path, entry["path"], optional=True)
            actual_sha = _owner.codec.raw_digest(actual) if actual is not None else None
            _owner._require(
                actual_sha == entry["after_sha256"],
                entry["after_sha256"],
                actual_sha,
                _owner.codec.ReasonCode.CONFLICT,
                entity_id=entry["path"],
                resume_ref=journal_rel,
                return_stage="4",
            )
        return {"status": "complete", "operation_id": operation_id, "entries": len(entries)}

    def _verify_all_states() -> dict[str, str | None]:
        return _check_public_sync_target_states(_owner, root_path, entries, journal_rel)

    observed_before = _verify_all_states()
    _ensure_public_sync_marker(_owner, root_path, pending_rel, marker_raw, _verify_all_states)
    existing_journal = _ensure_public_sync_intent(_owner,
        root_path, envelope, entries, operation_id, existing_journal, journal_rel, pending_rel, marker_raw,
        _verify_all_states,
    )
    _apply_public_sync_targets(_owner, root_path, entries, journal_rel, pending_rel, marker_raw)
    _verify_public_sync_applied(_owner, root_path, entries, journal_rel)
    _seal_applied_public_sync(_owner, root_path, existing_journal, entries, journal_rel, pending_rel, marker_raw)
    return {
        "status": "applied",
        "operation_id": operation_id,
        "entries": len(entries),
        "journal_ref": journal_rel,
        "pending_ref": pending_rel,
        "observed_before_count": len(observed_before),
    }


def _check_public_sync_target_states(_owner, root_path, entries, journal_rel):
    observed: dict[str, str | None] = {}
    for entry in entries:
        raw_now = _owner._read_bytes(root_path, entry["path"], optional=True)
        sha_now = _owner.codec.raw_digest(raw_now) if raw_now is not None else None
        allowed = {entry["before_sha256"], entry["after_sha256"]}
        _owner._require(
            sha_now in allowed,
            {"before": entry["before_sha256"], "after": entry["after_sha256"]},
            sha_now,
            _owner.codec.ReasonCode.CONFLICT,
            entity_id=entry["path"],
            resume_ref=journal_rel,
            return_stage="4",
        )
        observed[entry["path"]] = sha_now
    return observed


def _ensure_public_sync_marker(_owner, root_path, pending_rel, marker_raw, _verify_all_states):
    if _owner._read_bytes(root_path, pending_rel, optional=True) is None:
        def _recheck_marker():
            cur_m = _owner._read_bytes(root_path, pending_rel, optional=True)
            _owner._require(cur_m in (None, marker_raw), "absent or exact owned public-sync.pending.json", pending_rel)
            _verify_all_states()

        _owner._atomic_write_raw(root_path, pending_rel, marker_raw, recheck=_recheck_marker)
    _owner._checkpoint("public_sync_pending_durable")


def _ensure_public_sync_intent(
    _owner,
    root_path,
    envelope,
    entries,
    operation_id,
    existing_journal,
    journal_rel,
    pending_rel,
    marker_raw,
    _verify_all_states,
):
    if existing_journal is None:
        draft_journal = _owner._seal_public_sync_journal(
            {
                "schema_version": _owner.PUBLIC_SYNC_SCHEMA,
                "operation_id": operation_id,
                "frozen_digest": envelope["frozen_digest"],
                "phase": "intent",
                "entries": _owner.deepcopy(entries),
            }
        )
        draft_raw = _owner.projection.serialized(draft_journal)

        def _recheck_journal():
            _owner._require(_owner._read_bytes(root_path, pending_rel) == marker_raw, "durable public-sync.pending.json", pending_rel)
            _owner._require(_owner._read_bytes(root_path, journal_rel, optional=True) is None, "initial public-sync-journal.json", journal_rel)
            _verify_all_states()

        _owner._atomic_write_raw(root_path, journal_rel, draft_raw, recheck=_recheck_journal)
        existing_journal = draft_journal
    _owner._checkpoint("public_sync_journal_durable")
    return existing_journal


def _apply_public_sync_targets(_owner, root_path, entries, journal_rel, pending_rel, marker_raw):
    for idx, entry in enumerate(entries):
        rel = entry["path"]
        cur_raw = _owner._read_bytes(root_path, rel, optional=True)
        cur_sha = _owner.codec.raw_digest(cur_raw) if cur_raw is not None else None
        if cur_sha == entry["after_sha256"]:
            continue
        _owner._require(
            cur_sha == entry["before_sha256"],
            entry["before_sha256"],
            cur_sha,
            _owner.codec.ReasonCode.CONFLICT,
            entity_id=rel,
            resume_ref=journal_rel,
            return_stage="4",
        )
        _owner._checkpoint(f"public_sync_before_file:{idx}")
        after_bytes = _owner._decode_b64(entry["after_base64"])

        def _recheck_file(target_rel=rel, expected_before=entry["before_sha256"]):
            _owner._require(_owner._read_bytes(root_path, pending_rel) == marker_raw, "durable public-sync.pending.json", pending_rel)
            now_b = _owner._read_bytes(root_path, target_rel, optional=True)
            now_sha = _owner.codec.raw_digest(now_b) if now_b is not None else None
            _owner._require(
                now_sha == expected_before,
                expected_before,
                now_sha,
                _owner.codec.ReasonCode.INPUT_STALE,
                entity_id=target_rel,
                resume_ref=journal_rel,
                return_stage="4",
            )

        _owner._atomic_write_raw(root_path, rel, after_bytes, recheck=_recheck_file)
        _owner._checkpoint(f"public_sync_after_file:{idx}")


def _verify_public_sync_applied(_owner, root_path, entries, journal_rel):
    for entry in entries:
        after_now = _owner._read_bytes(root_path, entry["path"])
        _owner._require(
            _owner.codec.raw_digest(after_now) == entry["after_sha256"],
            entry["after_sha256"],
            _owner.codec.raw_digest(after_now),
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
            entity_id=entry["path"],
            resume_ref=journal_rel,
            return_stage="4",
        )


def _seal_applied_public_sync(_owner, root_path, existing_journal, entries, journal_rel, pending_rel, marker_raw):
    if existing_journal["phase"] != "applied":
        applied_journal = _owner._seal_public_sync_journal({**existing_journal, "phase": "applied"})
        applied_raw = _owner.projection.serialized(applied_journal)

        def _recheck_applied():
            _owner._require(_owner._read_bytes(root_path, pending_rel) == marker_raw, "durable public-sync.pending.json", pending_rel)
            for e in entries:
                _owner._require(
                    _owner.codec.raw_digest(_owner._read_bytes(root_path, e["path"])) == e["after_sha256"],
                    e["after_sha256"],
                    e["path"],
                )

        _owner._atomic_write_raw(root_path, journal_rel, applied_raw, recheck=_recheck_applied)
    _owner._checkpoint("public_sync_applied_durable")


def _atomic_write_raw(_owner, root: Path, relative: str, raw: bytes, *, recheck) -> None:
    """Write complete raw bytes inside writer_boundary via commit._replace."""
    with _owner.op_scope.writer_boundary(root, recheck=recheck):
        _owner.commit._replace(root, relative, raw)


def apply_public_sync(_owner, root: Path | str, *, operation_id: str, _lease_held: bool) -> dict[str, Any]:
    """Roll forward explicit raw-byte contract/overlay updates via public-sync-journal.json + .pending."""
    root_path = Path(root).resolve()
    envelope = _owner.journal.read_operation(root_path, operation_id=operation_id)
    _owner._require(
        envelope["schema_version"] == _owner.OPERATION_SCHEMA and envelope["state"] == "reserved",
        "reserved chapter4_binding operation",
        operation_id,
        entity_id=operation_id,
        resume_ref=_owner.journal._operation_ref(operation_id),
    )
    entries = envelope["frozen"]["refinement"]["public_sync_entries"]
    if not entries:
        return {"status": "noop", "operation_id": operation_id, "entries": 0}
    journal_rel, pending_rel = _owner.public_sync_paths(operation_id)
    marker_raw = _owner.projection.serialized(
        {
            "schema_version": _owner.PUBLIC_SYNC_PENDING_SCHEMA,
            "operation_id": operation_id,
            "frozen_digest": envelope["frozen_digest"],
        }
    )

    guard = (
        _owner.nullcontext()
        if _lease_held
        else _owner.op_scope.business_guard(root_path, envelope["frozen"]["scope_ids"], operation_id=operation_id)
    )
    with guard:
        return _apply_guarded_public_sync(_owner,
            root_path, envelope, entries, operation_id, journal_rel, pending_rel, marker_raw,
        )
