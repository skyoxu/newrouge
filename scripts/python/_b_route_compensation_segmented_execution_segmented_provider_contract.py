"""Segmented provider contract."""

from __future__ import annotations

def _official_runner(_owner, runner, *, root):
    from _isolated_runner_registry import is_official_isolated_runner_name, resolve_plane_b_runner
    if runner is None:
        selected_name = _owner.review._selected_review_runner_script(root)
        candidate = _owner.Path(_owner.__file__).with_name(selected_name)
    else:
        candidate = _owner.Path(runner)
        if not candidate.is_absolute() and candidate.parent == _owner.Path('.'):
            repo_root = _owner.Path(root) if root is not None and (_owner.Path(root) / 'docs/workflows/llm-routing.json').is_file() else _owner.Path(_owner.__file__).resolve().parents[2]
            effective_env = dict(_owner.os.environ)
            if effective_env.get('NEWROGUE_ALLOW_TEST_MODEL_OVERRIDE') != '1':
                effective_env.pop('NEWROGUE_LLM_ROUTING_PATH', None)
            candidate = resolve_plane_b_runner(repo_root, requested_runner=str(runner), env=effective_env)
    _owner.need(is_official_isolated_runner_name(candidate.name), 'official isolated Plane B runner script')
    return _owner.Path(_owner.__file__).with_name(candidate.name)


def _provider_ok(_owner, runner_name, provider):
    if runner_name == 'gemini_isolated_model_runner.py':
        return provider in {'google', 'gemini', 'gemini-cli'}
    return runner_name == 'codex_isolated_model_runner.py' and provider == 'openai'


def _expected_node_model(_owner, runner_name, root):
    if runner_name == 'gemini_isolated_model_runner.py':
        return _owner.review._governed_gemini_model(root)
    return 'auto'


def _command(_owner, workspace, runner, *, root):
    selected = _owner._official_runner(runner, root=root)
    return [*_owner._runner_prefix(selected,suppress_bytecode=True),'--workspace',str(workspace),
        '--prompt-file',str(workspace/'prompt.txt'),'--output',str(workspace/'output.json'),
        '--timeout-sec',str(_owner.TIMEOUT),'--output-schema',str(workspace/'schema.json'),'--model-request-budget','1']


def _verdict(_owner, value, schema, node):
    import jsonschema
    _owner.need(not list(jsonschema.Draft202012Validator(schema).iter_errors(value)),'exact node verdict/schema')
    rows=value['checks'];blocked=[r['rationale'] for r in rows if r['verdict']=='blocked']
    _owner.need(sorted(r['id'] for r in rows)==node['check_ids'] and len({r['id'] for r in rows})==len(rows)
        and all(r['rationale'].strip() for r in rows),'complete substantive node check accounting')
    _owner.need(len(value['findings'])==len(set(value['findings'])) and set(value['findings'])==set(blocked)
        and (value['verdict']=='blocked')==bool(blocked),'exact blocked node findings')
    _owner.need(not blocked and value['verdict']=='approved','no unresolved node findings')
