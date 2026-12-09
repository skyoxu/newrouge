"""Revocation recovery and report."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def recover_a_revocation(_owner, root: Path | str, *, operation_id: str, inspect_only: bool) -> dict[str, Any]:
    """Inspect or recover an interrupted Story 5.10 revocation operation without overwriting post-edits."""
    root_path = _owner.observability._validate_root(root)
    _owner.codec.validate_business_id(operation_id)
    before_pointers = _owner._pointer_snapshot(root_path)
    envelope = _owner.journal.read_operation(root_path, operation_id=operation_id)
    _owner._require(
        envelope.get("schema_version") == _owner.OPERATION_SCHEMA
        and envelope.get("frozen", {}).get("producer") == _owner.PRODUCER,
        _owner.OPERATION_SCHEMA,
        envelope.get("schema_version"),
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=_owner.journal._operation_ref(operation_id),
    )
    if inspect_only:
        inspected = _owner.commit.inspect_recovery(root_path, operation_id=operation_id)
        completion = _owner.evaluate_story_5_10_completion(root_path)
        return {
            "schema_version": _owner.REPORT_SCHEMA,
            "mode": "recover_inspect",
            "ok": True,
            "operation_id": operation_id,
            "recovery": inspected,
            "stale_before_overwritten": False,
            "automatic_source_code_restoration": False,
            "story_5_10_completed": bool(completion["story_5_10_completed"]),
            "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
            "story_5_10_status": completion["story_5_10_status"],
            "completion_truth": completion,
            "diagnostics": [],
            "invariants": {
                **_owner.STATIC_SAFETY_INVARIANTS,
                "read_only": True,
                "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
                "publish_pointer_mutated": _owner._pointer_snapshot(root_path) != before_pointers,
            },
        }
    if envelope.get("state") == "prepared":
        _owner.reserve(root_path, operation_id=operation_id)
    recovered = _owner.commit.recover(root_path, operation_id=operation_id)
    completion = _owner.evaluate_story_5_10_completion(root_path)
    return {
        "schema_version": _owner.REPORT_SCHEMA,
        "mode": "recover",
        "ok": True,
        "operation_id": operation_id,
        "published": bool(recovered.get("published")),
        "noop": bool(recovered.get("noop")),
        "recovery": recovered,
        "stale_before_overwritten": False,
        "automatic_source_code_restoration": False,
        "story_5_10_completed": bool(completion["story_5_10_completed"]),
        "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
        "story_5_10_status": completion["story_5_10_status"],
        "completion_truth": completion,
        "diagnostics": [],
        "invariants": {
            **_owner.STATIC_SAFETY_INVARIANTS,
            "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
            "publish_pointer_mutated": _owner._pointer_snapshot(root_path) != before_pointers,
        },
    }


def validate_revocation_report_path(_owner, root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate optional --report path under non-reserved logs/**/*.json without overwrite."""
    return _owner.a_exit_gate.validate_gate_report_path(root, report_rel)


def write_revocation_report(_owner, root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Write optional --report strictly under non-reserved logs/**/*.json with exclusive xb + no_reparse."""
    return _owner.a_exit_gate.write_gate_report(root, report_rel, payload)
