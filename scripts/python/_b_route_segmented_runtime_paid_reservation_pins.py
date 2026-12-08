"""Segmented runtime paid reservation pins."""

from __future__ import annotations


def _verify_paid_request_and_raw_pins(_owner, root, run, plan, node, reservation, state, observed, current, obs):
    workspace_role = (run / 'q' / ('n' + str(node['ordinal'])) / 'm').relative_to(root).as_posix()
    expected_workspace = str(_owner.path(root, workspace_role).resolve())
    identity = reservation.get('request_identity')
    mapping = state['runtime_identity']['candidate_lineages']
    lineages = [] if node['phase'] == 'selection' else sorted({mapping[label] for label in node['candidate_labels']})
    _owner.require(type(identity) is dict and identity.get('protocol') == plan['protocol']
        and identity.get('plan_digest') == plan['plan_digest'] and identity.get('node_id') == node['node_id']
        and identity.get('phase') == node['phase'] and observed['workspace'] == expected_workspace
        and reservation.get('workspace') == expected_workspace and reservation.get('run_id') == plan['run_id']
        and reservation.get('phase') == node['phase'] and reservation.get('candidate_labels') == node['candidate_labels']
        and reservation.get('lineage_ids') == lineages
        and reservation.get('candidate') == (lineages[0] if len(lineages) == 1 else None)
        and _owner.codec.canonical_digest(reservation.get('model_identity')) == _owner.codec.canonical_digest(state['runtime_identity'])
        and observed['claim']['registry_epoch'] == current['epoch'], 'paid_exact_phase_request_workspace_runtime')
    _owner.require(observed['claim_ref']['path'] == (run / 'q' / ('n' + str(node['ordinal'])) / 'claim.json').relative_to(root).as_posix()
        and observed['aux_ref']['path'] == (run / 'q/state.json').relative_to(root).as_posix()
        and observed['head_ref']['path'] == 'logs/ci/mvg-recovery/activity/segmented-active.json',
        'paid_original_claim_aux_head_locators')
    for ref in (observed['claim_ref'], observed['aux_ref'], observed['head_ref']):
        _owner.read_ref(obs, ref)
    _owner.require(observed['claim_ref']['raw_digest'] == _owner.codec.raw_digest(obs.files[observed['claim_ref']['path']])
        and observed['aux_ref']['raw_digest'] == _owner.codec.raw_digest(obs.files[observed['aux_ref']['path']])
        and observed['head_ref']['raw_digest'] == _owner.codec.raw_digest(obs.files[observed['head_ref']['path']]),
        'paid_metadata_raw_pins')
