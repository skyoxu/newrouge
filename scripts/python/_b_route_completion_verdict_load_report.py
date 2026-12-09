"""Completion verdict load report."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _load_strict_json(_owner, root: Path, raw_path: Any, *, label: str, allow_logs: bool) -> tuple[dict[str, Any], Path, str]:
    target, rel = _owner._normalize_repo_path(root, raw_path, label=label, allow_logs=allow_logs)
    if not target.is_file():
        raise _owner._err(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            _owner.codec.Stage.PATH,
            rel,
            f"existing JSON file for {label}",
            rel,
            rel,
        )
    _owner._check_no_reparse_chain(target, root, rel)
    try:
        raw_bytes = target.read_bytes()
    except OSError as exc:
        raise _owner._err(
            _owner.codec.ReasonCode.READ_ERROR,
            _owner.codec.Stage.DECODE,
            rel,
            f"readable UTF-8 JSON file for {label}",
            str(exc),
            rel,
        ) from exc
    try:
        doc = _owner.codec.strict_json_loads(raw_bytes)
    except _owner.codec.CodecError as exc:
        d = exc.diagnostic
        raise _owner._err(d.reason_code, d.stage or _owner.codec.Stage.DECODE, rel, d.expected, d.actual, rel) from exc
    if type(doc) is not dict:
        raise _owner._err(
            _owner.codec.ReasonCode.INVALID_TYPE,
            _owner.codec.Stage.CONTENT,
            rel,
            f"JSON object for {label}",
            type(doc).__name__,
            rel,
        )
    return doc, target, rel


def _validate_report_output(_owner, root: Path, report_path: str | None) -> tuple[Path, str] | None:
    if report_path is None:
        return None
    target, rel = _owner._normalize_repo_path(root, report_path, label="report", allow_logs=True)
    if not rel.startswith("logs/") or not rel.lower().endswith(".json"):
        raise _owner._err(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            _owner.codec.Stage.PATH,
            rel,
            "new repository-relative logs/**/*.json report path",
            rel,
            rel,
        )
    if _owner.os.path.lexists(target):
        raise _owner._err(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.PATH,
            rel,
            "non-existing report path (exclusive write)",
            rel,
            rel,
        )
    return target, rel


def _validate_events_output(_owner, root: Path, events_log_path: str | None) -> tuple[Path, str] | None:
    if events_log_path is None:
        return None
    target, rel = _owner._normalize_repo_path(root, events_log_path, label="events_log", allow_logs=True)
    if not rel.startswith("logs/") or not rel.lower().endswith(".jsonl"):
        raise _owner._err(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            _owner.codec.Stage.PATH,
            rel,
            "repository-relative logs/**/*.jsonl events log path",
            rel,
            rel,
        )
    return target, rel


def _write_exclusive_report(_owner, root: Path, target: Path, rel: str, payload: dict[str, Any]) -> None:
    if _owner.os.path.lexists(target):
        raise _owner._err(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.PATH, rel, "non-existing report path", rel, rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    _owner._check_no_reparse_chain(target, root, rel)
    payload["report_path"] = rel
    raw = (_owner.json.dumps(payload, ensure_ascii=True, allow_nan=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    try:
        with open(target, "xb") as fh:
            fh.write(raw)
    except FileExistsError as exc:
        payload["report_path"] = None
        raise _owner._err(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.PATH, rel, "non-existing report path", rel, rel) from exc
    _owner._check_no_reparse_chain(target, root, rel)
