"""Planning page coordinator summary."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_planning_page_planner_progress_inventory as _planner_progress_inventory


def _adoption_operation(_owner, root: Path, operation_id: str, pending: list[dict[str, Any]]) -> dict[str, Any]:
    op_hash = _owner.hashlib.sha256(operation_id.encode("utf-8")).hexdigest()
    hashed_base = f"{_owner.OPERATIONS_DIR}/{op_hash}"
    raw_base = f"{_owner.OPERATIONS_DIR}/{operation_id}"
    hashed_path = _owner._safe_path(root, hashed_base)
    raw_path = _owner._safe_path(root, raw_base)
    if hashed_path is not None and hashed_path.is_dir():
        base = hashed_base
    elif raw_path is not None and raw_path.is_dir():
        base = raw_base
    else:
        base = hashed_base
    files, _dirs = _owner._children(root, base, limit=50)
    journals = []
    for name in files:
        if name.endswith(".json"):
            value, problem = _owner._read_json(root, f"{base}/{name}")
            status = value.get("status", value.get("state", value.get("phase"))) if isinstance(value, dict) else None
            journals.append({"path": f"{base}/{name}", "status": status, "diagnostic": problem})
    related = [p for p in pending if p.get("operation_id") == operation_id
               or str(p.get("path", "")).startswith(hashed_base) or str(p.get("path", "")).startswith(raw_base)]
    diagnostic = None
    if related:
        diagnostic = _owner.normalize_diagnostic(related[0].get("diagnostic"), entity=operation_id,
                                          resume_ref=related[0].get("resume_ref"))
    elif not journals:
        diagnostic = _owner._diag(_owner.codec.ReasonCode.FILE_NOT_FOUND, _owner.codec.Stage.REFERENCE, operation_id,
                           "original adoption operation journal", None, base)
    return {"kind": "adoption_operation", "operation_id": operation_id, "journals": journals,
            "pending": bool(related), "recoverable": bool(journals) or bool(related),
            "resume_ref": (related[0].get("resume_ref") if related else base), "original_locator": base,
            "read_only_inspection": {"command": "b-route-adoption", "stage": "inspect", "context": True,
                                     "recommendation_only": True},
            "diagnostic": diagnostic}


def coordinator_progress(_owner, root: Path, proj: dict[str, Any], *, run_id: str | None, operation_id: str | None) -> dict[str, Any]:
    runs, registry_value, registry_problem = _planner_progress_inventory._discover_visible_planner_runs(_owner, root, proj, run_id)
    local = proj.get("local_recovery_status") or {}
    jobs = local.get("jobs") if isinstance(local.get("jobs"), list) else []
    candidate_states = [c for r in runs for c in r.get("candidates", [])]
    revoked_runs = [{"kind": r["kind"], "family": r["family"], "run_id": r["run_id"], "revoked": True,
                     "recoverable": False, "reasons": r["revocation_reasons"], "original_locator": r["original_locator"],
                     "diagnostic": r["diagnostic"]} for r in runs if r.get("revoked")]
    revoked_runs += [{"kind": "page_job", "job_id": j.get("job_id"), "revoked": True, "recoverable": False,
                      "reasons": j.get("reasons", []), "original_locator": j.get("original_locator"),
                      "diagnostic": _owner.normalize_diagnostic(j.get("diagnostic"), entity=j.get("job_id"))}
                     for j in jobs if j.get("local_status") == "revoked"]
    recoverable: list[dict[str, Any]] = []
    for r in runs:
        if r.get("recoverable"):
            recoverable.append({k: r[k] for k in ("kind", "family", "run_id", "recoverable", "revoked",
                                                  "budget_exhausted", "resume_ref", "original_locator",
                                                  "diagnostic")})
    for j in jobs:
        if j.get("recoverable") and j.get("local_status") != "revoked":
            recoverable.append({"kind": "page_job", "job_id": j.get("job_id"), "recoverable": True,
                                "revoked": False, "budget_exhausted": False,
                                "resume_ref": j.get("original_locator"), "original_locator": j.get("original_locator"),
                                "diagnostic": None})
    pending = proj.get("pending_operations") or []
    if operation_id is not None:
        recoverable.append(_owner._adoption_operation(root, operation_id, pending))
    for p in pending[:50]:
        if operation_id is not None and p.get("operation_id") == operation_id:
            continue
        recoverable.append({"kind": "pending_operation", "operation_id": p.get("operation_id"), "path": p.get("path"),
                            "recoverable": p.get("pending_status") != "damaged", "revoked": False,
                            "budget_exhausted": False, "resume_ref": p.get("resume_ref"),
                            "original_locator": p.get("path"),
                            "diagnostic": _owner.normalize_diagnostic(p.get("diagnostic"), entity=p.get("path"),
                                                               resume_ref=p.get("resume_ref"))})
    progress = proj.get("planning_progress") or {}
    partial = (bool(progress.get("partial"))
               or any(not r.get("revoked") and r.get("partial_planning") and r.get("selected") for r in runs)
               or bool(candidate_states))
    exhausted = [r for r in runs if r.get("budget_exhausted")]
    return {
        "committed_prefix": {
            "partial_planning": partial, "planning_complete": False, "runtime_verified": False,
            "workspace_local_progress": progress.get("workspace_local_progress"),
            "runs": [{"family": r["family"], "run_id": r["run_id"], "selected": r.get("selected"),
                      "total": r.get("total"), "partial_planning": r.get("partial_planning", False),
                      "planning_complete": False, "original_locator": r["original_locator"]} for r in runs
                     if r.get("status") != "corrupt"],
        },
        "candidate_states": candidate_states,
        "budget_summary": {
            "runs": [{"family": r["family"], "run_id": r["run_id"], **r["budget"]} for r in runs if r.get("budget")],
            "budget_exhausted": bool(exhausted),
            "exhausted_runs": [r["run_id"] for r in exhausted],
            "recoverable": not exhausted,
            "budget_is_billing": False,
        },
        "revoked_runs": revoked_runs,
        "recoverable_operations": recoverable,
        "planner_runs": runs,
        "registry_epoch": registry_value.get("epoch") if registry_value else None,
        "registry_diagnostic": registry_problem,
        "bounded_scan": {"max_run_dirs": _owner.MAX_RUN_DIRS, "recursive_glob": False},
    }
