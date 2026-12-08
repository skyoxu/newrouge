"""Completion verdict verdict path inputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _normalize_completion_evidence_paths(
    _owner, receipt_paths, manifest_path, verification_scope_path, chapter7_slice_report,
    manual_signoff_path, milestone_handoff_path,
):
    norm_receipts: list[str] = []
    if receipt_paths is not None:
        raw_list = [receipt_paths] if isinstance(receipt_paths, (str, Path)) else list(receipt_paths)
        for item in raw_list:
            norm_receipts.append(str(item))

    norm_manifest_arg = str(manifest_path) if manifest_path is not None else None
    norm_scope_arg = str(verification_scope_path) if verification_scope_path is not None else None
    norm_ch7_arg = str(chapter7_slice_report) if chapter7_slice_report is not None else None
    norm_manual_arg = str(manual_signoff_path) if manual_signoff_path is not None else None
    norm_handoff_arg = str(milestone_handoff_path) if milestone_handoff_path is not None else None
    return norm_receipts, norm_manifest_arg, norm_scope_arg, norm_ch7_arg, norm_manual_arg, norm_handoff_arg


def _observe_optional_completion_handoff(
    _owner, root_path, norm_handoff_arg, norm_scope_arg, norm_manifest_arg, task_id,
    inline_handoff,
):
    handoff_doc: dict[str, Any] | None = None
    if norm_handoff_arg is not None:
        handoff_doc, h_path, h_rel = _owner._load_strict_json(root_path, norm_handoff_arg, label="milestone_handoff", allow_logs=True)
        if handoff_doc.get("schema_version") != _owner.handoff_mod.HANDOFF_SCHEMA:
            raise _owner._err(
                _owner.codec.ReasonCode.UNKNOWN_SCHEMA,
                _owner.codec.Stage.SCHEMA,
                h_rel,
                _owner.handoff_mod.HANDOFF_SCHEMA,
                handoff_doc.get("schema_version"),
                h_rel,
            )
        h_tid = str(handoff_doc.get("task_id") or "").strip()
        if not h_tid:
            raise _owner._err(
                _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
                _owner.codec.Stage.CONTENT,
                h_rel,
                "nonempty task_id in milestone handoff",
                handoff_doc.get("task_id"),
                h_rel,
            )
        if task_id is not None:
            if type(task_id) is bool:
                raise _owner._err(_owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.PATH, None, "strict positive integer --task-id", task_id, None)
            if str(_owner.ch6_gate.parse_strict_task_id(task_id)) != h_tid:
                raise _owner._err(
                    _owner.codec.ReasonCode.MAPPING_MISMATCH,
                    _owner.codec.Stage.CONTENT,
                    h_rel,
                    str(task_id),
                    h_tid,
                    h_rel,
                )
        h_ok, h_reason, _ = _owner.handoff_mod.validate_task_handoff(root_path, h_path, h_tid)
        if not h_ok:
            h_code = (
                _owner.codec.ReasonCode.INPUT_STALE
                if ("stale" in h_reason or "drift" in h_reason)
                else _owner.codec.ReasonCode.CONFLICT
            )
            raise _owner._err(
                h_code,
                _owner.codec.Stage.CONTENT,
                h_rel,
                "valid fresh milestone task handoff",
                h_reason,
                h_rel,
            )
        if norm_scope_arg is None and isinstance(handoff_doc.get("b_route_verification_scope"), dict):
            scoped_ref = handoff_doc["b_route_verification_scope"].get("scope_path")
            if isinstance(scoped_ref, str) and scoped_ref.strip():
                norm_scope_arg = scoped_ref.strip()
        if norm_manifest_arg is None and isinstance(handoff_doc.get("baseline_manifest_path"), str):
            norm_manifest_arg = handoff_doc["baseline_manifest_path"]
    elif isinstance(inline_handoff, dict):
        handoff_doc = inline_handoff
        if handoff_doc.get("schema_version") == _owner.handoff_mod.HANDOFF_SCHEMA:
            if norm_scope_arg is None and isinstance(handoff_doc.get("b_route_verification_scope"), dict):
                scoped_ref = handoff_doc["b_route_verification_scope"].get("scope_path")
                if isinstance(scoped_ref, str) and scoped_ref.strip():
                    norm_scope_arg = scoped_ref.strip()
            if norm_manifest_arg is None and isinstance(handoff_doc.get("baseline_manifest_path"), str):
                norm_manifest_arg = handoff_doc["baseline_manifest_path"]
    return handoff_doc, norm_scope_arg, norm_manifest_arg
