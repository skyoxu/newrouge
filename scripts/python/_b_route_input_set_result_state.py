"""Input set result state."""

from __future__ import annotations

from typing import Any


def _base_result(
    _owner,
    task_id: int | None,
    operation: str | None,
    *,
    lock_mode: str,
) -> dict[str, Any]:
    return {
        "schema_version": _owner.SCHEMA,
        "ok": False,
        "stable": False,
        "valid_input_set": False,
        "task_id": task_id,
        "operation": operation,
        "route": "blocked",
        "governance_state": "blocked",
        "lock_mode": lock_mode,
        "uses_global_writer_lock": False,
        "uses_candidate_binding": False,
        "candidate_binding": None,
        "input_set_digest": None,
        "applicable_set_digest": None,
        "scope_ids": [],
        "items": [],
        "dependency_eligibility": None,
        "freshness": {
            "compared": False,
            "fresh": None,
            "status": "not_compared",
            "baseline_digest": None,
            "current_digest": None,
            "return_stage": None,
            "invalidated_items": [],
        },
        "return_stage": None,
        "read_attempts": 0,
        "clean_clone_sealed_logs": [],
        "origin_summary": None,
        **_owner.AUTHORIZATION_FLAGS,
        "authorization": dict(_owner.AUTHORIZATION_FLAGS),
        "report_path": None,
        "diagnostics": [],
    }


def _validate_max_attempts(_owner, max_attempts: Any) -> int:
    if type(max_attempts) is not int or max_attempts < 1 or max_attempts > _owner.MAX_ATTEMPTS_LIMIT:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_ARGUMENT,
            stage=_owner.codec.Stage.CONTENT,
            expected=f"integer max_attempts between 1 and {_owner.MAX_ATTEMPTS_LIMIT}",
            actual=max_attempts,
        )
    return max_attempts


def _validate_lock_mode(_owner, lock_mode: Any) -> str:
    if type(lock_mode) is not str or lock_mode not in _owner.LOCK_MODES:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_ARGUMENT,
            stage=_owner.codec.Stage.CONTENT,
            expected="lock_mode in ('none', 'scope')",
            actual=lock_mode,
        )
    return lock_mode


def _json_raw_bytes(_owner, value: Any) -> bytes:
    _owner.codec.validate_json_value(value)
    import json

    return (json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":"))).encode(
        "utf-8"
    )
