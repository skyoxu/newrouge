"""Parallel worker tools."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _run_stage_child(_owner, root: Path, *, action: str, op_id: str, arg_extra: str, crash_at: str, ready_file: str, timeout_sec: float) -> tuple[int, dict[str, Any] | None, str]:
    cmd = [
        _owner.sys.executable,
        "-B",
        "-c",
        _owner._STAGE_CHILD_RUNNER_CODE,
        str(_owner.SCRIPTS_PY),
        str(_owner.SCRIPTS_SC),
        str(root),
        action,
        op_id,
        arg_extra,
        crash_at,
        ready_file,
    ]
    env = dict(_owner.os.environ)
    env.pop("PYTHONUTF8", None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    kwargs: dict[str, _owner.Any] = {
        "stdout": _owner.subprocess.PIPE,
        "stderr": _owner.subprocess.PIPE,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "cwd": str(root),
        "env": env,
    }
    if _owner.os.name == "nt":
        kwargs["creationflags"] = _owner.subprocess.CREATE_NO_WINDOW
    proc = _owner.subprocess.Popen(cmd, **kwargs)
    try:
        stdout_s, stderr_s = proc.communicate(timeout=timeout_sec)
        rc = proc.returncode if proc.returncode is not None else 124
    except _owner.subprocess.TimeoutExpired:
        _owner._kill_child_process_tree(proc)
        stdout_s, stderr_s = "", f"stage child timed out after {timeout_sec}s"
        rc = 124
    finally:
        _owner._kill_child_process_tree(proc)
        if proc.stdout:
            proc.stdout.close()
        if proc.stderr:
            proc.stderr.close()
    parsed: dict[str, _owner.Any] | None = None
    out = (stdout_s or "").strip()
    if out:
        last_line = out.splitlines()[-1].strip()
        try:
            obj = _owner.codec.strict_json_loads(last_line.encode("utf-8"))
            if isinstance(obj, dict):
                parsed = obj
        except _owner.codec.CodecError:
            parsed = None
    return rc, parsed, (stderr_s or "")


def _start_parallel_workers(_owner, work_dir: Path, specs: dict[str, tuple[str, list[str]]]) -> dict[str, tuple[subprocess.Popen[Any], Path]]:
    env = dict(_owner.os.environ)
    env.pop("PYTHONUTF8", None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    handles: dict[str, tuple[_owner.subprocess.Popen[_owner.Any], _owner.Path]] = {}
    try:
        for key, (mode, extra_args) in specs.items():
            out_path = work_dir / f"worker-{key}.json"
            cmd = [
                _owner.sys.executable,
                "-B",
                "-c",
                _owner._PARALLEL_WORKER_CODE,
                str(_owner.SCRIPTS_PY),
                str(_owner.SCRIPTS_SC),
                mode,
                str(out_path),
                *extra_args,
            ]
            kwargs: dict[str, _owner.Any] = {
                "stdout": _owner.subprocess.PIPE,
                "stderr": _owner.subprocess.PIPE,
                "text": True,
                "encoding": "utf-8",
                "errors": "replace",
                "cwd": str(work_dir),
                "env": env,
            }
            if _owner.os.name == "nt":
                kwargs["creationflags"] = _owner.subprocess.CREATE_NO_WINDOW
            handles[key] = (_owner.subprocess.Popen(cmd, **kwargs), out_path)
    except (OSError, _owner.subprocess.SubprocessError, ValueError) as exc:
        _owner._cleanup_parallel_workers(handles)
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "parallel_workers",
            "spawn isolated verification workers",
            str(exc)[:200],
            None,
        )) from exc
    return handles


def _cleanup_parallel_workers(_owner, handles: dict[str, tuple[subprocess.Popen[Any], Path]]) -> None:
    for proc, _ in handles.values():
        try:
            _owner._kill_child_process_tree(proc)
        except (OSError, _owner.subprocess.SubprocessError):
            pass
        finally:
            try:
                if proc.stdout:
                    proc.stdout.close()
            except OSError:
                pass
            try:
                if proc.stderr:
                    proc.stderr.close()
            except OSError:
                pass


def _collect_parallel_workers(_owner, handles: dict[str, tuple[subprocess.Popen[Any], Path]], *, timeout_sec: float) -> dict[str, dict[str, Any]]:
    deadline = _owner.time.monotonic() + timeout_sec
    results: dict[str, dict[str, _owner.Any]] = {}
    for key, (proc, out_path) in handles.items():
        rem = max(1.0, deadline - _owner.time.monotonic())
        try:
            _out, err = proc.communicate(timeout=rem)
            rc = proc.returncode
        except _owner.subprocess.TimeoutExpired:
            _owner._kill_child_process_tree(proc)
            rc = 124
            err = f"worker {key} timed out after {timeout_sec}s"
        if rc != 0 or not out_path.is_file():
            raise _owner.codec.CodecError(_owner.codec.Diagnostic(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.BUNDLE,
                f"worker:{key}",
                "parallel worker exit 0 with JSON output",
                f"rc={rc}: {(err or '')[-240:]}",
                None,
            ))
        loaded = _owner.codec.strict_json_loads(out_path.read_bytes())
        if not isinstance(loaded, dict):
            raise _owner.codec.CodecError(_owner.codec.Diagnostic(
                _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
                _owner.codec.Stage.DECODE,
                f"worker:{key}",
                "JSON object payload from parallel worker",
                type(loaded).__name__,
                None,
            ))
        results[key] = loaded
    return results


def _snapshot_tree_bytes(_owner, root: Path, prefixes: tuple[str, ...]) -> dict[str, bytes]:
    snap: dict[str, bytes] = {}
    for prefix in prefixes:
        target = root / prefix
        if target.is_file():
            snap[prefix] = target.read_bytes()
        elif target.is_dir():
            for p in sorted(target.rglob("*")):
                if p.is_file():
                    snap[p.relative_to(root).as_posix()] = p.read_bytes()
    return snap


def _file_sha(_owner, path: Path) -> str:
    return _owner.hashlib.sha256(path.read_bytes()).hexdigest()
