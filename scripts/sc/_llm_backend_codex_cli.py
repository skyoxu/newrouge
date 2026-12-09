"""Run the Codex CLI in its read-only mode."""

from __future__ import annotations


def run(m, root, prompt, output_last_message, timeout_sec, codex_configs, output_schema):
    exe = m.shutil.which("codex")
    if not exe:
        return 127, "codex executable not found in PATH\n", ["codex"]

    extra_config = [c for c in (codex_configs or []) if str(c).strip()]
    extra_config_args: list[str] = []
    for item in extra_config:
        extra_config_args.extend(["-c", str(item)])

    cmd = [
        exe,
        "exec",
        "--ephemeral",
        *extra_config_args,
        "-s",
        "read-only",
        "-C",
        str(root),
        "--output-last-message",
        str(output_last_message),
    ]
    if output_schema is not None:
        cmd.extend(["--output-schema", str(output_schema)])
    cmd.append("-")
    try:
        proc = m.subprocess.Popen(
            cmd,
            stdin=m.subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="ignore",
            cwd=str(root),
            stdout=m.subprocess.PIPE,
            stderr=m.subprocess.STDOUT,
        )
        try:
            stdout, _ = proc.communicate(input=prompt, timeout=timeout_sec)
        except m.subprocess.TimeoutExpired:
            m._kill_timed_out_proc(proc)
            return 124, "codex exec timeout\n", cmd
    except Exception as exc:  # noqa: BLE001
        return 1, f"codex exec failed to start: {exc}\n", cmd
    return proc.returncode or 0, stdout or "", cmd
