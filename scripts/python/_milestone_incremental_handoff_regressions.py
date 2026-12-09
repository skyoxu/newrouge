"""Verify task readiness and milestone regression evidence."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def validate_milestone_regressions(
    m,
    root: Path,
    handoff: dict[str, Any],
    summary_path: Path | None,
    *,
    verification_scope_path: Path | str | None,
    receipt_paths: list[Path | str] | Path | str | None,
    manifest_path: Path | str | None,
    manual_signoff_path: Path | str | None,
    chapter7_slice_report: Path | str | None,
) -> tuple[bool, str]:
    if verification_scope_path is not None or receipt_paths is not None:
        eff_scope = verification_scope_path
        if eff_scope is None and isinstance(handoff.get("b_route_verification_scope"), dict):
            eff_scope = handoff["b_route_verification_scope"].get("scope_path")
        if eff_scope is None or receipt_paths is None:
            return False, "milestone_b_route_scope_or_receipt_missing"
        verdict = m.validate_b_route_milestone_completion(
            root,
            handoff=handoff,
            verification_scope_path=eff_scope,
            receipt_paths=receipt_paths,
            manifest_path=manifest_path,
            manual_signoff_path=manual_signoff_path,
            chapter7_slice_report=chapter7_slice_report,
        )
        if verdict.get("ok") and verdict.get("milestone_completed"):
            return True, "ok"
        return False, str(verdict.get("reason") or verdict.get("reason_code") or "milestone_b_route_blocked")

    required = set(map(str, handoff.get("required_regressions") or []))
    if not required:
        return True, "ok"
    if summary_path is None or not summary_path.is_file():
        return False, "milestone_regression_evidence_missing"
    try:
        summary_path.resolve().relative_to((root / "logs/ci/mvg-acceptance").resolve())
        if summary_path.name != "summary.json":
            raise ValueError("not a MVG run summary")
        evidence = m._load(summary_path)
        manifest_ref = str(evidence.get("manifest") or "")
        manifest_path_obj = (root / manifest_ref).resolve()
        manifest_path_obj.relative_to(root.resolve())
        manifest = m._load(manifest_path_obj)
    except (OSError, ValueError, KeyError, AttributeError, m.codec.CodecError):
        return False, "milestone_regression_evidence_invalid"
    if (
        not manifest_ref.startswith("docs/testing/mvg/")
        or evidence.get("schema_version") != "newrouge.mvg-acceptance.v1"
        or evidence.get("mode") != "run"
        or evidence.get("status") != "passed"
        or evidence.get("runtime_verified") is not True
        or evidence.get("workspace_dirty")
        or evidence.get("manifest_sha256") != m.normalized_file_sha(manifest_path_obj)
    ):
        return False, "milestone_regression_evidence_stale_or_unverified"
    try:
        revision = m.subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True, timeout=15).stdout.strip()
        dirty = m.subprocess.run(["git", "-C", str(root), "status", "--porcelain", "--untracked-files=normal"], capture_output=True, text=True, check=True, timeout=15).stdout.strip()
    except (OSError, m.subprocess.SubprocessError):
        return False, "milestone_regression_revision_unavailable"
    if evidence.get("source_revision") != revision:
        return False, "milestone_regression_revision_drift"
    if dirty:
        return False, "milestone_regression_workspace_dirty"
    tests = {str(item.get("id")) for item in manifest.get("tests", []) if isinstance(item, dict)}
    passed = {str(item.get("id")) for item in evidence.get("steps", []) if isinstance(item, dict) and item.get("status") == "passed"}
    if not required <= tests & passed:
        return False, "milestone_required_regressions_not_passed"
    return True, "ok"
