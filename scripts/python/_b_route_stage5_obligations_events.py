"""Stage5 obligations events."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _events_path(_owner, root: Path, operation_id: str) -> Path:
    _owner._validate_file_id(operation_id, "operation_id")
    rel = f"{_owner.EVENTS_BASE}/{operation_id}/events.jsonl"
    return _owner.journal._operation_path(root, rel)


def append_event(
    _owner, root: Path, operation_id: str, stage: str, status: str, detail: dict[str, Any] | None,
) -> str:
    """Append one deterministic JSONL audit event under logs/ci/b-route-stage5-obligations/<op>/events.jsonl."""
    path = _owner._events_path(root, operation_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "schema_version": "newrouge.b-route-stage5-obligations-event.v1",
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
