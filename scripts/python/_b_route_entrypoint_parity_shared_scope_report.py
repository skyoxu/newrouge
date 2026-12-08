"""Entrypoint parity shared scope report."""

from __future__ import annotations


def _verify_shared_scope_lock_coverage(_owner, root_path, tid, expected_scopes, locked, inherited_scopes, plan_ids, gate_res):
    contended = [
        sid
        for sid in sorted(set(expected_scopes) | set(locked))
        if sid not in inherited_scopes and _owner.ch6_gate._probe_scope_lock_is_held(root_path, sid)
    ]
    if contended:
        d = _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(tid),
            expected="all union business scopes available (unlocked by competing processes)",
            actual={"contended_scopes": contended, "return_stage": "5"},
            resume_ref=_owner.op_scope.STORE,
        )
        return {
            "schema_version": _owner.WIN_CONCURRENCY_SCHEMA,
            "ok": False,
            "task_id": tid,
            "plan_ids": plan_ids,
            "expected_union_scope_ids": expected_scopes,
            "locked_scope_ids": [],
            "contended_scope_ids": contended,
            "union_scope_fully_locked": False,
            "marker_deletion_bypass_blocked": True,
            "unresolved_pending": [],
            "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
            "return_stage": "5",
            "diagnostics": [d],
            **_owner.INVARIANT_FLAGS,
        }

    covers_all = bool(locked) and set(expected_scopes).issubset(set(locked))
    return {
        "schema_version": _owner.WIN_CONCURRENCY_SCHEMA,
        "ok": covers_all,
        "task_id": tid,
        "plan_ids": plan_ids,
        "expected_union_scope_ids": expected_scopes,
        "locked_scope_ids": locked,
        "union_scope_fully_locked": covers_all,
        "marker_deletion_bypass_blocked": True,
        "unresolved_pending": [],
        "uses_global_writer_lock": bool(gate_res.get("uses_global_writer_lock")),
        "reason_code": _owner.codec.ReasonCode.OK.value if covers_all else _owner.codec.ReasonCode.CONFLICT.value,
        "return_stage": None if covers_all else "5",
        "diagnostics": [],
        **_owner.INVARIANT_FLAGS,
    }
