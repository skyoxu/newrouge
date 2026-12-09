"""Execute, skip, and log per-task stages and retries."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _skip_for_guard(m, step_map, step_name):
    guard_step = next(
        (
            step_map.get(name)
            for name in m._EARLY_GUARD_STEP_NAMES
            if isinstance(step_map.get(name), dict)
            and not bool(step_map.get(name, {}).get("skipped"))
            and int(step_map.get(name, {}).get("rc") or 0) != 0
        ),
        None,
    )
    if isinstance(guard_step, dict) and str(guard_step.get("step") or "").strip() != step_name:
        step_map[step_name] = m._make_skipped_step(step_name, skip_reason="preflight_extract_guard_failed")
        issue_ids = list((guard_step.get("inner_summary") or {}).get("issue_ids") or [])
        if issue_ids:
            step_map[step_name]["preflight_issue_ids"] = issue_ids
        return True
    return False


def _skip_for_extract(m, step_map, step_name, fill_refs_after_extract_fail,
                      downstream_on_extract_fail, downstream_on_extract_family_fail):
    extract_step = step_map.get("extract")
    extract_failed = isinstance(extract_step, dict) and not bool(extract_step.get("skipped")) and int(extract_step.get("rc") or 0) != 0
    if extract_failed:
        extract_fail_signature = m._extract_fail_signature(extract_step) or ""
        extract_fail_family = m._extract_fail_signature_family(extract_fail_signature)
        skip_reason = m._skip_reason_for_step_after_extract_fail(
            step_name,
            fill_refs_after_extract_fail=fill_refs_after_extract_fail,
            downstream_on_extract_fail=downstream_on_extract_fail,
            downstream_on_extract_family_fail=downstream_on_extract_family_fail,
            extract_fail_family=extract_fail_family,
        )
        if skip_reason:
            step_map[step_name] = m._make_skipped_step(step_name, skip_reason=skip_reason)
            if extract_fail_signature:
                step_map[step_name]["extract_fail_signature"] = extract_fail_signature
            if extract_fail_family:
                step_map[step_name]["extract_fail_family"] = extract_fail_family
            return True
    return False


def _run_logged_step(m, root, out_dir, task_id, step_map, step_name, template, delivery_profile,
                      explicit_timeout_sec, llm_timeout_sec):
    cmd = [part.format(id=task_id) for part in template]
    step_started = m.dt.datetime.now()
    step_started_monotonic = m.time.monotonic()
    rc, stdout, stderr, retry_meta = m._run_step_with_retry(
        root=root,
        cmd=cmd,
        step_name=step_name,
        delivery_profile=delivery_profile,
        explicit_timeout_sec=explicit_timeout_sec,
        llm_timeout_sec=llm_timeout_sec,
    )
    duration_sec = round(max(0.0, m.time.monotonic() - step_started_monotonic), 3)
    log_path = out_dir / f"t{task_id:04d}--{step_name}.log"
    snapshot_stdout, snapshot_stderr = _write_step_log(log_path, retry_meta, cmd, rc, stdout, stderr)
    step_map[step_name] = {
        "step": step_name,
        "rc": rc,
        "started_at": step_started.isoformat(timespec="seconds"),
        "duration_sec": duration_sec,
        "log": m._relative_to_root(root, log_path),
        "stdout_tail": stdout.strip().splitlines()[-1] if stdout.strip() else "",
        "stderr_tail": stderr.strip().splitlines()[-1] if stderr.strip() else "",
        "retry_count": int(retry_meta.get("retry_count") or 0),
        "retry_rcs": [int(item) for item in list(retry_meta.get("retry_rcs") or [])],
        "attempt_count": int(retry_meta.get("attempt_count") or 1),
    }
    step_map[step_name].update(
        m._snapshot_inner_artifacts(
            root=root,
            wrapper_out_dir=out_dir,
            task_id=task_id,
            step_name=step_name,
            stdout=snapshot_stdout,
            stderr=snapshot_stderr,
        )
    )
    return rc


def _write_step_log(log_path, retry_meta, cmd, rc, stdout, stderr):
    attempts = retry_meta.get("attempts") or []
    if isinstance(attempts, list) and attempts:
        log_chunks: list[str] = []
        for attempt in attempts:
            if not isinstance(attempt, dict):
                continue
            log_chunks.extend(
                [
                    f"attempt: {int(attempt.get('attempt') or 0)}",
                    f"cmd: {' '.join(list(attempt.get('cmd') or []))}",
                    f"timeout_sec: {int(attempt.get('timeout_sec') or 0)}",
                    f"rc: {int(attempt.get('rc') or 0)}",
                    "--- stdout ---",
                    str(attempt.get("stdout") or ""),
                    "--- stderr ---",
                    str(attempt.get("stderr") or ""),
                    "",
                ]
            )
        log_body = "\n".join(log_chunks).rstrip() + "\n"
        snapshot_stdout = "\n".join(str(attempt.get("stdout") or "") for attempt in attempts if isinstance(attempt, dict))
        snapshot_stderr = "\n".join(str(attempt.get("stderr") or "") for attempt in attempts if isinstance(attempt, dict))
    else:
        log_body = "\n".join(
            [
                f"cmd: {' '.join(cmd)}",
                f"rc: {rc}",
                "--- stdout ---",
                stdout or "",
                "--- stderr ---",
                stderr or "",
            ]
        )
        snapshot_stdout = stdout
        snapshot_stderr = stderr
    log_path.write_text(log_body, encoding="utf-8")
    return snapshot_stdout, snapshot_stderr


def _run_step(m, root: Path, cmd: list[str], *, timeout_sec: int) -> tuple[int, str, str]:
    try:
        proc = m.subprocess.run(
            cmd,
            cwd=str(root),
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            timeout=max(1, int(timeout_sec)),
        )
        return int(proc.returncode), proc.stdout or "", proc.stderr or ""
    except m.subprocess.TimeoutExpired as exc:
        stdout = str(exc.stdout or "") if exc.stdout is not None else ""
        stderr = str(exc.stderr or "") if exc.stderr is not None else ""
        return 124, stdout, stderr


def _run_named_steps_for_task(m,
    *,
    root: Path,
    out_dir: Path,
    task_id: int,
    step_map: dict[str, dict[str, Any]],
    step_items: list[tuple[str, list[str]]],
    delivery_profile: str,
    explicit_timeout_sec: int | None,
    llm_timeout_sec: int | None,
    fill_refs_after_extract_fail: str,
    downstream_on_extract_fail: str,
    downstream_on_extract_family_fail: str,
    stop_on_step_failure: bool,
) -> list[str]:
    failed_steps: list[str] = []
    for step_name, template in step_items:
        if _skip_for_guard(m, step_map, step_name):
            continue
        if _skip_for_extract(m, step_map, step_name, fill_refs_after_extract_fail,
                             downstream_on_extract_fail, downstream_on_extract_family_fail):
            continue
        rc = _run_logged_step(m, root, out_dir, task_id, step_map, step_name, template,
                              delivery_profile, explicit_timeout_sec, llm_timeout_sec)
        if rc != 0:
            failed_steps.append(step_name)
            if stop_on_step_failure:
                break
    return failed_steps
