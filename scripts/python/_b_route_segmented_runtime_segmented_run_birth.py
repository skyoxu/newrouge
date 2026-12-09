"""Segmented runtime segmented run birth."""

from __future__ import annotations

from pathlib import Path
import _b_route_segmented_runtime_run_birth_host as _run_birth_host
import _b_route_segmented_runtime_run_birth_publication as _run_birth_publication


def _describe(_owner, root, source):
    from _planning_skill_common import inspect_isolated_runner
    runner_script = ('gemini_isolated_model_runner.py'
        if 'scripts/python/gemini_isolated_model_runner.py' in source._policy.get('model_source_files', {})
        else 'codex_isolated_model_runner.py')
    runner = Path(source._policy['source_root']) / 'scripts/python' / runner_script
    with _owner._source_runner_scope(root, runner, source):
        description = inspect_isolated_runner(runner, suppress_bytecode=True)
    _owner.require(description.get('requested_reasoning_effort') == 'high' and description.get('model_tools') == []
        and description.get('tool_access_scope') == 'none' and description.get('fresh_session_per_invocation') is True
        and description.get('can_read_outside_workspace') is False and description.get('filesystem_scope') == 'prompt_only'
        and description.get('supports_input_preflight') is True and description.get('supports_request_budget') is True,
        'original_official_high_fresh_no_tools_runner')
    return description


def prepare_run(_owner, root, *, run_id, planner, plan, planning_contract, semantic_catalog_ref):
    """Create one genuine fresh versioned run, not an old descriptor or opt-in flag.

    Qualification is complete before namespace creation. The initial immutable
    archive has zero calls and no born_ref; born hashes that archive; only then
    does run.json refer to born. This is a directed hash graph, not a fixed point.
    """
    root = Path(root).absolute()
    _owner.require(run_id not in {'c4', 'm4'} and plan.get('run_id') == run_id and plan.get('planner') == planner, 'fresh_declared_run_only')
    run = _owner._homes(root, planner, run_id)
    _owner.require(not _owner.os.path.lexists(run), 'new_run_namespace_already_exists')
    authority = _owner.capture_plan_authority(root, run_id=run_id, planner=planner, planning_contract=planning_contract,
        semantic_catalog_ref=semantic_catalog_ref)
    authority_facts = _owner.verify_plan_authority(root, authority)
    issued = authority._facts()
    source, campaign = issued['source'], issued['campaign']
    _owner._validate_plan_source(plan, source)
    description = _owner._describe(root, source)
    runtime_identity = _owner._run_identity(source, plan, description)
    funding, _rows, registry, entries = _owner._funding(root, planner, run, campaign)
    _owner.require(_owner.codec.canonical_digest(funding) == _owner.codec.canonical_digest(authority_facts['funding']), 'preplan_funding_before_preparation')
    _owner.require(not funding['pending_encumbrances'], 'pending_original_publication_before_new_birth')
    _owner.require(len(plan['nodes']) <= min(_owner.PROFILE[planner][1] - funding['retained_profile_calls'],
            290 - funding['paid_or_unknown_before_run']), 'whole_plan_must_fit_actual_remaining_original_budgets')
    for lineage in runtime_identity['candidate_lineages'].values():
        expected = sum(node['phase'] != 'selection' and lineage in
            {runtime_identity['candidate_lineages'][label] for label in node['candidate_labels']} for node in plan['nodes'])
        _owner.require(expected + funding['retained_lineage_calls'].get(lineage, 0) <= 64, 'whole_plan_original_lineage_budget')
    epoch_request = _owner.os.environ.get('SC_MVG_RECOVERY_EPOCH')
    _owner.require(epoch_request is None or _owner.re.fullmatch('[0-9]+', epoch_request) and int(epoch_request) == registry['epoch'], 'original_current_epoch_before_birth')
    host, host_ref, source_identity, base, initial = _run_birth_host._prepare_segmented_birth_host(_owner,
        root, run, run_id, planner, planning_contract, semantic_catalog_ref,
        source, runtime_identity, funding, plan,
    )
    import _b_route_segmented_journal as journal
    from _mvg_capability_checkpoint import coordinator_lock
    with _owner.recovery.operation_lock(root):
        _owner.require(_owner.codec.canonical_digest(_owner.verify_plan_authority(root, authority)) == _owner.codec.canonical_digest(authority_facts),
            'preplan_authority_at_birth_cas')
        _owner.verify_candidate_context(root, source)
        now_funding, _rows, current, _entries = _owner._funding(root, planner, run, campaign)
        _owner.require(now_funding == funding and current['epoch'] == registry['epoch'] and not _owner.os.path.lexists(run), 'birth_currentness_cas')
        run.parent.mkdir(parents=True, exist_ok=True)
        run.mkdir(exist_ok=False)
        with coordinator_lock(run):
            born_ref, state = _run_birth_publication._publish_segmented_birth_records(_owner,
                root, run, run_id, planner, plan, source, campaign, runtime_identity,
                source_identity, host, base, initial, coordinator_lock, journal,
            )
    _owner.verify_candidate_context(root, source)
    _owner.require(_owner.raw(root, base + '/run.json') == _owner.wire(state), 'born_publication_exact')
    return {'status': 'segmented-run-prepared', 'run_ref': base + '/run.json', 'born_ref': born_ref,
        'host_ref': host_ref, 'plan_digest': plan['plan_digest'], 'logical_calls': 0,
        'formal_adoption': False, 'readiness': False, 'runtime_verified': False}


def _birth(_owner, root, run, state, plan, obs):
    """Recheck the immutable directed birth alongside legitimate paid progress."""
    base = run.relative_to(root).as_posix()
    _owner.require(state.get('schema_version') == _owner.RUN and state.get('run_id') == plan['run_id']
        and state.get('planner') == plan['planner'] and state.get('segmented_plan_digest') == plan['plan_digest']
        and state.get('segmented_campaign') == _owner.CAMPAIGN and state.get('protocol') == _owner._core().PROTOCOL,
        'actual_segmented_birth_required')
    _owner.require(_owner.reference(state['segmented_born_ref'])['path'] == base + '/b/born.json'
        and state['segmented_born_ref']['schema_version'] == _owner._core().BORN, 'exact_original_born_locator')
    _, born = _owner.read_ref(obs, state['segmented_born_ref'])
    _owner.closed(born, ('schema_version', 'protocol', 'plan_digest', 'run_id', 'initial_run_ref', 'initial_calls',
        'native_profile', 'source_identity', 'runtime_identity'), 'closed_original_born')
    _owner.require(born['schema_version'] == _owner._core().BORN and born['run_id'] == plan['run_id']
        and born['plan_digest'] == plan['plan_digest'] and born['protocol'] == _owner._core().PROTOCOL
        and born['native_profile'] == _owner.PROFILE[plan['planner']][0]
        and type(born['initial_calls']) is int and born['initial_calls'] == 0, 'actual_born_identity')
    _owner.require(_owner.reference(born['initial_run_ref'])['path'] == base + '/b/initial-run.json'
        and born['initial_run_ref']['schema_version'] == _owner.RUN, 'exact_original_initial_locator')
    _, initial = _owner.read_ref(obs, born['initial_run_ref'])
    _owner.require(initial['schema_version'] == _owner.RUN and initial['capability_selection']['calls'] == []
        and type(initial['capability_selection']['total_invocations']) is int
        and initial['capability_selection']['total_invocations'] == 0 and 'segmented_born_ref' not in initial
        and state['runtime_identity'] == initial['runtime_identity'] == born['runtime_identity']
        and state['source_identity'] == initial['source_identity'] == born['source_identity'], 'immutable_zero_call_directed_birth')
    mutable = {'capability_selection', 'active_elapsed_seconds', 'segmented_born_ref'}
    _owner.require(_owner.codec.canonical_digest({k: v for k, v in state.items() if k not in mutable})
        == _owner.codec.canonical_digest({k: v for k, v in initial.items() if k not in mutable}), 'immutable_born_controls_changed')
    ledger_mutable = {'calls', 'total_invocations', 'lineage_invocations'}
    _owner.require(_owner.codec.canonical_digest({k: v for k, v in state['capability_selection'].items() if k not in ledger_mutable})
        == _owner.codec.canonical_digest({k: v for k, v in initial['capability_selection'].items() if k not in ledger_mutable}),
        'segmented_ledger_does_not_grant_native_selected')
    _owner.require(_owner.reference(state['segmented_host_ref'])['path'] == base + '/b/host.json'
        and state['segmented_host_ref']['schema_version'] == _owner.HOST
        and state['source_identity']['host_ref'] == state['segmented_host_ref'], 'original_host_ref_binding')
    return initial
