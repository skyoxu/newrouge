"""Chapter4 binding common."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _fail(
    _owner,
    code: codec.ReasonCode,
    expected: Any,
    actual: Any,
    *,
    entity_id: str | None,
    resume_ref: str | None,
    stage: codec.Stage,
    return_stage: str | None,
) -> None:
    actual_payload = actual
    if return_stage is not None:
        if type(actual) is dict:
            actual_payload = {**actual, "return_stage": return_stage}
        else:
            actual_payload = {
                "return_stage": return_stage,
                "entity_id": entity_id,
                "detail": actual,
            }
    raise _owner.codec.CodecError(
        _owner.codec.Diagnostic(code, stage, entity_id, expected, actual_payload, resume_ref)
    )


def _require(
    _owner,
    condition: Any,
    expected: Any,
    actual: Any,
    code: codec.ReasonCode,
    *,
    entity_id: str | None,
    resume_ref: str | None,
    stage: codec.Stage,
    return_stage: str | None,
) -> None:
    if not condition:
        _owner._fail(
            code,
            expected,
            actual,
            entity_id=entity_id,
            resume_ref=resume_ref,
            stage=stage,
            return_stage=return_stage,
        )


def extract_mismatch_attribution(_owner, diagnostic: dict[str, Any]) -> dict[str, Any] | None:
    """Extract return_stage (3A|3B|3C|4) and offending entity from a 6-field Diagnostic dict."""
    actual = diagnostic.get("actual")
    if type(actual) is dict and actual.get("return_stage") in ("3A", "3B", "3C", "4"):
        return {
            "return_stage": actual["return_stage"],
            "entity_id": diagnostic.get("entity_id") or actual.get("entity_id"),
            "reason_code": diagnostic.get("reason_code"),
            "resume_ref": diagnostic.get("resume_ref"),
        }
    return None


def _validate_file_id(_owner, value: Any, label: str) -> str:
    _owner._require(
        type(value) is str
        and _owner._FILE_ID_RE.fullmatch(value) is not None
        and value.split(".", 1)[0].upper() not in _owner._WIN_RESERVED,
        f"portable FileId for {label}",
        value,
        _owner.codec.ReasonCode.INVALID_ARGUMENT,
        stage=_owner.codec.Stage.PATH,
    )
    _owner.codec.validate_business_id(value)
    return value


def _compact_json(_owner, value: Any) -> str:
    _owner.codec.validate_json_value(value)
    return _owner.json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _encode_b64(_owner, raw: bytes | None) -> str | None:
    return None if raw is None else _owner.base64.b64encode(raw).decode("ascii")


def _decode_b64(_owner, value: Any) -> bytes | None:
    if value is None:
        return None
    try:
        return _owner.base64.b64decode(value, validate=True)
    except (ValueError, TypeError):
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_JSON,
            "valid base64 raw bytes",
            "invalid base64",
            stage=_owner.codec.Stage.DECODE,
            return_stage="4",
        )


def _read_bytes(_owner, root: Path, relative: str, *, optional: bool) -> bytes | None:
    path = _owner.journal._operation_path(root, relative)
    if optional and not path.exists():
        return None
    return _owner.codec.read_reference_bytes(root, relative)


def _events_path(_owner, root: Path, operation_id: str) -> Path:
    _owner._validate_file_id(operation_id, "operation_id")
    rel = f"{_owner.EVENTS_BASE}/{operation_id}/events.jsonl"
    return _owner.journal._operation_path(root, rel)


def append_event(
    _owner,
    root: Path,
    operation_id: str,
    stage: str,
    status: str,
    detail: dict[str, Any] | None,
) -> str:
    """Append one deterministic JSONL audit event under logs/ci/b-route-chapter4-binding/<op>/events.jsonl."""
    path = _owner._events_path(root, operation_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "schema_version": "newrouge.b-route-chapter4-binding-event.v1",
        "ts_utc": _owner.dt.datetime.now(_owner.dt.timezone.utc).isoformat(),
        "producer": _owner.PRODUCER,
        "operation_id": operation_id,
        "stage": stage,
        "status": status,
        "detail": detail or {},
        **_owner.FLAGS,
    }
    line = _owner.json.dumps(record, ensure_ascii=True, allow_nan=False, separators=(",", ":")) + "\n"
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(line)
        stream.flush()
    return path.relative_to(Path(root).resolve()).as_posix()
