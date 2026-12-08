"""Chapter4 binding build eligibility."""

from __future__ import annotations


def _verify_conserved_stage4_origins(_owner, root, read_operation_id, pre_sync_overrides, conserved_task_ids, plan_id):
    with _owner.commit.read_operation_context(read_operation_id, pre_sync_bytes=pre_sync_overrides):
        for tid in conserved_task_ids:
            resolved = _owner._resolve_stage4_task_origin(root, tid)
            if not (resolved.get("ok") is True and resolved.get("stable") is True and resolved.get("route") == "B"):
                diags = resolved.get("diagnostics") or []
                first_code = _owner.codec.ReasonCode.CONFLICT
                resume = _owner.records.CATALOG_PATH
                if diags:
                    raw_code = diags[0].get("reason_code")
                    try:
                        first_code = _owner.codec.ReasonCode(raw_code)
                    except ValueError:
                        first_code = _owner.codec.ReasonCode.CONFLICT
                    resume = diags[0].get("resume_ref") or resume
                _owner._fail(
                    first_code,
                    "Story 3.3 task origin route='B' without pending or conflict",
                    {
                        "task_id": tid,
                        "route": resolved.get("route"),
                        "diagnostics": diags,
                    },
                    entity_id=str(tid),
                    resume_ref=resume,
                    return_stage="3C",
                )
            resolved_plan_ids = {ref["entity_id"] for ref in resolved.get("plan_refs", [])}
            _owner._require(
                plan_id in resolved_plan_ids,
                f"plan {plan_id} in Story 3.3 applicable plan_refs for Task {tid}",
                sorted(resolved_plan_ids),
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                entity_id=str(tid),
                resume_ref=_owner.records.BASE + "task-origins.v1.json",
                return_stage="3C",
            )


def _verify_requested_stage4_tasks(_owner, root, request, read_operation_id, conserved_task_ids, prior_binding_ref, plan_id):
    if request.get("task_ids") is not None:
        req_tids = sorted(set(request["task_ids"]))
        if req_tids != conserved_task_ids:
            # Check if any supplied extra task is non-B to give clearest diagnostic.
            for extra_tid in req_tids:
                if extra_tid not in conserved_task_ids:
                    with _owner.commit.read_operation_context(read_operation_id):
                        extra_res = _owner._resolve_stage4_task_origin(root, extra_tid)
                    _owner._fail(
                        _owner.codec.ReasonCode.MAPPING_MISMATCH,
                        conserved_task_ids,
                        {"requested_task_ids": req_tids, "extra_task_route": extra_res.get("route")},
                        entity_id=str(extra_tid),
                        resume_ref=prior_binding_ref["path"],
                        return_stage="3C",
                    )
            _owner._fail(
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                conserved_task_ids,
                req_tids,
                entity_id=plan_id,
                resume_ref=prior_binding_ref["path"],
                return_stage="3C",
            )
