"""Evaluate task gates, committed UI obligations, and non-UI claims."""

from __future__ import annotations

from typing import Any
from types import SimpleNamespace


def _evaluate_slice_task_gates(m, root_path, operation, selection, b_ctx, tamper):
    result = SimpleNamespace(
        task_contexts={}, all_diagnostics=list(tamper.diagnostics), verified_items=[], pending_items=[],
        manual_items=[], blocked_items=list(tamper.blocked), return_stages=list(tamper.stages),
    )
    for tid, gate_res, iset_res in _evaluate_target_task_entries(m, root_path, selection.sorted_tids, operation):
        _record_slice_gate_result(m, root_path, b_ctx, selection, result, tid, gate_res, iset_res)
    return result


def _evaluate_target_task_entries(m, root_path, sorted_tids, operation):
    gate_args = [(str(root_path), tid, operation) for tid in sorted_tids]
    if len(gate_args) > 1:
        try:
            with m.ProcessPoolExecutor(max_workers=min(4, len(gate_args))) as gate_pool:
                evaluated_gates = list(gate_pool.map(m._eval_single_task_gate_worker, gate_args))
        except (OSError, PermissionError, RuntimeError):
            evaluated_gates = [m._eval_single_task_gate_worker(item) for item in gate_args]
    else:
        evaluated_gates = [m._eval_single_task_gate_worker(item) for item in gate_args]
    return evaluated_gates



def _record_slice_gate_result(m, root_path, b_ctx, selection, result, tid, gate_res, iset_res):
    primary_flow_id = selection.primary_flow_id
    primary_binding_ref = selection.primary_binding_ref
    master_status_by_tid = selection.master_status_by_tid
    default_declaring_candidates = selection.default_declaring_candidates
    task_contexts = result.task_contexts
    return_stages = result.return_stages
    all_diagnostics = result.all_diagnostics
    blocked_items = result.blocked_items
    revs_by_path: dict[str, int] = {}
    for pid, bdoc in b_ctx["bindings"].items():
        if any(int(tm.get("task_id") or 0) == tid for tm in (bdoc.get("task_mappings") or [])):
            bpath = b_ctx["binding_paths"].get(pid)
            if bpath:
                revs_by_path[bpath] = int(bdoc.get("binding_revision") or 0)
    task_contexts[tid] = {
        "task_id": tid,
        "gate": gate_res,
        "input_set": iset_res,
        "input_set_digest": gate_res.get("input_set_digest") or iset_res.get("input_set_digest"),
        "binding_refs": list(gate_res.get("binding_refs") or iset_res.get("binding_refs") or []),
        "plan_refs": list(gate_res.get("plan_refs") or iset_res.get("plan_refs") or []),
        "binding_revisions": list(revs_by_path.values()),
        "binding_revisions_by_path": revs_by_path,
        "master_status": master_status_by_tid.get(tid, ""),
    }
    if not gate_res.get("ok"):
        rstage = str(gate_res.get("return_stage") or "5")
        return_stages.append(rstage)
        diags = list(gate_res.get("diagnostics") or [])
        all_diagnostics.extend(diags)
        first_bref = next(
            (str(r.get("path")) for r in task_contexts[tid]["binding_refs"] if isinstance(r, dict) and r.get("path")),
            primary_binding_ref,
        )
        blocked_items.append(
            m._make_item(
                item_id=f"gate:task-{tid}",
                category="chapter6_gate",
                status="blocked",
                binding_ref=first_bref,
                task_id=tid,
                flow_id=primary_flow_id,
                evidence_ref=m._declaring_evidence_ref(root_path, [first_bref, *default_declaring_candidates]),
                summary=f"Target-slice Task {tid} blocked by Story 3.8 gate: {gate_res.get('reason')}",
                details={"return_stage": rstage, "reason_code": gate_res.get("reason_code")},
            )
        )


def _gather_committed_ui_scope(m, b_ctx, selection, bucket_cfg):
    semantic = _new_ui_scope(m)
    semantic.target_plans = [b_ctx["plans"][pid] for pid in selection.matched_plan_ids if pid in b_ctx["plans"]]
    semantic.target_bindings = [b_ctx["bindings"][pid] for pid in selection.matched_plan_ids if pid in b_ctx["bindings"]]
    for pid in selection.matched_plan_ids:
        _gather_committed_plan_ui_scope(m, pid, b_ctx, selection, semantic)
    if bucket_cfg.get("scene_rel_path"):
        semantic.scene_paths.append(str(bucket_cfg["scene_rel_path"]).strip())
    return semantic


def _new_ui_scope(m, ):
    return SimpleNamespace(
        all_impl_objects=[], all_obligations=[], stage4_semantics_list=[], scene_paths=[], adapter_paths=[],
        manifest_paths=[], covered_flow_req_pairs=set(), committed_plan_req_ids=set(), flow_to_binding_ref={},
        flow_to_task_ids={}, target_stage5_test_ids=set(),
    )


def _gather_committed_plan_ui_scope(m, pid, b_ctx, selection, semantic):
    primary_binding_ref = selection.primary_binding_ref
    target_tids = selection.target_tids
    matched_flow_docs = selection.matched_flow_docs
    committed_plan_req_ids = semantic.committed_plan_req_ids
    flow_to_binding_ref = semantic.flow_to_binding_ref
    flow_to_task_ids = semantic.flow_to_task_ids
    covered_flow_req_pairs = semantic.covered_flow_req_pairs
    pdoc = b_ctx["plans"].get(pid)
    bdoc = b_ctx["bindings"].get(pid)
    bpath = b_ctx["binding_paths"].get(pid) or primary_binding_ref
    if not isinstance(pdoc, dict) or not isinstance(bdoc, dict):
        return
    for req_row in pdoc.get("requirements") or []:
        if isinstance(req_row, dict) and req_row.get("requirement_id"):
            committed_plan_req_ids.add(str(req_row["requirement_id"]))
    plan_flow_tids: set[int] = set()
    for tm in bdoc.get("task_mappings") or []:
        tm_tid = int(tm.get("task_id") or 0)
        tm_flows = [str(f) for f in (tm.get("flow_ids") or []) if str(f).strip()]
        if set(tm_flows) & set(matched_flow_docs.keys()):
            plan_flow_tids.add(tm_tid)
        for fid in tm_flows:
            if fid in matched_flow_docs:
                flow_to_binding_ref.setdefault(fid, bpath)
                flow_to_task_ids.setdefault(fid, [])
                if tm_tid not in flow_to_task_ids[fid]:
                    flow_to_task_ids[fid].append(tm_tid)
        if tm_tid in target_tids or not target_tids:
            for fid in tm_flows:
                for rid in tm.get("requirement_ids") or []:
                    covered_flow_req_pairs.add((fid, str(rid)))
    _collect_committed_implementation_objects(m, bdoc, target_tids | plan_flow_tids, matched_flow_docs, semantic)
    _collect_committed_obligations_and_manifests(m, bdoc, bpath, target_tids, matched_flow_docs, semantic)
    stage4_semantics_list = semantic.stage4_semantics_list
    if bdoc.get("stage") in {"4", "5"}:
        try:
            stage4_semantics_list.append(m.ch4_binding.extract_stage4_semantics(pdoc, bdoc))
        except m.codec.CodecError:
            pass



def _collect_committed_implementation_objects(m, bdoc, effective_obj_tids, matched_flow_docs, semantic):
    all_impl_objects = semantic.all_impl_objects
    scene_paths = semantic.scene_paths
    adapter_paths = semantic.adapter_paths
    for obj in bdoc.get("implementation_objects") or []:
        resp_tids = set(int(x) for x in (obj.get("responsible_task_ids") or []) if type(x) is int or str(x).isdigit())
        obj_flows = set(str(f) for f in (obj.get("flow_ids") or []) if str(f).strip())
        is_ui_obj = obj.get("kind") in {"scene", "binding", "adapter"}
        include_obj = (
            not effective_obj_tids
            or bool(resp_tids & effective_obj_tids)
            or (is_ui_obj and bool(obj_flows & set(matched_flow_docs.keys())))
        )
        if include_obj:
            all_impl_objects.append(obj)
            tref = obj.get("target_ref")
            if isinstance(tref, dict):
                for f in tref.get("files") or []:
                    fpath = str(f.get("path") or "").strip()
                    if fpath.lower().endswith(".tscn"):
                        scene_paths.append(fpath)
                    elif fpath.lower().endswith((".cs", ".gd")) and obj.get("kind") in {"adapter", "binding"}:
                        adapter_paths.append(fpath)



def _collect_committed_obligations_and_manifests(m, bdoc, bpath, target_tids, matched_flow_docs, semantic):
    all_obligations = semantic.all_obligations
    manifest_paths = semantic.manifest_paths
    target_stage5_test_ids = semantic.target_stage5_test_ids
    for obl in bdoc.get("obligations") or []:
        if not isinstance(obl, dict):
            continue
        obl_copy = m.deepcopy(obl)
        obl_copy["_binding_ref"] = bpath
        all_obligations.append(obl_copy)
        s4_meta = m.ch4_binding._parse_prefixed_json(str(obl.get("responsibility") or ""), m.ch4_binding.STAGE4_OBL_PREFIX) or {}
        obl_tids = set(int(x) for x in (s4_meta.get("task_ids") or []) if type(x) is int)
        obl_flows = set(str(f) for f in (obl.get("flow_ids") or []) if str(f).strip())
        if (not target_tids or (obl_tids & target_tids)) or (obl_flows & set(matched_flow_docs.keys())):
            for tid_s in s4_meta.get("test_ids") or []:
                if str(tid_s).strip():
                    target_stage5_test_ids.add(str(tid_s).strip())
    for mref in bdoc.get("manifest_refs") or []:
        if isinstance(mref, dict):
            if mref.get("path"):
                manifest_paths.append(str(mref["path"]).strip())
            mfiles = mref.get("files") or []
            for mf in mfiles:
                if isinstance(mf, dict) and mf.get("path"):
                    manifest_paths.append(str(mf["path"]).strip())
            if not mref.get("path") and not mfiles and mref.get("ref"):
                manifest_paths.append(str(mref["ref"]).strip())


def _verified_non_ui_slice(m, root_path, selector, selection, inputs, semantic, result):
    if not semantic.target_plans or not semantic.target_bindings or result.blocked_items or result.all_diagnostics:
        return None
    proofs = _collect_non_ui_proofs(m, root_path, selection, inputs, semantic)
    if not proofs:
        return None
    return _non_ui_slice_report(m, root_path, selector, selection, proofs, result.verified_items)


def _collect_non_ui_proofs(m, root_path, selection, inputs, semantic):
    matched_plan_ids = selection.matched_plan_ids
    matched_flow_docs = selection.matched_flow_docs
    target_tids = selection.target_tids
    b_ctx = inputs.b_ctx
    bucket_cfg = inputs.bucket_cfg
    all_impl_objects = semantic.all_impl_objects
    all_non_ui = True
    non_ui_proofs: list[dict[str, Any]] = []
    for pid in matched_plan_ids:
        pdoc = b_ctx["plans"][pid]
        bdoc = b_ctx["bindings"][pid]
        plan_flows = [fdoc for _fid, (fpid, fdoc) in sorted(matched_flow_docs.items()) if fpid == pid]
        if plan_flows:
            for fdoc in plan_flows:
                ok_non_ui, proof_info = m._plan_non_ui_proof_valid(
                    root_path,
                    plan_doc=pdoc,
                    binding_doc=bdoc,
                    flow_doc=fdoc,
                    bucket_cfg=bucket_cfg,
                    impl_objects=all_impl_objects,
                    target_tids=target_tids,
                )
                if not ok_non_ui:
                    all_non_ui = False
                    break
                non_ui_proofs.append(proof_info)
            if not all_non_ui:
                break
        else:
            ok_non_ui, proof_info = m._plan_non_ui_proof_valid(
                root_path,
                plan_doc=pdoc,
                binding_doc=bdoc,
                flow_doc=None,
                bucket_cfg=bucket_cfg,
                impl_objects=all_impl_objects,
                target_tids=target_tids,
            )
            if not ok_non_ui:
                all_non_ui = False
                break
            non_ui_proofs.append(proof_info)
    return non_ui_proofs if all_non_ui else []



def _non_ui_slice_report(m, root_path, selector, selection, non_ui_proofs, verified_items):
    _, norm_slice, _ = selector
    matched_plan_ids = selection.matched_plan_ids
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    sorted_tids = selection.sorted_tids
    proof_ref_path = (
        non_ui_proofs[0]["other_verification_refs"][0]
        if non_ui_proofs[0].get("other_verification_refs")
        else non_ui_proofs[0]["adoption_proof_refs"][0]
    )
    verified_items.append(
        m._make_item(
            item_id=f"non-ui:{matched_plan_ids[0]}",
            category="non_ui_applicability",
            status="verified",
            binding_ref=primary_binding_ref,
            task_id=primary_tid,
            flow_id=primary_flow_id,
            evidence_ref=m._declaring_evidence_ref(root_path, [proof_ref_path, *default_declaring_candidates]),
            summary="Committed non-UI / non-Flow scope verified with substantive rationale and live proof.",
            details=non_ui_proofs[0],
        )
    )
    return {
        "ok": True,
        "route": "B",
        "legacy_a_passthrough": False,
        "target_slice": norm_slice,
        "target_flow_id": primary_flow_id,
        "target_task_ids": sorted_tids,
        "ui_applicability": "not_applicable",
        "non_ui_proof": non_ui_proofs[0],
        "reason_code": m.codec.ReasonCode.OK.value,
        "reason": "ui_not_applicable_with_committed_proof",
        "return_stage": None,
        "diagnostics": [],
        "verified_items": verified_items,
        "pending_items": [],
        "manual_items": [],
        "blocked_items": [],
        "reused_ui_obligations": [],
        "rejected_evidence": [],
        "governed_gap_routing": [],
        "proposed_governed_deltas": None,
        "wiring_inspection": {
            "wiring_static_ok": True,
            "scenes_inspected": [],
            "adapters_inspected": [],
            "findings": [],
        },
        "native_scene_manual_regions_preserved": True,
    }



def _block_unmapped_ui_flow(m, root_path, selector, selection, result):
    _, norm_slice, _ = selector
    matched_flow_docs = selection.matched_flow_docs
    sorted_tids = selection.sorted_tids
    primary_flow_id = selection.primary_flow_id
    primary_binding_ref = selection.primary_binding_ref
    default_declaring_candidates = selection.default_declaring_candidates
    return_stages = result.return_stages
    all_diagnostics = result.all_diagnostics
    blocked_items = result.blocked_items
    if matched_flow_docs and not sorted_tids:
        return_stages.append("3C")
        diag = m._diag(
            m.codec.ReasonCode.MAPPING_MISMATCH,
            stage=m.codec.Stage.BUNDLE,
            entity_id=primary_flow_id or norm_slice or "flow",
            expected="at least one mapped Task for B-route UI Flow",
            actual={"flow_ids": sorted(matched_flow_docs.keys()), "mapped_task_ids": [], "return_stage": "3C"},
            resume_ref=primary_binding_ref,
        )
        all_diagnostics.append(diag)
        blocked_items.append(
            m._make_item(
                item_id=f"blocked:flow-zero-tasks:{primary_flow_id or 'flow'}",
                category="slice_scope",
                status="blocked",
                binding_ref=primary_binding_ref,
                task_id=None,
                flow_id=primary_flow_id,
                evidence_ref=m._declaring_evidence_ref(root_path, default_declaring_candidates),
                summary=f"B-route UI Flow(s) {sorted(matched_flow_docs.keys())} map to zero Tasks; cannot close empty scope.",
                details={"flow_ids": sorted(matched_flow_docs.keys()), "return_stage": "3C"},
            )
        )
