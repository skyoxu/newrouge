"""Segmented runtime run birth host."""

from __future__ import annotations


def _prepare_segmented_birth_host(
    _owner, root, run, run_id, planner, planning_contract, semantic_catalog_ref, source,
    runtime_identity, funding, plan,
):
    host_name = run.relative_to(root).as_posix() + '/b/host.json'
    host = {'schema_version': _owner.HOST, 'frozen': source['frozen'], 'source_identity': source['source_identity'],
        'source_request': {'run_id': run_id, 'planner': planner, 'planning_contract': planning_contract,
                           'semantic_catalog_ref': semantic_catalog_ref},
        'observations': [{'path': p, 'raw_base64': _owner.base64.b64encode(b).decode('ascii') if b is not None else None}
                         for p, b in source._files.items()],
        'globs': source._globs, 'policy_identity': source._policy}
    host_ref = _owner.ref_for(host_name, _owner.HOST, _owner.wire(host))
    source_identity = {**source['source_identity'], 'host_ref': host_ref}
    base = run.relative_to(root).as_posix()
    initial = {'schema_version': _owner.RUN, 'protocol': _owner._core().PROTOCOL, 'input_stage': '3b', 'run_id': run_id,
        'planner': planner, 'segmented_campaign': _owner.CAMPAIGN, 'segmented_plan_digest': plan['plan_digest'],
        'segmented_host_ref': host_ref, 'runtime_identity': runtime_identity, 'source_identity': source_identity,
        'native_profile': _owner.PROFILE[planner][0], 'mvg.run_invocation_limit': _owner.PROFILE[planner][1],
        'checkpoint_strategy': _owner.recovery.CHECKPOINT_STRATEGY, 'active_elapsed_seconds': 0,
        'b_route_campaign_funding': _owner.deepcopy(funding),
        'capability_selection': {'total_invocations': 0, 'calls': [], 'lineage_invocations': {
            lineage: 0 for lineage in runtime_identity['candidate_lineages'].values()},
            'selected': [], 'current': None, 'terminal': False},
        'phase': 'segmented-prepared', 'selection_status': 'segmented-unselected',
        'formal_adoption': False, 'readiness': False, 'runtime_verified': False}
    return host, host_ref, source_identity, base, initial
