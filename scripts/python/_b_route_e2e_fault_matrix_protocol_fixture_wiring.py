"""Protocol fixture wiring."""

from __future__ import annotations

from pathlib import Path


def _write_protocol_fixture_wrappers(_owner, ws: Path) -> tuple[str, str]:
    script_path = ws / "_e2e_protocol_runner.py"
    script_path.write_text(_owner._PROTOCOL_FIXTURE_RUNNER_CODE, encoding="utf-8")
    if _owner.os.name == "nt":
        dotnet_cmd = ws / "_e2e_dotnet.cmd"
        godot_cmd = ws / "_e2e_godot.cmd"
        body = f'@echo off\r\n"{_owner.sys.executable}" -B "{script_path}" %*\r\n'
        dotnet_cmd.write_text(body, encoding="utf-8")
        godot_cmd.write_text(body, encoding="utf-8")
        return str(dotnet_cmd), str(godot_cmd)
    sh = ws / "_e2e_runner.sh"
    sh.write_text(f'#!/usr/bin/env sh\nexec "{_owner.sys.executable}" -B "{script_path}" "$@"\n', encoding="utf-8")
    sh.chmod(0o755)
    return str(sh), str(sh)
