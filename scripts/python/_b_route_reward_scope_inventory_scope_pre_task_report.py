"""Scope pre task report."""

from __future__ import annotations

from typing import Any


def _build_pre_task_scope_proof(
    _owner, post_active, post_adoption_ctx, master_tasks, back_list, gp_list, status_counts,
    master_by_tid, broken_ref_checks, mature_tasks_deleted, diagnostics, premature_task_hits,
    fake_witness_hits, post_adoption_governed_b_task_ids, root,
):
    readiness_hits, governed_readiness_or_bindings = _owner._scan_bounded_readiness_files(
        root,
        diagnostics,
        post_adoption_ctx=post_adoption_ctx,
    )
    if readiness_hits:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "chapter5_readiness",
            "zero Chapter 5 readiness or premature binding records for new Reward delta",
            readiness_hits,
            "logs/ci/chapter5/readiness",
        ))

    dedicated_change_task_exists = len(premature_task_hits) > 0
    dedicated_change_readiness_exists = len(readiness_hits) > 0
    fake_witness_task_created = len(fake_witness_hits) > 0
    reference_tasks_preserved = len(broken_ref_checks) == 0 and not mature_tasks_deleted
    pre_planning_zero_change_task_proven = (
        reference_tasks_preserved
        and not mature_tasks_deleted
        and not dedicated_change_task_exists
        and not dedicated_change_readiness_exists
        and not fake_witness_task_created
        and (not post_active or bool(post_adoption_ctx and post_adoption_ctx.get("historical_zero_task_receipt_verified")))
    )

    result: dict[str, _owner.Any] = {
        "master_task_count": len(master_tasks),
        "back_task_count": len(back_list),
        "gameplay_task_count": len(gp_list),
        "master_status_counts": dict(sorted(status_counts.items())),
        "reference_task_ids_preserved": [tid for tid in _owner.INSPECTION_REFERENCE_TASK_IDS if tid in master_by_tid],
        "reference_tasks_preserved": reference_tasks_preserved,
        "mature_tasks_deleted": mature_tasks_deleted,
        "dedicated_change_task_exists": dedicated_change_task_exists,
        "dedicated_change_readiness_exists": dedicated_change_readiness_exists,
        "fake_witness_task_created": fake_witness_task_created,
        "premature_task_hits": premature_task_hits,
        "fake_witness_hits": fake_witness_hits,
        "premature_readiness_hits": readiness_hits,
        "pre_planning_zero_change_task_proven": pre_planning_zero_change_task_proven,
    }
    if post_active:
        result["post_adoption_mode"] = True
        result["historical_zero_task_receipt_verified"] = bool(
            post_adoption_ctx and post_adoption_ctx.get("historical_zero_task_receipt_verified")
        )
        result["post_adoption_governed_b_task_ids"] = sorted(post_adoption_governed_b_task_ids)
        result["post_adoption_governed_readiness_or_bindings"] = governed_readiness_or_bindings
    return result
