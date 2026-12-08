"""Planning page page chapter6 routing."""

from __future__ import annotations


def _route_page_chapter6_action(_owner, root_path, clean, read_only):
    sub_action = clean.get("sub_action")
    if sub_action not in _owner.CHAPTER6_SUB_ACTIONS:
        raise _owner._error(_owner.codec.ReasonCode.INVALID_ENUM, _owner.codec.Stage.CONTENT, "sub_action",
                     list(_owner.CHAPTER6_SUB_ACTIONS), sub_action)
    _owner._require(clean, "task_id")
    sub = {"action": sub_action, "task_id": clean["task_id"], "mode": _owner._parity_mode(clean["mode"]),
           "recommendation_only": read_only}
    res = _owner._chapter6_trigger(root_path, sub)
    result = {"ok": bool(res.get("ok")), "status": "ok" if res.get("ok") else "blocked",
              "delegate": {"service": "_b_route_entrypoint_parity.handle_page_b_route_trigger",
                           "request": sub},
              "delegate_result": res, "route": res.get("route"),
              "route_required": res.get("route_required"),
              "admitted": res.get("admitted"),
              "legacy_a_passthrough": bool(res.get("legacy_a_passthrough")),
              "resume_ref": res.get("resume_ref"),
              "diagnostics": _owner._normalize_all(res.get("diagnostics"), entity=clean["task_id"],
                                            resume_ref=res.get("resume_ref"))}
    if not result["ok"] and not result["diagnostics"]:
        result["diagnostics"].append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.TARGET, clean["task_id"],
                                           "admitted Story 3.12 unified gate",
                                           {"route": res.get("route"), "reason_code": res.get("reason_code")},
                                           res.get("resume_ref")))
    return result
