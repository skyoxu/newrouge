"""Knowledge projection reopen and progress."""

from __future__ import annotations

from typing import Any


def _reopen_markers(_owner, ctx: _Context) -> dict[str, Any]:
    """Persistent reopen/revocation markers, aligned with Chapter 6 recovery parsing."""
    result: dict[str, Any] = {"tasks": {}, "plans": {}, "scopes": {}, "global": [], "damaged": []}
    paths = ctx.logs.list(_owner.REOPEN_ROOT, "*.json") + ctx.logs.list(_owner.REOPEN_ROOT, "*/*.json")
    for rel in sorted(set(paths)):
        doc = _owner._strict_parse(ctx, ctx.logs.read(rel), rel)
        if doc is _owner._CORRUPT or not isinstance(doc, dict):
            if doc is not _owner._CORRUPT:
                ctx.issue("blocked", _owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.DECODE, rel,
                          "valid reopen/revocation record JSON object", type(doc).__name__, rel)
            result["damaged"].append({"path": rel, "diagnostic": ctx.issues[-1]["diagnostic"]})
            continue
        state = str(doc.get("status") or "").strip().lower()
        revoking = (doc.get("revoked") is True or doc.get("reopened") is True or doc.get("superseded") is True
                    or doc.get("epoch_revoked") is True
                    or state in {"revoked", "reopened", "invalidated", "active"})
        if not revoking:
            continue
        tasks = set(_owner._ids(doc.get("task_ids")))
        plans = set(_owner._ids(doc.get("plan_ids")))
        scopes = set(_owner._ids(doc.get("scope_ids")))
        for key, sink in (("task_id", tasks), ("plan_id", plans), ("scope_id", scopes)):
            if _owner._id(doc.get(key)) is not None:
                sink.add(_owner._id(doc.get(key)))
        code = _owner.codec.ReasonCode.INPUT_STALE if doc.get("epoch_revoked") is True else _owner.codec.ReasonCode.CONFLICT
        marker = {"path": rel, "status": state or "revoked", "resume_ref": _owner._id(doc.get("resume_ref")) or rel,
                  "reason_code": code.value, "epoch": doc.get("epoch")}
        if doc.get("global") is True or not (tasks or plans or scopes):
            result["global"].append(marker)
        for key, ids in (("tasks", tasks), ("plans", plans), ("scopes", scopes)):
            for ident in ids:
                result[key].setdefault(ident, []).append(marker)
    return result


def _planning_progress(_owner, ctx: _Context, recovery: dict[str, Any]) -> dict[str, Any]:
    info: dict[str, Any] = {"partial": False, "mvg": None, "capability_jobs": [], "registry_active_entries": 0}
    try:
        from _project_health_planning import mvg_progress
        progress = mvg_progress(ctx.root)
    except Exception as exc:
        progress = {"available": False, "reason": str(exc)[:200]}
    mvg = {key: progress.get(key) for key in ("epoch", "completed", "total", "status", "job_status",
                                               "manifest", "reason", "runtime_verified") if key in progress}
    info["mvg"] = mvg
    total = progress.get("total") if type(progress.get("total")) is int else 0
    completed = progress.get("completed") if type(progress.get("completed")) is int else 0
    job_status = str(progress.get("job_status") or "").lower()
    if (total > 0 and completed < total) or job_status in _owner.PARTIAL_JOB_STATUSES:
        info["partial"] = True
    active_entries = recovery.get("active_entries") if type(recovery.get("active_entries")) is int else 0
    info["registry_active_entries"] = active_entries
    if active_entries > 0 and not (total > 0 and completed >= total):
        info["partial"] = True
    rel = f"{_owner.KNOWLEDGE_PLANNING_DIR}/capability-attempt.json"
    pointer = _owner._strict_parse(ctx, ctx.logs.read(rel), rel, blocking=False, status="invalid_evidence")
    job_id = _owner._id(pointer.get("job_id")) if isinstance(pointer, dict) else None
    if job_id is not None and _owner._FILTER_RE.fullmatch(job_id):
        job_rel = f"{_owner.KNOWLEDGE_PLANNING_DIR}/{job_id}/job.json"
        job = _owner._strict_parse(ctx, ctx.logs.read(job_rel), job_rel, blocking=False, status="invalid_evidence")
        if isinstance(job, dict):
            state = str(job.get("status") or "").lower()
            info["capability_jobs"].append({"job_id": job_id, "status": state})
            if state in _owner.PARTIAL_JOB_STATUSES:
                info["partial"] = True
    return info
