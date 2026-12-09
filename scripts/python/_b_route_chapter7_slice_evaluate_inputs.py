"""Validate input and discover the selected scope and handoff."""

from __future__ import annotations

from typing import Any
from pathlib import Path
from types import SimpleNamespace


def _read_slice_inputs(m, root_path, selector, profile_path, gap_input):
    norm_flow_id, norm_slice, parsed_tids = selector
    if not norm_flow_id and not norm_slice and not parsed_tids:
        diag = m._diag(
            m.codec.ReasonCode.INVALID_ARGUMENT,
            stage=m.codec.Stage.PATH,
            expected="at least one of --flow-id, --slice, or --task-id",
            actual={"flow_id": norm_flow_id, "slice": norm_slice, "task_ids": parsed_tids},
        )
        return None, _initial_slice_failure(m,
            selector, m.codec.ReasonCode.INVALID_ARGUMENT.value, "missing_target_selector", [diag],
        )
    profile, error = _read_slice_profile(m, root_path, selector, profile_path)
    if error is not None:
        return None, error
    bucket_cfg, profile_is_explicit, profile_rel_ref, error = _select_slice_profile(m, root_path, selector, profile)
    if error is not None:
        return None, error
    gap_doc, gap_rel, gap_err = m._safe_load_json_arg(
        root_path, gap_input, label="gap_input", entity_id=norm_flow_id or norm_slice or "gap"
    )
    if gap_err is not None:
        return None, _initial_slice_failure(m, selector, gap_err["reason_code"], "invalid_gap_input", [gap_err])
    presence = m.ch6_gate.detect_b_route_presence(root_path, parsed_tids[0] if parsed_tids else None)
    b_ctx = m._load_committed_b_context(root_path)
    is_b_repo = bool(
        presence.get("has_b_traces")
        or presence.get("capability_apply_pending")
        or presence.get("pending_journals")
        or presence.get("na_labels")
        or b_ctx["has_bundle"]
    )

    if b_ctx["errors"] and is_b_repo:
        return None, _initial_slice_failure(m,
            selector, b_ctx["errors"][0]["reason_code"], "committed_b_route_bundle_invalid", b_ctx["errors"],
            return_stage="3B",
        )
    return SimpleNamespace(
        profile=profile, profile_is_explicit=profile_is_explicit, profile_rel_ref=profile_rel_ref,
        bucket_cfg=bucket_cfg, gap_doc=gap_doc, gap_rel=gap_rel, b_ctx=b_ctx, is_b_repo=is_b_repo,
    ), None


def _initial_slice_failure(m, selector, reason_code, reason, diagnostics, *, return_stage="4"):
    norm_flow_id, norm_slice, parsed_tids = selector
    return {
        "ok": False,
        "route": "blocked",
        "target_slice": norm_slice,
        "target_flow_id": norm_flow_id,
        "target_task_ids": parsed_tids,
        "ui_applicability": "unknown",
        "reason_code": reason_code,
        "reason": reason,
        "return_stage": return_stage,
        "diagnostics": diagnostics,
        "verified_items": [],
        "pending_items": [],
        "manual_items": [],
        "blocked_items": [],
        "reused_ui_obligations": [],
        "rejected_evidence": [],
        "governed_gap_routing": [],
        "proposed_governed_deltas": None,
        "native_scene_manual_regions_preserved": True,
    }


def _read_slice_profile(m, root_path, selector, profile_path):
    resolved_profile_arg: Path | None = None
    if profile_path is not None and str(profile_path).strip():
        target_p, _rel_p, err_p = m._resolve_contained_path(
            root_path, profile_path, label="profile", entity_id="chapter7-profile"
        )
        if err_p is not None or target_p is None:
            return None, _initial_slice_failure(m,
                selector, (err_p or {}).get("reason_code", m.codec.ReasonCode.UNSAFE_PATH.value),
                "invalid_profile_path", [err_p] if err_p else [],
            )
        resolved_profile_arg = target_p
    try:
        profile = m.ch7_profile.load_chapter7_profile(
            repo_root=root_path, profile_path=resolved_profile_arg
        )
    except (FileNotFoundError, ValueError, m.json.JSONDecodeError) as exc:
        rc = m.codec.ReasonCode.FILE_NOT_FOUND if isinstance(exc, FileNotFoundError) else m.codec.ReasonCode.INVALID_JSON
        diag = m._diag(
            rc,
            stage=m.codec.Stage.CONTENT,
            entity_id="chapter7-profile",
            expected="valid chapter7-profile.json",
            actual=str(exc),
            resume_ref=str(profile_path or "docs/workflows/chapter7-profile.json"),
        )
        return None, _initial_slice_failure(m, selector, rc.value, "invalid_chapter7_profile", [diag])
    return profile, None


def _select_slice_profile(m, root_path, selector, profile):
    _, norm_slice, _ = selector
    profile_is_explicit = bool(str(profile.get("_loaded_profile_path") or "").strip())
    profile_rel_ref: str | None = None
    if profile_is_explicit:
        try:
            profile_rel_ref = Path(profile["_loaded_profile_path"]).resolve().relative_to(root_path.resolve()).as_posix()
        except ValueError:
            profile_rel_ref = "docs/workflows/chapter7-profile.json"

    bucket_cfg: dict[str, Any] = {}
    if norm_slice:
        available_buckets = set(m.ch7_profile.bucket_names(profile))
        if norm_slice not in available_buckets:
            diag = m._diag(
                m.codec.ReasonCode.UNKNOWN_ENTITY,
                stage=m.codec.Stage.CONTENT,
                entity_id=norm_slice,
                expected={"available_slices": sorted(available_buckets)},
                actual={"slice": norm_slice, "return_stage": "4"},
                resume_ref=profile_rel_ref or "docs/workflows/chapter7-profile.json",
            )
            return {}, profile_is_explicit, profile_rel_ref, _initial_slice_failure(m,
                selector, m.codec.ReasonCode.UNKNOWN_ENTITY.value, "unknown_target_slice", [diag],
            )
        bucket_cfg = m.ch7_profile.bucket_profile(profile, norm_slice)
    return bucket_cfg, profile_is_explicit, profile_rel_ref, None


def _discover_slice_targets(m, root_path, selector, b_ctx, bucket_cfg, profile_rel_ref):
    norm_flow_id, norm_slice, parsed_tids = selector
    master_tasks, all_existing_tasks, triplet_statuses_by_tid = m._load_existing_tasks(root_path)
    existing_tids = {int(t["id"]) for t in master_tasks if type(t.get("id")) is int}
    master_status_by_tid = {
        int(t["id"]): str(t.get("status") or "").strip().lower()
        for t in master_tasks
        if type(t.get("id")) is int
    }

    target_tids: set[int] = set(parsed_tids)
    matched_plan_ids: list[str] = []
    matched_flow_docs: dict[str, tuple[str, dict[str, Any]]] = {}

    if b_ctx["has_bundle"]:
        _match_selected_flow(m, b_ctx, norm_flow_id, target_tids, matched_plan_ids, matched_flow_docs)
        if norm_slice:
            _match_profile_bucket(m,
                b_ctx, norm_slice, bucket_cfg, existing_tids, target_tids, matched_plan_ids, matched_flow_docs,
            )
        if parsed_tids:
            _match_selected_tasks(m, b_ctx, parsed_tids, matched_plan_ids, matched_flow_docs)
    elif norm_slice:
        target_tids.update(_configured_bucket_tasks(m, bucket_cfg, existing_tids))

    sorted_tids = sorted(target_tids)
    primary_binding_ref = (
        b_ctx["binding_paths"].get(matched_plan_ids[0])
        if matched_plan_ids
        else (m.records.CATALOG_PATH if b_ctx["has_bundle"] else (profile_rel_ref or "docs/workflows/chapter7-profile.json"))
    )
    primary_plan_ref = b_ctx["plan_paths"].get(matched_plan_ids[0]) if matched_plan_ids else None
    primary_flow_id = norm_flow_id or (sorted(matched_flow_docs)[0] if matched_flow_docs else None)
    primary_tid = sorted_tids[0] if sorted_tids else None
    default_declaring_candidates: list[str | None] = [
        primary_binding_ref,
        primary_plan_ref,
        m.records.CATALOG_PATH if b_ctx["has_bundle"] else None,
        profile_rel_ref,
        ".taskmaster/tasks/tasks.json",
    ]
    return SimpleNamespace(
        all_existing_tasks=all_existing_tasks, existing_tids=existing_tids,
        triplet_statuses_by_tid=triplet_statuses_by_tid, master_status_by_tid=master_status_by_tid,
        target_tids=target_tids, sorted_tids=sorted_tids, matched_plan_ids=matched_plan_ids,
        matched_flow_docs=matched_flow_docs, primary_binding_ref=primary_binding_ref,
        primary_plan_ref=primary_plan_ref, primary_flow_id=primary_flow_id, primary_tid=primary_tid,
        default_declaring_candidates=default_declaring_candidates,
    )


def _match_selected_flow(m, b_ctx, norm_flow_id, target_tids, matched_plan_ids, matched_flow_docs):
    for pid, bdoc in sorted(b_ctx["bindings"].items()):
        pdoc = b_ctx["plans"].get(pid)
        if not isinstance(pdoc, dict):
            continue
        plan_flows = {f["id"]: f for f in (pdoc.get("definitions", {}).get("flows") or []) if isinstance(f, dict) and f.get("id")}
        if norm_flow_id and norm_flow_id in plan_flows:
            matched_plan_ids.append(pid)
            matched_flow_docs[norm_flow_id] = (pid, plan_flows[norm_flow_id])
            for tm in bdoc.get("task_mappings") or []:
                if norm_flow_id in (tm.get("flow_ids") or []):
                    target_tids.add(int(tm["task_id"]))



def _configured_bucket_tasks(m, bucket_cfg, existing_tids):
    bucket_tids = set(int(x) for x in (bucket_cfg.get("feature_task_ids") or []) if type(x) is int)
    bucket_tids.update(int(x) for x in (bucket_cfg.get("closure_task_ids") or []) if type(x) is int)
    w_tid = bucket_cfg.get("wiring_task_id")
    if type(w_tid) is int and w_tid > 0:
        bucket_tids.add(w_tid)
    present_bucket_tids = bucket_tids & existing_tids if existing_tids else bucket_tids
    return present_bucket_tids


def _match_profile_bucket(
    m,
    b_ctx, norm_slice, bucket_cfg, existing_tids, target_tids, matched_plan_ids, matched_flow_docs,
):
    target_tids.update(_configured_bucket_tasks(m, bucket_cfg, existing_tids))
    slice_toks = m._tokens(norm_slice.replace("_", " "))
    for pid, bdoc in sorted(b_ctx["bindings"].items()):
        pdoc = b_ctx["plans"].get(pid)
        if not isinstance(pdoc, dict):
            continue
        for tm in bdoc.get("task_mappings") or []:
            tid = int(tm["task_id"])
            if tid in target_tids:
                if pid not in matched_plan_ids:
                    matched_plan_ids.append(pid)
                for fid in tm.get("flow_ids") or []:
                    fdoc = next(
                        (f for f in (pdoc.get("definitions", {}).get("flows") or []) if f.get("id") == fid),
                        None,
                    )
                    if fdoc is not None:
                        matched_flow_docs[fid] = (pid, fdoc)
        if not target_tids and slice_toks:
            for fdoc in pdoc.get("definitions", {}).get("flows") or []:
                fid = str(fdoc.get("id") or "")
                if slice_toks & m._tokens(fid.replace("-", " ")):
                    if pid not in matched_plan_ids:
                        matched_plan_ids.append(pid)
                    matched_flow_docs[fid] = (pid, fdoc)
                    for tm in bdoc.get("task_mappings") or []:
                        if fid in (tm.get("flow_ids") or []):
                            target_tids.add(int(tm["task_id"]))



def _match_selected_tasks(m, b_ctx, parsed_tids, matched_plan_ids, matched_flow_docs):
    for pid, bdoc in sorted(b_ctx["bindings"].items()):
        pdoc = b_ctx["plans"].get(pid)
        if not isinstance(pdoc, dict):
            continue
        for tm in bdoc.get("task_mappings") or []:
            if int(tm["task_id"]) in set(parsed_tids):
                if pid not in matched_plan_ids:
                    matched_plan_ids.append(pid)
                for fid in tm.get("flow_ids") or []:
                    fdoc = next(
                        (f for f in (pdoc.get("definitions", {}).get("flows") or []) if f.get("id") == fid),
                        None,
                    )
                    if fdoc is not None:
                        matched_flow_docs[fid] = (pid, fdoc)


def _invalid_evidence_input_report(m, root_path, selector, selection, ev_diags):
    norm_flow_id, norm_slice, _ = selector
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    sorted_tids = selection.sorted_tids
    early_tamper_diags: list[dict[str, Any]] = []
    early_tamper_blocked: list[dict[str, Any]] = []
    early_tamper_stages: list[str | None] = []
    for ed in ev_diags:
        early_tamper_stages.append("4")
        early_tamper_diags.append(ed)
        early_tamper_blocked.append(
            m._make_item(
                item_id=f"blocked:evidence-input:{ed.get('entity_id') or 'evidence'}",
                category="evidence_input",
                status="blocked",
                binding_ref=primary_binding_ref,
                task_id=primary_tid,
                flow_id=primary_flow_id,
                evidence_ref=m._declaring_evidence_ref(root_path, [ed.get("resume_ref"), *default_declaring_candidates]),
                summary=f"Invalid evidence input rejected fail-closed: {ed.get('reason_code')}",
                details=ed,
            )
        )
    return {
            "ok": False,
            "route": "blocked",
            "legacy_a_passthrough": False,
            "target_slice": norm_slice,
            "target_flow_id": norm_flow_id,
            "target_task_ids": sorted_tids,
            "ui_applicability": "unknown",
            "reason_code": str(ev_diags[0]["reason_code"]),
            "reason": "invalid_evidence_input",
            "return_stage": "4",
            "diagnostics": early_tamper_diags,
            "verified_items": [],
            "pending_items": [],
            "manual_items": [],
            "blocked_items": early_tamper_blocked,
            "reused_ui_obligations": [],
            "rejected_evidence": [],
            "governed_gap_routing": [],
            "proposed_governed_deltas": None,
            "native_scene_manual_regions_preserved": True,
        }


def _finish_slice_payload(m, started: float, payload: dict[str, Any]) -> dict[str, Any]:
    elapsed = round(max(0.0, m.time.monotonic() - started), 6)
    payload.setdefault("schema_version", m.SCHEMA)
    payload.setdefault("flow_all_required_obligations_completed", False)
    payload["flow_completed"] = False
    payload["cumulative_milestone_completed"] = False
    payload["downstream_flow_obligations_preserved"] = True
    payload["cumulative_milestone_obligations_preserved"] = True
    payload["task_triplet_written"] = False
    payload["global_knowledge_refresh"] = "not_performed"
    payload["runtime_verified"] = False
    payload["default_b_enabled"] = False
    payload.setdefault("report_path", None)
    payload["metrics"] = {
        **dict(payload.get("metrics") or {}),
        "active_elapsed_seconds": elapsed,
        "model_invocation_count": 0,
    }
    payload["handoff"] = {
        "schema_version": m.HANDOFF_SCHEMA,
        "target_slice": payload.get("target_slice"),
        "target_flow_id": payload.get("target_flow_id"),
        "target_task_ids": list(payload.get("target_task_ids") or []),
        "ui_applicability": payload.get("ui_applicability"),
        "verified_items": list(payload.get("verified_items") or []),
        "pending_items": list(payload.get("pending_items") or []),
        "manual_items": list(payload.get("manual_items") or []),
        "blocked_items": list(payload.get("blocked_items") or []),
        "reused_ui_obligations": list(payload.get("reused_ui_obligations") or []),
        "governed_gap_routing": list(payload.get("governed_gap_routing") or []),
        "proposed_governed_deltas": payload.get("proposed_governed_deltas"),
        "downstream_flow_obligations_preserved": True,
        "cumulative_milestone_obligations_preserved": True,
        "flow_all_required_obligations_completed": False,
        "flow_completed": False,
        "cumulative_milestone_completed": False,
        "global_knowledge_refresh": "not_performed",
        **m.INVARIANT_FLAGS,
    }
    return payload
