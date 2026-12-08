"""Segmented runtime published history."""

from __future__ import annotations

from pathlib import Path


def _registry_entries(_owner, root):
    """Original current registry and its original clear archives; no new index."""
    _owner._configured_store(root)
    store = 'logs/ci/mvg-recovery'
    current = _owner.recovery.registry(Path(root))
    snapshots = []
    for epoch in range(current['epoch']):
        name = store + '/clears/epoch-' + str(epoch) + '.json'
        previous = _owner.value(root, name)
        _owner.require(previous['schema_version'] == _owner.recovery.SCHEMA and previous['epoch'] == epoch, 'complete_original_clear_history')
        snapshots.append(previous)
    snapshots.append(current)
    result = {}
    for snapshot in snapshots:
        for entry in _owner._index(snapshot)['runs']:
            _owner.require(entry['epoch'] == snapshot['epoch'], 'original_index_epoch')
            _owner.require(entry['run_path'] not in result, 'run_cannot_reopen_under_new_epoch')
            result[entry['run_path']] = entry
    return current, result


def _fixed_recovery_store(_owner, root, binding, epoch):
    """Original resolved store identity, with a role gate before any path IO."""
    _owner.closed(binding, ('store', 'epoch'), 'closed_original_recovery_store')
    _owner.require(type(binding['epoch']) is int and binding['epoch'] == epoch, 'original_recovery_store_epoch')
    _owner.require(type(binding['store']) is str, 'fixed_original_recovery_store_role')
    recorded = Path(binding['store'])
    expected = _owner._configured_store(root)
    # Windows Path equality accepts casing/separator differences emitted by
    # the original owner, without resolving any caller-selected foreign path.
    _owner.require(recorded.is_absolute() and '..' not in recorded.parts and recorded == expected,
        'fixed_original_recovery_store_role')
    checked = _owner.path(Path(root).absolute(), expected.relative_to(Path(root).absolute()).as_posix())
    _owner.require(checked.is_dir(), 'fixed_original_recovery_store_directory')
    canonical = _owner.recovery.store_root(Path(root).absolute(), {'recovery': binding})
    _owner.require(canonical == checked.resolve(), 'fixed_original_recovery_store_identity')
    _owner.path(Path(root).absolute(), expected.relative_to(Path(root).absolute()).as_posix())
    return canonical


def _history(_owner, root, entry, state):
    import _b_route_segmented_journal as journal
    run_dir = _owner.path(root, entry['run_path']).parent
    _owner._fixed_recovery_store(root, state.get('recovery'), entry['epoch'])
    _owner.require(state.get('planner') == entry['planner'] and state.get('segmented_born_ref') == entry['born_ref'],
        'same_registered_profile_birth_and_historical_epoch')
    plan = _owner.value(root, run_dir.relative_to(root).as_posix() + '/b/plan.json')
    _owner._core().validate_plan(plan)
    obs = _owner.sources.Observations(root)
    _owner._birth(root, run_dir, state, plan, obs)
    obs.verify()
    history = journal.inspect_native_history(root, run_dir, state)
    head = entry['head']
    _owner.require(_owner.codec.raw_digest(_owner.raw(root, head['claim_ref'])) == head['claim_raw_digest'], 'monotonic_original_claim_head')
    actual_digest = _owner.codec.raw_digest(_owner.raw(root, entry['run_path']))
    if actual_digest != head['native_run_after_digest']:
        _owner.require(any(view['target_path'] == entry['run_path'] and view['actual_relation'] == 'after'
            and view['before_digest'] == head['native_run_after_digest'] and view['after_digest'] == actual_digest
            for view in history.get('pending_native_views', [])), 'native_ledger_highwater_changed')
    known = [*history['reservations'], *history.get('completions', [])]
    known_head = any(row['journal_ref'] == head['journal_ref'] and row['claim_ref'] == head['claim_ref']
            and row['claim_raw_digest'] == head['claim_raw_digest'] and row['run_after_digest'] == head['native_run_after_digest']
            for row in known)
    if not known_head:
        claim = _owner.value(root, head['claim_ref'])
        _owner.require(claim.get('schema_version') == 'newrouge.b-route-segmented-birth-claim.v1'
            and head['claim_ref'] == Path(entry['run_path']).parent.as_posix() + '/b/claim.json'
            and claim['born_ref'] == entry['born_ref'] and claim['native_after_digest'] == head['native_run_after_digest']
            and claim['journal_ref'] == head['journal_ref'], 'actual_zero_birth_head')
    return history


def _rows_lineages(_owner, row):
    if 'lineage_ids' in row:
        _owner.require(type(row['lineage_ids']) is list and len(set(row['lineage_ids'])) == len(row['lineage_ids'])
            and all(type(x) is str and x for x in row['lineage_ids']), 'actual_request_lineages')
        return row['lineage_ids']
    return [row['candidate']] if row.get('candidate') else []
