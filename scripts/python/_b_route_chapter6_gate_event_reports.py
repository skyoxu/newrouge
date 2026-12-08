"""Chapter6 gate event reports."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def record_chapter6_gate_event(
    _owner, root: Path | str, *, task_id: int | str | None, consumer: str, event_kind: str,
    gate_result: dict[str, Any] | None, out_dir: Path | str | None, extra: dict[str, Any] | None,
) -> str:
    """Append one deterministic JSONL event under logs/ci/.../chapter6-gate-events.jsonl."""
    root_path = Path(root).resolve()
    kind = event_kind if event_kind in _owner.VALID_EVENT_KINDS else "execution"
    tid_label = str(task_id) if task_id is not None else "unknown"
    if out_dir is not None:
        base_dir = Path(out_dir)
        if not base_dir.is_absolute():
            base_dir = (root_path / base_dir).resolve()
    else:
        base_dir = (root_path / _owner.DEFAULT_EVENTS_DIR / f"task-{tid_label}").resolve()
    base_dir.mkdir(parents=True, exist_ok=True)
    events_file = base_dir / "chapter6-gate-events.jsonl"
    gate = gate_result if isinstance(gate_result, dict) else {}
    metrics = gate.get("metrics") if isinstance(gate.get("metrics"), dict) else {}
    record = {
        "schema_version": _owner.EVENT_SCHEMA,
        "ts_utc": _owner.dt.datetime.now(_owner.dt.timezone.utc).isoformat(),
        "task_id": gate.get("task_id", task_id),
        "consumer": str(consumer or "chapter6"),
        "event_kind": kind,
        "route": gate.get("route"),
        "ok": bool(gate.get("ok")),
        "reason_code": gate.get("reason_code"),
        "return_stage": gate.get("return_stage"),
        "input_set_digest": gate.get("input_set_digest"),
        "active_elapsed_seconds": float(metrics.get("active_elapsed_seconds") or 0.0),
        "model_invocation_count": int(metrics.get("model_invocation_count") or 0),
        "reused": bool(metrics.get("reused") or kind == "reuse"),
        "extra": dict(extra or {}),
        **_owner.INVARIANT_FLAGS,
    }
    line = _owner.json.dumps(record, ensure_ascii=True, allow_nan=False, separators=(",", ":")) + "\n"
    with events_file.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(line)
        stream.flush()
    try:
        return events_file.relative_to(root_path).as_posix()
    except ValueError:
        return str(events_file).replace("\\", "/")


def write_report(_owner, root: Path | str, report_path: str | Path, payload: dict[str, Any]) -> str:
    """Write a read-only gate report strictly under logs/ci/ with reparse protection."""
    root_path = _owner.task_resolver._validate_root(Path(root))
    target, rel = _owner.ch5_b._validate_log_path(root_path, report_path, require_logs=True)
    if not rel.startswith("logs/ci/") or not rel.endswith(".json"):
        _owner._fail(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            stage=_owner.codec.Stage.PATH,
            expected="repository-relative JSON path under logs/ci/",
            actual=rel,
        )
    out = _owner.deepcopy(payload)
    out["report_path"] = rel
    out["runtime_verified"] = False
    out["default_b_enabled"] = False
    _owner._atomic_write_json(target, out)
    return rel
