"""Planning page page delegate result."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _run_delegate(
    _owner, root: Path, clean: dict[str, Any], argv: list[str], info: dict[str, Any],
    command_runner: CommandRunner | None, timeout: int,
) -> dict[str, Any]:
    runner = command_runner or _owner._default_runner
    code, stdout, stderr = runner(list(argv), root, timeout)
    payload = _owner._parse_payload(stdout)
    entity = info.get("run_id") or info.get("operation_id") or clean.get("run_id") or clean.get("operation_id")
    diagnostics = _owner._normalize_all(payload.get("diagnostics") if isinstance(payload, dict) else None, entity=entity)
    if code != 0 and not diagnostics:
        actual: dict[str, Any] = {"exit_code": code, "stderr_tail": stderr[-1000:] if stderr else None}
        if isinstance(payload, dict):
            for key in ("reason", "message", "errors"):
                if payload.get(key) is not None:
                    actual[key] = payload[key]
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.DEPENDENCY_UNAVAILABLE, _owner.codec.Stage.TARGET, entity,
                                 "owning entrypoint exit code 0", actual, info.get("resume_ref")))
    display = [Path(argv[2]).name if len(argv) > 2 else None, *argv[3:]]
    return {"ok": code == 0, "status": "ok" if code == 0 else "blocked", "delegate": {**info, "argv": display},
            "delegate_exit_code": code, "delegate_result": payload, "run_id": info.get("run_id"),
            "invocation_mode": info.get("invocation_mode"), "diagnostics": diagnostics}


def write_page_report(_owner, root: Path, report_rel: str, payload: dict[str, Any]) -> Path:
    """Optional CLI report strictly under non-reserved logs/**/*.json."""
    from _b_route_observability import write_observability_report
    return write_observability_report(root, report_rel, payload)
