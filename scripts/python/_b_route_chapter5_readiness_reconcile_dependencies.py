"""Reconcile prerequisite edges and overlapping implementation decisions."""

from __future__ import annotations

from typing import Any


def _reconcile_dependencies(
    m,
    validated_tid, master_tasks, back_by_tid, gameplay_by_tid, views, state, decisions_doc, add_blocking,
):
    direct_deps = _read_and_check_dependency_closure(m,
        validated_tid, master_tasks, back_by_tid, gameplay_by_tid, views, state, add_blocking,
    )
    dependency_decisions = _index_dependency_decisions(m, decisions_doc, add_blocking)
    dependency_corrections: list[dict[str, Any]] = []
    all_expected = sorted(set(direct_deps) | state.required_prereq_deps)
    for dep in all_expected:
        _reconcile_dependency(m,
            dep, dependency_decisions.get(dep), dep in state.required_prereq_deps, dep in direct_deps,
            validated_tid, dependency_corrections, add_blocking,
        )
    return direct_deps, dependency_corrections


def _read_and_check_dependency_closure(
    m,
    validated_tid, master_tasks, back_by_tid, gameplay_by_tid, views, state, add_blocking,
):
    try:
        direct_deps, transitive_deps = m.input_set._compute_dependency_closure(
            validated_tid,
            master_tasks=master_tasks,
            back_by_tid=back_by_tid,
            gameplay_by_tid=gameplay_by_tid,
            views=views,
        )
    except m.codec.CodecError as err:
        add_blocking(
            {
                "finding_type": "dependency",
                "status": "invalid_dependency",
                "priority": "P1",
                "reason": f"dependency closure failed: {err.diagnostic.reason_code.value} ({err.diagnostic.actual})",
            },
            reason_code=err.diagnostic.reason_code,
            rstage="3C",
            resume_ref=m.task_resolver.TRIPLET["master"],
        )
        direct_deps, transitive_deps = [], []

    if validated_tid in transitive_deps:
        state.self_lock_detected = True
        add_blocking(
            {
                "finding_type": "dependency",
                "status": "invalid_dependency",
                "priority": "P1",
                "reason": f"task {validated_tid} depends on itself (self-lock cycle)",
            },
            reason_code=m.codec.ReasonCode.DIGEST_CYCLE,
            rstage="3C",
            resume_ref=m.task_resolver.TRIPLET["master"],
        )
    return direct_deps



def _index_dependency_decisions(m, decisions_doc, add_blocking):
    raw_dep_decisions = decisions_doc.get("dependency_decisions")
    dep_by_id: dict[int, dict[str, Any]] = {}
    if "dependency_decisions" in decisions_doc and raw_dep_decisions is not None:
        if type(raw_dep_decisions) is not list:
            add_blocking(
                {
                    "finding_type": "decisions_schema",
                    "status": "invalid_decisions_schema",
                    "priority": "P1",
                    "field": "dependency_decisions",
                    "reason": "decisions.dependency_decisions must be a list",
                },
                rstage="5",
            )
        else:
            for idx_d, row in enumerate(raw_dep_decisions):
                if type(row) is not dict:
                    add_blocking(
                        {
                            "finding_type": "decisions_schema",
                            "status": "invalid_decisions_schema",
                            "priority": "P1",
                            "field": "dependency_decisions",
                            "reason": f"decisions.dependency_decisions[{idx_d}] must be an object",
                        },
                        rstage="5",
                    )
                    continue
                raw_did = row.get("dependency_id")
                did_str = m._canonical_task_id_str(raw_did)
                if m._POS_INT_RE.fullmatch(did_str) is None:
                    add_blocking(
                        {
                            "finding_type": "decisions_schema",
                            "status": "invalid_decisions_schema",
                            "priority": "P1",
                            "field": "dependency_decisions",
                            "dependency_id": raw_did,
                            "reason": f"decisions.dependency_decisions[{idx_d}] has invalid dependency_id={raw_did}",
                        },
                        rstage="5",
                    )
                    continue
                did_int = int(did_str)
                if did_int in dep_by_id:
                    add_blocking(
                        {
                            "finding_type": "decisions_schema",
                            "status": "duplicate_decision_key",
                            "priority": "P1",
                            "field": "dependency_decisions",
                            "dependency_id": str(did_int),
                            "reason": f"duplicate dependency_decisions entry for dependency_id={did_int}",
                        },
                        rstage="5",
                    )
                    continue
                dep_by_id[did_int] = row
    return dep_by_id



def _reconcile_dependency(
    m,
    dep, dec, required_prerequisite, is_recorded, validated_tid, dependency_corrections, add_blocking,
):
    if required_prerequisite and not is_recorded:
        # Taskmaster erased a handoff prerequisite!
        add_blocking(
            {
                "finding_type": "dependency",
                "status": "erased_prerequisite_dependency",
                "priority": "P1",
                "dependency_id": str(dep),
                "reason": f"required handoff prerequisite task {dep} is missing from Task {validated_tid} dependencies",
            },
            reason_code=m.codec.ReasonCode.MAPPING_MISMATCH,
            rstage="3C",
            resume_ref=m.task_resolver.TRIPLET["master"],
        )
        return
    if dec is None:
        dependency_corrections.append(
            {
                "dependency_id": str(dep),
                "action": "needs_human_decision",
                "reason": "dependency lacks explicit Chapter 5 dependency_decisions entry",
                "dependency_evidence": [],
            }
        )
        add_blocking(
            {
                "finding_type": "dependency",
                "status": "dependency_unresolved",
                "priority": "P1",
                "dependency_id": str(dep),
                "reason": f"dependency {dep} lacks explicit Chapter 5 dependency_decisions review",
            },
            rstage="5",
        )
        return
    _record_dependency_decision(m, dep, dec, required_prerequisite, dependency_corrections, add_blocking)


def _record_dependency_decision(m, dep, dec, required_prerequisite, dependency_corrections, add_blocking):
    action = str(dec.get("action") or "").strip()
    reason = str(dec.get("dependency_reason") or dec.get("reason") or "").strip()
    evidence = [
        str(x).strip()
        for x in (dec.get("dependency_evidence") or dec.get("evidence") or [])
        if str(x).strip()
    ]
    relation = str(dec.get("relation") or "").strip()
    if action == "remove" and required_prerequisite:
        add_blocking(
            {
                "finding_type": "dependency",
                "status": "erased_prerequisite_dependency",
                "priority": "P1",
                "dependency_id": str(dep),
                "reason": f"cannot erase required handoff prerequisite dependency {dep}",
            },
            reason_code=m.codec.ReasonCode.MAPPING_MISMATCH,
            rstage="3C",
        )
        return
    effective_action = "keep" if action == "add" else action
    valid_dep = effective_action in {"keep", "remove"} and m._is_substantive_text(reason)
    if effective_action == "keep":
        valid_dep = valid_dep and relation in m.ALLOWED_DEPENDENCY_RELATIONS and bool(evidence)
    if not valid_dep:
        dependency_corrections.append(
            {
                "dependency_id": str(dep),
                "action": "needs_human_decision",
                "relation": relation,
                "dependency_reason": reason,
                "dependency_evidence": evidence,
            }
        )
        add_blocking(
            {
                "finding_type": "dependency",
                "status": "dependency_unresolved",
                "priority": "P1",
                "dependency_id": str(dep),
                "reason": f"dependency {dep} decision lacks valid relation/reason/evidence",
            },
            rstage="5",
        )
    else:
        dependency_corrections.append(
            {
                "dependency_id": str(dep),
                "action": effective_action,
                "relation": relation,
                "dependency_reason": reason,
                "dependency_evidence": evidence,
            }
        )


def _reconcile_overlap(m, decisions_doc, overlap_candidates, add_blocking, add_concern):
    overlap_by_other = _index_overlap_decisions(m, decisions_doc, add_blocking)
    overlap_reviews: list[dict[str, Any]] = []
    for other in sorted(overlap_candidates):
        other_id = m._canonical_task_id_str(other)
        dec = overlap_by_other.get(other_id) or {}
        status = str(dec.get("status") or "").strip()
        rationale = str(dec.get("rationale") or "").strip()
        if status not in m.ALLOWED_OVERLAP_DECISIONS or not m._is_substantive_text(rationale):
            status = "needs_human_decision"
            add_concern(
                {
                    "finding_type": "overlap",
                    "category": "overlap",
                    "status": "needs_human_decision",
                    "priority": "P2",
                    "other_task_id": other_id,
                    "reason": f"overlap candidate {other_id} lacks reviewed overlap_decisions entry",
                },
                rstage="5",
            )
        overlap_reviews.append(
            {
                "other_task_id": other_id,
                "status": status,
                "rationale": rationale,
            }
        )
    return overlap_reviews



def _index_overlap_decisions(m, decisions_doc, add_blocking):
    raw_overlap = decisions_doc.get("overlap_decisions")
    overlap_by_other: dict[str, dict[str, Any]] = {}
    if "overlap_decisions" in decisions_doc and raw_overlap is not None:
        if type(raw_overlap) is not list:
            add_blocking(
                {
                    "finding_type": "decisions_schema",
                    "status": "invalid_decisions_schema",
                    "priority": "P1",
                    "field": "overlap_decisions",
                    "reason": "decisions.overlap_decisions must be a list",
                },
                rstage="5",
            )
        else:
            for idx_o, row in enumerate(raw_overlap):
                if type(row) is not dict:
                    add_blocking(
                        {
                            "finding_type": "decisions_schema",
                            "status": "invalid_decisions_schema",
                            "priority": "P1",
                            "field": "overlap_decisions",
                            "reason": f"decisions.overlap_decisions[{idx_o}] must be an object",
                        },
                        rstage="5",
                    )
                    continue
                oid_str = m._canonical_task_id_str(row.get("other_task_id"))
                if not oid_str:
                    add_blocking(
                        {
                            "finding_type": "decisions_schema",
                            "status": "invalid_decisions_schema",
                            "priority": "P1",
                            "field": "overlap_decisions",
                            "reason": f"decisions.overlap_decisions[{idx_o}] lacks other_task_id",
                        },
                        rstage="5",
                    )
                    continue
                if oid_str in overlap_by_other:
                    add_blocking(
                        {
                            "finding_type": "decisions_schema",
                            "status": "duplicate_decision_key",
                            "priority": "P1",
                            "field": "overlap_decisions",
                            "other_task_id": oid_str,
                            "reason": f"duplicate overlap_decisions entry for other_task_id={oid_str}",
                        },
                        rstage="5",
                    )
                    continue
                overlap_by_other[oid_str] = row
    return overlap_by_other
