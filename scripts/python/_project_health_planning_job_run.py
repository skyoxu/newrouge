"""Run each job stage and publish its guarded local result."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace


def _prepare_runner(m, context):
    m.update_job(context.root, context.job, status='running',
               message=f'Generating {context.action} from local workspace {context.job["revision"][:12]}',
               owner_pid=m.os.getpid())
    derived_source = None
    if context.action == 'mvg' and context.job.get('checkout_job_id'):
        parent = m.read_job(context.root, context.job['checkout_job_id'])
        derived_source = m.execution_root(context.root, parent)
    m.prepare_checkout(context.root, context.checkout, context.job['revision'], derived_source=derived_source)
    if context.action == 'mvg':
        from _mvg_capability_recovery import store_root
        if not m._mvg_epoch_current(context.root, context.job):
            raise ValueError('MVG generation was cleared; start a new job')
        m.atomic_json(context.checkout / 'logs/ci/mvg-recovery-store.json', {
            'store': str(store_root(context.root)), 'epoch': context.job.get('mvg_epoch', 0)})
    m.validate_checkout(context.root, context.checkout, context.job['revision'])
    if context.action == 'mvg' and context.job.get('capabilities_sha256'):
        prepared_index = (context.checkout / 'logs/ci/mvg-planning' / context.run_id / 'analysis-input' /
                          'analysis-index.json')
        if prepared_index.is_file():
            m.validate_mvg_capability_binding(context.root, context.checkout, context.job)
    runner = m.capability_runner_path() if context.action == 'capability' else m.runner_path()
    task_args = [value for tid in m.task_scope(context.checkout) for value in ('--task-id', tid)]
    script = 'plan_capabilities.py' if context.action == 'capability' else 'plan_mvg.py'
    stages = ['prepare', 'generate', 'review', 'align', 'apply'] if context.action == 'capability' else ['prepare', 'generate', 'review', 'validate', 'apply']
    return runner, task_args, script, stages



def _run_job_stages(m, context, runner, task_args, script, stages):
    for stage in stages[stages.index(context.job['stage']):]:
        context.stage = stage
        if m._cancel_requested(context.root, context.run_id):
            raise m.PlanningCancelled('Planning cancelled by operator')
        if context.action == 'mvg' and not m._mvg_epoch_current(context.root, context.job):
            raise ValueError('MVG generation was cleared; start a new job')
        context.invoked_stage = None
        m.validate_checkout(context.root, context.checkout, context.job['revision'])
        context.job['stage'] = stage
        m.update_job(context.root, context.job, stage=stage)
        args = [stage, '--run-id', context.run_id]
        if stage == 'prepare':
            args += task_args
            if context.action == 'mvg':
                args += ['--capabilities', f'{m.TOPOLOGY_ROOT}/capabilities.v1.json', '--manifest', context.job['manifest']]
        elif stage in ('generate', 'review', 'align'):
            if context.action == 'mvg' and stage == 'generate':
                args += ['--llm-backend', m.mvg_backend()]
            else:
                args += ['--runner', str(runner)]
        elif stage == 'apply':
            args += ['--confirm']
            if context.action == 'capability':
                # The align stage is LLM-reviewed. Apply must consume
                # that exact reviewed artifact instead of rebuilding the
                # unresolved deterministic preview from the candidate.
                args += ['--alignment-override',
                         f'logs/ci/capability-planning/{context.run_id}/alignment-preview.json']
        run_state = context.checkout / 'logs/ci' / ('capability-planning' if context.action == 'capability' else 'mvg-planning') / context.run_id / 'run.json'
        if stage == 'prepare' and run_state.is_file():
            continue
        context.invoked_stage = stage
        context_token = m._ACTIVE_JOB_CONTEXT.set((context.root, context.run_id))
        try:
            result = m.invoke(context.checkout, script, args, context.directory / f'{stage}.log')
        finally:
            m._ACTIVE_JOB_CONTEXT.reset(context_token)
        # Cancellation may arrive while the child is returning.  Check it
        # before accepting the stage result so a late request cannot race
        # into a completed publication.
        if m._cancel_requested(context.root, context.run_id):
            raise m.PlanningCancelled('Planning cancelled before stage result acceptance')
        if context.action == 'mvg' and stage == 'prepare' and context.job.get('capabilities_sha256'):
            m.validate_mvg_capability_binding(context.root, context.checkout, context.job)
        if result.get('status') in ('blocked', 'failed') or result.get('formal_applicable') is False:
            errors = result.get('errors') or result.get('formal_blockers') or []
            raise ValueError(result.get('reason') or '; '.join(str(error) for error in errors[:3]) or 'Planning stage blocked')
        if stage == 'review' and result.get('status') == 'no_valid_winner':
            raise ValueError('Capability review found no valid winner; inspect the retained review')
        if stage == 'align' and result.get('resolved') is not True:
            raise ValueError('Capability ID alignment needs explicit reviewed decisions; existing data is preserved')
        if context.action == 'capability' and stage == 'apply':
            # Apply updates the derived Capability projection inside the
            # isolated checkout. Refresh Chapter 5 Knowledge before
            # publishing the planning result so workspace consumers and
            # the subsequent MVG job see the same selected bytes.
            context.job['knowledge_refresh'] = m._refresh_capability_knowledge(context.root, context.checkout, context.job)
        m.update_job(context.root, context.job)


def _publish_job(m, context):
    if m._cancel_requested(context.root, context.run_id):
        raise m.PlanningCancelled('Planning cancelled before publication')
    m.validate_checkout(context.root, context.checkout, context.job['revision'])
    result = m.build_result(context.checkout, context.job)
    if context.action == 'capability':
        result['knowledge_refresh'] = context.job.get('knowledge_refresh')
    if m._cancel_requested(context.root, context.run_id):
        raise m.PlanningCancelled('Planning cancelled before result write')
    if not m._write_result_if_not_cancelled(context.root, context.job, result):
        raise m.PlanningCancelled('Planning cancelled before result publication')
    owned_paths = set(m.git(context.checkout, 'diff', '--name-only', 'HEAD').splitlines())
    # Formal planning outputs are intentionally ignored by Git. Keep their
    # hashes in the local job record so a tampered generated result is still
    # rejected without making the files repository authority.
    if context.action == 'capability':
        owned_paths.update({
            'docs/planning/semantic-topology/capabilities.v1.json',
            'docs/planning/semantic-topology/capability-selection.v1.json',
            'docs/planning/semantic-topology/topology-edges.v1.json',
            'docs/planning/semantic-topology/topology-manifest.v1.json',
        })
    elif context.job.get('manifest'):
        owned_paths.add(str(context.job['manifest']).replace('\\', '/'))
    owned = {
        path: m.file_sha(context.checkout / path) for path in sorted(owned_paths)
        if (context.checkout / path).is_file()
    }
    context.job['input_identity_sha256'] = m.load_json(
        context.checkout / 'logs/ci' / ('capability-planning' if context.action == 'capability' else 'mvg-planning') /
        context.job['job_id'] / 'analysis-input/analysis-index.json', {}
    ).get('analysis_identity_sha256')
    context.job['output_hashes'] = owned
    context.job['result_sha256'] = m.file_sha(context.directory / 'result.json')
    context.job['count'] = len(result['topology']['nodes']['capabilities']) if context.action == 'capability' else len(next(
        row['flows'] for row in result['overview']['manifests'] if row['path'] == context.job['manifest']))
    context.job.pop('recoverable_stage', None)
    if m._cancel_requested(context.root, context.run_id):
        raise m.PlanningCancelled('Planning cancelled before completion')
    context.job.update(status='completed', stage='complete', message=f'{context.action.title()} generated: {context.job["count"]} '
               + ('capabilities' if context.action == 'capability' else 'flows') +
               f' · local workspace {context.job["revision"][:12]} · local planning result')
    m.update_job(context.root, context.job)
    if context.action == 'mvg' and not m._mvg_epoch_current(context.root, context.job):
        raise ValueError('MVG generation was cleared before publication')
    if not m._publish_latest_if_not_cancelled(context.root, context.job):
        raise m.PlanningCancelled('Planning cancelled before latest pointer publication')



def _record_job_failure(m, context, exc):
    error = m.compact_error(str(exc))
    recovery_stage = (
        m._capability_recovery_stage(context.root, context.checkout, context.job, context.stage)
        if context.invoked_stage is not None and context.invoked_stage == context.stage
        else None
    )
    if isinstance(exc, m.PlanningCancelled) or m._cancel_requested(context.root, context.run_id):
        run_dir = context.checkout / 'logs/ci' / (
            'capability-planning' if context.action == 'capability' else 'mvg-planning'
        ) / context.run_id
        try:
            m._mark_run_cancelled(run_dir, action=context.action, stage=context.stage)
        except (OSError, ValueError, TypeError, m.json.JSONDecodeError):
            # The HTTP job must still reach a terminal cancelled state if
            # a very early cancellation happened before run.json existed.
            pass
        context.job.pop('recoverable_stage', None)
        context.job.update(status='cancelled', stage=context.stage,
                   message=f'{context.action.title()} planning cancelled during {context.stage}')
    elif recovery_stage:
        context.job.update(
            status='recoverable',
            stage=recovery_stage,
            recoverable_stage=recovery_stage,
            message=(
                f'Capability {recovery_stage} needs retry '
                f'(durable planning evidence preserved): {error}'
            ),
        )
    else:
        context.job.pop('recoverable_stage', None)
        context.job.update(status='failed', message=f'{context.action.title()} failed ({context.stage}): {error}')
    m.update_job(context.root, context.job)


def run_job(m, root: Path, job: dict) -> dict:
    directory = m.job_path(root, job['job_id']).parent
    checkout = m.execution_root(root, job)
    stage, action = job['stage'], job['action']
    run_id = job['job_id']

    context = SimpleNamespace(stage=stage, invoked_stage=None, root=root, checkout=checkout, job=job,
                              directory=directory, action=action, run_id=run_id)
    try:
        runner, task_args, script, stages = _prepare_runner(m, context)
        _run_job_stages(m, context, runner, task_args, script, stages)
        context.invoked_stage = None
        context.stage = "publish"
        _publish_job(m, context)
    except Exception as exc:
        _record_job_failure(m, context, exc)
    return m.public_job(job)
