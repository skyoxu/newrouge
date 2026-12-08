"""Tear down owned temporary files and subprocesses."""

from __future__ import annotations

from pathlib import Path


def _cleanup_sc_temp_dir(m, temp_dir: tempfile.TemporaryDirectory[str]) -> None:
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


def _kill_timed_out_proc(m, proc: subprocess.Popen[str]) -> None:
    if m.os.name == "nt":
        try:
            m.subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                stdout=m.subprocess.DEVNULL,
                stderr=m.subprocess.STDOUT,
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
    else:
        try:
            proc.kill()
        except OSError:
            pass
    try:
        proc.wait(timeout=5)
    except (m.subprocess.TimeoutExpired, OSError):
        pass
