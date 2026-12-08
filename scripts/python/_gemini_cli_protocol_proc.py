"""Process lifecycle, sandbox preparation, and transient transport checks for Gemini CLI."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tempfile
import threading
from typing import Any, Callable, Mapping


def _posix_descendant_pids_impl(m: Any, root_pid: int) -> list[int]:
    children_map: dict[int, list[int]] = {}
    proc_root = Path("/proc")
    if proc_root.is_dir():
        for entry in proc_root.iterdir():
            if not entry.name.isdigit():
                continue
            pid = int(entry.name)
            try:
                stat_text = (entry / "stat").read_text(encoding="ascii", errors="ignore")
                rparen = stat_text.rfind(")")
                if rparen == -1:
                    continue
                fields = stat_text[rparen + 2 :].split()
                ppid = int(fields[1])
                children_map.setdefault(ppid, []).append(pid)
            except (OSError, ValueError, IndexError):
                continue
    descendants: list[int] = []
    stack = list(children_map.get(root_pid, ()))
    seen: set[int] = set()
    while stack:
        current = stack.pop()
        if current in seen or current == m.os.getpid():
            continue
        seen.add(current)
        descendants.append(current)
        stack.extend(children_map.get(current, ()))
    return descendants


def _terminate_child_tree_impl(m: Any, proc: subprocess.Popen[Any], *, own_session: bool) -> None:
    if proc.poll() is not None:
        return
    if m.os.name == "nt":
        try:
            m.subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                stdout=m.subprocess.DEVNULL,
                stderr=m.subprocess.DEVNULL,
                check=False,
                timeout=5,
            )
        except (OSError, m.subprocess.SubprocessError):
            pass
        if proc.poll() is None:
            try:
                proc.kill()
            except OSError:
                pass
        return
    if own_session:
        try:
            m.os.killpg(proc.pid, m.signal.SIGKILL)
            return
        except OSError:
            pass
    descendants = m._posix_descendant_pids(proc.pid)
    for child_pid in reversed(descendants):
        try:
            m.os.kill(child_pid, m.signal.SIGKILL)
        except OSError:
            pass
    try:
        proc.kill()
    except OSError:
        pass


def _cleanup_temp_dir_safely_impl(m: Any, temp_dir: tempfile.TemporaryDirectory[str]) -> None:
    sandbox_path = Path(temp_dir.name)
    for attempt in range(3):
        try:
            temp_dir.cleanup()
            return
        except PermissionError:
            if attempt < 2:
                m.time.sleep(0.05 * (attempt + 1))
        except OSError:
            return
    if sandbox_path.exists():
        m.shutil.rmtree(sandbox_path, ignore_errors=True)


def _is_transient_pre_turn_transport_error_impl(
    m: Any,
    exc: BaseException,
    *,
    saw_assistant_output: bool,
) -> bool:
    if saw_assistant_output or not isinstance(exc, ValueError):
        return False
    message = str(exc)
    if message == "gemini_cli_protocol_agy_upstream_stream_error":
        return True
    if not message.startswith("gemini_cli_protocol_process_failed:"):
        return False
    lowered = message.lower()
    return any(sig in lowered for sig in m._TRANSIENT_PRE_TURN_TRANSPORT_SIGNATURES)


def prepare_sandbox_dir(
    m: Any,
    sandbox_dir: Path,
    *,
    is_agy: bool,
    schema: dict[str, Any] | None,
    settings_bytes: bytes,
    system_md_bytes: bytes,
    system_md_text: str,
    prompt: str,
    prompt_bytes: bytes,
    source_env: Mapping[str, str],
    executable: str,
    append_record: Callable[[dict[str, Any]], None],
) -> tuple[Path, Path, dict[str, str]]:
    empty_cwd = sandbox_dir / "empty_cwd"
    empty_cwd.mkdir(parents=True, exist_ok=True)
    gemini_home = sandbox_dir / "gemini_home"
    dot_gemini = gemini_home / ".gemini"
    dot_gemini.mkdir(parents=True, exist_ok=True)
    try:
        m.os.chmod(dot_gemini, 0o700)
    except OSError:
        pass

    m._copy_oauth_credentials(dot_gemini, env=source_env, include_agy=is_agy)

    isolated_settings_path = dot_gemini / "settings.json"
    system_settings_path = sandbox_dir / "system-settings.json"
    system_md_path = sandbox_dir / "system.md"
    req_file_path = sandbox_dir / "request.stdin"

    isolated_settings_path.write_bytes(settings_bytes)
    system_settings_path.write_bytes(settings_bytes)
    system_md_path.write_bytes(system_md_bytes)
    if is_agy:
        if schema is not None:
            (sandbox_dir / "schema.json").write_bytes(m._canonical_bytes(schema) + b"\n")
        agy_stdin_obj = {
            "event": "user",
            "message": {"content": system_md_text + m.AGY_SYSTEM_PROMPT_BOUNDARY + prompt},
        }
        append_record({"direction": "stdin", "line": agy_stdin_obj})
        req_file_path.write_bytes(
            (
                json.dumps(agy_stdin_obj, ensure_ascii=False, separators=(",", ":"))
                + "\n"
            ).encode("utf-8")
        )
    else:
        req_file_path.write_bytes(prompt_bytes)

    child_env = m._build_child_env(
        gemini_home=gemini_home,
        system_settings_path=system_settings_path,
        system_md_path=system_md_path,
        executable=executable,
        base_env=source_env,
    )
    return empty_cwd, req_file_path, child_env


def cleanup_process_and_pipes(
    m: Any,
    proc: subprocess.Popen[Any] | None,
    workers: list[threading.Thread],
    stopping: threading.Event,
    *,
    own_session: bool,
) -> None:
    from _planning_skill_common import _stop_owned_pipe_workers

    stopping.set()
    if proc is None:
        return
    try:
        m._terminate_child_tree(proc, own_session=own_session)
    except BaseException:
        pass
    try:
        _stop_owned_pipe_workers(workers, stopping)
    except BaseException:
        pass
    try:
        proc.wait(timeout=0.5)
    except BaseException:
        pass
    if not any(worker.is_alive() for worker in workers):
        for stream_name in ("stdout", "stderr"):
            stream = getattr(proc, stream_name, None)
            if stream is not None and not stream.closed:
                try:
                    stream.close()
                except OSError:
                    pass


def cleanup_attempt_artifacts(
    m: Any,
    temp_sandbox: tempfile.TemporaryDirectory[str] | None,
    journal: Any,
    journal_path: Path | None,
    stderr_chunks: list[str],
) -> None:
    if temp_sandbox is not None:
        try:
            m._cleanup_temp_dir_safely(temp_sandbox)
        except BaseException:
            pass
    if journal is not None:
        try:
            journal.close()
        except OSError:
            pass
    if journal_path is not None:
        stderr_sidecar = journal_path.with_suffix(".stderr.txt")
        try:
            stderr_sidecar.write_text("".join(stderr_chunks), encoding="utf-8")
        except OSError:
            pass
