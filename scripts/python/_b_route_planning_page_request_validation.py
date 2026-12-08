"""Planning page request validation."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _validate_id(_owner, name: str, value: Any, pattern: re.Pattern[str]) -> str | None:
    if value is None:
        return None
    if type(value) is not str or not pattern.fullmatch(value):
        raise _owner._error(_owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.codec.Stage.TARGET, name,
                     f"{name} matching {pattern.pattern}", value if type(value) is str else type(value).__name__)
    return value


def _forbidden_keys(_owner) -> tuple[str, ...]:
    from _b_route_entrypoint_parity import FORBIDDEN_BYPASS_KEYS, SPOOFED_CLIENT_CACHE_KEYS
    return _owner.PAGE_FORBIDDEN_FIELDS + tuple(SPOOFED_CLIENT_CACHE_KEYS) + tuple(FORBIDDEN_BYPASS_KEYS)


def _validated_path(_owner, root: Path, name: str, value: Any) -> str:
    if type(value) is not str or not value.strip() or value != value.strip():
        raise _owner._error(_owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.codec.Stage.PATH, name,
                     "nonempty unpadded repository-relative POSIX path",
                     value if type(value) is str else type(value).__name__)
    try:
        path = _owner.inventory.safe_input(root, value, allow_logs=True)
        _owner.inventory.no_reparse(path)
    except ValueError as exc:
        raise _owner._error(_owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, name,
                     "canonical repository path without traversal, symlink or reparse point",
                     str(exc)[:200]) from exc
    try:
        path.resolve().relative_to(root)
    except ValueError as exc:
        raise _owner._error(_owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, name, "path contained in repository root",
                     value) from exc
    return value.removeprefix("./")


def validate_request(_owner, root: Path, request: Any) -> dict[str, Any]:
    """Strict page request validation; raises CodecError with a six-field Diagnostic."""
    if not isinstance(request, dict):
        raise _owner._error(_owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.CONTENT, None, "JSON object request",
                     type(request).__name__)
    _owner.codec.validate_json_value(request)
    forbidden = sorted(key for key in _owner._forbidden_keys() if key in request)
    if forbidden:
        raise _owner._error(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, forbidden[0],
                     "no gate bypass, budget reset, origin switch, summary or forged recovery fields", forbidden)
    unknown = sorted(set(request) - _owner.ALLOWED_FIELDS)
    if unknown:
        raise _owner._error(_owner.codec.ReasonCode.UNKNOWN_FIELD, _owner.codec.Stage.CONTENT, unknown[0], sorted(_owner.ALLOWED_FIELDS), unknown)
    if "schema_version" in request and request["schema_version"] != _owner.SCHEMA_VERSION:
        raise _owner._error(_owner.codec.ReasonCode.UNKNOWN_SCHEMA, _owner.codec.Stage.SCHEMA, "schema_version", _owner.SCHEMA_VERSION,
                     request["schema_version"])
    clean: dict[str, Any] = {}
    for key, value in request.items():
        if key == "recommendation_only":
            if type(value) is not bool:
                raise _owner._error(_owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.CONTENT, key, "boolean",
                             type(value).__name__)
            clean[key] = value
        elif key == "task_id":
            clean[key] = _owner._strict_task_id(value)
        elif key in _owner.POSITIVE_INT_FIELDS:
            if type(value) is not int:
                raise _owner._error(_owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.CONTENT, key, "positive integer",
                             type(value).__name__)
            if value <= 0:
                raise _owner._error(_owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.codec.Stage.CONTENT, key, "positive integer (> 0)",
                             value)
            clean[key] = value
        elif key in _owner.PATH_FIELDS:
            clean[key] = _owner._validated_path(root, key, value)
        elif key in _owner.ID_FIELDS:
            if type(value) is not str or not value.strip():
                raise _owner._error(_owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.codec.Stage.CONTENT, key, "nonempty string",
                             value if type(value) is str else type(value).__name__)
            clean[key] = _owner._validate_id(key, value, _owner._RUN_ID_RE if key in ("run_id", "attempt_id") else _owner._ID_RE)
        else:
            if type(value) is not str or not value.strip() or value != value.strip():
                raise _owner._error(_owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.codec.Stage.CONTENT, key, "nonempty unpadded string",
                             value if type(value) is str else type(value).__name__)
            clean[key] = value
    action = clean.get("action")
    if action not in _owner.ACTIONS:
        raise _owner._error(_owner.codec.ReasonCode.INVALID_ENUM, _owner.codec.Stage.CONTENT, "action", list(_owner.ACTIONS), action)
    if action != "3a_sources":
        for key in _owner.POSITIVE_INT_FIELDS:
            if key in clean:
                raise _owner._error(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, key,
                             f"{key} is permitted only on action 3a_sources (never as a 3B budget override)",
                             {"action": action, key: clean[key]})
    if clean.get("citation_guidance") is not None and clean["citation_guidance"] not in _owner.CITATION_GUIDANCE_CHOICES:
        raise _owner._error(_owner.codec.ReasonCode.INVALID_ENUM, _owner.codec.Stage.CONTENT, "citation_guidance",
                     list(_owner.CITATION_GUIDANCE_CHOICES), clean["citation_guidance"])
    mode = clean.setdefault("mode", "workspace_preview")
    if mode not in _owner.VALID_MODES:
        raise _owner._error(_owner.codec.ReasonCode.INVALID_ENUM, _owner.codec.Stage.CONTENT, "mode", list(_owner.VALID_MODES), mode)
    return clean


def _read_only(_owner, clean: dict[str, Any]) -> bool:
    action = clean["action"]
    stage = clean.get("stage")
    if action == "inspect":
        return True
    if action == "3b_adoption":
        return stage in _owner.ADOPTION_READ_ONLY_STAGES
    if action == "3c_task_compile":
        return stage in _owner.COMPILE_READ_ONLY_STAGES
    if action == "chapter6":
        default = clean.get("sub_action") != "execute"
        return clean.get("recommendation_only", default) is True
    return False
