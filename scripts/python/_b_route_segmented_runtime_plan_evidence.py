"""Segmented runtime plan evidence."""

from __future__ import annotations


def _plan_authority_observations(_owner, root, registry, entries):
    """Pin the real pre-plan index, clear chain and original publication files."""
    obs = _owner.sources.Observations(root)
    obs.read('logs/ci/mvg-recovery/registry.json', optional=True)
    for epoch in range(registry['epoch']):
        obs.read('logs/ci/mvg-recovery/clears/epoch-' + str(epoch) + '.json')
    for name in entries:
        obs.read(name)
    directories = {
        'logs/ci/mvg-recovery/clears': r'epoch-[0-9]+\.json',
        'logs/ci/mvg-recovery/activity/segmented-journals': r'[0-9a-f]{24}-[0-9]{3}-(born|init|reserve|complete|fail|finalize)\.json'}
    memberships = {name: _owner._metadata_members(root, name, pattern) for name, pattern in directories.items()}
    for name in memberships['logs/ci/mvg-recovery/clears'] or []:
        obs.read(name)
    for name in memberships['logs/ci/mvg-recovery/activity/segmented-journals'] or []:
        _owner.role(name)
        publication = _owner.codec.strict_json_loads(obs.read(name))
        _owner.require(publication.get('schema_version') == 'newrouge.planning-apply-journal.v1'
            and publication.get('status') in {'pending', 'complete'}, 'original_preplan_publication_shape')
        _owner.require(publication['status'] == 'complete', 'preplan_pending_original_publication_requires_resume')
        for entry in publication['entries']:
            _owner.role(entry['path'])
            obs.read(entry['path'], optional=True)
    return obs, tuple((name, directories[name], members) for name, members in memberships.items())


def _verify_plan_pins(_owner, issued):
    issued['observations'].verify()
    for name, pattern, members in issued['memberships']:
        _owner.require(_owner._metadata_members(issued['root'], name, pattern) == members, 'preplan_original_metadata_membership_changed')


def _plan_authority_facts(_owner, root, run, source, campaign):
    funding, rows, registry, entries = _owner._funding(root, source['planner'], run, campaign)
    result = {'schema_version': _owner.PLAN_AUTHORITY, 'run_id': source['run_id'], 'planner': source['planner'],
        'source_input_identity': source['frozen']['input_identity'], 'domain': source['domain'],
        'funding': funding, 'retained_time': _owner._retained_time(rows), 'registry_epoch': registry['epoch'],
        'source_policy': source._policy}
    result['authority_digest'] = _owner.codec.canonical_digest(result)
    return result, registry, entries
