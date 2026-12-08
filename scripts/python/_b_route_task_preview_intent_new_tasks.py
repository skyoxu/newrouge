"""Task preview intent new tasks."""

from __future__ import annotations


def _check_create_intent(
    _owner, op, idx, ci_path, check_not_story_like, check_id_lists, register_candidate,
    check_roles, check_part_kinds,
):
    if op.get("task_id") is not None:
        _owner._fail(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            owning_stage="3C",
            entity_id=str(op.get("task_id")),
            expected="task_id=null for create (permanent ID allocation belongs to Story 3.2)",
            actual=op.get("task_id"),
            resume_ref=ci_path,
            path=ci_path,
        )
    view = op.get("view")
    if view not in ("back", "gameplay"):
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_ENUM,
            owning_stage="3C",
            entity_id=f"operations[{idx}]",
            expected=["back", "gameplay"],
            actual=view,
            resume_ref=ci_path,
            path=ci_path,
        )
    req_ids, f_ids = check_id_lists(op, f"operations[{idx}]")
    register_candidate(
        view_name=view,
        action_name="create",
        f_ids=f_ids,
        req_ids=req_ids,
        explicit_ckey=op.get("candidate_key"),
        explicit_bid=op.get("proposed_business_id") if op.get("proposed_business_id") is not None else op.get("business_id"),
        entity=f"operations[{idx}]",
    )
    if "roles" in op:
        check_roles(op["roles"], f"operations[{idx}].roles")
    if "part_kinds" in op:
        check_part_kinds(op["part_kinds"], f"operations[{idx}].part_kinds")
    if "proposed_fields" in op and op["proposed_fields"] is not None:
        if type(op["proposed_fields"]) is not dict:
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_TYPE,
                owning_stage="3C",
                entity_id=f"operations[{idx}]",
                expected="proposed_fields object",
                actual=type(op["proposed_fields"]).__name__,
                resume_ref=ci_path,
                path=ci_path,
            )
        if "id" in op["proposed_fields"]:
            check_not_story_like(op["proposed_fields"]["id"], "proposed_fields.id")
        if "taskmaster_id" in op["proposed_fields"]:
            check_not_story_like(op["proposed_fields"]["taskmaster_id"], "proposed_fields.taskmaster_id")


def _check_split_target_intents(
    _owner, targets, view, src_tid, ci_path, check_id_lists, register_candidate, check_roles,
    check_part_kinds,
):
    for t_idx, target in enumerate(targets, start=1):
        if type(target) is not dict:
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_TYPE,
                owning_stage="3C",
                entity_id=f"{src_tid}:split[{t_idx}]",
                expected="split target object",
                actual=type(target).__name__,
                resume_ref=ci_path,
                path=ci_path,
            )
        if target.get("task_id") is not None:
            _owner._fail(
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                owning_stage="3C",
                entity_id=str(target.get("task_id")),
                expected="task_id=null for split target (Story 3.2 owns permanent IDs)",
                actual=target.get("task_id"),
                resume_ref=ci_path,
                path=ci_path,
            )
        t_view = target.get("view", view)
        if t_view not in ("back", "gameplay"):
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_ENUM,
                owning_stage="3C",
                entity_id=f"{src_tid}:split[{t_idx}]",
                expected=["back", "gameplay"],
                actual=t_view,
                resume_ref=ci_path,
                path=ci_path,
            )
        t_reqs, t_flows = check_id_lists(target, f"{src_tid}:split[{t_idx}]")
        register_candidate(
            view_name=t_view,
            action_name="split",
            f_ids=t_flows,
            req_ids=t_reqs,
            explicit_ckey=target.get("candidate_key"),
            explicit_bid=(
                target.get("proposed_business_id")
                if target.get("proposed_business_id") is not None
                else target.get("business_id")
            ),
            entity=f"{src_tid}:split[{t_idx}]",
            split_index=t_idx,
        )
        if "roles" in target:
            check_roles(target["roles"], f"split[{t_idx}].roles")
        if "part_kinds" in target:
            check_part_kinds(target["part_kinds"], f"split[{t_idx}].part_kinds")


def _check_split_intent(
    _owner, op, ci_path, triplet, register_target, check_mature_protections, check_id_lists,
    register_candidate, check_roles, check_part_kinds,
):
    src_tid = op.get("source_task_id")
    view = op.get("view")
    if view not in ("back", "gameplay") or type(src_tid) is not int or src_tid not in triplet["master"]:
        _owner._fail(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            owning_stage="3C",
            entity_id=str(src_tid),
            expected="existing source_task_id and valid view for split",
            actual={"source_task_id": src_tid, "view": view},
            resume_ref=ci_path,
            path=ci_path,
        )
    view_map = triplet["back_by_tid"] if view == "back" else triplet["gameplay_by_tid"]
    if src_tid not in view_map:
        _owner._fail(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            owning_stage="3C",
            entity_id=str(src_tid),
            expected=f"source_task_id {src_tid} present in {view} view",
            actual={"source_task_id": src_tid, "view": view},
            resume_ref=ci_path,
            path=ci_path,
        )
    register_target(view, src_tid)
    check_mature_protections(op, triplet["master"][src_tid], view_map[src_tid], view)
    targets = op.get("targets")
    if type(targets) is not list or len(targets) < 2:
        _owner._fail(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            owning_stage="3C",
            entity_id=str(src_tid),
            expected="at least 2 split targets",
            actual=len(targets) if isinstance(targets, list) else type(targets).__name__,
            resume_ref=ci_path,
            path=ci_path,
        )
    _check_split_target_intents(_owner,
        targets, view, src_tid, ci_path, check_id_lists, register_candidate, check_roles, check_part_kinds,
    )
