"""Execute the configured Plane A subagent bridge."""

from __future__ import annotations


def run(m, backend_name, root, prompt, output_last_message, timeout_sec, output_schema):
    info = m.inspect_llm_backend(backend_name, root=root)
    blocking_errors = [
        str(item).strip() for item in list(info.get("blocking_errors") or []) if str(item).strip()
    ]
    if blocking_errors:
        details = "; ".join(blocking_errors)
        return 2, f"agy-subagent backend is not runnable: {details}\n", [backend_name]
    bridge_raw = str(
        m.os.environ.get("SC_AGY_SUBAGENT_CMD")
        or m.os.environ.get("NEWROGUE_AGY_SUBAGENT_CMD")
        or ""
    ).strip()
    if m.os.name == "nt":
        import ctypes
        from ctypes import wintypes

        argc = ctypes.c_int(0)
        cmd_line_to_argv = ctypes.windll.shell32.CommandLineToArgvW
        cmd_line_to_argv.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
        cmd_line_to_argv.restype = ctypes.POINTER(wintypes.LPWSTR)
        argv_ptr = cmd_line_to_argv(bridge_raw, ctypes.byref(argc))
        if not argv_ptr:
            return 2, "agy-subagent bridge command could not be parsed\n", [backend_name]
        try:
            cmd = [argv_ptr[i] for i in range(argc.value)]
        finally:
            ctypes.windll.kernel32.LocalFree(argv_ptr)
    else:
        cmd = m.shlex.split(bridge_raw, posix=True)
    child_env = dict(m.os.environ)
    child_env["SC_AGY_OUTPUT_LAST_MESSAGE"] = str(output_last_message)
    child_env["SC_AGY_OUTPUT_SCHEMA"] = str(output_schema or "")
    child_env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        proc = m.subprocess.Popen(
            cmd,
            stdin=m.subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="ignore",
            cwd=str(root),
            env=child_env,
            stdout=m.subprocess.PIPE,
            stderr=m.subprocess.STDOUT,
        )
        try:
            stdout, _ = proc.communicate(input=prompt, timeout=timeout_sec)
        except m.subprocess.TimeoutExpired:
            m._kill_timed_out_proc(proc)
            return 124, "agy-subagent exec timeout\n", cmd
    except Exception as exc:  # noqa: BLE001
        return 1, f"agy-subagent exec failed to start: {exc}\n", cmd
    rc = proc.returncode or 0
    out_text = (stdout or "").strip()
    if rc == 0 and not output_last_message.is_file() and out_text:
        output_last_message.parent.mkdir(parents=True, exist_ok=True)
        output_last_message.write_text(out_text + "\n", encoding="utf-8")
    return rc, stdout or "", cmd
