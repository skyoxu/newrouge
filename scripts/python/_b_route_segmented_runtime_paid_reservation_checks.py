"""Segmented runtime paid reservation checks."""

from __future__ import annotations

from pathlib import Path
import _b_route_segmented_runtime_paid_reservation_pins as _paid_reservation_pins


def assert_paid_reservation(_owner, root, plan, node, reservation):
    """Observe one real permanent native charge, never a result/dispatch grant.

    This is a direct fresh assertion, not a verifier of a caller-provided paid
    witness. It intentionally uses only B's metadata reader plus original index
    and journal history, never session.snapshot or a core result replay.
    """
    import _b_route_segmented_journal as journal
    root = Path(root).absolute()
    run = _owner._homes(root, plan['planner'], plan['run_id'])
    active = _owner._active(root, run, plan)
    _owner._close_campaign(active['campaign'])
    _owner.require(type(node) is dict and type(node.get('ordinal')) is int
        and 0 <= node['ordinal'] < len(plan['nodes'])
        and _owner.codec.canonical_digest(node) == _owner.codec.canonical_digest(plan['nodes'][node['ordinal']]),
        'paid_exact_original_plan_node')
    _owner.require(type(reservation) is dict and 'outcome' not in reservation, 'paid_original_reservation_without_later_outcome')
    obs = _owner.sources.Observations(root)
    name = (run / 'run.json').relative_to(root).as_posix()
    state = obs.json(name)
    registry = obs.json('logs/ci/mvg-recovery/registry.json')
    current, entries = _owner._registry_entries(root)
    _owner.require(_owner.codec.canonical_digest(registry) == _owner.codec.canonical_digest(current)
        and name in entries and entries[name]['epoch'] == current['epoch'] == state['recovery']['epoch']
        and entries[name]['born_ref'] == state['segmented_born_ref'], 'paid_current_registered_birth_epoch')
    _owner.recovery.assert_epoch(root, state, value=current)
    _owner._history(root, entries[name], state)
    paid_rows = [row for row in state['capability_selection']['calls']
                 if row.get('reservation_id') == reservation.get('reservation_id')]
    _owner.require(len(paid_rows) == 1
        and _owner.codec.canonical_digest({k: v for k, v in paid_rows[0].items() if k != 'outcome'}) == _owner.codec.canonical_digest(reservation),
        'paid_original_row_missing_or_caller_changed')
    observed = journal.inspect_reservation_metadata(root, run, plan=plan, node=node, reservation=reservation)
    _owner.require(observed['run_ref'] == name and observed['run_raw_digest'] == _owner.codec.raw_digest(obs.files[name])
        and _owner.codec.canonical_digest(observed['original_reservation']) == _owner.codec.canonical_digest(reservation),
        'paid_actual_original_native_reservation')
    actual = observed['actual_row']
    _owner.require(_owner.codec.canonical_digest({k: v for k, v in actual.items() if k != 'outcome'}) == _owner.codec.canonical_digest(reservation),
        'paid_native_row_only_appends_original_outcome')
    _paid_reservation_pins._verify_paid_request_and_raw_pins(_owner, root, run, plan, node, reservation, state, observed, current, obs)
    # Close the full original metadata prefix again without result/protocol
    # recursion; all relevant authoritative files must remain the same bytes.
    _owner._history(root, entries[name], state)
    obs.verify()
    _owner.verify_candidate_context(root, active['source'])
    _owner._close_campaign(active['campaign'])
    obs.verify()
    result = {'schema_version': 'newrouge.b-route-segmented-paid-reservation.v1',
        'protocol': plan['protocol'], 'plan_digest': plan['plan_digest'], 'node_id': node['node_id'],
        'reservation_id': reservation['reservation_id'], 'number': reservation['number'],
        'run_ref': _owner.ref_for(name, _owner.RUN, obs.files[name]),
        'registry_ref': _owner.ref_for('logs/ci/mvg-recovery/registry.json', _owner.recovery.SCHEMA,
            obs.files['logs/ci/mvg-recovery/registry.json']),
        'registry_epoch': current['epoch'], 'claim_ref': _owner.deepcopy(observed['claim_ref']),
        'aux_ref': _owner.deepcopy(observed['aux_ref']), 'head_ref': _owner.deepcopy(observed['head_ref']),
        'reservation_digest': _owner.codec.canonical_digest(reservation), 'actual_row_digest': _owner.codec.canonical_digest(actual),
        'publication': 'encumbered', 'released': 0}
    result['witness_digest'] = _owner.codec.canonical_digest(result)
    return result
