"""Scope runner scheduled receipt requests."""

from __future__ import annotations

from typing import Any


def _describe_requested_scope_tests(_owner, state):
    requested: list[dict[str, Any]] = []
    if state.has_static_wiring:
        requested.append({
            "id": "static-wiring:scoped",
            "obligation_id": "static-wiring:scoped",
            "tier": state.sw_tier,
            "kind": "static-wiring",
            "evidence_level": "static-wiring",
            "manifest_evidence_level": "static-wiring",
            "path": state.scene_paths[0] if state.scene_paths else state.adapter_paths[0],
            "flow_ids": sorted(state.selected_flows),
            "state": "implemented",
            "blocking_current_delivery": True,
        })
    for spec in state.run_test_specs:
        t = spec["test"]
        requested.append({
            "id": t["id"],
            "obligation_id": spec["obligation_id"],
            "tier": spec["tier"],
            "kind": t["kind"],
            "evidence_level": _owner.normalize_evidence_tier(t["kind"], t.get("evidence_level")),
            "manifest_evidence_level": t.get("evidence_level"),
            "path": t["path"],
            "flow_ids": spec["flow_ids"],
            "state": t["state"],
            "blocking_current_delivery": True,
        })
    for item in state.scoped_other_scripts:
        requested.append({
            "id": item["test_id"],
            "obligation_id": item["obligation_id"],
            "tier": item.get("tier", "current_new"),
            "kind": "other_verification",
            "evidence_level": "other-verification",
            "manifest_evidence_level": "other-verification",
            "path": item["path"],
            "flow_ids": list(item.get("flow_ids") or []),
            "state": "implemented",
            "blocking_current_delivery": True,
        })
    return requested


def _record_pending_scope_tests(_owner, state, requested):
    not_run: list[dict[str, Any]] = []
    for pitem in (state.scope_doc.get("execution_plan") or {}).get("pending_obligations") or []:
        oid = pitem["obligation_id"]
        obl = state.obligations_by_id.get(oid) or {}
        tier = pitem.get("tier") or obl.get("tier") or "current_new"
        blocking = bool(pitem.get("blocking_current_delivery"))
        tids = list(obl.get("test_ids") or [])
        entry_id = tids[0] if tids else oid
        kind = obl.get("execution_kind") or "pending_obligation"
        ev_level = _owner.normalize_evidence_tier(kind, obl.get("evidence_level"))
        if blocking:
            requested.append({
                "id": entry_id,
                "obligation_id": oid,
                "tier": tier,
                "kind": kind,
                "evidence_level": ev_level,
                "manifest_evidence_level": obl.get("evidence_level"),
                "path": (pitem.get("missing_targets") or [None])[0],
                "flow_ids": list(pitem.get("flow_ids") or []),
                "state": "planned" if pitem.get("status") == "pending" else "blocked",
                "blocking_current_delivery": True,
            })
        not_run.append({
            "id": entry_id,
            "obligation_id": oid,
            "tier": tier,
            "kind": kind,
            "evidence_level": ev_level,
            "reason_code": "planned_not_implemented" if pitem.get("status") == "pending" else (
                "out_of_scope_future" if not blocking else "pending_or_broken_obligation"
            ),
            "reason": str(pitem.get("reason") or "pending_obligation"),
            "blocking_current_delivery": blocking,
        })
    state.receipt["requested_tests"] = requested
    state.receipt["not_run"] = not_run
    state.summary["required_tests"] = [item["id"] for item in requested]


def _append_all_scheduled_to_not_run(_owner, state, reason_code_val: str, reason_text: str) -> list[str]:
    added_ids: list[str] = []
    if state.has_static_wiring:
        added_ids.append("static-wiring:scoped")
        state.receipt["not_run"].append({
            "id": "static-wiring:scoped",
            "obligation_id": "static-wiring:scoped",
            "tier": state.sw_tier,
            "kind": "static-wiring",
            "evidence_level": "static-wiring",
            "reason_code": reason_code_val,
            "reason": reason_text,
            "blocking_current_delivery": True,
        })
    for ov_item in state.scoped_other_scripts:
        added_ids.append(ov_item["test_id"])
        state.receipt["not_run"].append({
            "id": ov_item["test_id"],
            "obligation_id": ov_item["obligation_id"],
            "tier": ov_item.get("tier", "current_new"),
            "kind": "other_verification",
            "evidence_level": "other-verification",
            "reason_code": reason_code_val,
            "reason": reason_text,
            "blocking_current_delivery": True,
        })
    for spec in state.run_test_specs:
        t = spec["test"]
        added_ids.append(t["id"])
        state.receipt["not_run"].append({
            "id": t["id"],
            "obligation_id": spec["obligation_id"],
            "tier": spec["tier"],
            "kind": t["kind"],
            "evidence_level": _owner.normalize_evidence_tier(t["kind"], t.get("evidence_level")),
            "reason_code": reason_code_val,
            "reason": reason_text,
            "blocking_current_delivery": True,
        })
    return added_ids


def _observe_scoped_execution_environment(_owner, state):
    state.scene_paths, state.adapter_paths, state.binding_objects = _owner._collect_scoped_wiring_targets(
        state.execution_root, state.scope_doc, state.manifest_doc, state.selected_flows, is_superset=state.is_superset
    )
    state.has_static_wiring = bool(state.scene_paths or state.adapter_paths)

    # Recompute accurate environment needs & fixture classification.
    needs_dotnet = any(spec["test"]["kind"] == "dotnet" for spec in state.run_test_specs)
    needs_godot = any(spec["test"]["kind"] == "gdunit" for spec in state.run_test_specs)
    state.receipt["environment"] = _owner.probe_environment(
        dotnet_bin=state.dotnet_bin,
        godot_bin=state.godot_bin,
        explicit_protocol_fixture=state.protocol_fixture,
        needs_dotnet=needs_dotnet,
        needs_godot=needs_godot,
    )
    state.evidence_authenticity = state.receipt["environment"]["evidence_authenticity"]

    state.sw_tier = (
        "existing_required"
        if any(spec["tier"] == "existing_required" for spec in state.run_test_specs)
        else "current_new"
    )
