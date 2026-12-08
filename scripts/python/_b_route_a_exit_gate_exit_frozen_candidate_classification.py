"""Exit frozen candidate classification."""

from __future__ import annotations

def _classify_missing_exit_authority(
    _owner, diagnostics, tid, frozen_inv, unknown_or_unproven, in_master, in_back, in_gameplay,
    in_origins, in_frozen_a, live_status,
):
    if in_frozen_a and not in_master:
        unknown_or_unproven.append({
            "task_id": tid,
            "classification": "unknown_or_unproven",
            "owning_scope": f"task:{tid}",
            "status": None,
            "reason": "deleted_from_taskmaster",
            "reason_code": _owner.codec.ReasonCode.IDENTITY_UNPROVABLE.value,
            "next_governance_entrypoint": "b-route-task-compile",
        })
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            _owner.codec.Stage.BUNDLE,
            f"task:{tid}",
            "frozen-A task present in .taskmaster/tasks/tasks.json (no trace/task deletion bypass)",
            "deleted_from_taskmaster",
            _owner.TRIPLET["master"],
        ))
        return True

    # Anti-bypass 2: Triplet view desync (master task must map to at least one business view).
    if in_master and (not in_back and not in_gameplay):
        unknown_or_unproven.append({
            "task_id": tid,
            "classification": "unknown_or_unproven",
            "owning_scope": f"task:{tid}",
            "status": live_status,
            "reason": "triplet_view_missing",
            "reason_code": _owner.codec.ReasonCode.MAPPING_MISMATCH.value,
            "next_governance_entrypoint": "b-route-task-compile",
        })
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            _owner.codec.Stage.BUNDLE,
            f"task:{tid}",
            "task mapped to at least one Taskmaster business view (tasks_back.json or tasks_gameplay.json)",
            {"in_back": in_back, "in_gameplay": in_gameplay},
            _owner.TRIPLET["master"],
        ))
        return True

    # Anti-bypass 3: Orphan task in Taskmaster missing from both origins and frozen_a_refs.
    if not in_origins and not in_frozen_a:
        reason = "frozen_a_snapshot_unproven" if not frozen_inv["valid"] else "orphan_task_missing_from_origins_and_frozen_a"
        unknown_or_unproven.append({
            "task_id": tid,
            "classification": "unknown_or_unproven",
            "owning_scope": f"task:{tid}",
            "status": live_status,
            "reason": reason,
            "reason_code": _owner.codec.ReasonCode.IDENTITY_UNPROVABLE.value,
            "next_governance_entrypoint": "b-route-sources",
        })
        if frozen_inv["valid"]:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
                _owner.codec.Stage.BUNDLE,
                f"task:{tid}",
                "task registered in task-origins.v1.json or policy.frozen_a_refs",
                reason,
                _owner.ORIGINS_PATH,
            ))
        return True
    return False


def _validate_frozen_exit_candidate(
    _owner, diagnostics, task_projections, tid, expected_legacy_tasks, expected_legacy_cands,
    unknown_or_unproven, live_status,
):
    snap_task = expected_legacy_tasks.get(tid)
    snap_cand = expected_legacy_cands.get(tid)
    if snap_task is None or snap_cand is None:
        unknown_or_unproven.append({
            "task_id": tid,
            "classification": "unknown_or_unproven",
            "owning_scope": f"task:{tid}",
            "status": live_status,
            "reason": "incomplete_frozen_a_snapshot_entry",
            "reason_code": _owner.codec.ReasonCode.IDENTITY_UNPROVABLE.value,
            "next_governance_entrypoint": "b-route-sources",
        })
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            _owner.codec.Stage.BUNDLE,
            f"task:{tid}",
            "both snapshot.tasks and snapshot.frozen_a.candidates entries",
            {"has_task": snap_task is not None, "has_candidate": snap_cand is not None},
            _owner.POLICY_PATH,
        ))
        return True, None, None, None

    blocking_reasons = snap_cand.get("blocking_reasons")
    frozen_def_dg = snap_task.get("definition_digest")
    cand_def_dg = snap_cand.get("definition_digest")
    live_def_dg = task_projections.get(tid)

    if not isinstance(blocking_reasons, list) or "historical_evidence_not_proven" in blocking_reasons:
        unknown_or_unproven.append({
            "task_id": tid,
            "classification": "unknown_or_unproven",
            "owning_scope": f"task:{tid}",
            "status": live_status,
            "reason": "historical_evidence_not_proven",
            "blocking_reasons": list(blocking_reasons) if isinstance(blocking_reasons, list) else None,
            "reason_code": _owner.codec.ReasonCode.IDENTITY_UNPROVABLE.value,
            "next_governance_entrypoint": "b-route-sources",
        })
        return True, None, None, None

    if frozen_def_dg != cand_def_dg or (live_def_dg is not None and live_def_dg != frozen_def_dg):
        unknown_or_unproven.append({
            "task_id": tid,
            "classification": "unknown_or_unproven",
            "owning_scope": f"task:{tid}",
            "status": live_status,
            "reason": "live_definition_drifted_from_frozen_a",
            "reason_code": _owner.codec.ReasonCode.INPUT_STALE.value,
            "next_governance_entrypoint": "b-route-sources",
        })
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.INPUT_STALE,
            _owner.codec.Stage.BUNDLE,
            f"task:{tid}",
            frozen_def_dg,
            live_def_dg,
            _owner.TRIPLET["master"],
        ))
        return True, None, None, None
    return False, blocking_reasons, frozen_def_dg, live_def_dg


def _classify_frozen_exit_task(
    _owner, tid, closure_proofs, completed_with_proven_exit_closure, active_a_blocking_exit, live_status,
    blocking_reasons, frozen_def_dg, live_def_dg,
):
    closure = closure_proofs.get(tid)
    if (
        closure is not None
        and live_status in ("done", "cancelled")
        and closure.get("status") == live_status
        and closure.get("definition_digest") == frozen_def_dg
        and live_def_dg == frozen_def_dg
    ):
        completed_with_proven_exit_closure.append({
            "task_id": tid,
            "classification": "completed_with_proven_exit_closure",
            "owning_scope": f"task:{tid}",
            "status": live_status,
            "proof_path": closure["proof_path"],
            "reviewed_by_operation_id": closure["reviewed_by_operation_id"],
        })
        return True

    # Case 3: Active A blocking exit (still relies on bounded legacy A operations / unmigrated).
    active_a_blocking_exit.append({
        "task_id": tid,
        "classification": "active_a_blocking_exit",
        "owning_scope": f"task:{tid}",
        "status": live_status,
        "reason": (
            "legacy_done_without_governed_exit_closure_or_b_migration"
            if live_status in ("done", "cancelled")
            else "incomplete_active_a_task"
        ),
        "blocking_reasons": list(blocking_reasons),
        "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
        "next_governance_entrypoint": "b-route-task-compile",
    })
    return False
