"""Stage5 obligations role prerequisites."""

from __future__ import annotations

from typing import Any


def _verify_role_prerequisites(_owner, conserved_task_ids, plan_id, request, triplet):
    role_checks = request.get("role_handoff_checks") or {}
    _owner._require(
        not role_checks.get("require_self_done", False),
        "no self-done prerequisite (entering Stage-5/6 never requires self Task done)",
        {"require_self_done": True},
        _owner.codec.ReasonCode.DIGEST_CYCLE,
        entity_id=plan_id,
        return_stage="5",
    )
    _owner._require(
        not role_checks.get("require_integration_owner_api", False),
        "integration_only_owner does not require runtime API objects",
        {"require_integration_owner_api": True},
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=plan_id,
        return_stage="5",
    )

    back_by_tid: dict[int, list[dict[str, Any]]] = {}
    for row in triplet["docs"]["back"]:
        back_by_tid.setdefault(row["taskmaster_id"], []).append(row)
    gameplay_by_tid: dict[int, list[dict[str, Any]]] = {}
    for row in triplet["docs"]["gameplay"]:
        gameplay_by_tid.setdefault(row["taskmaster_id"], []).append(row)

    declared_prereqs = role_checks.get("declared_prerequisites") or {}
    dependency_summary: dict[str, Any] = {}
    for tid in conserved_task_ids:
        try:
            direct_deps, transitive_deps = _owner.input_set._compute_dependency_closure(
                tid,
                master_tasks=triplet["master"],
                back_by_tid=back_by_tid,
                gameplay_by_tid=gameplay_by_tid,
                views=triplet["views"],
            )
        except _owner.codec.CodecError as err:
            _owner._fail(
                err.diagnostic.reason_code,
                err.diagnostic.expected,
                err.diagnostic.actual,
                entity_id=str(tid),
                resume_ref=err.diagnostic.resume_ref or _owner.TRIPLET["master"],
                stage=err.diagnostic.stage,
                return_stage="3C",
            )
        _owner._require(
            tid not in transitive_deps,
            "acyclic prerequisites with no self-lock",
            {"task_id": tid, "transitive_deps": transitive_deps},
            _owner.codec.ReasonCode.DIGEST_CYCLE,
            entity_id=str(tid),
            resume_ref=_owner.TRIPLET["master"],
            return_stage="3C",
        )
        if str(tid) in declared_prereqs:
            decl = set(declared_prereqs[str(tid)])
            erased = sorted(set(direct_deps) - decl)
            _owner._require(
                not erased,
                "preserve all declared Task prerequisites (no erasing dependencies)",
                {"task_id": tid, "erased_prerequisites": erased, "declared": sorted(decl)},
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                entity_id=str(tid),
                resume_ref=_owner.TRIPLET["master"],
                return_stage="3C",
            )
        dependency_summary[str(tid)] = {
            "direct_dependencies": direct_deps,
            "transitive_dependencies": transitive_deps,
            "self_done_required": False,
            "non_done_dependencies_legal": True,
            "non_done_dependency_ids": [
                dep for dep in transitive_deps if str(triplet["master"][dep].get("status", "")).lower() != "done"
            ],
        }
    return dependency_summary
