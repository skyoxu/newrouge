"""Scope runner other verification."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _run_other_verification_script(
    _owner, snapshot_root: Path, item: dict[str, Any], out: Path, deadline: float,
    env: dict[str, str],
) -> dict[str, Any]:
    if (out / "command.json").exists() or (out / "console.log").exists():
        raise FileExistsError(f"Output directory already contains execution artifacts: {out}")
    out.mkdir(parents=True, exist_ok=True)
    started_at = _owner._now()
    started_mono = _owner.time.monotonic()
    script_rel = str(item.get("path") or "")
    target = _owner.safe_path(snapshot_root, script_rel)
    log_path = out / "console.log"
    if not target.is_file():
        log_path.write_text(f"Missing other_verification script: {script_rel}\n", encoding="utf-8")
        command: list[str] = []
        rc = 127
    elif script_rel.lower().endswith(".py"):
        command = [_owner.sys.executable, "-B", str(target)]
        rc = _owner.run_child(command, snapshot_root, log_path, deadline - _owner.time.monotonic(), env)
    elif script_rel.lower().endswith(".ps1"):
        command = ["pwsh", "-NoProfile", "-File", str(target)]
        rc = _owner.run_child(command, snapshot_root, log_path, deadline - _owner.time.monotonic(), env)
    else:
        log_path.write_text(f"Unsupported other_verification script type: {script_rel}\n", encoding="utf-8")
        command = []
        rc = 127
    finished_at = _owner._now()
    elapsed_seconds = round(max(0.0, _owner.time.monotonic() - started_mono), 4)
    log_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.is_file() else ""
    non_empty_output = bool(log_text.strip())
    cmd_rec = out / "command.json"
    _owner._write_json(cmd_rec, {
        "id": item["test_id"],
        "kind": "other_verification",
        "evidence_level": "other-verification",
        "cwd": str(snapshot_root),
        "command": command,
        "exit_code": rc,
        "non_empty_output": non_empty_output,
        "started_at": started_at,
        "finished_at": finished_at,
        "elapsed_seconds": elapsed_seconds,
        "log_path": str(log_path),
        "report_paths": [str(log_path)] if non_empty_output else [],
    })
    passed = rc == 0 and bool(command) and non_empty_output
    reason = (
        "verified" if passed
        else ("other_verification_empty_output" if (rc == 0 and bool(command) and not non_empty_output)
              else "other_verification_script_failed")
    )
    return {
        "id": item["test_id"],
        "obligation_id": item.get("obligation_id"),
        "tier": item.get("tier", "current_new"),
        "kind": "other_verification",
        "evidence_level": "other-verification",
        "manifest_evidence_level": "other-verification",
        "command": command,
        "command_record": str(cmd_rec),
        "exit_code": rc,
        "status": "passed" if passed else "failed",
        "passed_cases": 1 if passed else 0,
        "failed_cases": 0 if passed else 1,
        "skipped_cases": 0,
        "log_path": str(log_path),
        "report_paths": [str(log_path)] if non_empty_output else [],
        "input_authenticity": {"checked": False, "valid": True, "reason": "not_applicable"},
        "evidence_reason": reason,
        "reused": False,
        "freshly_executed": True,
        "original_executed_at": finished_at,
        "referencing_flow_ids": sorted(set(item.get("flow_ids") or [])),
        "elapsed_seconds": elapsed_seconds,
    }
