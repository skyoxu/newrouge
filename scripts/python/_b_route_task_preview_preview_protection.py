"""Task preview preview protection."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_task_preview_preview_protection_input as _preview_protection_input


def _observe_preview_snapshot_artifacts(_owner, obs, snapshot_path, ref_path, is_protection_input, doc):
    snapshot_doc = obs.json(snapshot_path)
    parent = snapshot_path.rsplit("/", 1)[0] + "/" if "/" in snapshot_path else ""
    obs.read(parent + "inventory.json")
    for row in snapshot_doc.get("raw_files", []):
        if isinstance(row, dict) and row.get("exists") is True and isinstance(row.get("artifact"), str):
            archived = obs.read(parent + row["artifact"])
            if _owner.codec.raw_digest(archived) != row.get("raw_digest"):
                _owner._fail(
                    _owner.codec.ReasonCode.DIGEST_MISMATCH,
                    owning_stage="3C",
                    entity_id=row.get("path"),
                    expected=row.get("raw_digest"),
                    actual=_owner.codec.raw_digest(archived),
                    resume_ref=snapshot_path,
                    path=parent + row["artifact"],
                )
    if is_protection_input:
        inv_digest = doc["inventory_ref"]["files"][0].get("raw_digest")
        if snapshot_doc.get("inventory", {}).get("raw_digest") != inv_digest:
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                owning_stage="3C",
                entity_id=ref_path,
                expected=inv_digest,
                actual=snapshot_doc.get("inventory", {}).get("raw_digest"),
                resume_ref=ref_path,
                path=ref_path,
            )
    return snapshot_doc


def _verify_optional_protection(
    _owner, root: Path, obs: preflight.Observations, protection_ref: str | None,
) -> dict[str, Any] | None:
    if not protection_ref:
        return None
    ref_path = _owner.preflight.path(protection_ref)
    doc = obs.json(ref_path)
    is_protection_input = isinstance(doc, dict) and doc.get("document_version") == _owner.preflight.PROTECTION_VERSION
    if is_protection_input:
        _preview_protection_input._validate_preview_protection_definition(_owner, doc, ref_path)
        snapshot_path = _preview_protection_input._verify_preview_protection_owned_refs(_owner, doc, obs, ref_path)
    elif isinstance(doc, dict) and doc.get("schema_version") == _owner.protection.SCHEMA:
        snapshot_path = ref_path
    else:
        _owner._fail(
            _owner.codec.ReasonCode.UNKNOWN_SCHEMA,
            owning_stage="3C",
            stage=_owner.codec.Stage.SCHEMA,
            entity_id=ref_path,
            expected=[_owner.preflight.PROTECTION_VERSION, _owner.protection.SCHEMA],
            actual=(
                doc.get("document_version") or doc.get("schema_version")
                if isinstance(doc, dict)
                else type(doc).__name__
            ),
            resume_ref=ref_path,
            path=ref_path,
        )

    verified = _owner.protection.verify_protection(root, snapshot_path)
    if not verified.get("ok"):
        _owner._fail(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            owning_stage="3C",
            entity_id=snapshot_path,
            expected="valid verified Story 1.5 protection archive",
            actual=verified.get("diagnostics"),
            resume_ref=snapshot_path,
            path=snapshot_path,
        )

    # Record every protection snapshot archive file in obs for end-of-run re-read drift checks.
    snapshot_doc = _observe_preview_snapshot_artifacts(_owner,
        obs, snapshot_path, ref_path, is_protection_input, doc,
    )

    if verified.get("capture_complete") is not True:
        _owner._fail(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            owning_stage="3C",
            entity_id=snapshot_path,
            expected="verified protection snapshot with capture_complete=true",
            actual={
                "capture_complete": verified.get("capture_complete"),
                "unresolved_inventory_diagnostics": verified.get("unresolved_inventory_diagnostics"),
            },
            resume_ref=snapshot_path,
            path=snapshot_path,
        )

    return {
        "path": ref_path,
        "snapshot_path": snapshot_path,
        "snapshot_digest": verified.get("snapshot_digest"),
        "capture_complete": True,
        "ok": True,
    }
