"""Evidence reuse build eligibility."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def evaluate_build_reuse(
    _owner, execution_root: Path, *, kind: str, toolchain_env: dict[str, Any] | None,
    prior_build_record: dict[str, Any] | None, configuration: str,
) -> dict[str, Any]:
    """Decide whether a prior dotnet_build or godot_prewarm artifact may be reused.

    Build/prewarm reuse NEVER implies test pass and NEVER claims reserved budget as savings.
    """
    current = _owner.compute_build_artifact_identity(
        execution_root,
        kind=kind,
        toolchain_env=toolchain_env,
        configuration=configuration,
    )

    def _reject(reason_code: str, reason: str) -> dict[str, Any]:
        return {
            "reused": False,
            "kind": kind,
            "artifact_id": current["build_artifact_id"],
            "source_digest": current["source_digest"],
            "artifact_present": current["artifact_present"],
            "artifact_digest": current["artifact_digest"],
            "source_run_id": prior_build_record.get("source_run_id") if isinstance(prior_build_record, dict) else None,
            "source_step_id": prior_build_record.get("source_step_id") if isinstance(prior_build_record, dict) else None,
            "original_created_at": (
                prior_build_record.get("original_created_at") if isinstance(prior_build_record, dict) else None
            ),
            "match_reason": None,
            "reason_code": reason_code,
            "reason": reason,
            "build_reuse_implies_test_pass": False,
            "reserved_budget_claimed_as_savings": False,
        }

    if not isinstance(prior_build_record, dict):
        return _reject("no_prior_build_record", f"No prior {kind} record available in current snapshot")
    if prior_build_record.get("kind") != kind:
        return _reject("build_kind_mismatch", f"Prior build kind {prior_build_record.get('kind')} != {kind}")
    if prior_build_record.get("status") not in {"ready", "built", "passed"}:
        return _reject("prior_build_not_ready", f"Prior {kind} status is not ready ({prior_build_record.get('status')})")
    if prior_build_record.get("configuration", "Debug") != str(configuration):
        return _reject("build_configuration_mismatch", "Build configuration differs from prior record")
    if prior_build_record.get("source_digest") != current["source_digest"]:
        return _reject("build_source_digest_mismatch", f"Source files affecting {kind} changed since prior build")
    if prior_build_record.get("build_artifact_id") != current["build_artifact_id"]:
        return _reject("build_toolchain_or_env_mismatch", f"Toolchain or environment for {kind} differs from prior build")
    if not current["artifact_present"]:
        return _reject("build_artifact_missing", f"Verified {kind} output artifact is missing on disk")
    prior_art_digest = prior_build_record.get("artifact_digest")
    if prior_art_digest and current["artifact_digest"] != prior_art_digest:
        return _reject("build_artifact_digest_mismatch", f"On-disk {kind} artifact digest does not match prior record")

    match_reason = (
        "matching_dotnet_source_and_toolchain_identity"
        if kind == "dotnet_build"
        else "matching_godot_source_and_toolchain_identity"
    )
    return {
        "reused": True,
        "kind": kind,
        "artifact_id": current["build_artifact_id"],
        "source_digest": current["source_digest"],
        "artifact_present": True,
        "artifact_digest": current["artifact_digest"],
        "source_run_id": prior_build_record.get("source_run_id"),
        "source_step_id": prior_build_record.get("source_step_id"),
        "original_created_at": prior_build_record.get("original_created_at"),
        "match_reason": match_reason,
        "reason_code": "reused",
        "reason": f"Reused verified {kind} artifact from {prior_build_record.get('source_run_id')}",
        "build_reuse_implies_test_pass": False,
        "reserved_budget_claimed_as_savings": False,
    }
