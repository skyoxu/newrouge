"""Check applicable planned objects, obligations, and bound requirements."""

from __future__ import annotations

from types import SimpleNamespace


def _analyze_plan_scope(
    m,
    root_path, validated_tid, loaded_plans, loaded_bindings, master_tasks, bound_manifests, add_blocking,
):
    state = _new_plan_scope(m)
    contract_sources = (
        m.records._Bytes({}, root_path).contracts()
        if (root_path / "Game.Core/Contracts").is_dir()
        else {}
    )

    for pid in sorted(loaded_bindings):
        bref, _braw, bdoc, mapping = loaded_bindings[pid]
        pref, _praw, pdoc = loaded_plans[pid]
        state.task_roles.update(mapping.get("roles") or [])
        plan_mapped_req_ids = sorted(set(mapping.get("requirement_ids") or []))
        state.applicable_req_ids.update(plan_mapped_req_ids)
        plan = SimpleNamespace(pid=pid, bref=bref, bdoc=bdoc, mapping=mapping, pref=pref, pdoc=pdoc)
        _collect_stage4_planned_objects(m, plan, state, validated_tid, add_blocking)
        _check_implementation_objects(m, plan, state, root_path, validated_tid, master_tasks, contract_sources, add_blocking)
        _check_plan_requirements(m, plan, state, plan_mapped_req_ids, add_blocking)
        _verify_stage5_semantics(m, plan, master_tasks, bound_manifests, add_blocking)
    return state, contract_sources


def _new_plan_scope(m, ):
    return SimpleNamespace(
        planned_objects=[], planned_tests=[], planned_obj_paths=set(), planned_test_paths=set(),
        bound_manifest_test_paths=set(), applicable_req_ids=set(), deferred_req_ids=set(), other_verif_paths=set(),
        extra_contract_refs=set(), task_roles=set(), required_prereq_deps=set(), unowned_handoffs=[],
        handoff_count=0, self_lock_detected=False, total_task_obls=0, task_assigned_test_ids=set(),
        all_mapped_dispositions=[],
    )


def _collect_stage4_planned_objects(m, plan, state, validated_tid, add_blocking):
    try:
        s4_sem = m.ch4_binding.extract_stage4_semantics(plan.pdoc, plan.bdoc)
    except m.codec.CodecError as err:
        add_blocking(
            {
                "finding_type": "stage4_semantics",
                "status": "stage4_semantics_invalid",
                "priority": "P1",
                "reason": f"Stage-4 semantics invalid for {plan.pid}: {err.diagnostic.actual}",
            },
            reason_code=err.diagnostic.reason_code,
            rstage="4",
            resume_ref=plan.bref["path"],
        )
        s4_sem = {"planned_objects": [], "existing_objects": []}

    # Check planned objects completeness (no fake disk stubs required; target_ref may be null!).
    for pobj in s4_sem.get("planned_objects") or []:
        if validated_tid not in (pobj.get("responsible_task_ids") or []):
            continue
        tref = pobj.get("target_ref")
        tpath = str(tref.get("ref") or "").strip().replace("\\", "/") if type(tref) is dict else None
        if not m._is_substantive_text(pobj.get("expected_type")) or not pobj.get("later_checks"):
            add_blocking(
                {
                    "finding_type": "planned_object",
                    "category": "planned-only",
                    "status": "incomplete_planned_object",
                    "priority": "P1",
                    "object_id": pobj.get("id"),
                    "reason": f"planned object {pobj.get('id')} lacks explicit expected_type or later_checks",
                },
                rstage="4",
                resume_ref=plan.bref["path"],
            )
        else:
            if tpath:
                state.planned_obj_paths.add(tpath)
            state.planned_objects.append(
                {
                    "plan_id": plan.pid,
                    "id": pobj["id"],
                    "kind": pobj["kind"],
                    "expected_type": pobj["expected_type"],
                    "later_checks": list(pobj["later_checks"]),
                    "target_ref": tpath,
                    "responsible_task_ids": list(pobj["responsible_task_ids"]),
                    "implementation_verified": False,
                    "runtime_verified": False,
                }
            )



def _check_implementation_objects(m, plan, state, root_path, validated_tid, master_tasks, contract_sources, add_blocking):
    for obj in plan.bdoc.get("implementation_objects") or []:
        if validated_tid not in (obj.get("responsible_task_ids") or []):
            continue
        meta = m.ch4_binding._parse_prefixed_json(obj.get("lifecycle", ""), m.ch4_binding.STAGE4_LIFECYCLE_PREFIX) or {}
        if meta.get("claimed_implemented") is True or meta.get("runtime_verified") is True:
            if obj.get("availability") == "planned":
                add_blocking(
                    {
                        "finding_type": "planned_object",
                        "category": "planned-only",
                        "status": "planned_marked_implemented",
                        "priority": "P0",
                        "object_id": obj.get("id"),
                        "reason": f"planned object {obj.get('id')} cannot claim implemented or runtime_verified",
                    },
                    rstage="4",
                    resume_ref=plan.bref["path"],
                )
        obj_cref = str(meta.get("contract_ref") or "").strip().replace("\\", "/")
        if obj_cref:
            if (root_path / obj_cref).is_file() or obj_cref in state.planned_obj_paths:
                if obj_cref.startswith("Game.Core/Contracts/"):
                    state.extra_contract_refs.add(obj_cref)
            else:
                bound_obj_c = (
                    m.contract_bindings.resolve_contract(root_path, obj_cref, sources=contract_sources)
                    if contract_sources
                    else None
                )
                if bound_obj_c is not None:
                    state.extra_contract_refs.add(obj_cref)
                else:
                    add_blocking(
                        {
                            "finding_type": "authority_scope",
                            "status": "contract_missing",
                            "authority_type": "contract",
                            "authority_ref": obj_cref,
                            "object_id": obj.get("id"),
                            "priority": "P1",
                            "reason": f"Stage-4 object {obj.get('id')} contract_ref unresolved: {obj_cref}",
                        },
                        reason_code=m.codec.ReasonCode.UNRESOLVED_REFERENCE,
                        rstage="4",
                        resume_ref=plan.bref["path"],
                    )
        handoff = meta.get("handoff")
        if type(handoff) is dict:
            state.handoff_count += 1
            owner_val = handoff.get("owner")
            owner_task_val = handoff.get("owner_task")
            owner_ok = (type(owner_val) is str and m._is_substantive_text(owner_val)) or (
                type(owner_task_val) is int and owner_task_val in master_tasks
            )
            if owner_task_val is not None and (
                type(owner_task_val) is not int or owner_task_val not in master_tasks
            ):
                owner_ok = False
            if not owner_ok:
                state.unowned_handoffs.append({"plan_id": plan.pid, "object_id": obj.get("id"), "handoff": handoff})
                add_blocking(
                    {
                        "finding_type": "handoff",
                        "status": "unowned_handoff",
                        "priority": "P1",
                        "object_id": obj.get("id"),
                        "reason": f"Stage-4 object {obj.get('id')} has an unowned or invalid handoff",
                    },
                    rstage="4",
                    resume_ref=plan.bref["path"],
                )


def _check_plan_requirements(m, plan, state, plan_mapped_req_ids, add_blocking):
    verif_by_req = {r["requirement_id"]: r for r in plan.pdoc.get("requirement_verification") or []}
    app_by_req = {r["requirement_id"]: r for r in plan.pdoc.get("applicability") or []}
    ev_refs_by_key = {(r["owner"], r["ref"]): r for r in plan.pdoc.get("evidence_source_refs") or []}
    obl_by_id = {o["id"]: o for o in plan.bdoc.get("obligations") or []}
    task_obls = [obl_by_id[oid] for oid in (plan.mapping.get("obligation_ids") or []) if oid in obl_by_id]
    state.total_task_obls += len(task_obls)
    for tobl in task_obls:
        state.task_assigned_test_ids.update(str(t) for t in (tobl.get("test_ids") or []) if str(t).strip())

    for rid in plan_mapped_req_ids:
        _check_requirement(m,
            plan, state, rid, verif_by_req, app_by_req, ev_refs_by_key, task_obls, add_blocking,
        )


def _check_requirement(m, plan, state, rid, verif_by_req, app_by_req, ev_refs_by_key, task_obls, add_blocking):
    if rid not in verif_by_req or rid not in app_by_req:
        add_blocking(
            {
                "finding_type": "requirement_disposition",
                "status": "missing_3b_requirement_verification",
                "priority": "P1",
                "plan_id": plan.pid,
                "requirement_id": rid,
                "reason": f"requirement {rid} in plan {plan.pid} lacks 3B requirement_verification or applicability entry",
            },
            reason_code=m.codec.ReasonCode.UNRESOLVED_REFERENCE,
            rstage="3B",
            resume_ref=plan.pref["path"],
        )
        return
    vrow = verif_by_req[rid]
    app_row = app_by_req[rid]
    disp = str(vrow.get("disposition") or "")
    state.all_mapped_dispositions.append(disp)
    if not m._is_substantive_text(vrow.get("rationale")) or not m._is_substantive_text(app_row.get("rationale")):
        add_blocking(
            {
                "finding_type": "requirement_disposition",
                "status": "invalid_requirement_rationale",
                "priority": "P1",
                "plan_id": plan.pid,
                "requirement_id": rid,
                "reason": f"requirement {rid} in plan {plan.pid} lacks substantive non-N/A 3B rationale",
            },
            rstage="3B",
            resume_ref=plan.pref["path"],
        )
    if disp == "source_gap":
        add_blocking(
            {
                "finding_type": "requirement_disposition",
                "status": "source_gap_unresolved",
                "priority": "P1",
                "plan_id": plan.pid,
                "requirement_id": rid,
                "reason": f"requirement {rid} has unresolved source_gap disposition",
            },
            rstage="3A",
            resume_ref=plan.pref["path"],
        )
    elif disp == "deferred":
        state.deferred_req_ids.add(rid)
        if not m._is_substantive_text(vrow.get("rationale")) or not vrow.get("authority_ref"):
            add_blocking(
                {
                    "finding_type": "requirement_disposition",
                    "status": "invalid_deferred_disposition",
                    "priority": "P1",
                    "plan_id": plan.pid,
                    "requirement_id": rid,
                    "reason": f"deferred requirement {rid} lacks substantive rationale or authority_ref",
                },
                rstage="3B",
                resume_ref=plan.pref["path"],
            )
    elif disp == "other_verification":
        _check_other_verification_requirement(m, plan, state, rid, vrow, app_row, ev_refs_by_key, add_blocking)
    elif disp == "flow":
        _check_flow_requirement(m, plan, rid, vrow, task_obls, add_blocking)


def _check_other_verification_requirement(m, plan, state, rid, vrow, app_row, ev_refs_by_key, add_blocking):
    if (
        not m._is_substantive_text(vrow.get("rationale"))
        or not m._is_substantive_text(app_row.get("rationale"))
        or not vrow.get("sink_id")
        or not vrow.get("verification_ref")
    ):
        add_blocking(
            {
                "finding_type": "non_flow_disposition",
                "status": "invalid_non_flow_exemption",
                "priority": "P1",
                "plan_id": plan.pid,
                "requirement_id": rid,
                "reason": f"non-Flow requirement {rid} lacks substantive 3B rationale or verification_ref",
            },
            rstage="5",
            resume_ref=plan.pref["path"],
        )
    else:
        oref = ev_refs_by_key.get(("other_verification", vrow["verification_ref"]))
        if oref is None:
            add_blocking(
                {
                    "finding_type": "non_flow_disposition",
                    "status": "missing_other_verification_ref",
                    "priority": "P1",
                    "plan_id": plan.pid,
                    "requirement_id": rid,
                    "reason": f"other_verification ref {vrow['verification_ref']} missing from evidence_source_refs",
                },
                rstage="5",
                resume_ref=plan.pref["path"],
            )
        else:
            for frow in oref.get("files") or []:
                state.other_verif_paths.add(m.preflight.path(frow["path"]))



def _check_flow_requirement(m, plan, rid, vrow, task_obls, add_blocking):
    # Verify a Stage-5 MVG manifest obligation covers this flow requirement!
    fid = vrow.get("flow_id")
    has_manifest_obl = any(
        v.get("owner") in ("manifest", "mvg_manifest")
        for tobl in task_obls
        if (rid in tobl.get("requirement_ids", []) or fid in tobl.get("flow_ids", []))
        for v in tobl.get("verification_refs", [])
    )
    if not has_manifest_obl:
        add_blocking(
            {
                "finding_type": "stage5_obligation",
                "status": "missing_mvg_manifest_obligation",
                "priority": "P1",
                "plan_id": plan.pid,
                "requirement_id": rid,
                "flow_id": fid,
                "reason": f"Flow requirement {rid} ({fid}) lacks a bound Stage-5 MVG manifest obligation",
            },
            rstage="5",
            resume_ref=plan.bref["path"],
        )



def _verify_stage5_semantics(m, plan, master_tasks, bound_manifests, add_blocking):
    try:
        m.stage5_obls.extract_stage5_semantics(
            plan.pdoc, plan.bdoc, master_tasks=master_tasks, manifests=bound_manifests
        )
    except m.codec.CodecError as err:
        add_blocking(
            {
                "finding_type": "stage5_obligations",
                "status": "stage5_semantics_invalid",
                "priority": "P1",
                "reason": f"Stage-5 semantics invalid for {plan.pid}: {err.diagnostic.actual}",
            },
            reason_code=err.diagnostic.reason_code,
            rstage="5",
            resume_ref=plan.bref["path"],
        )
