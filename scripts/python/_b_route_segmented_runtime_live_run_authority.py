"""Segmented runtime live run authority."""

from __future__ import annotations

from pathlib import Path


def _load_source_for_run(_owner, root, run, plan):
    state = _owner.value(root, run.relative_to(root).as_posix() + '/run.json')
    obs = _owner.sources.Observations(root)
    _owner._birth(root, run, state, plan, obs)
    _, host = _owner.read_ref(obs, state['segmented_host_ref'])
    _owner.closed(host, ('schema_version', 'frozen', 'source_identity', 'source_request', 'observations', 'globs', 'policy_identity'),
        'closed_original_host_archive')
    _owner.require(host['schema_version'] == _owner.HOST and host['policy_identity'] == _owner.policy_identity(), 'current_segmented_host_policy')
    source = _owner.capture_source(root, **host['source_request'])
    _owner._validate_plan_source(plan, source)
    _owner.require(source['frozen'] == host['frozen'] and source['source_identity'] == host['source_identity'], 'actual_original_host_source_reproduced')
    expected = [{'path': p, 'raw_base64': _owner.base64.b64encode(b).decode('ascii') if b is not None else None}
                for p, b in source._files.items()]
    _owner.require(expected == host['observations'] and source._globs == host['globs'], 'complete_original_host_observation_archive')
    obs.verify()
    return source


def verified_run(_owner, root, run_dir, plan):
    """Fresh full qualification before locks; action-local facts, never saved approval."""
    root, run = Path(root).absolute(), Path(run_dir).absolute()
    _owner.require(_owner._ACTIVE.get() is None, 'no_nested_or_cross_run_action_capture')
    _owner.require(run == _owner._homes(root, plan['planner'], plan['run_id']), 'exact_original_run_path')
    source = _owner._load_source_for_run(root, run, plan)
    campaign = _owner._capture_campaign(root)
    token = _owner._ACTIVE.set({'root': root, 'run': run, 'plan': _owner.deepcopy(plan), 'source': source, 'campaign': campaign})
    try:
        yield
        _owner.verify_candidate_context(root, source)
        _owner._close_campaign(campaign)
    finally:
        _owner._ACTIVE.reset(token)


def _active(_owner, root, run, plan):
    active = _owner._ACTIVE.get()
    _owner.require(active is not None and active['root'] == Path(root).absolute() and active['run'] == Path(run).absolute()
        and _owner.codec.canonical_digest(active['plan']) == _owner.codec.canonical_digest(plan), 'genuine_action_context_before_metadata_locks')
    _owner.verify_candidate_context(root, active['source'])
    return active


def candidate_context(_owner, root, run_dir, plan):
    active = _owner._active(root, run_dir, plan)
    return active['source']


def excluded_turns(_owner, root, run_dir, plan):
    source = _owner._active(root, run_dir, plan)['source']
    return _owner.deepcopy(source['source_identity']['upstream_turns'])
