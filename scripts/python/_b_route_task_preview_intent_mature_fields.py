"""Task preview intent mature fields."""

from __future__ import annotations

from typing import Any


def _require_mature_task_identity(
    _owner, proposed, tid, bid, ci_path, disallow_status, check_identity_match, existing_master,
    existing_view,
):
    if disallow_status:
        if "status" in proposed:
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                owning_stage="3C",
                entity_id=str(tid),
                expected="new merge candidate must not forge or overwrite mature Task status",
                actual={"proposed_status": proposed["status"]},
                resume_ref=ci_path,
                path=ci_path,
            )
    elif check_identity_match and "status" in proposed and proposed["status"] != existing_master.get("status"):
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            owning_stage="3C",
            entity_id=str(tid),
            expected={"status": existing_master.get("status"), "rule": "never overwrite mature Task status"},
            actual={"proposed_status": proposed["status"]},
            resume_ref=ci_path,
            path=ci_path,
        )
    if "subtasks" in proposed and isinstance(proposed["subtasks"], list):
        old_sub = {s.get("id"): s.get("status") for s in existing_master.get("subtasks", []) if isinstance(s, dict)}
        for sub in proposed["subtasks"]:
            if isinstance(sub, dict) and sub.get("id") in old_sub:
                if "status" in sub and sub["status"] != old_sub[sub["id"]]:
                    _owner._fail(
                        _owner.codec.ReasonCode.CONFLICT,
                        owning_stage="3C",
                        entity_id=str(tid),
                        expected={"subtask_status": old_sub[sub["id"]]},
                        actual={"proposed_subtask_status": sub["status"]},
                        resume_ref=ci_path,
                        path=ci_path,
                    )
    if check_identity_match:
        if "taskmaster_id" in proposed and proposed["taskmaster_id"] != tid:
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                owning_stage="3C",
                entity_id=str(tid),
                expected={"taskmaster_id": tid},
                actual={"proposed_taskmaster_id": proposed["taskmaster_id"]},
                resume_ref=ci_path,
                path=ci_path,
            )
        if "id" in proposed and proposed["id"] != bid:
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                owning_stage="3C",
                entity_id=str(tid),
                expected={"business_id": bid},
                actual={"proposed_business_id": proposed["id"]},
                resume_ref=ci_path,
                path=ci_path,
            )


def _build_mature_task_protection_check(_owner, ci_path, check_not_story_like):
    def check_mature_protections(
        op: dict[str, Any],
        existing_master: dict[str, Any],
        existing_view: dict[str, Any],
        view_name: str,
        *,
        check_identity_match: bool = True,
        disallow_status: bool = False,
    ) -> None:
        tid = existing_master["id"]
        bid = existing_view["id"]
        proposed = op.get("proposed_fields")
        if proposed is None:
            return
        if type(proposed) is not dict:
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_TYPE,
                owning_stage="3C",
                entity_id=str(tid),
                expected="proposed_fields object",
                actual=type(proposed).__name__,
                resume_ref=ci_path,
                path=ci_path,
            )
        if "id" in proposed:
            check_not_story_like(proposed["id"], "proposed_fields.id")
        if "taskmaster_id" in proposed:
            check_not_story_like(proposed["taskmaster_id"], "proposed_fields.taskmaster_id")
        _require_mature_task_identity(_owner,
            proposed, tid, bid, ci_path, disallow_status, check_identity_match, existing_master, existing_view,
        )
        for list_field in ("acceptance", "history", "evidence_refs", "test_refs"):
            if list_field in proposed:
                old_items = existing_view.get(list_field, existing_master.get(list_field, []))
                new_items = proposed[list_field]
                if not isinstance(new_items, list):
                    _owner._fail(
                        _owner.codec.ReasonCode.INVALID_TYPE,
                        owning_stage="3C",
                        entity_id=str(tid),
                        expected=f"{list_field} list",
                        actual=type(new_items).__name__,
                        resume_ref=ci_path,
                        path=ci_path,
                    )
                old_set = {_owner.codec.canonical_digest(x) for x in old_items}
                new_set = {_owner.codec.canonical_digest(x) for x in new_items}
                if old_set - new_set:
                    _owner._fail(
                        _owner.codec.ReasonCode.SEMANTIC_ERROR,
                        owning_stage="3C",
                        entity_id=str(tid),
                        expected=f"preserve existing {list_field}; weakening or history loss forbidden",
                        actual={"removed_count": len(old_set - new_set), "field": list_field},
                        resume_ref=ci_path,
                        path=ci_path,
                    )
    return check_mature_protections


def _check_existing_task_intent(
    _owner, op, idx, ci_path, action, triplet, obs, plan, register_target, check_id_lists,
    check_mature_protections, check_roles, check_part_kinds,
):
    tid = op.get("task_id")
    view = op.get("view")
    if view not in ("back", "gameplay") or type(tid) is not int or tid not in triplet["master"]:
        _owner._fail(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            owning_stage="3C",
            entity_id=str(tid),
            expected="existing master task_id and valid view (back|gameplay)",
            actual={"task_id": tid, "view": view},
            resume_ref=ci_path,
            path=ci_path,
        )
    view_map = triplet["back_by_tid"] if view == "back" else triplet["gameplay_by_tid"]
    if tid not in view_map:
        _owner._fail(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            owning_stage="3C",
            entity_id=str(tid),
            expected=f"existing task_id {tid} in {view} view",
            actual={"task_id": tid, "view": view},
            resume_ref=ci_path,
            path=ci_path,
        )
    existing_view = view_map[tid]
    if "business_id" in op and op["business_id"] != existing_view["id"]:
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            owning_stage="3C",
            entity_id=str(tid),
            expected={"business_id": existing_view["id"]},
            actual={"business_id": op["business_id"]},
            resume_ref=ci_path,
            path=ci_path,
        )
    register_target(view, tid)
    check_id_lists(op, f"operations[{idx}]")
    check_mature_protections(op, triplet["master"][tid], existing_view, view)
    if "roles" in op:
        check_roles(op["roles"], f"operations[{idx}].roles")
    if "part_kinds" in op:
        check_part_kinds(op["part_kinds"], f"operations[{idx}].part_kinds")
    if action == "retire":
        auth_ref = op.get("authority_ref")
        if auth_ref is not None:
            auth_str = _owner._validate_nonempty_str(auth_ref, f"operations[{idx}].authority_ref", path=ci_path)
            auth_file = _owner.preflight.path(auth_str.split("#", 1)[0])
            obs.read(auth_file)
        # Ungrounded retire check: retiring a task that still covers an active plan requirement
        # without reviewed authority / replacement is blocked.
        existing_reqs = set(existing_view.get("requirement_ids", []))
        active_plan_reqs = {
            rid
            for rid, vrow in {r["requirement_id"]: r for r in plan["requirement_verification"]}.items()
            if vrow["disposition"] in ("flow", "other_verification")
        }
        if existing_reqs & active_plan_reqs and not auth_ref:
            _owner._fail(
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                owning_stage="3C",
                entity_id=str(tid),
                expected="cannot retire mature Task covering active Requirements without reviewed authority_ref",
                actual={"active_requirements": sorted(existing_reqs & active_plan_reqs)},
                resume_ref=ci_path,
                path=ci_path,
            )
