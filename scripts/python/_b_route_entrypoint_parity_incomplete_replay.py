"""Entrypoint parity incomplete replay."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_entrypoint_parity_incomplete_targets as _incomplete_targets


def _require_incomplete_replay_journal(_owner, root_path, operation_id, found, jpath, jdoc):
    if jpath is None:
        d = _owner._diag(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            stage=_owner.codec.Stage.PATH,
            entity_id=operation_id,
            expected="incomplete journal or operation path",
            actual=None,
        )
        return None, {
            "schema_version": _owner.WIN_CONCURRENCY_SCHEMA,
            "ok": False,
            "conflict_detected": False,
            "mutated": False,
            "post_edit_preserved": True,
            "operation_id": operation_id,
            "reason_code": d["reason_code"],
            "diagnostics": [d],
            **_owner.INVARIANT_FLAGS,
        }
    jrel = jpath.relative_to(root_path).as_posix()
    if jdoc is None:
        d = _owner._diag(
            _owner.codec.ReasonCode.INVALID_JSON,
            stage=_owner.codec.Stage.DECODE,
            entity_id=operation_id,
            expected="valid JSON journal",
            actual={"corrupt_journal": jrel},
            resume_ref=jrel,
        )
        return None, {
            "schema_version": _owner.WIN_CONCURRENCY_SCHEMA,
            "ok": False,
            "conflict_detected": True,
            "mutated": False,
            "post_edit_preserved": True,
            "operation_id": operation_id,
            "journal_path": jrel,
            "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
            "diagnostics": [d],
            **_owner.INVARIANT_FLAGS,
        }

    state = str(found.get("derived_state") or jdoc.get("state") or jdoc.get("status") or "").strip().lower()
    if state not in _owner._INCOMPLETE_JOURNAL_STATES:
        d = _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=operation_id,
            expected=sorted(_owner._INCOMPLETE_JOURNAL_STATES),
            actual={"journal_state": state},
            resume_ref=jrel,
        )
        return None, {
            "schema_version": _owner.WIN_CONCURRENCY_SCHEMA,
            "ok": False,
            "conflict_detected": False,
            "mutated": False,
            "post_edit_preserved": True,
            "operation_id": operation_id,
            "journal_path": jrel,
            "journal_state": state,
            "conflicts": [],
            "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
            "diagnostics": [d],
            **_owner.INVARIANT_FLAGS,
        }
    return (jrel, state), None


def _report_interrupted_operation(_owner, root_path, operation_id, targets, jrel, state, conflicts, before_bytes_map):
    mutated = any(
        ((root_path / rel).read_bytes() if (root_path / rel).is_file() else None) != prev_raw
        for rel, prev_raw in before_bytes_map.items()
    )

    if conflicts:
        d = _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=operation_id,
            expected="raw preimage digest match before resuming incomplete apply",
            actual={"journal_state": state, "conflicts": conflicts},
            resume_ref=jrel,
        )
        return {
            "schema_version": _owner.WIN_CONCURRENCY_SCHEMA,
            "ok": False,
            "conflict_detected": True,
            "mutated": mutated,
            "post_edit_preserved": not mutated,
            "operation_id": operation_id,
            "journal_path": jrel,
            "journal_state": state,
            "conflicts": conflicts,
            "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
            "diagnostics": [d],
            **_owner.INVARIANT_FLAGS,
        }

    return {
        "schema_version": _owner.WIN_CONCURRENCY_SCHEMA,
        "ok": True,
        "conflict_detected": False,
        "mutated": mutated,
        "post_edit_preserved": not mutated,
        "operation_id": operation_id,
        "journal_path": jrel,
        "journal_state": state,
        "conflicts": [],
        "reason_code": _owner.codec.ReasonCode.OK.value,
        "diagnostics": [],
        **_owner.INVARIANT_FLAGS,
    }


def verify_incomplete_apply_raw_preimage_guard(
    _owner,
    root: Path | str,
    *,
    operation_id: str,
) -> dict[str, Any]:
    """Verify interrupted/in_progress journal checks exact raw preimage digest and halts with CONFLICT on drift."""
    root_path = _owner.task_resolver._validate_root(Path(root))
    found = _owner._find_operation_journal(root_path, operation_id)
    jpath: Path | None = found["path"]
    jdoc: dict[str, Any] | None = found["doc"]
    journal_state, rejection = _require_incomplete_replay_journal(_owner, root_path, operation_id, found, jpath, jdoc)
    if rejection is not None:
        return rejection
    jrel, state = journal_state

    targets: list[dict[str, Any]] = list(found.get("extra_targets") or [])
    conflicts, before_bytes_map = _incomplete_targets._check_interrupted_preimages(_owner, root_path, targets)
    return _report_interrupted_operation(_owner, root_path, operation_id, targets, jrel, state, conflicts, before_bytes_map)
