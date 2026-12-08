"""Run dotnet and handle the existing retryable test process failures."""


def run_cmd(m, args, cwd, timeout):
    preferred_encoding = m.locale.getpreferredencoding(False) or 'utf-8'
    p = m.subprocess.Popen(args, cwd=cwd, stdout=m.subprocess.PIPE, stderr=m.subprocess.STDOUT,
                         text=True, encoding=preferred_encoding, errors='ignore')
    try:
        out, _ = p.communicate(timeout=timeout/1000.0)
    except m.subprocess.TimeoutExpired:
        p.kill()
        out, _ = p.communicate()
        return 124, out
    return p.returncode, out


def _best_effort_cleanup_testhosts(m, cwd: str) -> None:
    if m.platform.system().lower() != "windows":
        return
    cleanup_cmd = [
        "powershell",
        "-NoProfile",
        "-Command",
        (
            "$ancestors = @{}; $cur = $PID; "
            "while ($cur -and $cur -gt 0 -and -not $ancestors.ContainsKey($cur)) { "
            "$ancestors[$cur] = $true; "
            "$proc = Get-CimInstance Win32_Process -Filter \"ProcessId = $cur\" -ErrorAction SilentlyContinue; "
            "$cur = if ($proc) { [int]$proc.ParentProcessId } else { 0 } "
            "}; "
            "$targets = Get-Process testhost -ErrorAction SilentlyContinue | Where-Object { -not $ancestors.ContainsKey($_.Id) }; "
            "if ($targets) { $targets | Stop-Process -Force -ErrorAction SilentlyContinue }"
        ),
    ]
    try:
        m.subprocess.run(
            cleanup_cmd,
            cwd=cwd,
            stdout=m.subprocess.DEVNULL,
            stderr=m.subprocess.DEVNULL,
            check=False,
            timeout=15,
        )
    except Exception:
        pass


def _is_retryable_coverlet_file_lock_abort(m, output: str) -> bool:
    text = str(output or "")
    lowered = text.lower()
    return (
        "test run aborted" in lowered
        and "xplat code coverage" in lowered
        and "failed to get coverage result" in lowered
        and "because it is being used by another process" in lowered
    )


def _is_retryable_post_run_abort(m, output: str) -> bool:
    text = str(output or "")
    lowered = text.lower()
    if m._is_retryable_coverlet_file_lock_abort(text):
        return True
    return (
        "the active test run was aborted" in lowered
        and "test run aborted" in lowered
        and "results file:" in lowered
        and "attachments:" in lowered
        and "passed!  - failed:     0" in lowered
    )


def _trx_reports_all_green(m, path: str | None) -> bool:
    if not path or not m.os.path.exists(path):
        return False
    try:
        tree = m.ET.parse(path)
        root = tree.getroot()
    except Exception:
        return False

    summary = root.find(".//{http://microsoft.com/schemas/VisualStudio/TeamTest/2010}ResultSummary")
    if summary is None:
        return False
    counters = summary.find("{http://microsoft.com/schemas/VisualStudio/TeamTest/2010}Counters")
    if counters is None:
        return False
    try:
        failed = int(counters.attrib.get("failed", "0"))
        total = int(counters.attrib.get("total", "0"))
        passed = int(counters.attrib.get("passed", "0"))
    except ValueError:
        return False
    return total > 0 and failed == 0 and passed == total


def _is_retryable_post_run_abort_with_trx(m, output: str, trx_path: str | None) -> bool:
    if m._is_retryable_post_run_abort(output):
        return True

    text = str(output or "")
    lowered = text.lower()
    if not m._trx_reports_all_green(trx_path):
        return False
    if "coverage.cobertura.xml" in lowered:
        return True
    if ".trx" in lowered:
        return True
    if "results file:" in lowered:
        return False
    return False


def _clean_retry_test_outputs(m, root: str, configuration: str) -> None:
    paths = [
        m.os.path.join(root, "Game.Core.Tests", "TestResults"),
        m.os.path.join(root, "Game.Core.Tests", "bin", configuration),
        m.os.path.join(root, "Game.Core", "bin", configuration),
    ]
    for path in paths:
        if not m.os.path.exists(path):
            continue
        try:
            m.shutil.rmtree(path, ignore_errors=False)
        except Exception:
            m.shutil.rmtree(path, ignore_errors=True)
