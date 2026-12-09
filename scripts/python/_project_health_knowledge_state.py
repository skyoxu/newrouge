"""Read project-health eligibility, runtime results, and status."""

from __future__ import annotations

from pathlib import Path


def apply_runtime_eligibility(m, state: dict) -> None:
    source = state.get('sources', {}).get('.taskmaster/tasks/tasks_gameplay.json')
    rows = m.codec.strict_json_loads(source) if isinstance(source, str) else []
    eligible = set()
    for row in rows:
        combined = m.json.dumps({'test_refs': row.get('test_refs', []),
                               'acceptance': row.get('acceptance', row.get('acceptance_criteria', [])),
                               'test_strategy': row.get('testStrategy', row.get('test_strategy', []))},
                              ensure_ascii=False).replace('\\\\', '/')
        refs = m.re.findall(r'Tests\.Godot/[A-Za-z0-9_./-]+', combined)
        if any(ref.rstrip('.,;/') in state.get('sources', {}) or
               any(path.startswith(ref.rstrip('.,;/') + '/') for path in state.get('sources', {}))
               for ref in refs):
            eligible.add(str(row.get('taskmaster_id')))
    for detail in state.get('tasks', []):
        detail['godot']['runtime_eligible'] = str(detail['task']['id']) in eligible


def apply_runtime_results(m, root: Path, state: dict) -> None:
    m.apply_runtime_eligibility(state)
    workspace_index = m.base_dir(root) / 'runtime/workspace-latest.json'
    if workspace_index.exists():
        workspace = m.read_json(workspace_index)
        if workspace.get('verification_mode') == 'workspace':
            by_task = {str(row.get('task_id')): row for row in workspace.get('tasks', [])}
            for detail in state.get('tasks', []):
                detail['godot']['workspace_evidence'] = by_task.get(str(detail['task']['id']))
    path = m.base_dir(root) / 'runtime' / 'latest.json'
    if not path.exists():
        return
    runtime = m.read_json(path)
    if runtime.get('source_revision') != state.get('revision'):
        return
    by_id = {str(row.get('task_id')): row for row in runtime.get('tasks', [])}
    for detail in state.get('tasks', []):
        evidence = by_id.get(str(detail['task']['id']))
        if not evidence:
            detail['godot']['runtime_status'] = 'runtime_unverified'
            continue
        required = {'task_id', 'source_revision', 'test_refs', 'scenes', 'status',
                    'started_at', 'finished_at', 'evidence_path'}
        evidence_file_matches = False
        try:
            evidence_path = m.safe_file(root, evidence.get('evidence_path', ''))
            runtime_root = (m.base_dir(root) / 'runtime').resolve()
            evidence_path.resolve().relative_to(runtime_root)
            evidence_file_matches = evidence_path.is_file() and m.read_json(evidence_path) == evidence
        except (ValueError, OSError, TypeError, m.codec.CodecError):
            pass
        detail['godot']['runtime_evidence'] = evidence
        verified = (evidence.get('verification_mode', 'main') == 'main'
                    and required <= evidence.keys() and evidence.get('status') == 'passed'
                    and evidence.get('source_revision') == state.get('revision')
                    and bool(evidence.get('test_refs'))
                    and all(m.re.fullmatch(r'Tests\.Godot/[A-Za-z0-9_./-]+', str(ref))
                            and '..' not in m.PurePosixPath(str(ref)).parts for ref in evidence['test_refs'])
                    and evidence_file_matches)
        detail['godot']['runtime_verified'] = verified
        detail['godot']['runtime_status'] = ('runtime_verified' if verified
                                                else evidence.get('status', 'runtime_unverified'))
        if verified:
            detail['godot']['status'] = 'runtime_verified'
        elif evidence.get('status') == 'failed' and detail['godot']['status'] == 'static_attached':
            detail['godot']['status'] = 'runtime_failed_static_attached'


def status(m, root: Path, state: dict) -> dict:
    if state.get('tasks'):
        state['summary'] = m.task_summary(state['tasks'])
    result = {key: state.get(key) for key in ('schema_version', 'revision', 'scanned_at', 'branch',
                                              'summary', 'gdd_files', 'publication', 'config')}
    graph = state.get('scene_graph', {})
    result['scene_graph'] = {
        'main_scene': graph.get('main_scene'),
        'nodes': len(graph.get('nodes', {})),
        'confirmed_reachable': sum(1 for n in graph.get('nodes', {}).values() if n.get('classification') == 'confirmed-reachable'),
        'diagnostics': len(graph.get('diagnostics', [])),
    }
    runtime_path = m.base_dir(root) / 'runtime' / 'latest.json'
    if runtime_path.exists():
        runtime = m.read_json(runtime_path)
        if runtime.get('source_revision') == state.get('revision'):
            result['runtime'] = runtime.get('summary', {})
        else:
            result['runtime'] = {'total': 0, 'runtime_verified': 0, 'runtime_failed': 0,
                                 'stale': True, 'reason': 'Runtime evidence belongs to another scan revision'}
    else:
        result['runtime'] = {'total': 0, 'runtime_verified': 0, 'runtime_failed': 0}
    result['b_route_identity'] = m.b_route_identity(root)
    return result


def b_route_identity(m, root: Path, task_id: str | None) -> dict:
    """Additive read-only B-route identity; never refreshes or publishes Knowledge."""
    try:
        from _b_route_knowledge_projection import identity_summary
        return identity_summary(root, task_id=task_id)
    except Exception as exc:
        return {'b_route_projection_available': False, 'read_only': True,
                'implicit_global_refresh_performed': False, 'reason': str(exc)[:300]}
