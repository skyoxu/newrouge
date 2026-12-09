"""Segmented runtime runner transport checks."""

from __future__ import annotations

from pathlib import Path


def _source_runner_scope(_owner, root, runner, source):
    _owner.verify_candidate_context(root, source)
    runner_name = Path(runner).name
    _owner.require(_owner._is_official_runner_script(runner_name), 'exact_source_bound_official_runner')
    expected = Path(source._policy['source_root']) / 'scripts/python' / runner_name
    _owner.require(Path(runner).absolute() == expected, 'exact_source_bound_official_runner')
    token = _owner._RunnerTransport(_owner._SEAL)
    facts = {'source': source, 'launches': [], 'closed': False, 'data': None}
    _owner._TRANSPORTS[token] = facts
    bootstrap = _owner._model_bootstrap(source, runner_name)
    prior = _owner.subprocess.Popen
    def launch(command, *args, **kwargs):
        _owner.require(type(command) in {list, tuple} and all(type(x) is str for x in command)
            and not kwargs.get('shell') and 'executable' not in kwargs, 'source_runner_explicit_argv')
        logical = list(command)
        _owner.require(logical[:3] == [_owner.sys.executable, '-B', str(expected)] and len(logical) >= 4
            and not facts['launches'], 'one_exact_official_runner_launch')
        actual = [_owner.sys.executable, '-I', '-S', '-B', '-c', bootstrap, *logical[3:]]
        _owner.require(len(_owner.subprocess.list2cmdline(actual)) < 30000, 'bounded_source_runner_commandline')
        record = {'logical_argv': logical, 'transport_argv': actual,
            'source_pins': _owner.deepcopy(source._policy['model_source_files']),
            'bootstrap_raw_digest': _owner.codec.raw_digest(bootstrap.encode('utf-8')), 'child_pid': None}
        facts['launches'].append(record)
        child = prior(actual, *args, **kwargs)
        record['child_pid'] = child.pid
        return child
    try:
        _owner.subprocess.Popen = launch
        yield token
    finally:
        _owner.subprocess.Popen = prior
        # Restore before original source/current metadata children may spawn.
        _owner.verify_candidate_context(root, source)
        _owner.require(len(facts['launches']) == 1 and type(facts['launches'][0]['child_pid']) is int, 'actual_runner_started_once')
        facts['data'] = _owner.wire({'schema_version': 'newrouge.b-route-segmented-runner-transport.v1', **facts['launches'][0]})
        facts['launches'] = []
        facts['closed'] = True


def source_only_runner(_owner, root, runner):
    active = _owner._ACTIVE.get()
    _owner.require(active is not None and active['root'] == Path(root).absolute(), 'verified_action_before_runner')
    return _owner._source_runner_scope(root, runner, active['source'])


def verify_runner_transport(_owner, root, token, *, logical_command):
    _owner.require(type(token) is _owner._RunnerTransport and token.seal is _owner._SEAL and token in _owner._TRANSPORTS and _owner._TRANSPORTS[token]['closed'],
        'original_closed_runner_transport_token')
    _owner.verify_candidate_context(root, _owner._TRANSPORTS[token]['source'])
    data = token._data()
    _owner.require(data['logical_argv'] == list(logical_command) and type(data['child_pid']) is int and data['child_pid'] > 0,
        'actual_transport_matches_original_logical_command')
    return data


def replay_runner_transport(_owner, root, provenance, *, logical_command):
    """Cold replay of the host-captured actual transport; never an OS0 factory."""
    active = _owner._ACTIVE.get()
    _owner.require(active is not None, 'fresh_action_before_transport_replay')
    _owner.closed(provenance, ('schema_version', 'logical_argv', 'transport_argv', 'source_pins', 'bootstrap_raw_digest', 'child_pid'),
        'closed_actual_runner_transport')
    source = active['source']
    _owner.verify_candidate_context(root, source)
    logical = list(logical_command)
    runner_name = Path(logical[2]).name if len(logical) >= 3 else ''
    _owner.require(_owner._is_official_runner_script(runner_name), 'exact_original_source_transport_replay')
    code = _owner._model_bootstrap(source, runner_name)
    expected_runner = Path(source._policy['source_root']) / 'scripts/python' / runner_name
    _owner.require(logical[:3] == [_owner.sys.executable, '-B', str(expected_runner)]
        and provenance['schema_version'] == 'newrouge.b-route-segmented-runner-transport.v1'
        and provenance['logical_argv'] == logical
        and provenance['transport_argv'] == [_owner.sys.executable, '-I', '-S', '-B', '-c', code, *logical[3:]]
        and provenance['source_pins'] == source._policy['model_source_files']
        and provenance['bootstrap_raw_digest'] == _owner.codec.raw_digest(code.encode('utf-8'))
        and type(provenance['child_pid']) is int and provenance['child_pid'] > 0, 'exact_original_source_transport_replay')


def _run_identity(_owner, source, plan, description):
    profile, limit, _ = _owner.PROFILE[plan['planner']]
    candidates = source['domain']['manifest']['candidates']
    # Original native budget slots are stable across new run IDs/business IDs.
    lineages = {row['label']: 'candidate-' + str(n + 1) for n, row in enumerate(candidates)}
    runner_script = ('gemini_isolated_model_runner.py'
        if 'scripts/python/gemini_isolated_model_runner.py' in source._policy.get('model_source_files', {})
        else 'codex_isolated_model_runner.py')
    runner = Path(source._policy['source_root']) / 'scripts/python' / runner_script
    return {'schema_version': 'newrouge.b-route-segmented-runtime-identity.v1',
        'protocol': _owner._core().PROTOCOL, 'plan_digest': plan['plan_digest'], 'native_profile_budget_source': profile,
        'source_policy': source._policy, 'host_input_identity': source['frozen']['input_identity'],
        'candidate_lineages': lineages, 'original_candidates': _owner.deepcopy(candidates),
        'runner': {'path': str(runner), 'raw_digest': _owner.codec.raw_digest(runner.read_bytes()), 'description': _owner.deepcopy(description)},
        'limits': {'native_requests': limit, 'candidate_requests': 64, 'final_input_tokens': 70000,
            'context_tokens': 96000, 'capability_candidate_seconds': 2700, 'capability_synthesis_seconds': 1200,
            'capability_total_seconds': 13500, 'mvg_invocation_seconds': 1800}}
