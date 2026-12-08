"""Planning page action result."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _finish(
    _owner, clean: dict[str, Any] | None, result: dict[str, Any], *, recommendation_only: bool,
    before: dict[str, Any] | None, root: Path | None,
) -> dict[str, Any]:
    diagnostics = [_owner.normalize_diagnostic(d) for d in result.pop("diagnostics", [])]
    guard: dict[str, Any] = {"checked": before is not None, "mutated": []}
    if before is not None and root is not None:
        after = _owner.snapshot_pointers(root)
        guard["mutated"] = [key for key in sorted(before) if before.get(key) != after.get(key)]
        if guard["mutated"]:
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.TARGET, "knowledge-pointers",
                                     "zero mutation of Knowledge publication pointers and refs/heads/main",
                                     guard["mutated"], guard["mutated"][0]))
            result["ok"] = False
            result["status"] = "blocked"
    first = diagnostics[0] if diagnostics else None
    payload = {
        "schema_version": _owner.SCHEMA_VERSION,
        "ok": bool(result.pop("ok")),
        "status": result.pop("status"),
        "action": (clean or {}).get("action"),
        "mode": (clean or {}).get("mode"),
        "recommendation_only": bool(recommendation_only),
        **result,
        "diagnostics": diagnostics,
        "reason_code": first["reason_code"] if first else _owner.codec.ReasonCode.OK.value,
        "resume_ref": result.get("resume_ref") or (first["resume_ref"] if first else None),
        "original_locator": result.get("original_locator") or (first["resume_ref"] if first else None),
        "pointer_guard": guard,
        "implicit_global_refresh_performed": False,
        "runtime_verified": False,
        "ui_contract_only_not_godot_gameplay": True,
        "honest_notice": _owner.HONEST_NOTICE,
        "invariants": dict(_owner.INVARIANTS),
    }
    return payload


def _validate_events_log_path(_owner, root: Path, events_log: str) -> tuple[Path, str]:
    from _b_route_observability import validate_reserved_log_write_path
    target, cleaned, _root_path = validate_reserved_log_write_path(
        root, events_log, suffix=".jsonl", field="events_log",
    )
    return target, cleaned


def _emit_page_stage_event(
    _owner, events_target: tuple[Path, str] | None, clean: dict[str, Any] | None,
    payload: dict[str, Any], started_mono: float,
) -> dict[str, Any]:
    if events_target is None:
        return payload
    ev_path, ev_rel = events_target
    from _b_route_evidence_reuse import append_deduplicated_event
    elapsed = round(max(0.0, _owner.time.monotonic() - started_mono), 4)
    clean_req = clean or {}
    event_record = {
        "event_type": "b_route_page_stage_action",
        "action": payload.get("action") or clean_req.get("action"),
        "stage": clean_req.get("stage") or (payload.get("delegate") or {}).get("stage") or clean_req.get("sub_action") or "inspect",
        "mode": payload.get("mode") or clean_req.get("mode"),
        "run_id": payload.get("run_id") or clean_req.get("run_id"),
        "operation_id": clean_req.get("operation_id"),
        "scope_id": clean_req.get("scope_id"),
        "flow_id": clean_req.get("flow_id"),
        "task_id": clean_req.get("task_id"),
        "invocation_mode": payload.get("invocation_mode") or clean_req.get("invocation_mode"),
        "ok": bool(payload.get("ok")),
        "status": payload.get("status"),
        "reason_code": payload.get("reason_code"),
        "active_elapsed_seconds": elapsed,
        "recommendation_only": bool(payload.get("recommendation_only")),
    }
    try:
        append_deduplicated_event(ev_path, event_record)
    except (OSError, ValueError) as exc:
        diag = _owner._diag(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            _owner.codec.Stage.PATH,
            ev_rel,
            "writable non-reserved logs/**/*.jsonl without symlink or reparse point",
            str(exc)[:200],
            ev_rel,
        )
        diags = list(payload.get("diagnostics") or [])
        diags.append(diag)
        payload["diagnostics"] = diags
        payload["ok"] = False
        payload["status"] = "blocked"
        payload["reason_code"] = diag["reason_code"]
        return payload
    payload["events_log_path"] = ev_rel
    return payload
