"""Planning page delegate process io."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def is_read_only_request(_owner, root: Path, request: Any) -> bool:
    """Lock classification for the HTTP host; invalid requests are rejected without side effects."""
    try:
        return _owner._read_only(_owner.validate_request(_owner._validate_root(root), request))
    except (_owner.codec.CodecError, ValueError):
        return True


def _default_runner(_owner, argv: list[str], cwd: Path, timeout: int) -> tuple[int, str, str]:
    env = {**_owner.os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1"}
    try:
        proc = _owner.subprocess.Popen(argv, cwd=str(cwd), stdout=_owner.subprocess.PIPE, stderr=_owner.subprocess.PIPE,
                                text=True, encoding="utf-8", errors="replace", env=env)
    except OSError as exc:
        return 127, "", f"delegate failed to start: {exc}"
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except _owner.subprocess.TimeoutExpired as exc:
        if _owner.os.name == "nt":
            _owner.subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, check=False)
        else:
            proc.kill()
        try:
            proc.communicate(timeout=10)
        except (OSError, ValueError, _owner.subprocess.TimeoutExpired):
            pass
        return 124, "", f"delegate timed out after {timeout}s: {exc}"
    return proc.returncode, (stdout or "")[-_owner.OUTPUT_TAIL:], (stderr or "")[-_owner.OUTPUT_TAIL:]


def _parse_payload(_owner, stdout: str) -> Any:
    text = stdout.strip()
    if not text:
        return None
    try:
        return _owner.codec.strict_json_loads(text)
    except ValueError:
        pass
    for line in reversed(text.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return _owner.codec.strict_json_loads(line)
            except ValueError:
                continue
    return None


def _require(_owner, clean: dict[str, Any], *names: str) -> None:
    for name in names:
        if clean.get(name) is None:
            raise _owner._error(_owner.codec.ReasonCode.MISSING_REQUIRED_FIELD, _owner.codec.Stage.CONTENT, name,
                         f"{name} for action {clean['action']}", None)


def _python(_owner, script: str) -> list[str]:
    return [_owner.sys.executable, "-B", str(_owner.SCRIPTS_DIR / script)]


def _blocked(_owner, clean: dict[str, Any], diagnostics: list[dict[str, Any]], *, status: str, **extra: Any) -> dict[str, Any]:
    return {"ok": False, "status": status, "diagnostics": diagnostics, **extra}
