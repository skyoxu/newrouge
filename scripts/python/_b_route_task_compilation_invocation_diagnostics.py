"""Task compilation invocation diagnostics."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _fail(
    _owner, code: codec.ReasonCode, expected: Any, actual: Any, *, operation_id: str | None,
    resume_ref: str | None, stage: codec.Stage,
) -> None:
    raise _owner.codec.CodecError(
        _owner.codec.Diagnostic(code, stage, operation_id, expected, actual, resume_ref)
    )


def _require(
    _owner, condition: Any, expected: Any, actual: Any, code: codec.ReasonCode, *,
    operation_id: str | None, resume_ref: str | None, stage: codec.Stage,
) -> None:
    if not condition:
        _owner._fail(code, expected, actual, operation_id=operation_id, resume_ref=resume_ref, stage=stage)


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


def _events_path(_owner, root: Path, operation_id: str) -> Path:
    _owner._validate_file_id(operation_id, "operation_id")
    rel = f"{_owner.EVENTS_BASE}/{operation_id}/events.jsonl"
    return _owner.journal._operation_path(root, rel)


def append_event(_owner, root: Path, operation_id: str, stage: str, status: str, detail: dict[str, Any] | None) -> str:
    """Append one deterministic JSONL audit event under logs/ci/b-route-task-compilation/<op>/events.jsonl."""
    path = _owner._events_path(root, operation_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "schema_version": "newrouge.b-route-task-compilation-event.v1",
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


def _dedupe_owned_refs(_owner, refs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    for ref in refs:
        key = _owner.codec.canonical_digest(ref)
        if key not in seen:
            seen[key] = _owner.deepcopy(ref)
    return [seen[k] for k in sorted(seen)]


def _read_bytes(_owner, root: Path, relative: str, *, optional: bool) -> bytes | None:
    path = _owner.journal._operation_path(root, relative)
    if optional and not path.exists():
        return None
    return _owner.codec.read_reference_bytes(root, relative)
