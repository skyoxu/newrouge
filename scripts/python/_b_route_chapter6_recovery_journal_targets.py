"""Chapter6 recovery journal targets."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _compare_observed_journal_target(
    _owner, target_file, before_hex, after_hex, before_exists, has_before_field, rel, entity_id,
    resume_ref,
):
    try:
        _owner.inventory.no_reparse(target_file)
        if not target_file.is_file():
            return _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.PATH,
                entity_id=entity_id,
                expected={"path": rel, "regular_file": True},
                actual={"path": rel, "regular_file": False, "post_edit_detected": True},
                resume_ref=resume_ref,
            )
        live_digest = _owner.codec.raw_digest(target_file.read_bytes())
    except (_owner.codec.CodecError, OSError, ValueError) as exc:
        return _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.PATH,
            entity_id=entity_id,
            expected={"path": rel, "readable_regular_file": True},
            actual={"path": rel, "error": f"{type(exc).__name__}: {exc}", "post_edit_detected": True},
            resume_ref=resume_ref,
        )
    live_hex = _owner._normalize_digest_hex(live_digest)
    allowed = {h for h in (before_hex, after_hex) if h is not None}
    if allowed and live_hex is not None and live_hex not in allowed:
        return _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected={"path": rel, "allowed_sha256": sorted(allowed)},
            actual={"path": rel, "live_sha256": live_hex, "post_edit_detected": True},
            resume_ref=resume_ref,
        )
    if not allowed and (before_exists is False or has_before_field) and live_hex is not None:
        return _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected={"path": rel, "before_exists": False, "after_sha256": None},
            actual={"path": rel, "live_sha256": live_hex, "post_edit_detected": True},
            resume_ref=resume_ref,
        )
    return None


def _inspect_journal_target(_owner, root_path, target, entity_id, resume_ref):
    if not isinstance(target, dict):
        return None
    rel = str(target.get("path") or target.get("target_path") or "").strip().replace("\\", "/")
    if not rel:
        return None
    try:
        target_file = _owner.inventory.safe_input(root_path, rel, allow_logs=True)
    except (_owner.codec.CodecError, ValueError, OSError) as exc:
        return _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.PATH,
            entity_id=entity_id,
            expected={"path": rel, "safe_contained_path": True},
            actual={"path": rel, "error": f"{type(exc).__name__}: {exc}", "post_edit_detected": True},
            resume_ref=resume_ref,
        )
    before_hex = _owner._normalize_digest_hex(
        target.get("before_sha256")
        or target.get("before_digest")
        or target.get("before_raw_digest")
        or target.get("pre_image_sha256")
        or target.get("preimage_digest")
    )
    after_hex = _owner._normalize_digest_hex(
        target.get("after_sha256")
        or target.get("after_digest")
        or target.get("after_raw_digest")
        or target.get("post_image_sha256")
        or target.get("postimage_digest")
    )
    before_exists = target.get("before_exists")
    has_before_field = any(
        k in target
        for k in ("before_sha256", "before_digest", "before_raw_digest", "pre_image_sha256", "preimage_digest")
    )
    if not _owner.os.path.lexists(target_file):
        if before_hex is not None or before_exists is True:
            return _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected={"path": rel, "before_sha256": before_hex, "after_sha256": after_hex},
                actual={"path": rel, "exists": False, "post_edit_detected": True},
                resume_ref=resume_ref,
            )
        return None
    return _compare_observed_journal_target(_owner,
        target_file, before_hex, after_hex, before_exists, has_before_field, rel, entity_id, resume_ref,
    )


def _check_journal_target_post_edits(
    _owner, root_path: Path, targets: list[dict[str, Any]], *, resume_ref: str, entity_id: str,
) -> dict[str, Any] | None:
    """Detect user post-edits on journal targets without touching disk."""
    for target in targets:
        finding = _inspect_journal_target(_owner, root_path, target, entity_id, resume_ref)
        if finding is not None:
            return finding
    return None
