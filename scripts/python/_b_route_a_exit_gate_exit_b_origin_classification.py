"""Exit b origin classification."""

from __future__ import annotations

def _classify_pure_b_origin(
    _owner, diagnostics, root_path, tid, pub_plans, pub_bindings, origins_by_id,
    three_way_mismatch_reasons, source_ref_digests, b_origin_tasks, unknown_or_unproven, in_master,
    in_back, in_gameplay, in_origins, in_frozen_a, live_status,
):
    if in_origins and not in_frozen_a:
        if not in_master or (not in_back and not in_gameplay):
            unknown_or_unproven.append({
                "task_id": tid,
                "classification": "unknown_or_unproven",
                "owning_scope": f"task:{tid}",
                "status": live_status,
                "reason": "b_origin_task_missing_from_triplet",
                "reason_code": _owner.codec.ReasonCode.MAPPING_MISMATCH.value,
                "next_governance_entrypoint": "b-route-task-compile",
            })
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                _owner.codec.Stage.BUNDLE,
                f"task:{tid}",
                "B-origin task present in tasks.json and at least one business view",
                {"in_master": in_master, "in_back": in_back, "in_gameplay": in_gameplay},
                _owner.ORIGINS_PATH,
            ))
            return True
        b_ok, b_reasons = _owner._verify_b_origin_entry(
            root_path, origins_by_id[tid], pub_plans, pub_bindings, source_ref_digests,
        )
        if tid in three_way_mismatch_reasons:
            b_reasons = [*b_reasons, *three_way_mismatch_reasons[tid]]
            b_ok = False
        if b_ok:
            b_origin_tasks.append({
                "task_id": tid,
                "status": live_status,
                "owning_scope": f"task:{tid}",
                "plan_refs": [p["path"] for p in origins_by_id[tid]["plan_refs"]],
                "binding_refs": [b["path"] for b in origins_by_id[tid]["binding_refs"]],
            })
        else:
            unknown_or_unproven.append({
                "task_id": tid,
                "classification": "unknown_or_unproven",
                "owning_scope": f"task:{tid}",
                "status": live_status,
                "reason": "b_origin_provenance_incomplete",
                "details": b_reasons,
                "reason_code": _owner.codec.ReasonCode.UNPUBLISHED.value,
                "next_governance_entrypoint": "b-route-task-compile",
            })
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.UNPUBLISHED,
                _owner.codec.Stage.BUNDLE,
                f"task:{tid}",
                "valid published B-origin plan/binding/source refs",
                b_reasons,
                _owner.ORIGINS_PATH,
            ))
        return True
    return False


def _classify_governed_b_migration(
    _owner, diagnostics, root_path, tid, pub_plans, pub_bindings, origins_by_id,
    three_way_mismatch_reasons, source_ref_digests, governed_migrated_to_b, unknown_or_unproven,
    in_origins, live_status,
):
    if in_origins:
        mig_ok, mig_reasons = _owner._verify_b_origin_entry(
            root_path, origins_by_id[tid], pub_plans, pub_bindings, source_ref_digests,
        )
        if tid in three_way_mismatch_reasons:
            mig_reasons = [*mig_reasons, *three_way_mismatch_reasons[tid]]
            mig_ok = False
        if mig_ok:
            governed_migrated_to_b.append({
                "task_id": tid,
                "classification": "governed_migrated_to_b",
                "owning_scope": f"task:{tid}",
                "status": live_status,
                "plan_refs": [p["path"] for p in origins_by_id[tid]["plan_refs"]],
                "binding_refs": [b["path"] for b in origins_by_id[tid]["binding_refs"]],
            })
        else:
            unknown_or_unproven.append({
                "task_id": tid,
                "classification": "unknown_or_unproven",
                "owning_scope": f"task:{tid}",
                "status": live_status,
                "reason": "incomplete_b_migration_proof",
                "details": mig_reasons,
                "reason_code": _owner.codec.ReasonCode.UNPUBLISHED.value,
                "next_governance_entrypoint": "b-route-task-compile",
            })
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.UNPUBLISHED,
                _owner.codec.Stage.BUNDLE,
                f"task:{tid}",
                "complete catalog-published B migration proof",
                mig_reasons,
                _owner.ORIGINS_PATH,
            ))
        return True
    return False
