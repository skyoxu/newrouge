"""Adoption review review runner identity."""

from __future__ import annotations

from pathlib import Path


def _official_review_runner_scripts(_owner):
    return ('codex_isolated_model_runner.py', 'gemini_isolated_model_runner.py')


def _governed_gemini_model(_owner, root):
    from _gemini_cli_protocol import FORBIDDEN_MODEL_ALIASES
    routing_path = None
    if _owner.os.environ.get('NEWROGUE_ALLOW_TEST_MODEL_OVERRIDE') == '1':
        override_path = str(_owner.os.environ.get('NEWROGUE_LLM_ROUTING_PATH') or '').strip()
        if override_path:
            routing_path = Path(override_path).resolve()
    if routing_path is None and root is not None:
        candidate_routing = Path(root) / 'docs/workflows/llm-routing.json'
        if candidate_routing.is_file():
            routing_path = candidate_routing.resolve()
    if routing_path is None:
        routing_path = (_owner._repo_root() / 'docs/workflows/llm-routing.json').resolve()
    _owner.require(routing_path.is_file(), 'governed llm-routing.json exists', str(routing_path))
    routing = _owner.codec.strict_json_loads(routing_path.read_bytes())
    plane_b = routing.get('plane_b') if type(routing) is dict else None
    runners = plane_b.get('runners') if type(plane_b) is dict else None
    gemini_cfg = runners.get('gemini') if type(runners) is dict else None
    model = str(gemini_cfg.get('model') or '').strip() if type(gemini_cfg) is dict else ''
    _owner.require(bool(model) and not any(ch.isspace() for ch in model) and model.casefold() not in FORBIDDEN_MODEL_ALIASES,
            'exact governed Plane B Gemini model in llm-routing.json', model)
    return model


def _expected_review_model(_owner, matched_provider, root):
    if matched_provider in ('google', 'gemini', 'gemini-cli'):
        return _owner._governed_gemini_model(root)
    return 'auto'


def _selected_review_runner_script(_owner, root):
    from _isolated_runner_registry import resolve_plane_b_runner
    raw_override = str(
        _owner.os.environ.get('NEWROGUE_PLANE_B_RUNNER')
        or _owner.os.environ.get('NEWROGUE_PLANE_B_PROVIDER')
        or ''
    ).strip()
    requested = {
        'auto': 'auto',
        'codex-cli': 'codex',
        'openai': 'codex',
        'gemini-cli': 'gemini',
        'google': 'gemini',
    }.get(raw_override.casefold(), raw_override) or None
    effective_env = dict(_owner.os.environ)
    if effective_env.get('NEWROGUE_ALLOW_TEST_MODEL_OVERRIDE') != '1':
        effective_env.pop('NEWROGUE_LLM_ROUTING_PATH', None)
    if root is not None and (Path(root) / 'docs/workflows/llm-routing.json').is_file():
        return resolve_plane_b_runner(Path(root), requested_runner=requested, env=effective_env).name
    if raw_override or str(effective_env.get('NEWROGUE_LLM_ROUTING_PATH') or '').strip():
        return resolve_plane_b_runner(_owner._repo_root(), requested_runner=requested, env=effective_env).name
    if root is None and (_owner._repo_root() / 'docs/workflows/llm-routing.json').is_file():
        return resolve_plane_b_runner(_owner._repo_root(), requested_runner=requested, env=effective_env).name
    return 'codex_isolated_model_runner.py'


def _review_required_environment(_owner, root):
    script_name = _owner._selected_review_runner_script(root)
    if script_name == 'gemini_isolated_model_runner.py':
        return {'NEWROGUE_CODEX_REASONING_EFFORT': 'high', 'NEWROGUE_GEMINI_REASONING_EFFORT': 'high'}
    return {'NEWROGUE_CODEX_REASONING_EFFORT': 'high'}


def _build_runner_command_for_workspace(_owner, workspace, script_name, *, prompt_name, output_name, schema_name):
    runner = _owner._script_file(script_name)
    return [_owner.sys.executable, '-B', str(runner), '--workspace', str(workspace),
            '--prompt-file', str(workspace / prompt_name), '--output', str(workspace / output_name),
            '--timeout-sec', '1800', '--output-schema', str(workspace / schema_name), '--model-request-budget', '1']


def _allowed_runner_commands_for_workspace(_owner, workspace, *, prompt_name, output_name, schema_name):
    return {
        'openai': _owner._build_runner_command_for_workspace(
            workspace, 'codex_isolated_model_runner.py',
            prompt_name=prompt_name, output_name=output_name, schema_name=schema_name),
        'google': _owner._build_runner_command_for_workspace(
            workspace, 'gemini_isolated_model_runner.py',
            prompt_name=prompt_name, output_name=output_name, schema_name=schema_name),
    }


def segment_runner_command(_owner, root, operation_id, segment_id):
    home = _owner.location(operation_id)
    workspace = _owner.path(root, f'{home}/s/{segment_id}/w')
    return _owner._build_runner_command_for_workspace(
        workspace, _owner._selected_review_runner_script(root),
        prompt_name='p.txt', output_name='o.json', schema_name='s.json')


def prepared_review_response(_owner, root, operation_id, subject, flags):
    home = _owner.location(operation_id)
    if not _owner.segmented_adoption_required(subject):
        return {
            'status': 'review_prepared',
            'operation_id': operation_id,
            'subject_ref': home + '/subject.json',
            'subject_digest': _owner.codec.canonical_digest(subject),
            'workspace': home + '/w',
            'machine_preservation': _owner.machine_mode(subject),
            'semantic_execution_required': _owner.machine_mode(subject) is None,
            'runner_command': _owner.runner_command(root, operation_id),
            'required_environment': _owner._review_required_environment(root),
            'execution_capture_ref': home + '/execution.json',
            'model_dispatched': False,
            **flags,
        }
    plan = _owner.build_segmented_adoption_plan(subject)
    _owner._assert_segmented_adoption_path_capacity(root, operation_id, plan)
    seg_rows = [
        {
            'segment_id': seg['segment_id'],
            'ordinal': seg['ordinal'],
            'workspace': f"{home}/s/{seg['segment_id']}/w",
            'runner_command': _owner.segment_runner_command(root, operation_id, seg['segment_id']),
            'execution_capture_ref': f"{home}/s/{seg['segment_id']}/exec.json",
            'request_ref': f"{home}/s/{seg['segment_id']}/req.txt",
            'request_bytes': len(seg['request_bytes']),
            'required_checks': seg['required_checks'],
        }
        for seg in plan['segments']
    ]
    return {
        'status': 'review_prepared',
        'operation_id': operation_id,
        'subject_ref': home + '/subject.json',
        'subject_digest': _owner.codec.canonical_digest(subject),
        'segmented_review': True,
        'plan_ref': home + '/segmented-plan.json',
        'plan_digest': plan['plan_digest'],
        'segment_count': len(seg_rows),
        'segments': seg_rows,
        'segment_runner_commands': [row['runner_command'] for row in seg_rows],
        'workspace': seg_rows[0]['workspace'],
        'machine_preservation': None,
        'semantic_execution_required': True,
        'runner_command': seg_rows[0]['runner_command'],
        'required_environment': _owner._review_required_environment(root),
        'execution_capture_ref': seg_rows[0]['execution_capture_ref'],
        'model_dispatched': False,
        **flags,
    }
