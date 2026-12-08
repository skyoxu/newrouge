"""Revocation public inspection."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _check_sprint_status_bounded(_owner, root: Path) -> dict[str, Any]:
    raw = _owner._read_bytes(root, _owner.SPRINT_STATUS_PATH, optional=True)
    if raw is None:
        return {"present": False, "story_5_10_blocked": True, "epic_5_in_progress": True}
    text = raw.decode("utf-8", errors="replace")
    s510_blocked = False
    epic5_in_progress = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("5-10-在条件成熟后实际撤权并清理a写入兼容:"):
            s510_blocked = stripped.split(":", 1)[1].strip() == "blocked"
        elif stripped.startswith("epic-5:"):
            epic5_in_progress = stripped.split(":", 1)[1].strip() == "in-progress"
    return {
        "present": True,
        "story_5_10_blocked": s510_blocked,
        "epic_5_in_progress": epic5_in_progress,
    }


def inspect_a_revocation(_owner, root: Path | str, *, prior_eligibility: dict[str, Any] | str | Path | None, require_scope_leases: bool) -> dict[str, Any]:
    """Strictly read-only inspection of Story 5.9 gate, live policy, and Story 5.10 completion truth."""
    root_path = _owner.observability._validate_root(root)
    before_snap = _owner._protected_state_snapshot(root_path)
    gate = _owner._evaluate_live_a_exit_eligibility(
        root_path,
        prior_eligibility=prior_eligibility,
        require_scope_leases=require_scope_leases,
    )
    completion = _owner.evaluate_story_5_10_completion(root_path)
    sprint_check = _owner._check_sprint_status_bounded(root_path)
    after_snap = _owner._protected_state_snapshot(root_path)

    elig_status = gate.get("eligibility_status")
    pol_detail = completion["requirements"]["policy_revocation_committed"]["detail"]
    if completion["story_5_10_completed"]:
        rev_status = "retired_complete"
    elif completion["requirements"]["policy_revocation_committed"]["satisfied"]:
        rev_status = "policy_revoked_code_cleanup_pending"
    elif gate.get("lock_contended"):
        rev_status = "locked"
    elif elig_status == "stale":
        rev_status = "stale"
    elif elig_status == "allowed":
        rev_status = "eligible_for_governed_revocation"
    else:
        rev_status = "blocked_prerequisites_unmet"

    invariants = {
        **_owner.STATIC_SAFETY_INVARIANTS,
        "read_only": True,
        "default_b_enabled": bool(gate.get("default_b_enabled")),
        "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
        "protected_files_unchanged": before_snap == after_snap,
    }
    return {
        "schema_version": _owner.REPORT_SCHEMA,
        "mode": "inspect",
        "ok": before_snap == after_snap,
        "revocation_status": rev_status,
        "applied": False,
        "published": False,
        "noop": False,
        "reason_code": gate.get("reason_code"),
        "eligibility_status": elig_status,
        "gate_allowed": bool(gate.get("allowed")),
        "lock_contended": bool(gate.get("lock_contended")),
        "default_b_enabled": bool(gate.get("default_b_enabled")),
        "bounded_live_a_preserved": bool(pol_detail.get("a_write_allowed") is True and pol_detail.get("default_route") == "B"),
        "code_deleted": False,
        "story_5_10_completed": bool(completion["story_5_10_completed"]),
        "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
        "story_5_10_status": completion["story_5_10_status"],
        "gate_authority_digest": gate.get("authority_digest"),
        "unmet_conditions": list(gate.get("unmet_conditions") or []),
        "story_5_10_handoff": _owner.deepcopy(gate.get("story_5_10_handoff")),
        "completion_truth": completion,
        "sprint_status_check": sprint_check,
        "diagnostics": list(gate.get("diagnostics") or []) + list(completion.get("diagnostics") or []),
        "invariants": invariants,
    }


def verify_bounded_block(_owner, root: Path | str, *, require_scope_leases: bool, inspected: dict[str, Any] | None) -> dict[str, Any]:
    """Strictly read-only verifier proving live repo bounded block (zero revocation, zero code deletion, default B intact)."""
    root_path = _owner.observability._validate_root(root)
    if inspected is None:
        inspected = _owner.inspect_a_revocation(root_path, require_scope_leases=require_scope_leases)
    completion = inspected["completion_truth"]
    pol_detail = completion["requirements"]["policy_revocation_committed"]["detail"]
    sprint_check = inspected["sprint_status_check"]

    checks = {
        "gate_5_9_not_allowed": (not inspected["gate_allowed"]) and inspected["eligibility_status"] in ("blocked", "unknown"),
        "default_route_b_intact": pol_detail.get("default_route") == "B" and inspected["default_b_enabled"] is True,
        "live_a_write_not_revoked": pol_detail.get("a_write_allowed") is True,
        "completion_truth_blocked": (
            completion["story_5_10_completed"] is False
            and completion["a_write_compatibility_retired"] is False
            and completion["story_5_10_status"] == "blocked"
        ),
        "sprint_status_5_10_blocked": (not sprint_check["present"]) or (
            sprint_check["story_5_10_blocked"] and sprint_check["epic_5_in_progress"]
        ),
        "protected_files_unchanged": inspected["invariants"]["protected_files_unchanged"],
        "unmet_conditions_listed": len(inspected["unmet_conditions"]) > 0,
    }
    diags = list(inspected["diagnostics"])
    for key, passed in checks.items():
        if not passed:
            diags.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.BUNDLE,
                key,
                True,
                False,
                _owner.POLICY_PATH,
            ))
    all_ok = all(checks.values())
    return {
        **inspected,
        "mode": "verify_bounded_block",
        "ok": all_ok,
        "bounded_block_verified": all_ok,
        "checks": checks,
        "diagnostics": diags,
    }
