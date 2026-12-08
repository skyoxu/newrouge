"""Stage5 obligations conserved tasks."""

from __future__ import annotations

from typing import Any


def _conserve_stage4_tasks(_owner, plan_id, pre_sync_overrides, prior_binding, prior_binding_ref, read_operation_id, root):
    conserved_task_ids = sorted(m["task_id"] for m in prior_binding["task_mappings"])
    _owner._require(
        bool(conserved_task_ids),
        "nonempty conserved Task set in Stage-4/5 binding",
        plan_id,
        _owner.codec.ReasonCode.MAPPING_MISMATCH,
        entity_id=plan_id,
        resume_ref=prior_binding_ref["path"],
        return_stage="3C",
    )

    # 2. Verify every conserved Task resolves as route="B" via Story 3.3 (respecting active operation context).
    origins_by_tid: dict[int, dict[str, Any]] = {}
    with _owner.commit.read_operation_context(read_operation_id, pre_sync_bytes=pre_sync_overrides):
        for tid in conserved_task_ids:
            origin = _owner._resolve_conserved_task_origin(root, tid)
            if not origin["ok"] or not origin["stable"] or origin["route"] != "B":
                first_diag = origin["diagnostics"][0] if origin["diagnostics"] else None
                if first_diag is not None:
                    code = _owner.codec.ReasonCode(first_diag["reason_code"])
                    rstage = "3C" if origin["route"] in ("A", "explicit_not_enabled_a") else None
                    _owner._fail(
                        code,
                        first_diag["expected"],
                        first_diag["actual"],
                        entity_id=first_diag.get("entity_id") or str(tid),
                        resume_ref=first_diag.get("resume_ref"),
                        stage=_owner.codec.Stage(first_diag["stage"]) if first_diag.get("stage") else _owner.codec.Stage.BUNDLE,
                        return_stage=rstage,
                    )
                _owner._fail(
                    _owner.codec.ReasonCode.CONFLICT,
                    "Story 3.3 route='B' for every conserved Task",
                    {"task_id": tid, "route": origin["route"]},
                    entity_id=str(tid),
                    resume_ref=_owner.records.BASE + "task-origins.v1.json",
                    return_stage="3C",
                )
            origins_by_tid[tid] = origin
    return conserved_task_ids, origins_by_tid


def _require_current_task_coverage(_owner, conserved_task_ids, origins_by_tid):
    for tid in conserved_task_ids:
        na_labels = origins_by_tid[tid]["non_flow_summary"]["detected_non_authoritative_labels"]
        if na_labels:
            _owner._fail(
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                "Stage-5 exemption is governed by 3B applicability only, never free-form Task N/A labels",
                {"task_id": tid, "detected_non_authoritative_labels": na_labels},
                entity_id=str(tid),
                resume_ref=_owner.TRIPLET["master"],
                return_stage="5",
            )
