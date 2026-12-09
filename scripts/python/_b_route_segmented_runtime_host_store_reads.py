"""Segmented runtime host store reads."""

from __future__ import annotations

from pathlib import Path


def _write_new(_owner, root, name, data):
    target = _owner.path(root, name, missing=True)
    _owner.require(target.parent.is_dir(), 'owned_parent_required')
    with target.open('xb') as stream:
        stream.write(data)
        stream.flush()
        _owner.os.fsync(stream.fileno())


def _index(_owner, registry):
    result = registry.get('segmented_runs', {'schema_version': _owner.INDEX, 'campaign': _owner.CAMPAIGN, 'runs': []})
    _owner.closed(result, ('schema_version', 'campaign', 'runs'), 'closed_original_registry_segmented_metadata')
    _owner.require(result['schema_version'] == _owner.INDEX and result['campaign'] == _owner.CAMPAIGN and type(result['runs']) is list, 'registry_segmented_version')
    seen = set()
    for row in result['runs']:
        _owner.closed(row, ('run_path', 'born_ref', 'planner', 'epoch', 'head'), 'closed_index_entry')
        _owner.role(row['run_path'])
        _owner.reference(row['born_ref'])
        _owner.require(row['run_path'] not in seen and row['planner'] in _owner.PROFILE and type(row['epoch']) is int and row['epoch'] >= 0,
            'unique_original_index_run')
        _owner._head(row['head'])
        seen.add(row['run_path'])
    return _owner.deepcopy(result)


def _head(_owner, head):
    _owner.closed(head, ('journal_ref', 'claim_ref', 'claim_raw_digest', 'native_run_after_digest'), 'closed_immutable_ledger_head')
    _owner.role(head['journal_ref'])
    _owner.role(head['claim_ref'])
    _owner.require(head['journal_ref'].startswith('logs/ci/mvg-recovery/activity/segmented-journals/'), 'original_journal_head_namespace')
    _owner.require(all(type(head[k]) is str and _owner.re.fullmatch('sha256:[0-9a-f]{64}', head[k]) for k in
                ('claim_raw_digest', 'native_run_after_digest')), 'head_actual_raw_digests')


def with_ledger_head(
    _owner, root, registry, run_dir, plan, witness, *, journal_ref, claim_ref, claim_raw_digest,
    run_after_digest,
):
    """Pure original-registry metadata update, never fee authority or IO.

    B's original journal must independently verify the permanent claim and
    actual after-image. Its raw digest deliberately does not hash the journal
    that contains the registry after-image, avoiding a self-reference cycle.
    """
    result = _owner.deepcopy(registry)
    index = _owner._index(result)
    run_path = (Path(run_dir).absolute() / 'run.json').relative_to(Path(root).absolute()).as_posix()
    _owner.require(witness['run_path'] == run_path and witness['plan_digest'] == plan['plan_digest']
        and witness['registry_epoch'] == registry['epoch'], 'same_original_run_epoch_for_head')
    rows = [r for r in index['runs'] if r['run_path'] == run_path]
    _owner.require(len(rows) == 1 and rows[0]['epoch'] == registry['epoch'] and rows[0]['planner'] == plan['planner']
        and rows[0]['born_ref'] == witness['born_ref'], 'existing_same_born_index_only')
    head = {'journal_ref': journal_ref, 'claim_ref': claim_ref, 'claim_raw_digest': claim_raw_digest,
            'native_run_after_digest': run_after_digest}
    _owner._head(head)
    _owner.require(claim_ref.startswith(str(Path(run_path).parent.as_posix()) + '/'), 'claim_in_original_run')
    rows[0]['head'] = head
    result['segmented_runs'] = index
    return result
