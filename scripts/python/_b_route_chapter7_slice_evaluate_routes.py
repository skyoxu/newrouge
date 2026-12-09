"""Protect repository evidence and evaluate legacy or invalid selections."""

from __future__ import annotations

from typing import Any
from types import SimpleNamespace


def _check_slice_tamper(m, root_path, selector, selection, inputs):
    tamper = SimpleNamespace(stages=[], diagnostics=[], blocked=[], manual_preserved=True)
    gap_doc = inputs.gap_doc
    if not isinstance(gap_doc, dict):
        return tamper
    _check_direct_triplet_write(m, root_path, selector, selection, gap_doc, tamper)
    _check_permanent_id_allocation(m, root_path, selector, selection, gap_doc, inputs.gap_rel, tamper)
    _check_mature_done_status(m, root_path, selection, gap_doc, tamper)
    tamper.manual_preserved = _check_early_manual_regions(m, root_path, selection, inputs.bucket_cfg, gap_doc, tamper)
    return tamper


def _check_direct_triplet_write(m, root_path, selector, selection, gap_doc, tamper):
    norm_flow_id, norm_slice, _ = selector
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    early_tamper_stages = tamper.stages
    early_tamper_diags = tamper.diagnostics
    early_tamper_blocked = tamper.blocked
    if gap_doc.get("direct_triplet_write") is True:
        early_tamper_stages.append("3C")
        diag = m._diag(
            m.codec.ReasonCode.CONFLICT,
            stage=m.codec.Stage.BUNDLE,
            entity_id=str(primary_tid or norm_slice or norm_flow_id or "gap"),
            expected={"task_triplet_written": False, "route_via": "b-route-task-preview/b-route-task-compile", "return_stage": "3C"},
            actual={"direct_triplet_write": True, "return_stage": "3C"},
            resume_ref=".taskmaster/tasks/tasks.json",
        )
        early_tamper_diags.append(diag)
        early_tamper_blocked.append(
            m._make_item(
                item_id="blocked:direct-triplet-write",
                category="governed_gap_protection",
                status="blocked",
                binding_ref=primary_binding_ref,
                task_id=primary_tid,
                flow_id=primary_flow_id,
                evidence_ref=m._declaring_evidence_ref(root_path, [".taskmaster/tasks/tasks.json", *default_declaring_candidates]),
                summary="Direct unreviewed write to .taskmaster/tasks/*.json is forbidden; route via 3.1/3.2.",
                details={"return_stage": "3C"},
            )
        )



def _check_permanent_id_allocation(m, root_path, selector, selection, gap_doc, gap_rel, tamper):
    norm_flow_id, norm_slice, _ = selector
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    early_tamper_stages = tamper.stages
    early_tamper_diags = tamper.diagnostics
    early_tamper_blocked = tamper.blocked
    perm_id_violations: list[dict[str, Any]] = []
    if gap_doc.get("allocate_permanent_id") is True:
        perm_id_violations.append({"scope": "gap_input", "allocate_permanent_id": True})
    for idx_g, tg in enumerate(list(gap_doc.get("missing_ui_tasks") or [])):
        if not isinstance(tg, dict):
            continue
        action_s = str(tg.get("action") or "create").strip().lower()
        if tg.get("allocate_permanent_id") is True:
            perm_id_violations.append({"index": idx_g, "allocate_permanent_id": True})
        if action_s == "create" and tg.get("task_id") is not None:
            perm_id_violations.append({"index": idx_g, "action": "create", "task_id": tg.get("task_id")})
    if perm_id_violations:
        early_tamper_stages.append("3C")
        diag = m._diag(
            m.codec.ReasonCode.CONFLICT,
            stage=m.codec.Stage.CONTENT,
            entity_id=str(primary_tid or norm_slice or norm_flow_id or "gap"),
            expected={"permanent_ids_allocated": False, "create_task_id": None, "return_stage": "3C"},
            actual={"violations": perm_id_violations, "return_stage": "3C"},
            resume_ref=gap_rel or primary_binding_ref,
        )
        early_tamper_diags.append(diag)
        early_tamper_blocked.append(
            m._make_item(
                item_id="blocked:permanent-id-allocation",
                category="governed_gap_protection",
                status="blocked",
                binding_ref=primary_binding_ref,
                task_id=primary_tid,
                flow_id=primary_flow_id,
                evidence_ref=m._declaring_evidence_ref(root_path, [gap_rel, *default_declaring_candidates]),
                summary="Permanent Task ID allocation or non-null task_id on create intent is forbidden; route via Story 3.2.",
                details={"violations": perm_id_violations, "return_stage": "3C"},
            )
        )



def _check_mature_done_status(m, root_path, selection, gap_doc, tamper):
    sorted_tids = selection.sorted_tids
    triplet_statuses_by_tid = selection.triplet_statuses_by_tid
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    early_tamper_stages = tamper.stages
    early_tamper_diags = tamper.diagnostics
    early_tamper_blocked = tamper.blocked
    clear_done_tids: list[int] = []
    if gap_doc.get("clear_done_status") is True:
        clear_done_tids.extend(
            [
                tid
                for tid in sorted_tids
                if bool(triplet_statuses_by_tid.get(tid, set()) & m._MATURE_DONE_STATUSES)
            ]
        )
        if not clear_done_tids and primary_tid is not None:
            clear_done_tids.append(primary_tid)
        if not clear_done_tids:
            clear_done_tids.append(0)
    for sp in list(gap_doc.get("proposed_status_patches") or []):
        if isinstance(sp, dict):
            raw_stid = sp.get("task_id")
            if isinstance(raw_stid, bool):
                continue
            try:
                stid = int(raw_stid)
            except (TypeError, ValueError):
                continue
            to_st = str(sp.get("to_status") or "").strip().lower()
            cur_statuses = set(triplet_statuses_by_tid.get(stid) or set())
            from_st = str(sp.get("from_status") or "").strip().lower()
            if from_st:
                cur_statuses.add(from_st)
            if (cur_statuses & m._MATURE_DONE_STATUSES) and to_st and to_st not in m._MATURE_DONE_STATUSES:
                clear_done_tids.append(stid)
    if clear_done_tids:
        early_tamper_stages.append("3C")
        diag = m._diag(
            m.codec.ReasonCode.CONFLICT,
            stage=m.codec.Stage.CONTENT,
            entity_id=str(clear_done_tids[0]),
            expected={"mature_done_status_preserved": True, "return_stage": "3C"},
            actual={"attempted_clear_done_task_ids": sorted(set(clear_done_tids)), "return_stage": "3C"},
            resume_ref=".taskmaster/tasks/tasks.json",
        )
        early_tamper_diags.append(diag)
        early_tamper_blocked.append(
            m._make_item(
                item_id=f"blocked:clear-done:{clear_done_tids[0]}",
                category="governed_gap_protection",
                status="blocked",
                binding_ref=primary_binding_ref,
                task_id=clear_done_tids[0] if clear_done_tids[0] > 0 else primary_tid,
                flow_id=primary_flow_id,
                evidence_ref=m._declaring_evidence_ref(root_path, [".taskmaster/tasks/tasks.json", *default_declaring_candidates]),
                summary=f"Clearing mature 'done' status on Task(s) {sorted(set(clear_done_tids))} is forbidden.",
                details={"task_ids": sorted(set(clear_done_tids)), "return_stage": "3C"},
            )
        )



def _check_early_manual_regions(m, root_path, selection, bucket_cfg, gap_doc, tamper):
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    early_tamper_stages = tamper.stages
    early_tamper_diags = tamper.diagnostics
    early_tamper_blocked = tamper.blocked
    pre_scene_list = [str(bucket_cfg.get("scene_rel_path") or "").strip()] if bucket_cfg.get("scene_rel_path") else []
    early_manual_preserved, early_manual_violations = m._check_manual_region_preservation(
        root_path,
        wiring_report={"scenes_inspected": pre_scene_list, "parsed_scenes": {}},
        gap_doc=gap_doc,
    )
    for mv in early_manual_violations:
        early_tamper_stages.append("4")
        early_tamper_diags.append(mv["diagnostic"])
        early_tamper_blocked.append(
            m._make_item(
                item_id=f"manual-region:{mv.get('scene_path') or 'scene'}",
                category="native_scene_manual_region",
                status="blocked",
                binding_ref=primary_binding_ref,
                task_id=primary_tid,
                flow_id=primary_flow_id,
                evidence_ref=m._declaring_evidence_ref(root_path, [mv.get("scene_path"), *default_declaring_candidates]),
                summary=f"Proposed scene patch violates native .tscn manual regions: {mv['reason']}",
                details=mv,
            )
        )
    return early_manual_preserved


def _unknown_target_flow_report(m, root_path, selector, selection, tamper):
    norm_flow_id, norm_slice, _ = selector
    sorted_tids = selection.sorted_tids
    early_manual_preserved = tamper.manual_preserved
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    early_tamper_stages = tamper.stages
    early_tamper_diags = tamper.diagnostics
    early_tamper_blocked = tamper.blocked
    diag = m._diag(
        m.codec.ReasonCode.UNKNOWN_ENTITY,
        stage=m.codec.Stage.BUNDLE,
        entity_id=norm_flow_id,
        expected="committed B-route Flow definition matching --flow-id",
        actual={"flow_id": norm_flow_id, "return_stage": "3B"},
        resume_ref=m.records.CATALOG_PATH,
    )
    return {
        "ok": False,
        "route": "blocked",
        "target_slice": norm_slice,
        "target_flow_id": norm_flow_id,
        "target_task_ids": sorted_tids,
        "ui_applicability": "unknown",
        "reason_code": m.codec.ReasonCode.UNKNOWN_ENTITY.value,
        "reason": "unknown_target_flow",
        "return_stage": "3B",
        "diagnostics": [*early_tamper_diags, diag],
        "verified_items": [],
        "pending_items": [],
        "manual_items": [],
        "blocked_items": [
            *early_tamper_blocked,
            m._make_item(
                item_id=f"blocked:flow:{norm_flow_id}",
                category="slice_scope",
                status="blocked",
                binding_ref=primary_binding_ref,
                task_id=primary_tid,
                flow_id=norm_flow_id,
                evidence_ref=m._declaring_evidence_ref(root_path, [m.records.CATALOG_PATH, *default_declaring_candidates]),
                summary=f"Flow '{norm_flow_id}' not found in committed B-route catalog.",
            ),
        ],
        "reused_ui_obligations": [],
        "rejected_evidence": [],
        "governed_gap_routing": [],
        "proposed_governed_deltas": None,
        "native_scene_manual_regions_preserved": early_manual_preserved,
    }


def _legacy_slice_report(m, root_path, selector, selection, bucket_cfg, profile_rel_ref, tamper):
    if tamper.diagnostics or tamper.blocked:
        return _blocked_legacy_slice(m, selector, selection, bucket_cfg, tamper)
    return _inspect_legacy_slice(m, root_path, selector, selection, bucket_cfg, profile_rel_ref)


def _blocked_legacy_slice(m, selector, selection, bucket_cfg, tamper):
    norm_flow_id, norm_slice, _ = selector
    sorted_tids = selection.sorted_tids
    early_manual_preserved = tamper.manual_preserved
    early_tamper_stages = tamper.stages
    early_tamper_diags = tamper.diagnostics
    early_tamper_blocked = tamper.blocked
    return {
        "ok": False,
        "route": "blocked",
        "legacy_a_passthrough": False,
        "target_slice": norm_slice,
        "target_flow_id": norm_flow_id,
        "target_task_ids": sorted_tids,
        "ui_applicability": "applicable" if (bucket_cfg or sorted_tids) else "not_applicable",
        "reason_code": str(early_tamper_diags[0]["reason_code"]) if early_tamper_diags else m.codec.ReasonCode.CONFLICT.value,
        "reason": "anti_tamper_or_invalid_input_blocked",
        "return_stage": m._earliest_stage(early_tamper_stages, default="4"),
        "diagnostics": early_tamper_diags,
        "verified_items": [],
        "pending_items": [],
        "manual_items": [],
        "blocked_items": early_tamper_blocked,
        "reused_ui_obligations": [],
        "rejected_evidence": [],
        "governed_gap_routing": [],
        "proposed_governed_deltas": None,
        "native_scene_manual_regions_preserved": early_manual_preserved,
    }



def _inspect_legacy_slice(m, root_path, selector, selection, bucket_cfg, profile_rel_ref):
    norm_flow_id, norm_slice, _ = selector
    sorted_tids = selection.sorted_tids
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    scene_rel = str(bucket_cfg.get("scene_rel_path") or "").strip()
    wiring_rep = m.inspect_scene_and_adapter_wiring(
        root_path,
        scene_paths=[scene_rel] if scene_rel else [],
        adapter_paths=[],
        binding_objects=[],
    )
    legacy_decl_ref = m._declaring_evidence_ref(root_path, [scene_rel, profile_rel_ref, ".taskmaster/tasks/tasks.json"])
    pending_items = [
        m._make_item(
            item_id=f"legacy:ui:{norm_slice or 'slice'}:{s}",
            category="scene_entry",
            status="pending",
            binding_ref=primary_binding_ref,
            task_id=primary_tid,
            flow_id=norm_flow_id,
            evidence_ref=legacy_decl_ref,
            summary=f"Legacy A slice surface '{s}' pending verification.",
        )
        for s in (bucket_cfg.get("suggested_surfaces") or [])
    ]
    legacy_blocked = [
        m._make_item(
            item_id=f"legacy:wiring:{f['failure_kind']}:{f.get('scene_path') or 'scene'}",
            category="wiring_check",
            status="failed",
            binding_ref=primary_binding_ref,
            task_id=primary_tid,
            flow_id=norm_flow_id,
            evidence_ref=m._declaring_evidence_ref(root_path, [f.get("scene_path"), *default_declaring_candidates]),
            summary=f["message"],
            details=f,
        )
        for f in wiring_rep["findings"]
    ]
    return {
        "ok": wiring_rep["wiring_static_ok"],
        "route": "explicit_not_enabled_a",
        "legacy_a_passthrough": True,
        "target_slice": norm_slice,
        "target_flow_id": norm_flow_id,
        "target_task_ids": sorted_tids,
        "ui_applicability": "applicable" if (bucket_cfg or sorted_tids) else "not_applicable",
        "reason_code": m.codec.ReasonCode.OK.value if wiring_rep["wiring_static_ok"] else m.codec.ReasonCode.CONFLICT.value,
        "reason": "explicit_not_enabled_a",
        "return_stage": None if wiring_rep["wiring_static_ok"] else "4",
        "diagnostics": [],
        "verified_items": [],
        "pending_items": pending_items,
        "manual_items": [],
        "blocked_items": legacy_blocked,
        "reused_ui_obligations": [],
        "rejected_evidence": [],
        "governed_gap_routing": [],
        "proposed_governed_deltas": None,
        "wiring_inspection": {
            "wiring_static_ok": wiring_rep["wiring_static_ok"],
            "scenes_inspected": wiring_rep["scenes_inspected"],
            "adapters_inspected": wiring_rep["adapters_inspected"],
            "findings": wiring_rep["findings"],
        },
        "native_scene_manual_regions_preserved": True,
    }
