"""Governed impact closure output handling."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _blocked(_owner, diag: dict[str, Any], operation: Any, started: float) -> dict[str, Any]:
    return {
        "schema_version": _owner.SCHEMA,
        "ok": False,
        "status": "blocked",
        "operation": operation if type(operation) is str else None,
        "reason_code": diag["reason_code"],
        "reused": False,
        "conservative_expanded": False,
        **{name: [] for _, name in _owner.REPORTED_LISTS},
        "shared_rules": [],
        "unknown_items": [],
        "expansion_reasons": [],
        "invalidated_partitions": [],
        "recomputed_partitions": [],
        "reused_partitions": [],
        "impact_proof_id": None,
        "diagnostics": [diag],
        "report_path": None,
        "metrics": {"active_elapsed_seconds": _owner._elapsed(started)},
        **_owner.INVARIANT_FLAGS,
    }


def _io_diag(_owner, exc: Exception) -> dict[str, Any]:
    code = _owner.codec.ReasonCode.UNSAFE_PATH if isinstance(exc, ValueError) else _owner.codec.ReasonCode.READ_ERROR
    return _owner.codec.Diagnostic(code, _owner.codec.Stage.PATH, None, "safe readable repository inputs",
                            type(exc).__name__, None).to_dict()


def _write_report(_owner, target: Path, rel: str, payload: dict[str, Any]) -> None:
    if _owner.os.path.lexists(target):
        raise _owner._err(_owner.codec.ReasonCode.CONFLICT, "new non-existing report path", rel, entity=rel, stage=_owner.codec.Stage.PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    _owner.inventory.no_reparse(target.parent)
    payload["report_path"] = rel
    text = _owner._dumps(payload) + "\n"
    try:
        with open(target, "xb") as handle:
            handle.write(text.encode("utf-8"))
    except FileExistsError as exc:
        payload["report_path"] = None
        raise _owner._err(_owner.codec.ReasonCode.CONFLICT, "new non-existing report path", rel, entity=rel,
                   stage=_owner.codec.Stage.PATH) from exc


def _append_event(_owner, target: Path, payload: dict[str, Any]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    _owner.inventory.no_reparse(target.parent)
    _owner.inventory.no_reparse(target)
    record = {
        "event": "b_route_impact_closure",
        "schema_version": _owner.SCHEMA,
        "operation": payload.get("operation"),
        "ok": payload.get("ok"),
        "status": payload.get("status"),
        "reason_code": payload.get("reason_code"),
        "conservative_expanded": payload.get("conservative_expanded"),
        "impact_proof_id": payload.get("impact_proof_id"),
        "report_path": payload.get("report_path"),
        "active_elapsed_seconds": (payload.get("metrics") or {}).get("active_elapsed_seconds"),
    }
    with open(target, "ab") as handle:
        handle.write((_owner._dumps(record) + "\n").encode("utf-8"))


def _finish(
    _owner, root_path: Path | None, payload: dict[str, Any], report: tuple[Path, str] | None,
    events: tuple[Path, str] | None, started: float,
) -> dict[str, Any]:
    payload["metrics"] = {"active_elapsed_seconds": _owner._elapsed(started)}
    if report is not None and payload.get("ok"):
        try:
            _owner._write_report(report[0], report[1], payload)
        except _owner.codec.CodecError as err:
            payload = _owner._blocked(err.diagnostic.to_dict(), payload.get("operation"), started)
    if events is not None:
        _owner._append_event(events[0], payload)
    return payload


def _finish_blocked(
    _owner, root_path: Path | None, payload: dict[str, Any], events: tuple[Path, str] | None,
    started: float,
) -> dict[str, Any]:
    try:
        return _owner._finish(root_path, payload, None, events, started)
    except (_owner.codec.CodecError, ValueError, OSError):
        payload["metrics"] = {"active_elapsed_seconds": _owner._elapsed(started)}
        return payload


def _validate_operation(_owner, operation: Any) -> str:
    if type(operation) is not str or not _owner.IDENT_RE.fullmatch(operation):
        raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "portable operation identifier", operation)
    return operation


def _validate_outputs(_owner, root_path: Path, report_path: Any, events_log_path: Any):
    report = events = None
    if report_path is not None:
        report = _owner.validate_output_path(root_path, report_path, suffix=".json")
        if _owner.os.path.lexists(report[0]):
            raise _owner._err(_owner.codec.ReasonCode.CONFLICT, "new non-existing report path", report[1], entity=report[1],
                       stage=_owner.codec.Stage.PATH)
    if events_log_path is not None:
        events = _owner.validate_output_path(root_path, events_log_path, suffix=".jsonl")
    if report and events and _owner.os.path.normcase(str(report[0])) == _owner.os.path.normcase(str(events[0])):
        raise _owner._err(_owner.codec.ReasonCode.CONFLICT, "distinct report and events paths", report[1], stage=_owner.codec.Stage.PATH)
    return report, events


def _validate_lists(_owner, root_path: Path, manifest_paths: Any, plan_ids: Any) -> tuple[list[str], list[str]]:
    manifests: list[str] = []
    for value in manifest_paths or []:
        rel = _owner._normalize_rel(value)
        if not rel.endswith(".json"):
            raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "manifest *.json path", rel, stage=_owner.codec.Stage.PATH)
        _owner._safe_target(root_path, rel)
        if rel not in manifests:
            manifests.append(rel)
    plans: list[str] = []
    for value in plan_ids or []:
        if type(value) is not str or not _owner.IDENT_RE.fullmatch(value):
            raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "portable plan id", value)
        if value not in plans:
            plans.append(value)
    return sorted(manifests), sorted(plans)
