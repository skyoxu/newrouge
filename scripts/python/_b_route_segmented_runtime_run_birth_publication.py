"""Segmented runtime run birth publication."""

from __future__ import annotations


def _publish_segmented_birth_records(
    _owner, root, run, run_id, planner, plan, source, campaign, runtime_identity, source_identity,
    host, base, initial, coordinator_lock, journal,
):
    _owner.recovery.bind_epoch(root, initial)
    initial_ref = _owner.ref_for(base + '/b/initial-run.json', _owner.RUN, _owner.wire(initial))
    born = {'schema_version': _owner._core().BORN, 'protocol': _owner._core().PROTOCOL, 'plan_digest': plan['plan_digest'],
        'run_id': run_id, 'initial_run_ref': initial_ref, 'initial_calls': 0, 'native_profile': _owner.PROFILE[planner][0],
        'source_identity': source_identity, 'runtime_identity': runtime_identity}
    born_ref = _owner.ref_for(base + '/b/born.json', _owner._core().BORN, _owner.wire(born))
    state = {**initial, 'segmented_born_ref': born_ref}
    actual_after = _owner.codec.raw_digest(_owner.wire(state))
    stem = _owner.hashlib.sha256((str(run.resolve()) + '\0' + plan['plan_digest']).encode()).hexdigest()[:24]
    journal_ref = 'logs/ci/mvg-recovery/activity/segmented-journals/' + stem + '-000-born.json'
    claim_name = base + '/b/claim.json'
    claim = {'schema_version': 'newrouge.b-route-segmented-birth-claim.v1', 'run_path': base + '/run.json',
        'born_ref': born_ref, 'native_after_digest': actual_after, 'journal_ref': journal_ref}
    entry = {'run_path': base + '/run.json', 'born_ref': born_ref, 'planner': planner,
        'epoch': initial['recovery']['epoch'], 'head': {'journal_ref': journal_ref, 'claim_ref': claim_name,
            'claim_raw_digest': _owner.codec.raw_digest(_owner.wire(claim)), 'native_run_after_digest': actual_after}}
    with coordinator_lock(_owner._configured_store(root)):
        registry = _owner.recovery.registry(root)
        _owner.recovery.assert_epoch(root, state, value=registry)
        index = _owner._index(registry)
        _owner.require(all(row['run_path'] != entry['run_path'] for row in index['runs']), 'born_index_cannot_replace_run')
        index['runs'].append(entry)
        after_registry = {**registry, 'segmented_runs': index}
        _owner.verify_candidate_context(root, source)
        _owner._close_campaign(campaign)
        journal.publish_born(root, run, files={run / 'b/initial-run.json': initial,
            run / 'b/born.json': born, run / 'b/host.json': host, run / 'b/plan.json': _owner.deepcopy(plan),
            run / 'b/claim.json': claim, run / 'run.json': state}, registry_after=after_registry)
    return born_ref, state
