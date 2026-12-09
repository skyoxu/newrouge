"""Entrypoint parity completed replay."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _require_completed_replay_journal(_owner, root_path, operation_id, tid, found, jpath, jdoc):
    if jpath is None or jdoc is None:
        d = _owner._diag(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            stage=_owner.codec.Stage.PATH,
            entity_id=operation_id,
            expected="readable completed operation/apply-journal.json/public-sync-journal.json",
            actual={"found": jpath is not None},
        )
        return None, {
            "schema_version": _owner.WIN_CONCURRENCY_SCHEMA,
            "ok": False,
            "noop": False,
            "preserves_live_status": False,
            "overwrites_status": False,
            "operation_id": operation_id,
            "task_id": tid,
            "reason_code": d["reason_code"],
            "diagnostics": [d],
            **_owner.INVARIANT_FLAGS,
        }

    jrel = jpath.relative_to(root_path).as_posix()
    state = str(found.get("derived_state") or jdoc.get("state") or jdoc.get("status") or "").strip().lower()
    if state not in _owner._COMPLETED_JOURNAL_STATES:
        d = _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=operation_id,
            expected=sorted(_owner._COMPLETED_JOURNAL_STATES),
            actual=state,
            resume_ref=jrel,
        )
        return None, {
            "schema_version": _owner.WIN_CONCURRENCY_SCHEMA,
            "ok": False,
            "noop": False,
            "preserves_live_status": False,
            "overwrites_status": False,
            "operation_id": operation_id,
            "task_id": tid,
            "journal_state": state,
            "reason_code": d["reason_code"],
            "diagnostics": [d],
            **_owner.INVARIANT_FLAGS,
        }
    return (jrel, state), None


def _replay_finished_operation(_owner, root_path, operation_id, tid, found, jpath, jdoc, jrel, state):
    replay_mode = "verified_completed_journal_noop"
    replay_noop = True
    try:
        if found["kind"] == "hashed_b_route_op" and isinstance(found.get("commit_doc"), dict):
            rec_out = _owner.b_commit.recover(root_path, operation_id=operation_id)
            replay_mode = "b_route_commit.recover"
            replay_noop = bool(rec_out.get("noop")) and bool(rec_out.get("published"))
        elif found["kind"] == "legacy_planning_journal" and jdoc.get("schema_version") == "newrouge.planning-apply-journal.v1":
            _owner.journal.resume_journal(
                root_path,
                jpath,
                lambda *_a, **_kw: (_ for _ in ()).throw(ValueError("completed journal must not invoke writer")),
            )
            replay_mode = "planning_apply_journal.resume_journal"
            replay_noop = True
    except (_owner.codec.CodecError, ValueError, OSError) as exc:
        d = (
            exc.diagnostic.to_dict()
            if isinstance(exc, _owner.codec.CodecError)
            else _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=operation_id,
                expected="terminal no-op replay on completed journal",
                actual=str(exc),
                resume_ref=jrel,
            )
        )
        return None, {
            "schema_version": _owner.WIN_CONCURRENCY_SCHEMA,
            "ok": False,
            "noop": False,
            "preserves_live_status": False,
            "overwrites_status": False,
            "operation_id": operation_id,
            "task_id": tid,
            "journal_path": jrel,
            "journal_state": state,
            "replay_mode": replay_mode,
            "reason_code": d["reason_code"],
            "diagnostics": [d],
            **_owner.INVARIANT_FLAGS,
        }
    return (replay_mode, replay_noop), None


def verify_completed_apply_status_preservation(
    _owner,
    root: Path | str,
    *,
    operation_id: str,
    task_id: Any,
) -> dict[str, Any]:
    """Verify completed 3C/Stage-4/Stage-5 journal replay is a terminal no-op preserving newer live Task status."""
    root_path = _owner.task_resolver._validate_root(Path(root))
    tid = _owner.ch6_gate.parse_strict_task_id(task_id)
    found = _owner._find_operation_journal(root_path, operation_id)
    jpath: Path | None = found["path"]
    jdoc: dict[str, Any] | None = found["doc"]
    journal_state, rejection = _require_completed_replay_journal(_owner,
        root_path, operation_id, tid, found, jpath, jdoc,
    )
    if rejection is not None:
        return rejection
    jrel, state = journal_state

    master_rel = _owner.task_resolver.TRIPLET["master"]
    master_path = _owner.inventory.safe_input(root_path, master_rel, allow_logs=False)
    master_before_raw = master_path.read_bytes()
    master_doc = _owner._safe_read_json(master_path) or {}
    live_status = None
    for row in ((master_doc.get("master") or {}).get("tasks") or []):
        if isinstance(row, dict) and str(row.get("id")) == str(tid):
            live_status = str(row.get("status") or "").strip().lower()
            break

    replay, rejection = _replay_finished_operation(_owner,
        root_path, operation_id, tid, found, jpath, jdoc, jrel, state,
    )
    if rejection is not None:
        return rejection
    replay_mode, replay_noop = replay

    master_after_raw = master_path.read_bytes()
    after_doc = _owner._safe_read_json(master_path) or {}
    after_status = None
    for row in ((after_doc.get("master") or {}).get("tasks") or []):
        if isinstance(row, dict) and str(row.get("id")) == str(tid):
            after_status = str(row.get("status") or "").strip().lower()
            break
    unchanged = (master_before_raw == master_after_raw) and (after_status == live_status) and (live_status is not None)
    ok = replay_noop and unchanged
    return {
        "schema_version": _owner.WIN_CONCURRENCY_SCHEMA,
        "ok": ok,
        "noop": replay_noop,
        "preserves_live_status": unchanged,
        "overwrites_status": after_status != live_status,
        "operation_id": operation_id,
        "task_id": tid,
        "journal_path": jrel,
        "journal_state": state,
        "replay_mode": replay_mode,
        "live_status": after_status,
        "reason_code": _owner.codec.ReasonCode.OK.value if ok else _owner.codec.ReasonCode.CONFLICT.value,
        "diagnostics": [],
        **_owner.INVARIANT_FLAGS,
    }
