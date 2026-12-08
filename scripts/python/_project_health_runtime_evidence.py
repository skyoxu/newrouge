"""Execute individual runtime checks and account for their evidence."""

from __future__ import annotations

from pathlib import Path


def _write_evidence(
    m,
    root: Path,
    task: dict,
    revision: str,
    status: str,
    reason: str | None,
    command: list[str],
    started: str,
    exit_code: int | None,
) -> dict:
    task_id = m._task_id(task.get("taskmaster_id"))
    refs = task.get("runtime_test_refs", [])
    scenes = [item.get("scene") for item in task.get("static_godot", {}).get("scenes", []) if item.get("scene")]
    evidence = m.base_dir(root) / "runtime" / f"task-{task_id}-{m.uuid.uuid4().hex}.json"
    payload = {"schema_version": "newrouge.project-health-runtime.v1", "task_id": task_id,
               "source_revision": revision, "test_refs": refs, "scenes": scenes, "command": command,
               "status": status, "reason": reason, "started_at": started,
               "finished_at": m.datetime.now(m.timezone.utc).isoformat(), "exit_code": exit_code,
               "evidence_path": evidence.relative_to(root).as_posix(), "runtime_verified": False}
    m.write_json(evidence, payload)
    return payload


def _report_counts(m, report: Path) -> dict:
    path = report / 'run-summary.json'
    return m.read_json(path).get('results', {}) if path.exists() else {}


def _run_task(m, root: Path, task: dict, godot_bin: str, timeout: int, revision: str) -> dict:
    refs = task.get("runtime_test_refs", [])
    started = m.datetime.now(m.timezone.utc).isoformat()
    if not refs:
        return m._write_evidence(root, task, revision, "runtime_unverified",
                               "No task-scoped Godot/GdUnit assertion path was found", [], started, None)
    execution_root = Path(task.get('_execution_root', root))
    report = m.base_dir(root) / 'runtime' / 'reports' / m.uuid.uuid4().hex
    command = [m.sys.executable, str(execution_root / "scripts/python/run_gdunit.py"), "--godot-bin", godot_bin,
               "--project", "Tests.Godot", "--prewarm", "--timeout-sec", str(timeout)]
    if '_execution_root' in task:
        command.extend(['--rd', str(report)])
        previous_reports = execution_root / 'Tests.Godot/reports'
        if previous_reports.exists():
            previous_reports.rename(execution_root.parent / ('reports-' + m.uuid.uuid4().hex))
    for ref in refs:
        command.extend(["--add", ref.removeprefix("Tests.Godot/")])
    try:
        if '_execution_root' in task:
            report.mkdir(parents=True)
            proc = m.subprocess.Popen(command, cwd=execution_root, stdout=m.subprocess.PIPE, stderr=m.subprocess.PIPE,
                                    text=True, encoding='utf-8', errors='replace')
            try:
                stdout, stderr = proc.communicate(timeout=timeout + m.CLEANUP_MARGIN_SECONDS)
            except m.subprocess.TimeoutExpired:
                m.subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], capture_output=True, timeout=15)
                proc.communicate(timeout=15)
                raise
            proc = m.subprocess.CompletedProcess(command, proc.returncode, stdout, stderr)
            (report / 'runner-stdout.txt').write_text(stdout, encoding='utf-8')
            (report / 'runner-stderr.txt').write_text(stderr, encoding='utf-8')
        else:
            proc = m.subprocess.run(command, cwd=execution_root, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=timeout + m.CLEANUP_MARGIN_SECONDS)
        status = "passed" if proc.returncode == 0 else "failed"
        reason = None if status == "passed" else (proc.stderr or proc.stdout)[-2000:]
        if '_execution_root' in task and status == 'passed':
            counts = m._report_counts(report)
            if not (counts.get('tests', 0) > 0 and counts.get('failures') == 0 and counts.get('errors') == 0):
                status, reason = 'failed', 'Missing passing task assertions in the isolated test report'
    except m.subprocess.TimeoutExpired as exc:
        status, reason = "failed", "runtime test timed out"
        proc = None
    result = m._write_evidence(root, task, revision, status, reason, command, started,
                             proc.returncode if proc else None)
    if '_execution_root' in task:
        result['report_path'] = report.relative_to(root).as_posix()
        result['test_results'] = m._report_counts(report)
        if status == 'failed' and result['test_results']:
            result['reason'] = f"Task assertion results: {m.json.dumps(result['test_results'], sort_keys=True)}. {reason}"
    return result


def _main_revision(m, root: Path) -> str | None:
    proc = m.subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "refs/heads/main"],
                          capture_output=True, text=True, encoding="utf-8")
    return proc.stdout.strip() if proc.returncode == 0 else None


def _scan_revision(m, root: Path) -> str | None:
    latest = m.base_dir(root) / "latest.json"
    return m.read_json(latest).get("revision") if latest.exists() else None


def _complete(m, result: dict) -> bool:
    return m.REQUIRED_EVIDENCE_FIELDS <= result.keys() and bool(result.get("test_refs"))


def _unverified_evidence(m, root: Path, task: dict, revision: str, reason: str) -> dict:
    now = m.datetime.now(m.timezone.utc).isoformat()
    return m._write_evidence(root, task, revision, "runtime_unverified", reason, [], now, None)


def _runtime_inputs_match(m, root: Path, revision: str) -> tuple[bool, str | None]:
    if not m.re.fullmatch(r"[0-9a-f]{40}", revision or ""):
        return False, "Runtime verification requires a local-main Git revision"
    main = m._main_revision(root)
    if main != revision:
        return False, "The scanned revision no longer matches local main"
    return True, None


def _persist_result(m, root: Path, result: dict) -> None:
    path = root / result["evidence_path"]
    m.write_json(path, result)


def _summary(m, results: list[dict], timed_out: bool) -> dict:
    return {"total": len(results), "runtime_verified": sum(bool(x.get("runtime_verified")) for x in results),
            "runtime_failed": sum(x["status"] == "failed" for x in results),
            "runtime_unverified": sum(x["status"] == "runtime_unverified" for x in results),
            "global_timeout_reached": timed_out}
