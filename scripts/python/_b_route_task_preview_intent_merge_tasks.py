"""Task preview intent merge tasks."""

from __future__ import annotations


def _check_merge_target_intent(
    _owner, target_tid, src_tids, op, ci_path, view_map, triplet, view, check_mature_protections,
    register_candidate, f_ids, req_ids, idx,
):
    if target_tid is not None:
        if target_tid not in src_tids:
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                owning_stage="3C",
                entity_id=str(target_tid),
                expected="merge target_task_id must be one of source_task_ids or null",
                actual=target_tid,
                resume_ref=ci_path,
                path=ci_path,
            )
        if "business_id" in op and op["business_id"] != view_map[target_tid]["id"]:
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                owning_stage="3C",
                entity_id=str(target_tid),
                expected={"business_id": view_map[target_tid]["id"]},
                actual={"business_id": op["business_id"]},
                resume_ref=ci_path,
                path=ci_path,
            )
        if op.get("candidate_key") is not None:
            _owner._fail(
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                owning_stage="3C",
                entity_id=str(target_tid),
                expected="candidate_key=null when merge targets an existing target_task_id",
                actual=op.get("candidate_key"),
                resume_ref=ci_path,
                path=ci_path,
            )
        check_mature_protections(op, triplet["master"][target_tid], view_map[target_tid], view)
        for stid in src_tids:
            if stid != target_tid:
                check_mature_protections(
                    op,
                    triplet["master"][stid],
                    view_map[stid],
                    view,
                    check_identity_match=False,
                )
    else:
        for stid in src_tids:
            check_mature_protections(
                op,
                triplet["master"][stid],
                view_map[stid],
                view,
                check_identity_match=False,
                disallow_status=True,
            )
        register_candidate(
            view_name=view,
            action_name="merge",
            f_ids=f_ids,
            req_ids=req_ids,
            explicit_ckey=op.get("candidate_key"),
            explicit_bid=(
                op.get("proposed_business_id")
                if op.get("proposed_business_id") is not None
                else op.get("business_id")
            ),
            entity=f"operations[{idx}]",
        )


def _check_merge_intent(
    _owner, op, idx, ci_path, triplet, register_target, check_id_lists, check_mature_protections,
    register_candidate, check_roles, check_part_kinds,
):
    src_tids = op.get("source_task_ids")
    view = op.get("view")
    if (
        view not in ("back", "gameplay")
        or type(src_tids) is not list
        or len(src_tids) < 2
        or len(set(src_tids)) != len(src_tids)
    ):
        _owner._fail(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            owning_stage="3C",
            entity_id=f"operations[{idx}]",
            expected="at least 2 unique existing source_task_ids and valid view for merge",
            actual={"source_task_ids": src_tids, "view": view},
            resume_ref=ci_path,
            path=ci_path,
        )
    view_map = triplet["back_by_tid"] if view == "back" else triplet["gameplay_by_tid"]
    for stid in src_tids:
        if _owner._is_story_like_id(stid) or type(stid) is not int or stid not in triplet["master"] or stid not in view_map:
            _owner._fail(
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                owning_stage="3C",
                entity_id=str(stid),
                expected=f"existing positive integer task_id in {view} view",
                actual=stid,
                resume_ref=ci_path,
                path=ci_path,
            )
        register_target(view, stid)
    req_ids, f_ids = check_id_lists(op, f"operations[{idx}]")
    if "from_task_ids" in op["lineage"]:
        from_ids = op["lineage"]["from_task_ids"]
        if type(from_ids) is not list or not set(src_tids) <= set(from_ids):
            _owner._fail(
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                owning_stage="3C",
                entity_id=f"operations[{idx}]",
                expected={"lineage.from_task_ids_superset": sorted(src_tids)},
                actual=from_ids,
                resume_ref=ci_path,
                path=ci_path,
            )
    target_tid = op.get("target_task_id")
    _check_merge_target_intent(_owner,
        target_tid, src_tids, op, ci_path, view_map, triplet, view, check_mature_protections, register_candidate, f_ids, req_ids, idx,
    )
    if "roles" in op:
        check_roles(op["roles"], f"operations[{idx}].roles")
    if "part_kinds" in op:
        check_part_kinds(op["part_kinds"], f"operations[{idx}].part_kinds")
