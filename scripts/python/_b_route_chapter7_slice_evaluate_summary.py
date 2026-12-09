"""Report pending and manual items, then assemble the slice result."""

from __future__ import annotations


def _append_pending_coverage(m, root_path, selector, selection, semantic, result, runtime, wiring_report):
    if any(item.get("category") in {"ui_declaration", "ui_applicability"} for item in result.blocked_items):
        return
    _, norm_slice, _ = selector
    _append_pending_runtime_flows(m, root_path, norm_slice, selection, semantic, result, runtime, wiring_report)
    _append_pending_stage5_obligations(m, root_path, norm_slice, selection, semantic, result, runtime)


def _append_pending_runtime_flows(m, root_path, norm_slice, selection, semantic, result, runtime, wiring_report):
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    matched_flow_docs = selection.matched_flow_docs
    flow_to_binding_ref = semantic.flow_to_binding_ref
    flow_to_task_ids = semantic.flow_to_task_ids
    reused_flows = runtime.reused_flows
    reused_ui_obligations = runtime.reused_ui_obligations
    rejected_evidence = runtime.rejected_evidence
    pending_items = result.pending_items
    flows_to_check = sorted(matched_flow_docs.keys()) if matched_flow_docs else [primary_flow_id]
    for fid in flows_to_check:
        flow_bref = flow_to_binding_ref.get(fid or "", primary_binding_ref) if fid else primary_binding_ref
        flow_tids = flow_to_task_ids.get(fid or "", []) if fid else []
        flow_tid = flow_tids[0] if flow_tids else primary_tid
        if fid is not None:
            flow_covered = fid in reused_flows
        else:
            flow_covered = len(reused_ui_obligations) > 0
        if not flow_covered:
            pending_items.append(
                m._make_item(
                    item_id=f"pending:real_engine_input:{fid or norm_slice or flow_tid}",
                    category="real_engine_input",
                    status="pending",
                    binding_ref=flow_bref,
                    task_id=flow_tid,
                    flow_id=fid,
                    evidence_ref=m._declaring_evidence_ref(root_path, [flow_bref, *default_declaring_candidates]),
                    summary=(
                        f"Real engine input UI verification pending for '{fid or norm_slice or flow_tid}': "
                        "no matching Chapter 6 GdUnit4 engine-input evidence matches current InputSet."
                    ),
                    details={
                        "wiring_static_ok": wiring_report["wiring_static_ok"],
                        "rejected_evidence_count": len(rejected_evidence),
                    },
                )
            )



def _append_pending_stage5_obligations(m, root_path, norm_slice, selection, semantic, result, runtime):
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    target_tids = selection.target_tids
    matched_flow_docs = selection.matched_flow_docs
    all_obligations = semantic.all_obligations
    reused_keys = runtime.reused_keys
    pending_items = result.pending_items
    for obl in all_obligations:
        obl_id = str(obl.get("id") or "").strip()
        if not obl_id:
            continue
        resp_text = str(obl.get("responsibility") or "")
        is_ui_obl = bool(m._UI_KEYWORD_RE.search(f"{obl_id} {resp_text}"))
        if not is_ui_obl:
            continue
        obl_flows = [str(f) for f in (obl.get("flow_ids") or []) if str(f).strip()]
        s4_meta = m.ch4_binding._parse_prefixed_json(resp_text, m.ch4_binding.STAGE4_OBL_PREFIX) or {}
        obl_tids = [int(x) for x in (s4_meta.get("task_ids") or []) if type(x) is int and int(x) in target_tids]
        if not obl_tids:
            obl_tids = [primary_tid] if primary_tid is not None else []
        obl_bref = str(obl.get("_binding_ref") or primary_binding_ref)
        for fid in (obl_flows or [primary_flow_id]):
            if fid and matched_flow_docs and fid not in matched_flow_docs:
                continue
            for otid in obl_tids:
                if (fid, otid, obl_id) not in reused_keys:
                    pending_items.append(
                        m._make_item(
                            item_id=f"pending:stage5-ui-obl:{obl_id}:T{otid}:{fid or 'slice'}",
                            category="stage5_ui_obligation",
                            status="pending",
                            binding_ref=obl_bref,
                            task_id=otid,
                            flow_id=fid,
                            evidence_ref=m._declaring_evidence_ref(root_path, [obl_bref, *default_declaring_candidates]),
                            summary=f"Stage-5 UI obligation '{obl_id}' for Task {otid} ({fid or norm_slice}) pending matching runtime evidence.",
                            details={"obligation_id": obl_id, "task_id": otid, "flow_id": fid},
                        )
                    )



def _append_manual_slice_items(m, root_path, selection, semantic, result, declared_ui):
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    flow_to_binding_ref = semantic.flow_to_binding_ref
    manual_items = result.manual_items
    seen_manual: set[str] = set()
    if not declared_ui["manual_obligations"]:
        declared_ui["manual_obligations"].append(
            {
                "zone": "visual_feel_manual",
                "description": "Manual visual layout, readability, and interaction feel review for target UI slice.",
                "source": primary_binding_ref,
            }
        )
    for idx, mobl in enumerate(declared_ui["manual_obligations"]):
        key = f"{mobl['zone']}:{mobl['description']}"
        if key in seen_manual:
            continue
        seen_manual.add(key)
        m_source = str(mobl.get("source") or "")
        m_flow = mobl.get("flow_id") or primary_flow_id
        m_bref = flow_to_binding_ref.get(m_flow or "", primary_binding_ref) if m_flow else primary_binding_ref
        src_path_cand = m_source if "/" in m_source else None
        manual_items.append(
            m._make_item(
                item_id=f"manual:{mobl['zone']}:{idx + 1}",
                category="manual_visual_feel",
                status="manual_pending",
                binding_ref=m_bref,
                task_id=primary_tid,
                flow_id=m_flow,
                evidence_ref=m._declaring_evidence_ref(root_path, [src_path_cand, m_bref, *default_declaring_candidates]),
                summary=mobl["description"],
                details={"zone": mobl["zone"], "source": m_source, "auto_clearable": False},
            )
        )


def _governed_slice_report(
    m,
    selector, selection, result, runtime, declared_ui, wiring_report, governed_gap_routing,
    proposed_governed_deltas, manual_regions_preserved,
):
    _, norm_slice, _ = selector
    primary_flow_id = selection.primary_flow_id
    sorted_tids = selection.sorted_tids
    all_diagnostics = result.all_diagnostics
    verified_items = result.verified_items
    pending_items = result.pending_items
    manual_items = result.manual_items
    blocked_items = result.blocked_items
    return_stages = result.return_stages
    task_contexts = result.task_contexts
    reused_ui_obligations = runtime.reused_ui_obligations
    rejected_evidence = runtime.rejected_evidence
    overall_ok = len(blocked_items) == 0 and len(all_diagnostics) == 0
    earliest_rstage = m._earliest_stage(return_stages)
    if overall_ok:
        reason_code = m.codec.ReasonCode.OK.value
        reason = (
            "target_slice_ui_reused_and_verified_with_manual_independent"
            if reused_ui_obligations and not pending_items
            else "target_slice_ui_evaluated_pending_items_remaining"
        )
    else:
        reason_code = str(all_diagnostics[0]["reason_code"]) if all_diagnostics else m.codec.ReasonCode.CONFLICT.value
        reason = "target_slice_chapter7_blocked"
    return {
        "ok": overall_ok,
        "route": "B",
        "legacy_a_passthrough": False,
        "target_slice": norm_slice,
        "target_flow_id": primary_flow_id,
        "target_task_ids": sorted_tids,
        "ui_applicability": "applicable",
        "reason_code": reason_code,
        "reason": reason,
        "return_stage": earliest_rstage,
        "declared_ui_obligations": declared_ui,
        "task_input_sets": {
            str(tid): {
                "input_set_digest": ctx["input_set_digest"],
                "gate_ok": bool(ctx["gate"].get("ok")),
                "master_status": ctx["master_status"],
                "binding_refs": [
                    r["path"] for r in ctx["binding_refs"] if isinstance(r, dict) and r.get("path")
                ],
            }
            for tid, ctx in sorted(task_contexts.items())
        },
        "verified_items": verified_items,
        "pending_items": pending_items,
        "manual_items": manual_items,
        "blocked_items": blocked_items,
        "reused_ui_obligations": reused_ui_obligations,
        "rejected_evidence": rejected_evidence,
        "wiring_inspection": {
            "wiring_static_ok": wiring_report["wiring_static_ok"],
            "scenes_inspected": wiring_report["scenes_inspected"],
            "adapters_inspected": wiring_report["adapters_inspected"],
            "findings": wiring_report["findings"],
            "manual_region_counts": {
                k: len(v) for k, v in sorted(wiring_report["manual_region_inventory"].items())
            },
        },
        "governed_gap_routing": governed_gap_routing,
        "proposed_governed_deltas": proposed_governed_deltas,
        "native_scene_manual_regions_preserved": manual_regions_preserved,
        "diagnostics": all_diagnostics,
    }
