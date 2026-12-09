"""Defect routing handoff report."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def build_chapter6_handoff_summary(
    _owner, root: Path | str, task_id: Any, *, run_dir: Path | str | None,
    recovery_result: dict[str, Any] | None, changed_paths: list[str] | None, fix_through: str,
) -> dict[str, Any]:
    """Build compact auditable defect-routing summary for Chapter 6 resume/route/lane consumers (zero writes)."""
    full = _owner.evaluate_defect_routing(
        root,
        task_id,
        run_dir=run_dir,
        fix_through=fix_through,
        changed_paths=changed_paths,
        recovery_result=recovery_result,
    )
    handoff = full.get("governed_handoff") if isinstance(full.get("governed_handoff"), dict) else None
    resume_ref = (handoff.get("resume_ref") if handoff else None) or next(
        (d.get("resume_ref") for d in (full.get("diagnostics") or []) if isinstance(d, dict) and d.get("resume_ref")),
        None,
    )
    return {
        "schema_version": _owner.SCHEMA,
        "ok": full["ok"],
        "defect_class": full["defect_class"],
        "action": full["action"],
        "local_repair_allowed": full["local_repair_allowed"],
        "reruns_3a_3b": full["reruns_3a_3b"],
        "owning_stage": full["owning_stage"],
        "return_stage": full["return_stage"],
        "resume_ref": resume_ref,
        "reason_code": full["reason_code"],
        "reason": full["reason"],
        "classification_rationale": full.get("classification_rationale", ""),
        "plan_refs": full.get("plan_refs") or [],
        "binding_refs": full.get("binding_refs") or [],
        "applicable_flow_ids": full.get("applicable_flow_closure") or [],
        "readiness_path": full.get("readiness_path"),
        "required_local_self_checks": full.get("required_local_self_checks") or [],
        "required_applicable_regressions": full.get("required_applicable_regressions") or [],
        "governed_handoff": handoff,
        "delta_governance": full.get("delta_governance"),
        "upstream_reuse": full.get("upstream_reuse"),
        "recurrence_analysis": {
            "recurrence_detected": bool((full.get("recurrence_analysis") or {}).get("recurrence_detected")),
            "recurrence_count": int((full.get("recurrence_analysis") or {}).get("recurrence_count") or 0),
            "recurring_failure_signature": str((full.get("recurrence_analysis") or {}).get("recurring_failure_signature") or ""),
            "return_stage": (full.get("recurrence_analysis") or {}).get("return_stage"),
            "budget_preserved": True,
        },
        "verification_breakdown": full.get("verification_breakdown"),
        "needs_fix_policy": full.get("needs_fix_policy"),
        "metrics": full.get("metrics"),
        "diagnostics": full.get("diagnostics") or [],
        "flow_completed": False,
        "cumulative_milestone_completed": False,
        **_owner.INVARIANT_FLAGS,
    }


def write_report(_owner, root: Path | str, report_rel: str, payload: dict[str, Any]) -> str:
    """Write a report ONLY to a new non-reparse logs/ci/.../*.json path with non-null report_path on disk."""
    root_path = _owner.task_resolver._validate_root(Path(root))
    _target, rel = _owner.ch5_b._validate_log_path(root_path, report_rel, require_logs=True)
    output_payload = _owner.deepcopy(payload)
    output_payload["report_path"] = rel
    return _owner.ch6_gate.write_report(root_path, rel, output_payload)
