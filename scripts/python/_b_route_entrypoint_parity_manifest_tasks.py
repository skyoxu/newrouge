"""Entrypoint parity manifest tasks."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_entrypoint_parity_manifest_binding as _manifest_binding


def _read_manifest_origin_records(_owner, root_path, manifest_rel):
    origins_rel = _owner.task_resolver.ORIGINS_PATH
    try:
        origins_path = _owner.inventory.safe_input(root_path, origins_rel, allow_logs=False)
    except (_owner.codec.CodecError, ValueError, OSError) as exc:
        return None, None, _owner._diag(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            stage=_owner.codec.Stage.PATH,
            entity_id=manifest_rel,
            expected=origins_rel,
            actual={"error": str(exc), "return_stage": "3C"},
            resume_ref=origins_rel,
        )
    if not origins_path.is_file():
        return None, None, _owner._diag(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            stage=_owner.codec.Stage.PATH,
            entity_id=manifest_rel,
            expected=origins_rel,
            actual={"exists": False, "return_stage": "3C"},
            resume_ref=origins_rel,
        )
    try:
        origins_doc = _owner.codec.strict_json_loads(origins_path.read_bytes())
    except _owner.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        d["resume_ref"] = origins_rel
        return None, None, d
    if not isinstance(origins_doc, dict) or not isinstance(origins_doc.get("tasks"), list):
        return None, None, _owner._diag(
            _owner.codec.ReasonCode.INVALID_JSON,
            stage=_owner.codec.Stage.DECODE,
            entity_id=manifest_rel,
            expected="valid task-origins.v1.json object with tasks array",
            actual={"path": origins_rel, "return_stage": "3C"},
            resume_ref=origins_rel,
        )
    return origins_rel, origins_doc, None


def _json_contains_exact_path(_owner, node: Any, target_norm: str) -> bool:
    if isinstance(node, str):
        return _owner._norm_rel(node) == target_norm
    if isinstance(node, dict):
        return any(_owner._json_contains_exact_path(v, target_norm) for v in node.values())
    if isinstance(node, list):
        return any(_owner._json_contains_exact_path(item, target_norm) for item in node)
    return False


def _collect_b_route_tasks_for_manifest(_owner, root_path: Path, manifest_rel: str) -> tuple[list[int], dict[str, Any] | None]:
    """Find master task IDs bound to a manifest (failing closed on tampered origins/bindings or empty matches)."""
    origins_rel, origins_doc, origin_diag = _read_manifest_origin_records(_owner, root_path, manifest_rel)
    if origin_diag is not None:
        return [], origin_diag
    norm_manifest = _owner._norm_rel(manifest_rel)
    matched, binding_diag = _manifest_binding._resolve_manifest_task_matches(_owner,
        root_path, origins_doc, manifest_rel, norm_manifest, origins_rel,
    )
    if binding_diag is not None:
        return [], binding_diag

    if not matched:
        return [], _owner._diag(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=norm_manifest,
            expected="at least one B-origin Task Stage-5 binding referencing the selected MVG manifest",
            actual={"manifest_path": norm_manifest, "matched_tasks": [], "return_stage": "5"},
            resume_ref=origins_rel,
        )
    return sorted(set(matched)), None
