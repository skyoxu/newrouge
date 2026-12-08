"""Task preview intent validation actions."""

from __future__ import annotations

import _b_route_task_preview_intent_mature_fields as _intent_mature_fields
import _b_route_task_preview_intent_merge_tasks as _intent_merge_tasks
import _b_route_task_preview_intent_new_tasks as _intent_new_tasks


def _validate_preview_operations(
    _owner, operations, ci_path, triplet, obs, plan, register_target, check_not_story_like,
    check_roles, check_part_kinds, check_id_lists, register_candidate, check_governance_fields,
    check_mature_protections,
):
    for idx, op in enumerate(operations):
        if type(op) is not dict:
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_TYPE,
                owning_stage="3C",
                entity_id=f"operations[{idx}]",
                expected="operation object",
                actual=type(op).__name__,
                resume_ref=ci_path,
                path=ci_path,
            )
        action = op.get("action")
        if action not in _owner.ALLOWED_ACTIONS:
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_ENUM,
                owning_stage="3C",
                entity_id=f"operations[{idx}]",
                expected=sorted(_owner.ALLOWED_ACTIONS),
                actual=action,
                resume_ref=ci_path,
                path=ci_path,
            )

        # Validate Story-ID-as-Task-ID anywhere in task_id / source_task_id / target_task_id / business_id.
        for id_field in ("task_id", "source_task_id", "target_task_id"):
            if id_field in op and op[id_field] is not None:
                val = op[id_field]
                if _owner._is_story_like_id(val) or type(val) is not int or val < 1:
                    _owner._fail(
                        _owner.codec.ReasonCode.SEMANTIC_ERROR,
                        owning_stage="3C",
                        entity_id=str(val),
                        expected="positive integer Task ID (never Story ID)",
                        actual={id_field: val},
                        resume_ref=ci_path,
                        path=ci_path,
                    )
        for bid_field in ("business_id", "proposed_business_id"):
            if bid_field in op and op[bid_field] is not None:
                check_not_story_like(op[bid_field], f"operations[{idx}].{bid_field}")

        if action in _owner.MUTATING_ACTIONS:
            check_governance_fields(op, f"operations[{idx}]:{action}")

        if action == "create":
            _intent_new_tasks._check_create_intent(_owner,
                op, idx, ci_path, check_not_story_like, check_id_lists, register_candidate, check_roles, check_part_kinds,
            )
        elif action in ("reuse", "update", "retire"):
            _intent_mature_fields._check_existing_task_intent(_owner,
                op, idx, ci_path, action, triplet, obs, plan, register_target, check_id_lists, check_mature_protections, check_roles, check_part_kinds,
            )
        elif action == "split":
            _intent_new_tasks._check_split_intent(_owner,
                op, ci_path, triplet, register_target, check_mature_protections, check_id_lists, register_candidate, check_roles, check_part_kinds,
            )
        elif action == "merge":
            _intent_merge_tasks._check_merge_intent(_owner,
                op, idx, ci_path, triplet, register_target, check_id_lists, check_mature_protections, register_candidate, check_roles, check_part_kinds,
            )


def _check_change_intents_manifest_baseline(_owner, manifest_info, doc, ci_path):
    if manifest_info is not None:
        baseline_doc = manifest_info["document"]
        proposed_manifest = doc.get("proposed_manifest")
        if proposed_manifest is not None:
            if type(proposed_manifest) is not dict:
                _owner._fail(
                    _owner.codec.ReasonCode.INVALID_TYPE,
                    owning_stage="3C",
                    entity_id=manifest_info["path"],
                    expected="proposed_manifest JSON object",
                    actual=type(proposed_manifest).__name__,
                    resume_ref=ci_path,
                    path=ci_path,
                )
            changes = _owner.protection._manifest_changes(
                [{"path": manifest_info["path"], "document": baseline_doc, "canonical_digest": manifest_info["canonical_digest"]}],
                [{"path": manifest_info["path"], "document": proposed_manifest, "canonical_digest": _owner.codec.canonical_digest(proposed_manifest)}],
            )
            for change in changes:
                if change["weakening_detected"]:
                    _owner._fail(
                        _owner.codec.ReasonCode.SEMANTIC_ERROR,
                        owning_stage="3C",
                        entity_id=manifest_info["path"],
                        expected="cumulative MVG baseline non-weakening (no removed/weakened flows, tests, handoffs, or coverage)",
                        actual={
                            "removed_obligations": change["removed_obligations"],
                            "weakened_obligations": change["weakened_obligations"],
                            "manual_limits_changed": change["manual_limits_changed"],
                        },
                        resume_ref=manifest_info["path"],
                        path=manifest_info["path"],
                    )
