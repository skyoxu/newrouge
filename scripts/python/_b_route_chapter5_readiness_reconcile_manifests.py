"""Verify bound manifest tests, scope, handoffs, and actor roles."""

from __future__ import annotations

from typing import Any


def _check_task_requirement_scope(m, state, origin, validated_tid, add_blocking):
    if not state.applicable_req_ids and state.total_task_obls == 0 and "integration_only_owner" not in state.task_roles:
        add_blocking(
            {
                "finding_type": "requirement_scope",
                "status": "empty_task_requirements_and_obligations",
                "priority": "P1",
                "reason": f"task {validated_tid} has empty mapped requirements and empty obligations without integration_only_owner role",
            },
            rstage="3C",
            resume_ref=m.task_resolver.TRIPLET["master"],
        )

    # Anti-N/A free-text exemption check across all applicable plans.
    na_labels = list((origin.get("non_flow_summary") or {}).get("detected_non_authoritative_labels") or [])
    if na_labels:
        all_non_flow_valid = bool(state.all_mapped_dispositions) and all(
            d == "other_verification" for d in state.all_mapped_dispositions
        )
        if not all_non_flow_valid:
            add_blocking(
                {
                    "finding_type": "non_flow_disposition",
                    "status": "non_authoritative_na_label_blocked",
                    "priority": "P1",
                    "labels": na_labels,
                    "reason": f"free-text N/A labels cannot exempt MVG/Chapter 5 obligations: {na_labels}",
                },
                rstage="5",
                resume_ref=m.task_resolver.TRIPLET["master"],
            )


def _inspect_bound_manifests(
    m,
    state, root_path, loaded_bindings, bound_manifests, validated_tid, master_tasks,
    contract_sources, add_blocking,
):
    mapping_by_tid_all: dict[int, set[str]] = {}
    for _pid, (_bref, _braw, bdoc, _mapping) in loaded_bindings.items():
        for mrow in bdoc.get("task_mappings") or []:
            mapping_by_tid_all.setdefault(mrow["task_id"], set()).update(mrow.get("roles") or [])

    for mrel, mdoc in sorted(bound_manifests.items()):
        _check_manifest_self_lock(m, state, mrel, mdoc, add_blocking)
        tests_by_id = _inspect_manifest_tests(m, state, mrel, mdoc, validated_tid, add_blocking)
        _inspect_manifest_handoffs(m,
            state, root_path, mrel, mdoc, validated_tid, master_tasks, mapping_by_tid_all,
            contract_sources, tests_by_id, add_blocking,
        )


def _check_manifest_self_lock(m, state, mrel, mdoc, add_blocking):
    dedicated_owners = m.mvg_manifest._dedicated_integration_owner_task_ids(mdoc.get("flows") or [])
    declared_blockers = set((mdoc.get("coverage") or {}).get("blocking_task_ids") or [])
    self_locked = sorted(dedicated_owners & declared_blockers)
    if self_locked:
        state.self_lock_detected = True
        add_blocking(
            {
                "finding_type": "role_handoff",
                "status": "integration_owner_self_lock",
                "priority": "P1",
                "manifest": mrel,
                "self_locked_task_ids": self_locked,
                "reason": f"integration_only_owner task(s) {self_locked} self-locked in coverage.blocking_task_ids",
            },
            reason_code=m.codec.ReasonCode.DIGEST_CYCLE,
            rstage="5",
            resume_ref=mrel,
        )



def _inspect_manifest_tests(m, state, mrel, mdoc, validated_tid, add_blocking):
    applicable_flow_test_ids: set[str] = set(state.task_assigned_test_ids)
    for flow in mdoc.get("flows") or []:
        if validated_tid not in (flow.get("task_ids") or []):
            continue
        applicable_flow_test_ids.update(str(t) for t in (flow.get("test_ids") or []) if str(t).strip())
        for edge in flow.get("handoffs") or []:
            applicable_flow_test_ids.update(str(t) for t in (edge.get("test_ids") or []) if str(t).strip())

    tests_by_id: dict[str, dict[str, Any]] = {}
    for trow in mdoc.get("tests") or []:
        tid_str = str(trow.get("id") or "")
        tests_by_id[tid_str] = trow
        tpath = str(trow.get("path") or "").strip().replace("\\", "/")
        is_task_test = tid_str in applicable_flow_test_ids
        _check_manifest_test_row(m, state, mrel, trow, tid_str, tpath, is_task_test, add_blocking)
    return tests_by_id


def _check_manifest_test_row(m, state, mrel, trow, tid_str, tpath, is_task_test, add_blocking):
    if trow.get("state") == "planned":
        tsel = str(trow.get("selector") or "").strip()
        min_tests = trow.get("min_tests")
        if (
            not tpath
            or not tsel
            or type(min_tests) is not int
            or min_tests < 1
            or not m._is_substantive_text(trow.get("evidence_level"))
        ):
            add_blocking(
                {
                    "finding_type": "planned_test",
                    "category": "planned-only",
                    "status": "incomplete_planned_test",
                    "priority": "P1",
                    "test_id": tid_str,
                    "manifest": mrel,
                    "reason": f"planned test {tid_str} lacks explicit path, selector, evidence_level, or min_tests >= 1",
                },
                rstage="5",
                resume_ref=mrel,
            )
        else:
            if is_task_test:
                state.planned_test_paths.add(tpath)
                state.bound_manifest_test_paths.add(tpath)
            state.planned_tests.append(
                {
                    "manifest": mrel,
                    "id": tid_str,
                    "kind": trow.get("kind"),
                    "evidence_level": trow.get("evidence_level"),
                    "path": tpath,
                    "selector": tsel,
                    "min_tests": min_tests,
                    "state": "planned",
                    "implementation_verified": False,
                    "runtime_verified": False,
                }
            )
    else:
        # Existing implemented test must still have min_tests >= 1 (no threshold lowering).
        min_tests = trow.get("min_tests")
        if type(min_tests) is not int or min_tests < 1:
            add_blocking(
                {
                    "finding_type": "quality_floor",
                    "category": "test-false-green",
                    "status": "test_threshold_lowered",
                    "priority": "P0",
                    "test_id": tid_str,
                    "manifest": mrel,
                    "reason": f"test {tid_str} has invalid min_tests={min_tests}",
                },
                rstage="5",
                resume_ref=mrel,
            )
        elif is_task_test and tpath:
            state.bound_manifest_test_paths.add(tpath)


def _inspect_manifest_handoffs(
    m,
    state, root_path, mrel, mdoc, validated_tid, master_tasks, mapping_by_tid_all,
    contract_sources, tests_by_id, add_blocking,
):
    for flow in mdoc.get("flows") or []:
        flow_task_ids = [t for t in (flow.get("task_ids") or []) if type(t) is int]
        if validated_tid not in flow_task_ids:
            continue
        flow_task_id_set = set(flow_task_ids)
        for edge in flow.get("handoffs") or []:
            state.handoff_count += 1
            p_tid = edge.get("producer_task")
            c_tid = edge.get("consumer_task")
            o_tid = edge.get("owner_task")
            c_ref = str(edge.get("contract_ref") or "").strip().replace("\\", "/")
            e_tids = list(edge.get("test_ids") or [])
            _check_handoff_references(m,
                state, mrel, flow, flow_task_id_set, edge, p_tid, c_tid, o_tid, validated_tid,
                master_tasks, add_blocking,
            )
            _check_handoff_actor_roles(m, state, mrel, p_tid, c_tid, validated_tid, mapping_by_tid_all, add_blocking)
            _check_handoff_owner_role(m, state, mrel, o_tid, validated_tid, mapping_by_tid_all, add_blocking)
            _check_handoff_evidence(m,
                state, root_path, mrel, flow, c_ref, e_tids, validated_tid, (p_tid, c_tid, o_tid),
                contract_sources, tests_by_id, add_blocking,
            )


def _check_handoff_references(
    m,
    state, mrel, flow, flow_task_id_set, edge, p_tid, c_tid, o_tid, validated_tid, master_tasks, add_blocking,
):
    if type(o_tid) is not int or o_tid not in master_tasks or o_tid not in flow_task_id_set:
        state.unowned_handoffs.append({"manifest": mrel, "flow_id": flow.get("id"), "edge": edge})
        add_blocking(
            {
                "finding_type": "handoff",
                "status": "unowned_handoff",
                "priority": "P1",
                "flow_id": flow.get("id"),
                "reason": f"handoff in flow {flow.get('id')} has missing, unknown, or out-of-flow owner_task={o_tid}",
            },
            reason_code=m.codec.ReasonCode.UNRESOLVED_REFERENCE,
            rstage="5",
            resume_ref=mrel,
        )
    if type(p_tid) is not int or p_tid not in master_tasks or type(c_tid) is not int or c_tid not in master_tasks:
        state.unowned_handoffs.append({"manifest": mrel, "flow_id": flow.get("id"), "edge": edge})
        add_blocking(
            {
                "finding_type": "handoff",
                "status": "unowned_handoff",
                "priority": "P1",
                "flow_id": flow.get("id"),
                "reason": f"handoff in flow {flow.get('id')} references unknown producer={p_tid} or consumer={c_tid}",
            },
            reason_code=m.codec.ReasonCode.UNRESOLVED_REFERENCE,
            rstage="5",
            resume_ref=mrel,
        )

    # Record prerequisite relationships derived from handoff roles.
    if validated_tid == c_tid and type(p_tid) is int and p_tid != validated_tid:
        state.required_prereq_deps.add(p_tid)
    if validated_tid == o_tid and "integration_only_owner" in state.task_roles:
        if type(p_tid) is int and p_tid != validated_tid:
            state.required_prereq_deps.add(p_tid)
        if type(c_tid) is int and c_tid != validated_tid:
            state.required_prereq_deps.add(c_tid)



def _check_handoff_actor_roles(m, state, mrel, p_tid, c_tid, validated_tid, mapping_by_tid_all, add_blocking):
    if validated_tid == p_tid and "producer" not in state.task_roles:
        add_blocking(
            {
                "finding_type": "role_handoff",
                "status": "role_mismatch",
                "priority": "P1",
                "task_id": validated_tid,
                "reason": f"task {validated_tid} is handoff producer_task but lacks producer role in Stage-5 binding",
            },
            reason_code=m.codec.ReasonCode.MAPPING_MISMATCH,
            rstage="5",
            resume_ref=mrel,
        )
    elif p_tid in mapping_by_tid_all and "producer" not in mapping_by_tid_all[p_tid]:
        add_blocking(
            {
                "finding_type": "role_handoff",
                "status": "role_mismatch",
                "priority": "P1",
                "task_id": p_tid,
                "reason": f"producer_task {p_tid} missing producer role in Stage-5 binding",
            },
            reason_code=m.codec.ReasonCode.MAPPING_MISMATCH,
            rstage="5",
            resume_ref=mrel,
        )
    if validated_tid == c_tid and "consumer" not in state.task_roles:
        add_blocking(
            {
                "finding_type": "role_handoff",
                "status": "role_mismatch",
                "priority": "P1",
                "task_id": validated_tid,
                "reason": f"task {validated_tid} is handoff consumer_task but lacks consumer role in Stage-5 binding",
            },
            reason_code=m.codec.ReasonCode.MAPPING_MISMATCH,
            rstage="5",
            resume_ref=mrel,
        )
    elif c_tid in mapping_by_tid_all and "consumer" not in mapping_by_tid_all[c_tid]:
        add_blocking(
            {
                "finding_type": "role_handoff",
                "status": "role_mismatch",
                "priority": "P1",
                "task_id": c_tid,
                "reason": f"consumer_task {c_tid} missing consumer role in Stage-5 binding",
            },
            reason_code=m.codec.ReasonCode.MAPPING_MISMATCH,
            rstage="5",
            resume_ref=mrel,
        )



def _check_handoff_owner_role(m, state, mrel, o_tid, validated_tid, mapping_by_tid_all, add_blocking):
    if validated_tid == o_tid and not (
        state.task_roles & {"integration_only_owner", "producer", "consumer"}
    ):
        add_blocking(
            {
                "finding_type": "role_handoff",
                "status": "role_mismatch",
                "priority": "P1",
                "task_id": validated_tid,
                "reason": f"task {validated_tid} is handoff owner_task but lacks valid owner role in Stage-5 binding",
            },
            reason_code=m.codec.ReasonCode.MAPPING_MISMATCH,
            rstage="5",
            resume_ref=mrel,
        )
    elif o_tid in mapping_by_tid_all and not (
        mapping_by_tid_all[o_tid] & {"integration_only_owner", "producer", "consumer"}
    ):
        add_blocking(
            {
                "finding_type": "role_handoff",
                "status": "role_mismatch",
                "priority": "P1",
                "task_id": o_tid,
                "reason": f"owner_task {o_tid} lacks valid owner role in Stage-5 binding",
            },
            reason_code=m.codec.ReasonCode.MAPPING_MISMATCH,
            rstage="5",
            resume_ref=mrel,
        )



def _check_handoff_evidence(
    m,
    state, root_path, mrel, flow, c_ref, e_tids, validated_tid, role_task_ids,
    contract_sources, tests_by_id, add_blocking,
):
    if not c_ref:
        add_blocking(
            {
                "finding_type": "handoff",
                "status": "missing_handoff_contract",
                "priority": "P1",
                "flow_id": flow.get("id"),
                "contract_ref": c_ref,
                "reason": "handoff contract_ref is empty",
            },
            reason_code=m.codec.ReasonCode.UNRESOLVED_REFERENCE,
            rstage="4",
            resume_ref=mrel,
        )
    elif (root_path / c_ref).is_file() or c_ref in state.planned_obj_paths:
        pass
    else:
        bound_handoff_c = (
            m.contract_bindings.resolve_contract(root_path, c_ref, sources=contract_sources)
            if contract_sources
            else None
        )
        if bound_handoff_c is not None:
            if validated_tid in role_task_ids:
                state.extra_contract_refs.add(c_ref)
        else:
            add_blocking(
                {
                    "finding_type": "handoff",
                    "status": "missing_handoff_contract",
                    "priority": "P1",
                    "flow_id": flow.get("id"),
                    "contract_ref": c_ref,
                    "reason": f"handoff contract_ref missing, unplanned, and unresolved logically: {c_ref}",
                },
                reason_code=m.codec.ReasonCode.UNRESOLVED_REFERENCE,
                rstage="4",
                resume_ref=mrel,
            )
    if not e_tids or any(tid_s not in tests_by_id for tid_s in e_tids):
        add_blocking(
            {
                "finding_type": "handoff",
                "status": "missing_handoff_tests",
                "priority": "P1",
                "flow_id": flow.get("id"),
                "test_ids": e_tids,
                "reason": f"handoff test_ids missing or unresolved in manifest {mrel}",
            },
            reason_code=m.codec.ReasonCode.UNRESOLVED_REFERENCE,
            rstage="5",
            resume_ref=mrel,
        )
