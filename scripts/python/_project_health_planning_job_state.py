"""Coordinate durable job state and cancellation bookkeeping."""

from __future__ import annotations

from pathlib import Path
import threading


def _job_lock(m, job_id: str) -> threading.Lock:
    with m._JOB_LOCKS_GUARD:
        return m._JOB_LOCKS.setdefault(job_id, m.threading.Lock())


def _run_lock(m, run_dir: Path) -> threading.Lock:
    """Serialize cancellation cleanup with the publication boundary."""
    key = str(run_dir.resolve())
    with m._RUN_LOCKS_GUARD:
        return m._RUN_LOCKS.setdefault(key, m.threading.Lock())


def update_job(m, root: Path, job: dict, **values) -> dict:
    """Merge worker updates with a concurrent cancellation request."""
    with m._job_lock(job['job_id']):
        path = m.job_path(root, job['job_id'])
        current = m.load_json(path, {})
        merged = {**current, **job, **values}
        if current.get('cancel_requested'):
            merged['cancel_requested'] = True
            merged['cancel_requested_at'] = current.get('cancel_requested_at')
            if current.get('status') == 'cancelling' and merged.get('status') in ('queued', 'running'):
                merged['status'] = 'cancelling'
        merged['heartbeat_at'] = m.datetime.now(m.timezone.utc).isoformat()
        m.atomic_json(path, merged)
        job.clear()
        job.update(merged)
        return merged


def request_cancel(m, root: Path, job_id: str) -> dict:
    with m._job_lock(job_id):
        path = m.job_path(root, job_id)
        job = m.load_json(path, {})
        if job.get('job_id') != job_id:
            raise ValueError('Planning job is unavailable')
        if job.get('status') not in ('queued', 'running', 'cancelling'):
            raise ValueError('Planning job is not active')
        job.update(status='cancelling', cancel_requested=True,
                   cancel_requested_at=m.datetime.now(m.timezone.utc).isoformat(),
                   message='Cancellation requested; waiting for the current stage to stop')
        job['heartbeat_at'] = m.datetime.now(m.timezone.utc).isoformat()
        m.atomic_json(path, job)
    # Cleanup is serialized with publication, but never holds the job lock
    # while waiting for the run lock (the worker uses the opposite order).
    try:
        run_dir = m.execution_root(root, job) / 'logs/ci' / (
            'capability-planning' if job.get('action') == 'capability' else 'mvg-planning'
        ) / job_id
        with m._run_lock(run_dir):
            m._isolate_cancelled_result(root, job)
            m._revoke_latest_pointer(root, job)
    except (OSError, ValueError, TypeError, m.json.JSONDecodeError):
        pass
    return job


def recover_stale_jobs(m, root: Path) -> list[str]:
    """Close jobs left active after the previous server process exited."""
    jobs_dir = m.repo_path(root, m.JOB_ROOT.as_posix())
    recovered = []
    if not jobs_dir.is_dir():
        return recovered
    for path in jobs_dir.glob('planning-*/job.json'):
        try:
            job = m.load_json(path, {})
            if job.get('status') not in ('queued', 'running', 'cancelling'):
                continue
            owner_pid = int(job.get('owner_pid') or 0)
            if owner_pid and m._pid_alive(owner_pid):
                continue
            cancelled = bool(job.get('cancel_requested')) or job.get('status') == 'cancelling'
            job.update(status='cancelled' if cancelled else 'failed',
                       message=('Cancelled during service restart' if cancelled else
                                f'Interrupted by service restart during {job.get("stage", "unknown")}'),
                       interrupted_at=m.datetime.now(m.timezone.utc).isoformat(),
                       heartbeat_at=m.datetime.now(m.timezone.utc).isoformat())
            m.atomic_json(path, job)
            recovered.append(str(job.get('job_id') or path.parent.name))
        except (OSError, ValueError, TypeError):
            continue
    return recovered


def _pid_alive(m, pid: int) -> bool:
    if pid <= 0:
        return False
    if m.os.name == 'nt':
        result = m.subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/FO', 'CSV', '/NH'],
                                capture_output=True, text=True, check=False)
        return result.returncode == 0 and f'"{pid}"' in result.stdout
    try:
        m.os.kill(pid, 0)
        return True
    except (ProcessLookupError, PermissionError, OSError):
        return False


def _cancel_requested(m, root: Path, job_id: str) -> bool:
    return bool(m.load_json(m.job_path(root, job_id), {}).get('cancel_requested'))


def _applied_truth(m, run_dir: Path, state: dict) -> bool:
    """Return true only for an explicit apply receipt, never generic phases."""
    if state.get('applied') is True:
        return True
    journal = m.load_json(run_dir / 'apply-journal.json', {})
    summary = m.load_json(run_dir / 'apply-summary.json', {})
    if not isinstance(journal, dict) or journal.get('status') != 'complete':
        return False
    if not isinstance(summary, dict) or not summary:
        return False
    # Both production apply paths persist an explicit digest in state and a
    # non-empty summary after the journal reaches complete.
    return any(key in state for key in (
        'applied_manifest_sha256', 'applied_capabilities_sha256', 'changed_task_ids'))


def _close_attempt_records(m, value, *, stage: str, cancelled_at: str):
    if isinstance(value, dict):
        result = dict(value)
        if str(result.get('status', '')).casefold() in {
                'queued', 'running', 'in_progress', 'pending', 'started'}:
            result['status'] = 'cancelled'
            result['cancelled_at'] = cancelled_at
            result['cancelled_stage'] = stage
        return {key: m._close_attempt_records(child, stage=stage, cancelled_at=cancelled_at)
                for key, child in result.items()}
    if isinstance(value, list):
        return [m._close_attempt_records(child, stage=stage, cancelled_at=cancelled_at)
                for child in value]
    return value


def _isolate_cancelled_result(m, root: Path, job: dict) -> None:
    result_path = m.job_path(root, job['job_id']).parent / 'result.json'
    if not result_path.is_file():
        return
    quarantine = result_path.with_name('result.cancelled.json')
    if quarantine.exists():
        quarantine = result_path.with_name(f'result.cancelled.{m.uuid.uuid4().hex}.json')
    result_path.replace(quarantine)


def _revoke_latest_pointer(m, root: Path, job: dict) -> None:
    action = job.get('action')
    if action not in ('capability', 'mvg'):
        return
    pointer_path = root / m.JOB_ROOT / f'{action}-latest.json'
    pointer = m.load_json(pointer_path, {})
    if pointer.get('job_id') == job.get('job_id'):
        pointer_path.unlink(missing_ok=True)


def _write_result_if_not_cancelled(m, root: Path, job: dict, result: dict) -> bool:
    """Publish result.json only while the cancellation token is clear."""
    run_dir = m.execution_root(root, job) / 'logs/ci' / (
        'capability-planning' if job.get('action') == 'capability' else 'mvg-planning'
    ) / job['job_id']
    with m._job_lock(job['job_id']):
        current = m.load_json(m.job_path(root, job['job_id']), {})
        if current.get('cancel_requested') or current.get('status') == 'cancelling':
            return False
        with m._run_lock(run_dir):
            m.atomic_json(m.job_path(root, job['job_id']).parent / 'result.json', result)
            return True


def _publish_latest_if_not_cancelled(m, root: Path, job: dict) -> bool:
    """Publish a latest pointer using a cancellation-token compare-and-set."""
    action = job.get('action')
    if action not in ('capability', 'mvg'):
        return False
    with m._job_lock(job['job_id']):
        current = m.load_json(m.job_path(root, job['job_id']), {})
        if (current.get('cancel_requested') or current.get('status') in ('cancelling', 'cancelled')
                or current.get('status') != 'completed'):
            return False
        run_dir = m.execution_root(root, job) / 'logs/ci' / (
            'capability-planning' if action == 'capability' else 'mvg-planning'
        ) / job['job_id']
        with m._run_lock(run_dir):
            m.atomic_json(root / m.JOB_ROOT / f'{action}-latest.json', {'job_id': job['job_id']})
            return True


def _mark_run_cancelled(m, run_dir: Path, *, action: str, stage: str) -> None:
    """Close active child attempts after a planning run is cancelled.

    The HTTP job and the planner's durable ``run.json`` are separate state
    machines.  Updating only the former leaves a stale ``running`` attempt
    that recovery can later mistake for resumable work.  Preserve completed
    evidence and only transition active attempt records to ``cancelled``.
    """
    path = run_dir / 'run.json'
    with m._run_lock(run_dir):
        state = m.load_json(path, {})
        if not isinstance(state, dict) or not state:
            return
        cancelled_at = m.datetime.now(m.timezone.utc).isoformat()
        applied_truth = m._applied_truth(run_dir, state)
        updated = dict(state)
        # Only known attempt containers are mutable cancellation state.  Do
        # not recursively rewrite arbitrary evidence payloads containing a
        # business-level status such as ``running``.
        for key in ('candidate_attempts', 'review_attempts', 'alignment_attempts',
                    'generation_attempts', 'selection_attempts', 'semantic_review_attempts'):
            if key in updated:
                updated[key] = m._close_attempt_records(updated[key], stage=stage,
                                                      cancelled_at=cancelled_at)
        selection = updated.get('capability_selection')
        if isinstance(selection, dict) and 'attempts' in selection:
            selection = dict(selection)
            selection['attempts'] = m._close_attempt_records(
                selection['attempts'], stage=stage, cancelled_at=cancelled_at)
            updated['capability_selection'] = selection
        # A late cancellation request must not rewrite a successfully applied
        # projection as if it had never happened. Keep the applied phase and add a
        # cancellation audit marker; only unfinished runs become cancelled.
        if not applied_truth:
            updated['phase'] = 'cancelled'
            updated['status'] = 'cancelled'
        else:
            updated['cancel_requested_after_apply'] = True
        updated['cancelled_action'] = action
        updated['cancelled_stage'] = stage
        updated['cancelled_at'] = cancelled_at
        m.atomic_json(path, updated)


def _touch_job(m, root: Path, job_id: str) -> None:
    """Refresh liveness without allowing a worker snapshot to overwrite state."""
    with m._job_lock(job_id):
        path = m.job_path(root, job_id)
        current = m.load_json(path, {})
        if not current or current.get('job_id') != job_id:
            return
        current['heartbeat_at'] = m.datetime.now(m.timezone.utc).isoformat()
        m.atomic_json(path, current)


def compact_error(m, value: str) -> str:
    try:
        payload = m.codec.strict_json_loads(value)
        if isinstance(payload, dict) and payload.get('reason'):
            details = [str(payload['reason'])]
            if payload.get('error_type'):
                details.append(f"error_type={payload['error_type']}")
            if payload.get('attempts_used') is not None and payload.get('attempt_limit') is not None:
                details.append(f"attempts={payload['attempts_used']}/{payload['attempt_limit']}")
            if payload.get('last_error'):
                details.append(f"last_error={str(payload['last_error'])[:320]}")
            value = '; '.join(details)
    except (ValueError, TypeError):
        pass
    lines = [line.strip() for line in str(value).splitlines() if line.strip()]
    return ' '.join((lines[-1:] or ['Planning failed']))[:320]


def job_path(m, root: Path, job_id: str) -> Path:
    if not m.re.fullmatch(r'planning-[0-9a-f]{32}', job_id):
        raise ValueError('Invalid planning job ID')
    return m.repo_path(root, (m.JOB_ROOT / job_id / 'job.json').as_posix())


def public_job(m, job: dict) -> dict:
    return {key: job.get(key) for key in (
        'job_id', 'action', 'status', 'stage', 'revision', 'message', 'count',
        'recoverable_stage', 'heartbeat_at', 'cancel_requested', 'cancel_requested_at',
    )}


def read_job(m, root: Path, job_id: str) -> dict:
    result = m.load_json(m.job_path(root, job_id), {})
    if result.get('job_id') != job_id:
        raise ValueError('Planning job is unavailable')
    return result
