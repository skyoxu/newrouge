"""Execute child steps and retain their observed output."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _run_cmd(m, cmd: list[str], *, cwd: Path) -> tuple[int, str, str]:
    proc = m.subprocess.run(
        cmd,
        cwd=str(cwd),
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    return int(proc.returncode), proc.stdout or "", proc.stderr or ""


def _write_step_log(m, out_dir: Path, *, name: str, cmd: list[str], stdout: str, stderr: str, rc: int) -> str:
    log_path = out_dir / f"{name}.log"
    log_path.write_text(
        "\n".join(
            [
                f"cmd: {' '.join(cmd)}",
                f"rc: {int(rc)}",
                "--- stdout ---",
                stdout,
                "--- stderr ---",
                stderr,
            ]
        ).rstrip()
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return str(log_path).replace("\\", "/")


def _parse_json_stdout(m, stdout: str) -> dict[str, Any]:
    text = str(stdout or "")
    if not text.strip():
        return {}
    decoder = m.json.JSONDecoder()
    start = -1
    for marker in ("{", "["):
        idx = text.find(marker)
        if idx >= 0 and (start < 0 or idx < start):
            start = idx
    if start < 0:
        return {}
    try:
        payload, _ = decoder.raw_decode(text[start:])
    except m.json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _is_missing_latest_run_step(m, step: dict[str, Any]) -> bool:
    stderr_tail = str(step.get("stderr_tail") or "").strip().lower()
    stdout_tail = str(step.get("stdout_tail") or "").strip().lower()
    marker = "no latest run index found"
    return marker in stderr_tail or marker in stdout_tail


def _fresh_start_route_payload(m) -> dict[str, Any]:
    return {
        "preferred_lane": "inspect-first",
        "run_id": "n/a",
        "latest_reason": "n/a",
        "blocked_by": "n/a",
        "latest_run_type": "n/a",
        "latest_artifact_integrity": "n/a",
        "chapter6_next_action": "n/a",
        "chapter6_can_skip_6_7": "n/a",
        "chapter6_can_go_to_6_8": "n/a",
        "forbidden_commands": [],
    }


def _run_json_step(m, out_dir: Path, *, name: str, cmd: list[str]) -> tuple[dict[str, Any], dict[str, Any]]:
    rc, stdout, stderr = m._run_cmd(cmd, cwd=m._repo_root())
    log_path = m._write_step_log(out_dir, name=name, cmd=cmd, stdout=stdout, stderr=stderr, rc=rc)
    step = {
        "name": name,
        "cmd": list(cmd),
        "rc": rc,
        "stdout_tail": stdout.strip().splitlines()[-1] if stdout.strip() else "",
        "stderr_tail": stderr.strip().splitlines()[-1] if stderr.strip() else "",
        "log": log_path,
    }
    parsed = m._parse_json_stdout(stdout)
    if rc == 0 or str(parsed.get("blocked_by") or "").strip() in {
        "b_route_defect_routing",
        "b_route_chapter6_gate",
        "b_route_chapter6_recovery",
    }:
        payload = parsed
    else:
        payload = {}
    return step, payload


def _run_plain_step(m, out_dir: Path, *, name: str, cmd: list[str]) -> dict[str, Any]:
    rc, stdout, stderr = m._run_cmd(cmd, cwd=m._repo_root())
    log_path = m._write_step_log(out_dir, name=name, cmd=cmd, stdout=stdout, stderr=stderr, rc=rc)
    return {
        "name": name,
        "cmd": list(cmd),
        "rc": rc,
        "stdout_tail": stdout.strip().splitlines()[-1] if stdout.strip() else "",
        "stderr_tail": stderr.strip().splitlines()[-1] if stderr.strip() else "",
        "log": log_path,
    }
