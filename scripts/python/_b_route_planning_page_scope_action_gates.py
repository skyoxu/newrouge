"""Planning page scope action gates."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def gate_3c_tasks(_owner, proj: dict[str, Any]) -> dict[str, Any]:
    diagnostics: list[dict[str, Any]] = []
    plans = [r for r in proj.get("records", []) if r.get("kind") == "plan" and r.get("status") == "valid"]
    catalog = proj.get("catalog") or {}
    pending = proj.get("pending_operations") or []
    if pending:
        diagnostics.extend(_owner.normalize_diagnostic(p.get("diagnostic"), entity=p.get("path"), resume_ref=p.get("resume_ref"))
                           for p in pending[:20])
    if catalog.get("present") and catalog.get("status") != "valid":
        blocking = [i["diagnostic"] for i in proj.get("issues", []) if i.get("blocking")][:20]
        diagnostics.extend(_owner.normalize_diagnostic(d) for d in blocking)
    if proj.get("filters", {}).get("scope_id") and proj.get("target_found") is False:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.UNKNOWN_ENTITY, _owner.codec.Stage.TARGET,
                                 proj["filters"]["scope_id"], "scope_id present in catalog.v1.json",
                                 "absent", _owner.CATALOG_PATH))
    if not plans:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING, _owner.codec.Stage.TARGET, _owner.CATALOG_PATH,
                                 "formally adopted 3B plan in catalog.v1.json",
                                 {"catalog_present": bool(catalog.get("present")),
                                  "catalog_status": catalog.get("status"), "valid_plans": 0}, _owner.CATALOG_PATH))
    return _owner._gate("3C", not diagnostics, cli="dev_cli.py b-route-task-preview|b-route-task-compile",
                 cli_stages=_owner.COMPILE_STAGES, diagnostics=diagnostics, requires_tasks=False,
                 evidence={"valid_plans": [{"path": r["path"], "entity_id": r.get("entity_id"),
                                            "revision": r.get("revision")} for r in plans[:50]],
                           "pending_operations": len(pending)},
                 actions=["3c_task_preview", "3c_task_compile"])


def _parity_mode(_owner, mode: str) -> str:
    return "main" if mode == "main" else "workspace"


def _strict_task_id(_owner, value: Any) -> int:
    if type(value) is int and value > 0:
        return value
    if type(value) is str and _owner.re.fullmatch(r"[1-9][0-9]{0,8}", value):
        return int(value)
    raise _owner._error(_owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.CONTENT, "task_id", "positive integer Task ID",
                 type(value).__name__ if not isinstance(value, str) else value)


def gate_6_implement(_owner, root: Path, proj: dict[str, Any] | None, task_id: Any, mode: str) -> dict[str, Any]:
    tasks = (proj or {}).get("layers", {}).get("tasks", []) if proj else []
    summary = {"tasks_total": len(tasks),
               "b_governed": sum(1 for n in tasks if n.get("governed")),
               "a_or_unmapped": sum(1 for n in tasks if not n.get("governed")),
               "non_flow_governed_requirements": (proj or {}).get("summary", {}).get("non_flow_governed", 0),
               "non_flow_requires_flow_or_scene": False}
    if task_id is None:
        diag = _owner._diag(_owner.codec.ReasonCode.MISSING_REQUIRED_FIELD, _owner.codec.Stage.TARGET, "task_id",
                     "explicit Taskmaster task_id evaluated by the Story 3.12 unified gate", None, None)
        return _owner._gate("6", False, cli="dev_cli.py b-route-chapter6-gate|run-single-task-chapter6",
                     cli_stages=_owner.CHAPTER6_SUB_ACTIONS, diagnostics=[diag], evidence=summary,
                     action="chapter6", task_id=None, route=None, gate_result=None)
    tid = _owner._strict_task_id(task_id)
    result = _owner._chapter6_trigger(root, {"action": "gate", "task_id": tid, "mode": _owner._parity_mode(mode),
                                      "preview": True, "recommendation_only": True})
    allowed = bool(result.get("ok")) and result.get("admitted", True) is not False
    diagnostics = _owner._normalize_all(result.get("diagnostics"), entity=tid, resume_ref=result.get("resume_ref"))
    if not allowed and not diagnostics:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.TARGET, tid, "admitted Story 3.12 gate",
                                 {"route": result.get("route"), "reason_code": result.get("reason_code")},
                                 result.get("resume_ref")))
    return _owner._gate("6", allowed, cli="dev_cli.py b-route-chapter6-gate|run-single-task-chapter6",
                 cli_stages=_owner.CHAPTER6_SUB_ACTIONS, diagnostics=diagnostics, evidence=summary, action="chapter6",
                 task_id=tid, route=result.get("route"), reason_code=result.get("reason_code"),
                 legacy_a_passthrough=bool(result.get("legacy_a_passthrough")),
                 return_stage=result.get("return_stage"))
