"""Create, resume, and invoke planning jobs."""

from __future__ import annotations

from pathlib import Path


def _resume_planning_job(m, root, action, pointer, manifest, current_capability_id,
                         current_capability_hash):
    if pointer.get('job_id'):
        prior = m.read_job(root, pointer['job_id'])
        same_capability = action != 'mvg' or (
            prior.get('checkout_job_id') == current_capability_id and
            prior.get('capabilities_sha256') == current_capability_hash
        )
        if (prior.get('manifest') == manifest and same_capability
                and (action != 'mvg' or m._mvg_epoch_current(root, prior))
                and m._planning_input_fresh(root, prior)):
            # Resume interrupted planner stages, but never keep retrying a
            # prepare failure that happened before the planner created its
            # durable run state (for example, Git could not create the worktree).
            family = 'capability-planning' if action == 'capability' else 'mvg-planning'
            run_state = m.execution_root(root, prior) / 'logs/ci' / family / prior['job_id'] / 'run.json'
            # A failed generation run may have exhausted all candidate retry
            # slots under an older runner (for example OpenAI API).  Reusing
            # it after the runner configuration changes leaves no slot for the
            # current runner and reports an empty error.  Prepare failures are
            # still resumable because they have not consumed model attempts.
            if prior.get('status') == 'failed' and prior.get('stage') == 'generate':
                # Resume an interrupted run only when it persisted at least
                # one reusable candidate.  A run whose candidates all failed
                # must start fresh so a changed runner gets new retry slots.
                state = m.load_json(run_state, {}) if run_state.is_file() else {}
                if action == 'mvg' and state.get('selection_block_reason') == 'run_blocked_budget_exhausted':
                    # Explicit recovery retains the ended run and its receipts.
                    # A fresh page action intentionally bypasses this pointer.
                    return prior
                if action == 'mvg':
                    reusable = bool(m._mvg_valid_candidates(run_state.parent, state))
                    if state.get('generation_strategy') == 'capability-local-selection.v1':
                        try:
                            from _mvg_capability_selection import recovery_available
                            checkout = m.execution_root(root, prior)
                            # Current admissions and the selected prefix are
                            # independent recovery assets; never lose a valid
                            # prefix because this scope has no admitted slot.
                            reusable = recovery_available(checkout, run_state.parent, state)
                        except (OSError, ValueError, KeyError, TypeError, AttributeError):
                            reusable = False
                else:
                    candidates = state.get('candidate_attempts') or {}
                    reusable = any(
                        isinstance(row, dict) and row.get('final_meta')
                        for row in candidates.values()
                    )
                if not reusable:
                    pass
                else:
                    return prior
            elif prior.get('status') != 'failed' or run_state.is_file():
                return prior
    return None


def create_job(m, root: Path, action: str, manifest: str | None, *, fresh: bool) -> dict:
    if action not in ('capability', 'mvg'):
        raise ValueError('Unknown planning action')
    revision = m.workspace_revision(root)
    if action == 'mvg':
        manifest = manifest or 'docs/testing/mvg/m1-full.json'
        if not m.re.fullmatch(r'docs/testing/mvg/[A-Za-z0-9][A-Za-z0-9_.-]*\.json', manifest):
            raise ValueError('Choose a repository MVG manifest')
        existing = set(m.git(root, 'ls-files').splitlines())
        if manifest not in existing and manifest != 'docs/testing/mvg/m1-full.json':
            prior = m.selected_result(root, 'mvg')
            if not prior or prior.get('manifest') != manifest:
                raise ValueError('Selected manifest is not in the local workspace or an owned generated result')
    current_capability = m.selected_result(root, 'capability') if action == 'mvg' else None
    current_capability_id = current_capability.get('job_id') if current_capability else None
    current_capability_hash = current_capability.get('output_hashes', {}).get(
        'docs/planning/semantic-topology/capabilities.v1.json') if current_capability else None
    # A committed main topology may be the selected Capability source even
    # when no page-generated parent job exists. Bind its exact bytes so the
    # planner still has a durable identity without inventing a parent job.
    capability_rel = 'docs/planning/semantic-topology/capabilities.v1.json'
    if action == 'mvg' and not current_capability_hash:
        capability_file = root / capability_rel
        if capability_file.is_file() and capability_rel in set(m.git(root, 'ls-files').splitlines()):
            current_capability_hash = m.normalized_file_sha(capability_file)
    # Continue the same persisted attempt after a disconnect/restart. Reusing a
    # terminal result also avoids silently paying for another identical review.
    # A user-initiated page action always requests a fresh generation. Explicit
    # operator recovery may still resume a durable run independently of clicks.
    pointer = {} if fresh else m.load_json(root / m.JOB_ROOT / f'{action}-attempt.json', {})
    prior = _resume_planning_job(m, root, action, pointer, manifest, current_capability_id, current_capability_hash)
    if prior is not None:
        return prior
    job_id = 'planning-' + m.uuid.uuid4().hex
    job = {'schema_version': 'newrouge.knowledge-planning-job.v1', 'job_id': job_id,
           'action': action, 'revision': revision, 'manifest': manifest, 'stage': 'prepare',
           'status': 'queued', 'created_at': m.datetime.now(m.timezone.utc).isoformat(),
           'message': f'Queued {action} generation from local workspace {revision[:12]}'}
    if action == 'mvg':
        from _mvg_capability_recovery import registry
        job['mvg_epoch'] = registry(root)['epoch']
        capability = current_capability
        if capability:
            job['checkout_job_id'] = capability['job_id']
        if current_capability_hash:
            job['capabilities_sha256'] = current_capability_hash
    m.atomic_json(m.job_path(root, job_id), job)
    m.atomic_json(root / m.JOB_ROOT / f'{action}-attempt.json', {'job_id': job_id})
    return job


def invoke(m, checkout: Path, script: str, arguments: list[str], log: Path) -> dict:
    command = [m.sys.executable, str(m.Path(m.__file__).with_name(script)), '--repo-root', str(checkout), *arguments]
    # Planners retain their original per-attempt/time gates and process cleanup.
    # No outer timeout abandons a still-active model child or resets its budget.
    # The planner emits JSON with human-readable (possibly non-ASCII) reasons.
    # A redirected Windows stdout otherwise uses the active code page even
    # though the log file itself is opened as UTF-8, producing mixed/invalid
    # bytes when the log is read back below.
    child_env = {
        **m.os.environ,
        'PYTHONUNBUFFERED': '1',
        'PYTHONIOENCODING': 'utf-8',
    }
    recovery_binding = m.load_json(checkout / 'logs/ci/mvg-recovery-store.json', {})
    if script == 'plan_mvg.py' and recovery_binding:
        child_env.update(SC_MVG_RECOVERY_ROOT=recovery_binding['store'],
                         SC_MVG_RECOVERY_EPOCH=str(recovery_binding['epoch']))
    with log.open('w', encoding='utf-8', newline='\n') as output:
        process = m.subprocess.Popen(command, cwd=checkout, stdout=output, stderr=m.subprocess.STDOUT,
                                   text=True, encoding='utf-8', env=child_env)
        last_heartbeat = 0.0
        while process.poll() is None:
            context = m._ACTIVE_JOB_CONTEXT.get()
            if context and m._cancel_requested(*context):
                m._terminate_process_tree(process)
                process.wait(timeout=15)
                raise m.PlanningCancelled('Planning cancelled by operator')
            if context and m.time.monotonic() - last_heartbeat >= 2.0:
                m._touch_job(*context)
                last_heartbeat = m.time.monotonic()
            m.time.sleep(0.2)
        result = process
    text = log.read_text(encoding='utf-8')
    if result.returncode:
        raise ValueError(m.compact_error(text))
    try:
        # Current planners print one complete JSON result, not log chatter.
        return m.codec.strict_json_loads(text)
    except ValueError as exc:
        raise ValueError('Planning stage returned an invalid result') from exc
