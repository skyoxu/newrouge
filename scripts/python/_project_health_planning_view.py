"""Expose progress and the selected planning view."""

from __future__ import annotations

from pathlib import Path


def generated_view(m, root: Path, action: str) -> dict | None:
    job = m.selected_result(root, action)
    if not job:
        return None
    checkout = m.execution_root(root, job)
    m.validate_checkout(root, checkout, job['revision'])
    for path, expected in job.get('output_hashes', {}).items():
        if m.file_sha(m.repo_path(checkout, path)) != expected and not m._derived_output_is_current(root, job, path):
            raise ValueError('Generated planning output changed; retained main data is preserved')
    result = m.load_json(m.job_path(root, job['job_id']).parent / 'result.json')
    return result['topology' if action == 'capability' else 'overview']


def _mvg_epoch_current(m, root: Path, job: dict) -> bool:
    from _mvg_capability_recovery import registry
    return job.get('mvg_epoch', 0) == registry(root)['epoch']


def mvg_progress(m, root: Path) -> dict:
    """Current-epoch committed state survives failed jobs and server restart."""
    from _mvg_capability_recovery import registry, progress
    epoch = registry(root)['epoch']
    empty = {'epoch': epoch, 'completed': 0, 'total': 0, 'items': [],
             'status': 'partial_planning', 'runtime_verified': False}
    pointer = m.load_json(root / m.JOB_ROOT / 'mvg-attempt.json', {})
    if not pointer.get('job_id'):
        return empty
    job = m.read_job(root, pointer['job_id'])
    if job.get('action') != 'mvg' or not m._mvg_epoch_current(root, job):
        return empty
    checkout = m.execution_root(root, job)
    run_dir = checkout / 'logs/ci/mvg-planning' / job['job_id']
    state = m.load_json(run_dir / 'run.json', {})
    if not state.get('capability_selection') or not state.get('recovery'):
        return {**empty, 'job_status': job['status'], 'current': None}
    try:
        return {**progress(checkout, run_dir, state), 'job_status': job['status'],
                'manifest': job.get('manifest'), 'planning_result': True}
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        return {**empty, 'job_status': job['status'], 'reason': m.compact_error(str(exc))}


def planning_source(m, root: Path, job_id: str, path: str) -> dict:
    job = m.read_job(root, job_id)
    selected = m.selected_result(root, 'capability')
    if job['action'] != 'capability' or not selected or selected.get('job_id') != job_id:
        raise ValueError('Generated topology changed; refresh before reading source')
    topology = m.generated_view(root, 'capability')
    if path not in {row['source_path'] for row in topology['nodes']['source_blocks']}:
        raise ValueError('Source is not in the generated topology')
    checkout = m.execution_root(root, job)
    source = m.repo_path(checkout, path)
    if not source.is_file():
        raise ValueError('Source is not present in the generated local planning checkout')
    return {'path': path, 'revision': job['revision'], 'content': source.read_text(encoding='utf-8-sig')}
