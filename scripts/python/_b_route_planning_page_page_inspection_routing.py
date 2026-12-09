"""Planning page page inspection routing."""

from __future__ import annotations


def _route_page_inspection(_owner, root_path, clean, command_runner, timeout):
    target = clean.get("recovery_target", "state")
    if target not in _owner.RECOVERY_TARGETS:
        raise _owner._error(_owner.codec.ReasonCode.INVALID_ENUM, _owner.codec.Stage.CONTENT, "recovery_target",
                     list(_owner.RECOVERY_TARGETS), target)
    if target == "state":
        state = _owner.inspect_planning_page_state(
            root_path, mode=clean["mode"], scope_id=clean.get("scope_id"), flow_id=clean.get("flow_id"),
            capability_id=clean.get("capability_id"),
            task_id=str(clean["task_id"]) if clean.get("task_id") is not None else None,
            run_id=clean.get("run_id"), operation_id=clean.get("operation_id"))
        result = {"ok": state["ok"], "status": state["status"], "state": state,
                  "diagnostics": list(state["diagnostics"])}
    elif target in ("chapter6_resume", "chapter6_route"):
        _owner._require(clean, "task_id")
        sub = {"action": target.split("_", 1)[1], "task_id": clean["task_id"],
               "mode": _owner._parity_mode(clean["mode"]), "recommendation_only": True}
        res = _owner._chapter6_trigger(root_path, sub)
        result = {"ok": bool(res.get("ok")), "status": "ok" if res.get("ok") else "blocked",
                  "delegate": {"service": "_b_route_entrypoint_parity.handle_page_b_route_trigger",
                               "request": sub}, "delegate_result": res, "route": res.get("route"),
                  "route_required": res.get("route_required"),
                  "resume_ref": res.get("resume_ref"),
                  "diagnostics": _owner._normalize_all(res.get("diagnostics"), entity=clean["task_id"])}
    else:
        _owner._require(clean, "operation_id")
        argv = _owner._python("b_route_adoption.py") + ["--root", str(root_path), "--stage", "inspect",
                                                 "--operation-id", clean["operation_id"], "--context"]
        result = _owner._run_delegate(root_path, clean, argv, {"stage": "inspect", "cli": "dev_cli.py b-route-adoption"},
                               command_runner, timeout)
    return result
