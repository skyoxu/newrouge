"""Stream execution loop and retry orchestration for Gemini/Antigravity CLI protocol."""

from __future__ import annotations

import json
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
from typing import Any, Callable, Mapping

from _gemini_cli_protocol_agy import inspect_live_stream_event
from _gemini_cli_protocol_proc import (
    cleanup_attempt_artifacts,
    cleanup_process_and_pipes,
    prepare_sandbox_dir,
)


def _make_record_appender(
    m: Any,
    records: list[dict[str, Any]],
    transcript_bytes: list[int],
    journal: Any,
) -> Callable[[dict[str, Any]], None]:
    def append_record(row: dict[str, Any]) -> None:
        encoded_line = json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
        transcript_bytes[0] += len(encoded_line.encode("utf-8"))
        if transcript_bytes[0] > m.MAX_TRANSCRIPT_BYTES:
            raise ValueError("gemini_cli_protocol_transcript_budget_exceeded")
        records.append(row)
        if journal is not None:
            journal.write(encoded_line)
            journal.flush()

    return append_record


def _push_queue(
    incoming: queue.Queue[tuple[str, Any]],
    stopping: threading.Event,
    item: tuple[str, Any],
) -> bool:
    while not stopping.is_set():
        try:
            incoming.put(item, timeout=0.05)
            return True
        except queue.Full:
            continue
    return False


def _read_stdout_worker(
    m: Any,
    proc: subprocess.Popen[Any],
    incoming: queue.Queue[tuple[str, Any]],
    stopping: threading.Event,
) -> None:
    assert proc.stdout is not None
    try:
        for raw_line in proc.stdout:
            if stopping.is_set():
                break
            if len(raw_line.encode("utf-8")) > m.MAX_TRANSCRIPT_BYTES:
                _push_queue(incoming, stopping, ("error", ValueError("gemini_cli_protocol_line_too_large")))
                return
            stripped_line = raw_line.strip()
            if not stripped_line:
                continue
            try:
                parsed = m.codec.strict_json_loads(stripped_line.encode("utf-8"))
            except ValueError as exc:
                _push_queue(incoming, stopping, ("error", ValueError(f"gemini_cli_protocol_non_json_stdout:{exc}")))
                return
            if not isinstance(parsed, dict):
                _push_queue(incoming, stopping, ("error", ValueError("gemini_cli_protocol_non_object_stdout")))
                return
            if not _push_queue(incoming, stopping, ("stdout", parsed)):
                return
        _push_queue(incoming, stopping, ("eof", None))
    except (OSError, UnicodeError, ValueError) as exc:
        _push_queue(incoming, stopping, ("error", ValueError(f"gemini_cli_protocol_stdout_read_failed:{exc}")))


def _read_stderr_worker(
    proc: subprocess.Popen[Any],
    stopping: threading.Event,
    stderr_chunks: list[str],
) -> None:
    assert proc.stderr is not None
    retained = 0
    try:
        while not stopping.is_set():
            chunk = proc.stderr.read(4096)
            if not chunk:
                break
            if retained < 262144:
                piece = chunk[: 262144 - retained]
                stderr_chunks.append(piece)
                retained += len(piece)
    except OSError:
        pass


def _consume_stream_events(
    m: Any,
    incoming: queue.Queue[tuple[str, Any]],
    deadline: float,
    *,
    is_agy: bool,
    exact_model: str,
    attempt_state: dict[str, bool],
    append_record: Callable[[dict[str, Any]], None],
) -> None:
    while True:
        remaining = deadline - m.time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Gemini CLI timed out waiting for stream-json completion")
        try:
            kind, payload = incoming.get(timeout=min(0.25, remaining))
        except queue.Empty:
            continue
        if kind == "error":
            raise payload
        if kind == "eof":
            return
        append_record({"direction": "stdout", "line": payload})
        inspect_live_stream_event(
            m,
            payload,
            is_agy=is_agy,
            exact_model=exact_model,
            attempt_state=attempt_state,
        )


def _finalize_attempt(
    m: Any,
    proc: subprocess.Popen[Any],
    workers: list[threading.Thread],
    deadline: float,
    stderr_chunks: list[str],
    records: list[dict[str, Any]],
    append_record: Callable[[dict[str, Any]], None],
    *,
    prompt: str,
    schema: dict[str, Any] | None,
) -> tuple[str, dict[str, Any]]:
    remaining = deadline - m.time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Gemini CLI timed out waiting for process exit")
    try:
        proc.wait(timeout=remaining)
    except m.subprocess.TimeoutExpired as exc:
        raise TimeoutError("Gemini CLI did not exit after stream EOF") from exc

    for worker in workers:
        rem_worker = max(0.05, min(0.5, deadline - m.time.monotonic()))
        worker.join(timeout=rem_worker)

    stderr_text = "".join(stderr_chunks)
    m._require(
        proc.returncode == 0,
        "process_failed:rc=" + str(proc.returncode) + ":" + stderr_text[-1000:],
    )
    append_record(
        {
            "direction": "exit",
            "returncode": int(proc.returncode),
            "stderr_sha256": m.digest(stderr_text.encode("utf-8")),
        }
    )
    raw_transcript = (
        "\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in records)
        + "\n"
    ).encode("utf-8")
    return m.replay(raw_transcript, prompt=prompt, schema=schema)


def _spawn_stream_workers(
    m: Any, proc: subprocess.Popen[Any], incoming: queue.Queue[tuple[str, Any]],
    stopping: threading.Event, stderr_chunks: list[str],
) -> list[threading.Thread]:
    workers = [
        threading.Thread(target=_read_stdout_worker, args=(m, proc, incoming, stopping), daemon=True, name="gemini-cli-stdout"),
        threading.Thread(target=_read_stderr_worker, args=(proc, stopping, stderr_chunks), daemon=True, name="gemini-cli-stderr"),
    ]
    for worker in workers:
        worker.start()
    return workers


def _run_request_once_impl(
    m: Any, executable: str, *, prompt: str, prompt_bytes: bytes, schema: dict[str, Any] | None,
    deadline: float, exact_model: str, is_agy: bool, cmd: list[str], settings_bytes: bytes,
    system_md_bytes: bytes, system_md_text: str, header_record: dict[str, Any],
    journal_path: Path | None, source_env: Mapping[str, str], attempt_state: dict[str, bool],
) -> tuple[str, dict[str, Any]]:
    records: list[dict[str, Any]] = []
    stderr_chunks: list[str] = []
    incoming: queue.Queue[tuple[str, Any]] = queue.Queue(maxsize=32)
    stopping = threading.Event()
    journal = None
    if journal_path is not None:
        journal_path.parent.mkdir(parents=True, exist_ok=True)
        journal = journal_path.open("w", encoding="utf-8", newline="\n")
    append_record = _make_record_appender(m, records, [0], journal)

    proc: subprocess.Popen[Any] | None = None
    workers: list[threading.Thread] = []
    already_isolated_group = m.os.name != "nt" and hasattr(m.os, "getpgrp") and m.os.getpgrp() == m.os.getpid()
    own_session = m.os.name != "nt" and not already_isolated_group
    temp_sandbox: tempfile.TemporaryDirectory[str] | None = None

    try:
        temp_sandbox = m.tempfile.TemporaryDirectory(prefix="newrouge-gemini-no-tools-")
        try:
            append_record(header_record)
            empty_cwd, req_file_path, child_env = prepare_sandbox_dir(
                m, Path(temp_sandbox.name).resolve(), is_agy=is_agy, schema=schema,
                settings_bytes=settings_bytes, system_md_bytes=system_md_bytes,
                system_md_text=system_md_text, prompt=prompt, prompt_bytes=prompt_bytes,
                source_env=source_env, executable=executable, append_record=append_record,
            )
            if deadline - m.time.monotonic() <= 0:
                raise TimeoutError("Gemini CLI timed out waiting for stream-json completion")
            with req_file_path.open("rb") as req_stdin:
                proc = m.subprocess.Popen(
                    cmd, cwd=str(empty_cwd), env=child_env, stdin=req_stdin,
                    stdout=m.subprocess.PIPE, stderr=m.subprocess.PIPE, text=True,
                    encoding="utf-8", errors="strict", start_new_session=own_session,
                )
            workers = _spawn_stream_workers(m, proc, incoming, stopping, stderr_chunks)
            _consume_stream_events(
                m, incoming, deadline, is_agy=is_agy, exact_model=exact_model,
                attempt_state=attempt_state, append_record=append_record,
            )
            return _finalize_attempt(
                m, proc, workers, deadline, stderr_chunks, records, append_record, prompt=prompt, schema=schema,
            )
        finally:
            cleanup_process_and_pipes(m, proc, workers, stopping, own_session=own_session)
    finally:
        cleanup_attempt_artifacts(m, temp_sandbox, journal, journal_path, stderr_chunks)


def _prepare_launch_context(
    m: Any,
    executable: str,
    *,
    prompt: str,
    schema: dict[str, Any] | None,
    model: str | None,
    system_instruction: str | None,
    default_reasoning_effort: str,
    root: Path | None,
    source_env: Mapping[str, str],
) -> dict[str, Any]:
    if model is None or system_instruction is None:
        routing = m.load_llm_routing(root, env=source_env)
        gemini_cfg = routing["plane_b"]["runners"]["gemini"]
        if model is None:
            model = str(gemini_cfg["model"])
        if system_instruction is None:
            system_instruction = str(gemini_cfg["system_instruction"])
        default_reasoning_effort = str(gemini_cfg.get("reasoning_effort") or default_reasoning_effort)

    exact_model = m._valid_exact_model(model)
    is_agy = m.cli_flavor(executable) == "agy"
    cmd = m.gemini_command(executable, exact_model, has_schema=(schema is not None))
    req_effort = m.requested_reasoning_effort(source_env)
    run_effort = req_effort if req_effort is not None else default_reasoning_effort
    m._require(run_effort in ("low", "high"), "unsupported_runtime_reasoning_effort")

    settings_bytes = m._canonical_bytes(m.build_isolated_settings(run_effort)) + b"\n"
    isolated_settings_sha = m.digest(settings_bytes)
    system_md_bytes = m.build_system_markdown(system_instruction, schema)
    system_md_text = system_md_bytes.decode("utf-8")
    if is_agy:
        m._require(
            m.AGY_SYSTEM_PROMPT_BOUNDARY not in system_md_text,
            "system_instruction_boundary_collision",
        )
    prompt_bytes = prompt.encode("utf-8")
    header_record = {
        "direction": "host",
        "event": "gemini_cli_launch",
        "executable": executable,
        "command": cmd,
        "model": exact_model,
        "model_provider": "google",
        "requested_reasoning_effort": req_effort,
        "runtime_reasoning_effort": run_effort,
        "isolated_settings_sha256": isolated_settings_sha,
        "system_settings_sha256": isolated_settings_sha,
        "system_md_sha256": m.digest(system_md_bytes),
        "prompt_sha256": m.digest(prompt_bytes),
        "schema_sha256": m.schema_digest(schema),
        "model_tools": [],
    }
    return {
        "exact_model": exact_model,
        "is_agy": is_agy,
        "cmd": cmd,
        "settings_bytes": settings_bytes,
        "system_md_bytes": system_md_bytes,
        "system_md_text": system_md_text,
        "prompt_bytes": prompt_bytes,
        "header_record": header_record,
    }


def run_request_impl(
    m: Any,
    executable: str,
    *,
    prompt: str,
    schema: dict[str, Any] | None,
    timeout_sec: int,
    model: str | None = None,
    system_instruction: str | None = None,
    default_reasoning_effort: str = "high",
    journal_path: Path | None = None,
    root: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> tuple[str, dict[str, Any]]:
    source_env = m.os.environ if env is None else env
    ctx = _prepare_launch_context(
        m,
        executable,
        prompt=prompt,
        schema=schema,
        model=model,
        system_instruction=system_instruction,
        default_reasoning_effort=default_reasoning_effort,
        root=root,
        source_env=source_env,
    )
    overall_deadline = m.time.monotonic() + max(1, int(timeout_sec))
    for attempt_idx in range(m._TRANSIENT_PRE_TURN_MAX_ATTEMPTS):
        attempt_state = {"saw_assistant_output": False}
        try:
            return m._run_request_once(
                executable,
                prompt=prompt,
                prompt_bytes=ctx["prompt_bytes"],
                schema=schema,
                deadline=overall_deadline,
                exact_model=ctx["exact_model"],
                is_agy=ctx["is_agy"],
                cmd=ctx["cmd"],
                settings_bytes=ctx["settings_bytes"],
                system_md_bytes=ctx["system_md_bytes"],
                system_md_text=ctx["system_md_text"],
                header_record=ctx["header_record"],
                journal_path=journal_path,
                source_env=source_env,
                attempt_state=attempt_state,
            )
        except BaseException as exc:
            can_retry = (
                attempt_idx + 1 < m._TRANSIENT_PRE_TURN_MAX_ATTEMPTS
                and m._is_transient_pre_turn_transport_error(
                    exc,
                    saw_assistant_output=attempt_state["saw_assistant_output"],
                )
            )
            if not can_retry:
                raise
            remaining = overall_deadline - m.time.monotonic()
            if remaining < m._TRANSIENT_PRE_TURN_MIN_REMAINING_SEC:
                raise
            backoff = m._TRANSIENT_PRE_TURN_BACKOFF_SECONDS[
                min(attempt_idx, len(m._TRANSIENT_PRE_TURN_BACKOFF_SECONDS) - 1)
            ]
            sleep_sec = min(backoff, max(0.0, remaining - m._TRANSIENT_PRE_TURN_MIN_REMAINING_SEC))
            if sleep_sec > 0.0:
                m.time.sleep(sleep_sec)
    raise AssertionError("unreachable")
