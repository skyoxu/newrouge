"""Segmented runtime segmented contract."""

from __future__ import annotations

from pathlib import Path


def segmented_run_contract(_owner, root, state, run_dir, *, plan_digest, protocol):
    """Fresh native budget/source witness only for a genuinely born new run."""
    root, run = Path(root).absolute(), Path(run_dir).absolute()
    _owner.require(state.get('schema_version') == _owner.RUN and state.get('run_id') not in {'c4', 'm4'}, 'legacy_or_flag_only_run_rejected')
    active = _owner._ACTIVE.get()
    _owner.require(active is not None, 'full_verified_run_capture_before_metadata_locks')
    plan = active['plan']
    _owner.require(plan_digest == plan['plan_digest'] and protocol == _owner._core().PROTOCOL, 'same_original_plan_protocol')
    active = _owner._active(root, run, plan)
    name = (run / 'run.json').relative_to(root).as_posix()
    _owner.require(_owner.codec.canonical_digest(_owner.value(root, name)) == _owner.codec.canonical_digest(state), 'actual_live_native_state')
    obs = _owner.sources.Observations(root)
    _owner._birth(root, run, state, plan, obs)
    obs.verify()
    funding, _rows, registry, entries = _owner._funding(root, plan['planner'], run, active['campaign'])
    _owner.require(name in entries and entries[name]['epoch'] == registry['epoch'] == state['recovery']['epoch'], 'current_original_epoch_and_index')
    _owner.require(entries[name]['born_ref'] == state['segmented_born_ref'], 'actual_registered_birth')
    _owner.recovery.assert_epoch(root, state, value=registry)
    _owner.require(state['runtime_identity']['source_policy'] == _owner.policy_identity()
        and state['runtime_identity']['host_input_identity'] == active['source']['frozen']['input_identity'], 'actual_current_runtime_source')
    declared = state['b_route_campaign_funding']
    _owner.require(funding['paid_or_unknown_before_run'] >= declared['paid_or_unknown_before_run']
        and funding['retained_profile_calls'] >= declared['retained_profile_calls'], 'no_released_retained_liabilities')
    return {'schema_version': _owner._core().NATIVE_RUN, 'protocol': protocol, 'plan_digest': plan_digest,
        'run_id': plan['run_id'], 'planner': plan['planner'], 'run_path': name, 'run_raw_digest': _owner.codec.raw_digest(_owner.raw(root, name)),
        'born_ref': _owner.deepcopy(state['segmented_born_ref']), 'native_profile': _owner.PROFILE[plan['planner']][0],
        'registry_store': str(_owner._configured_store(root)), 'registry_epoch': registry['epoch'],
        'source_identity': _owner.deepcopy(state['source_identity']), 'runtime_identity': _owner.deepcopy(state['runtime_identity']),
        'funding': funding, 'candidate_lineages': _owner.deepcopy(state['runtime_identity']['candidate_lineages']),
        'native_limit': _owner.PROFILE[plan['planner']][1]}


def request_timeout(_owner, root, run_dir, state, plan, node, witness):
    active = _owner._active(root, run_dir, plan)
    actual = _owner.segmented_run_contract(root, state, run_dir, plan_digest=plan['plan_digest'], protocol=_owner._core().PROTOCOL)
    _owner.require(_owner.codec.canonical_digest(actual) == _owner.codec.canonical_digest(witness), 'fresh_timeout_budget_witness')
    funding, retained, _registry, _entries = _owner._funding(Path(root).absolute(), plan['planner'], Path(run_dir).absolute(), active['campaign'])
    if plan['planner'] == 'mvg':
        return 1800
    rows = [*retained, *state['capability_selection']['calls']]
    remaining = 13500 - sum(_owner._activity(row) for row in rows)
    supports = state['runtime_identity']['runner']['description'].get('supports_synthesis_budget') is True
    maximum = 1200 if node['phase'] == 'synthesis' and supports else 2700
    mapping = state['runtime_identity']['candidate_lineages']
    lineages = [] if node['phase'] == 'selection' else [mapping[label] for label in node['candidate_labels']]
    for lineage in lineages:
        spent = sum(_owner._activity(row) for row in rows if lineage in _owner._rows_lineages(row))
        remaining = min(remaining, 2700 + (1200 if supports else 0) - spent)
    timeout = _owner.math.floor(min(maximum, remaining))
    _owner.require(timeout >= 1, 'original_active_time_pool_exhausted')
    return timeout
