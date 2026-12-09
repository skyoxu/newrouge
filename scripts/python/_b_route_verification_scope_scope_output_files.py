"""Verification scope scope output files."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _blocked(_owner, diag: dict[str, Any], operation: Any, started: float, schema: str) -> dict[str, Any]:
    return {
        "schema_version": schema,
        "ok": False,
        "status": "blocked",
        "operation": operation if type(operation) is str else None,
        "reason_code": diag.get("reason_code"),
        "scope_id": None,
        "scope_status": None,
        "scope_closable": False,
        "diagnostics": [diag],
        "report_path": None,
        "metrics": {"active_elapsed_seconds": _owner._elapsed(started)},
        **_owner.INVARIANT_FLAGS,
    }


def _no_reparse_chain(_owner, target: Path, rel: str) -> None:
    try:
        for ancestor in reversed((target.parent, *target.parent.parents)):
            _owner.closure.inventory.no_reparse(ancestor)
        if _owner.os.path.lexists(target):
            _owner.closure.inventory.no_reparse(target)
    except ValueError as exc:
        raise _owner._err(_owner.codec.ReasonCode.UNSAFE_PATH, "output path without reparse ancestors or leaf", rel, entity=rel,
                   stage=_owner.codec.Stage.PATH) from exc


def _write_report(_owner, target: Path, rel: str, payload: dict[str, Any]) -> None:
    if _owner.os.path.lexists(target):
        raise _owner._err(_owner.codec.ReasonCode.CONFLICT, "new non-existing report path", rel, entity=rel, stage=_owner.codec.Stage.PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    _owner._no_reparse_chain(target, rel)
    payload["report_path"] = rel
    try:
        with open(target, "xb") as handle:
            handle.write((_owner.closure._dumps(payload) + "\n").encode("utf-8"))
    except FileExistsError as exc:
        payload["report_path"] = None
        raise _owner._err(_owner.codec.ReasonCode.CONFLICT, "new non-existing report path", rel, entity=rel,
                   stage=_owner.codec.Stage.PATH) from exc
    _owner._no_reparse_chain(target, rel)


def _append_event(_owner, target: Path, payload: dict[str, Any], rel: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    _owner._no_reparse_chain(target, rel)
    record = {
        "event": "b_route_verification_scope",
        "schema_version": payload.get("schema_version"),
        "operation": payload.get("operation"),
        "ok": payload.get("ok"),
        "status": payload.get("status"),
        "reason_code": payload.get("reason_code"),
        "scope_id": payload.get("scope_id") or payload.get("old_scope_id"),
        "scope_status": payload.get("scope_status"),
        "report_path": payload.get("report_path"),
        "active_elapsed_seconds": (payload.get("metrics") or {}).get("active_elapsed_seconds"),
    }
    with open(target, "ab") as handle:
        handle.write((_owner.closure._dumps(record) + "\n").encode("utf-8"))


def _finish(
    _owner, payload: dict[str, Any], report: tuple[Path, str] | None,
    events: tuple[Path, str] | None, started: float,
) -> dict[str, Any]:
    payload["metrics"] = {"active_elapsed_seconds": _owner._elapsed(started)}
    if report is not None and payload.get("ok"):
        try:
            _owner._write_report(report[0], report[1], payload)
        except _owner.codec.CodecError as err:
            payload = _owner._blocked(err.diagnostic.to_dict(), payload.get("operation"), started,
                               payload.get("schema_version") or _owner.SCHEMA)
        except (OSError, ValueError) as exc:
            payload = _owner._blocked(_owner.closure._io_diag(exc), payload.get("operation"), started,
                               payload.get("schema_version") or _owner.SCHEMA)
    if events is not None:
        try:
            _owner._append_event(events[0], payload, events[1])
        except (_owner.codec.CodecError, OSError, ValueError) as exc:
            # A failed audit event never silently passes a successful result.
            if payload.get("ok"):
                diag = exc.diagnostic.to_dict() if isinstance(exc, _owner.codec.CodecError) else _owner.closure._io_diag(exc)
                payload = _owner._blocked(diag, payload.get("operation"), started, payload.get("schema_version") or _owner.SCHEMA)
    return payload
