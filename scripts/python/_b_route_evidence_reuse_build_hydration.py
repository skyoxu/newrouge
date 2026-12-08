"""Evidence reuse build hydration."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_evidence_reuse_build_output_verification as _build_output_verification
import _b_route_evidence_reuse_build_receipt_validation as _build_receipt_validation


def load_prior_build_record(
    _owner, root: Path, prior_ref: str, *, kind: str, execution_root: Path,
    toolchain_env: dict[str, Any] | None, configuration: str,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Validate a --reuse-build-from prior run and hydrate read-only build outputs when identity matches."""
    rejections: list[dict[str, Any]] = []

    def _reject_build(code: str, msg: str) -> None:
        rejections.append({"entity_id": f"build:{kind}", "candidate": str(prior_ref), "reason_code": code, "reason": msg})

    sealed = _build_receipt_validation._load_sealed_build_receipt(_owner, root, prior_ref, _reject_build)
    if sealed is None:
        return None, rejections
    prior_run_dir, prior_receipt = sealed
    prior_art = _build_receipt_validation._validate_prior_build_identity(_owner,
        prior_run_dir, prior_receipt, kind, execution_root, toolchain_env, configuration, _reject_build,
    )
    if prior_art is None:
        return None, rejections
    verified_copies = _build_output_verification._read_verified_build_outputs(_owner, prior_run_dir, prior_art, kind, _reject_build)
    if verified_copies is None:
        return None, rejections

    # Hydrate verified read-only build/prewarm outputs into execution_root (outside tracked source files).
    for rel_posix, raw in verified_copies:
        dest = _owner.safe_path(execution_root, rel_posix)
        dest.parent.mkdir(parents=True, exist_ok=True)
        _owner._check_ancestors_no_reparse(dest, stop_at=execution_root)
        dest.write_bytes(raw)

    return prior_art, rejections
