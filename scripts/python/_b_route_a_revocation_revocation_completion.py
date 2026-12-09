"""Revocation completion."""

from __future__ import annotations

from _b_route_a_revocation_revocation_completion_evidence import _read_story510_code_and_historical_contract
from _b_route_a_revocation_revocation_completion_policy import _read_story510_policy_scope_completion
from pathlib import Path
from typing import Any


def _summarize_story_5_10_actual_completion(
    _owner, diagnostics, req1_ok, policy_detail, code_cleanup, req2_ok, req3_ok, hist_detail,
):
    incomplete: list[str] = []
    if not req1_ok:
        incomplete.append("policy_revocation_committed")
    if not req2_ok:
        incomplete.append("legacy_write_code_cleanup_verified")
    if not req3_ok:
        incomplete.append("historical_read_access_verified")

    completed = bool(req1_ok and req2_ok and req3_ok)
    return {
        "schema_version": _owner.COMPLETION_SCHEMA,
        "ok": True,
        "story_5_10_completed": completed,
        "a_write_compatibility_retired": completed,
        "epic_5_can_close": completed,
        "story_5_10_status": "done" if completed else "blocked",
        "gate_5_9_pass_substitutes_for_5_10": False,
        "requirements": {
            "policy_revocation_committed": {
                "satisfied": req1_ok,
                "detail": policy_detail,
            },
            "legacy_write_code_cleanup_verified": {
                "satisfied": req2_ok,
                "detail": code_cleanup,
            },
            "historical_read_access_verified": {
                "satisfied": req3_ok,
                "detail": hist_detail,
            },
        },
        "incomplete_requirements": incomplete,
        "diagnostics": diagnostics,
    }


def _audit_legacy_write_code_cleanup(_owner, root: Path) -> dict[str, Any]:
    """Read-only check whether normal reviewed code cleanup removed active legacy-A write shims."""
    remaining_shims: list[dict[str, str]] = []
    invalid_targets: list[dict[str, str]] = []
    checked_targets = 0
    for item in _owner.LEGACY_A_WRITE_COMPAT_AUDIT_TARGETS:
        rel = item["path"]
        try:
            raw = _owner._read_bytes(root, rel, optional=False)
            assert raw is not None
        except (_owner.codec.CodecError, OSError, AssertionError):
            invalid_targets.append({"id": item["id"], "path": rel, "error": "missing_or_unreadable"})
            continue
        try:
            text = raw.decode("utf-8")
            _owner.ast.parse(text, filename=rel)
        except (UnicodeDecodeError, SyntaxError) as exc:
            invalid_targets.append({
                "id": item["id"],
                "path": rel,
                "error": f"invalid_python_syntax:{type(exc).__name__}",
            })
            continue
        checked_targets += 1
        if item["token"] in text:
            remaining_shims.append({
                "id": item["id"],
                "path": rel,
                "token": item["token"],
                "description": item["description"],
            })
    return {
        "verified": (
            len(remaining_shims) == 0
            and len(invalid_targets) == 0
            and checked_targets == len(_owner.LEGACY_A_WRITE_COMPAT_AUDIT_TARGETS)
        ),
        "checked_target_count": checked_targets,
        "remaining_legacy_write_shims": remaining_shims,
        "invalid_or_missing_targets": invalid_targets,
    }


def evaluate_story_5_10_completion(_owner, root: Path | str, *, sample_legacy_a_task_id: int | None) -> dict[str, Any]:
    """AC-6 3-requirement completion truth gate for Story 5.10.

    Requires ALL THREE live requirements to be genuinely true:
      1. policy_revocation_committed (`a_write_allowed == False` published in catalog.v1.json)
      2. legacy_write_code_cleanup_verified (zero remaining legacy-A write compatibility shims)
      3. historical_read_access_verified (read-only historical records/evidence intact)
    Story 5.9 gate pass NEVER substitutes for Story 5.10 completion.
    """
    root_path = _owner.observability._validate_root(root)
    diagnostics: list[dict[str, _owner.Any]] = []

    # Requirement 1: Governed policy revocation committed & published in catalog.v1.json.
    req1_ok, policy_detail = _read_story510_policy_scope_completion(_owner, root_path, diagnostics)

    # Requirement 2: Reviewed legacy-A write compatibility code cleanup verified.
    code_cleanup, req2_ok, req3_ok, hist_detail = _read_story510_code_and_historical_contract(
        _owner, root_path, diagnostics, sample_legacy_a_task_id,
    )

    return _summarize_story_5_10_actual_completion(
        _owner, diagnostics, req1_ok, policy_detail, code_cleanup, req2_ok, req3_ok, hist_detail,
    )
