"""Completion verdict verdict entry."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_completion_verdict_verdict_eval_inputs as _verdict_eval_inputs
import _b_route_completion_verdict_verdict_scope_inputs as _verdict_scope_inputs


def evaluate_completion_verdict(
    _owner, root: Path | str, *, level: str, task_id: int | str | None, flow_id: str | None,
    manifest_path: str | Path | None, verification_scope_path: str | Path | None,
    receipt_paths: list[str | Path] | str | Path | None, chapter7_slice_report: str | Path | None,
    manual_signoff_path: str | Path | None, milestone_handoff_path: str | Path | None,
    inline_handoff: dict[str, Any] | None, operation: str, report_path: str | None,
    events_log_path: str | None,
) -> dict[str, Any]:
    """Evaluate completion verdict strictly at the requested level without mutating authority files."""
    started = _owner.time.monotonic()
    op = operation if isinstance(operation, str) and operation.strip() else "completion_verdict"
    lvl = str(level or "").strip().lower()
    payload = _owner._base_verdict_payload(level=lvl, operation=op, started=started)

    root_path: Path | None = None
    report_target: tuple[Path, str] | None = None
    events_target: tuple[Path, str] | None = None

    try:
        if lvl not in _owner.VALID_LEVELS:
            raise _owner._err(
                _owner.codec.ReasonCode.INVALID_ENUM,
                _owner.codec.Stage.PATH,
                None,
                sorted(_owner.VALID_LEVELS),
                level,
                None,
            )
        root_path = _owner.closure._validate_root(root)
        report_target = _owner._validate_report_output(root_path, report_path)
        events_target = _owner._validate_events_output(root_path, events_log_path)

        _verdict_eval_inputs._evaluate_requested_completion_scope(_owner,
            root_path, payload, lvl, task_id, flow_id, receipt_paths, manifest_path, verification_scope_path,
            chapter7_slice_report, manual_signoff_path, milestone_handoff_path, inline_handoff,
        )

        return _owner._finalize_verdict(root_path, payload, report_target, events_target, started)

    except _owner.codec.CodecError as err:
        return _verdict_scope_inputs._record_completion_codec_failure(_owner, err, payload, root_path, events_target, started)
    except (OSError, ValueError) as exc:
        d = _owner._diag(_owner.codec.ReasonCode.READ_ERROR, _owner.codec.Stage.DECODE, None, "valid readable inputs", str(exc), None)
        payload["ok"] = False
        payload["verdict_status"] = "blocked"
        payload["reason_code"] = d["reason_code"]
        payload["reason"] = f"io_error:{exc}"
        payload["diagnostics"] = [d]
        return _owner._finalize_verdict(root_path, payload, None, events_target, started)
