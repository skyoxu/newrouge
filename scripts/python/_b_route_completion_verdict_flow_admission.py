"""Completion verdict flow admission."""

from __future__ import annotations


def _validate_completion_flow_request(_owner, flow_id, payload, scope_doc, loaded_receipts):
    fid = str(flow_id or "").strip()
    if not fid:
        raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.codec.Stage.PATH, None, "nonempty --flow-id for level=flow", flow_id, None)
    payload["flow_id"] = fid
    payload["verified_scope"] = "single_flow"

    if scope_doc is None:
        raise _owner._err(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.PATH,
            f"flow:{fid}",
            "sealed VerificationScope (--verification-scope) for level=flow",
            None,
            None,
        )
    if not loaded_receipts:
        raise _owner._err(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.PATH,
            f"flow:{fid}",
            "at least one sealed coverage-receipt.json (--receipt) for level=flow",
            [],
            payload.get("verification_scope_path"),
        )
    return fid


def _resolve_completion_flow_target(_owner, scope_doc, fid, manifest_doc, payload):
    flow_class_map = {
        str(fc.get("flow_id")): fc
        for fc in (scope_doc.get("flow_classifications") or [])
        if isinstance(fc, dict) and fc.get("flow_id")
    }
    fc = flow_class_map.get(fid)
    manifest_flow = None
    if isinstance(manifest_doc, dict):
        for mf in manifest_doc.get("flows") or []:
            if isinstance(mf, dict) and mf.get("id") == fid:
                manifest_flow = mf
                break
    if fc is None and manifest_flow is None:
        raise _owner._err(
            _owner.codec.ReasonCode.UNKNOWN_ENTITY,
            _owner.codec.Stage.TARGET,
            f"flow:{fid}",
            "known Flow ID in VerificationScope or MVG manifest",
            fid,
            payload.get("verification_scope_path"),
        )
    if fc is not None and _owner._is_flow_out_of_scope_future(fc):
        payload["flow_status"] = "out_of_scope_future"
        payload["flow_completed"] = False
        payload["out_of_scope_future_tracked"] = [fid]
        payload["ok"] = False
        payload["verdict_status"] = "out_of_scope_future"
        payload["reason_code"] = _owner.codec.ReasonCode.PENDING.value
        payload["reason"] = "flow_is_out_of_scope_future"
        payload["diagnostics"] = [
            _owner._diag(_owner.codec.ReasonCode.PENDING, _owner.codec.Stage.CONTENT, f"flow:{fid}", "in-scope flow", "out_of_scope_future", payload.get("verification_scope_path"))
        ]
        return None, False
    return manifest_flow, True


def _identify_flow_blocking_participants(_owner, manifest_doc, bindings, fid, payload, manifest_flow, scope_doc, master_tasks):
    dedicated_owners = _owner._compute_dedicated_integration_owners(manifest_doc, bindings, flow_id=fid)
    payload["dedicated_integration_owner_task_ids"] = sorted(dedicated_owners)

    flow_task_ids: set[int] = set()
    if manifest_flow is not None:
        flow_task_ids.update(t for t in (manifest_flow.get("task_ids") or []) if type(t) is int)
    for binfo in bindings.values():
        for tm in (binfo.get("doc") or {}).get("task_mappings") or []:
            if isinstance(tm, dict) and fid in (tm.get("flow_ids") or []) and type(tm.get("task_id")) is int:
                flow_task_ids.add(tm["task_id"])
    for obl in scope_doc.get("obligations") or []:
        if isinstance(obl, dict) and fid in (obl.get("flow_ids") or []) and obl.get("tier") in _owner.vs.CURRENT_TIERS:
            flow_task_ids.update(t for t in (obl.get("task_ids") or []) if type(t) is int)

    blocking_participants = sorted(
        tid for tid in flow_task_ids
        if tid not in dedicated_owners
        and str((master_tasks.get(tid) or {}).get("status") or "").strip().lower() != "done"
    )
    payload["blocking_participant_task_ids"] = blocking_participants
    return dedicated_owners, blocking_participants
