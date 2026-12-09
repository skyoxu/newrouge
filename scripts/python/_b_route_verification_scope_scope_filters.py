"""Verification scope scope filters."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _normalize_manifests(_owner, root_path: Path, values: Any, label: str) -> list[str]:
    if values is None:
        return []
    if type(values) not in (list, tuple):
        raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, f"{label} list", type(values).__name__)
    result: set[str] = set()
    for value in values:
        if type(value) is not str or not value.strip():
            raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, f"nonempty {label} path", value)
        rel = _owner.closure._normalize_rel(value)
        if not rel.endswith(".json"):
            raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, f"{label} *.json path", rel, stage=_owner.codec.Stage.PATH)
        _owner.closure._safe_target(root_path, rel)
        result.add(rel)
    return sorted(result)


def _normalize_ids(_owner, values: Any, label: str) -> list[str]:
    if values is None:
        return []
    if type(values) not in (list, tuple):
        raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, f"{label} list", type(values).__name__)
    result: set[str] = set()
    for value in values:
        if type(value) is not str or not _owner.closure.LOOSE_IDENT_RE.fullmatch(value):
            raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, f"portable {label}", value)
        result.add(value)
    return sorted(result)


def _normalize_tasks(_owner, values: Any) -> list[int]:
    if values is None:
        return []
    if type(values) not in (list, tuple):
        raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "in_scope_task_ids list", type(values).__name__)
    result: set[int] = set()
    for value in values:
        if type(value) is str and _owner.closure.TASK_ID_RE.fullmatch(value):
            value = int(value)
        if type(value) is not int:
            raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "strict positive integer task id", value)
        result.add(_owner.codec.validate_task_id(value))
    return sorted(result)


def _delivery_scope(_owner, ctx: _Ctx, index: _Index, tasks: list[int], plans: list[str], flows: list[str]) -> dict[str, set]:
    scope_flows = set(flows)
    for fid in flows:
        if fid not in index.flows and fid not in index.plan_flow_owner and fid not in index.flow_plans:
            ctx.gap(f"flow:{fid}", "unknown_in_scope_flow")
    for pid in plans:
        if pid not in ctx.plans:
            ctx.gap(f"plan:{pid}", "unknown_in_scope_plan")
        elif pid not in ctx.bindings:
            ctx.gap(f"plan:{pid}", "missing_stage5_binding")
        scope_flows |= set(index.plan_flows.get(pid, [])) | index.binding_flows_by_plan.get(pid, set())
    for tid in tasks:
        scope_flows |= index.mapping_flows_by_task.get(tid, set())
        scope_flows |= {fid for fid, info in index.flows.items() if tid in info["task_ids"]}
    reqs: set[str] = set()
    for fid in scope_flows:
        info = index.flows.get(fid)
        if info:
            reqs |= info["requirement_ids"]
        owner = index.plan_flow_owner.get(fid)
        if owner:
            reqs |= set(_owner.closure._str_ids(owner[1].get("requirement_ids")))
    for pid in plans:
        reqs |= set(index.plan_requirements.get(pid, []))
    for tid in tasks:
        reqs |= index.mapping_reqs_by_task.get(tid, set())
    return {"flows": scope_flows, "plans": set(plans), "tasks": set(tasks), "requirements": reqs}
