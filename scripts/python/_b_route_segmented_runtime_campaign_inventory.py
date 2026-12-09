"""Segmented runtime campaign inventory."""

from __future__ import annotations

from pathlib import Path


def _tree_pins(_owner, root, reference, obs):
    directory = _owner.path(root, reference)
    files, dirs = {}, []
    def walk(parent):
        for target in sorted(parent.iterdir()):
            name = target.relative_to(root).as_posix()
            _owner.path(root, name)
            if target.is_dir():
                dirs.append(name)
                walk(target)
            elif target.name == 'capability-coordinator.lock' and target.parent == directory:
                _owner.require(target.stat().st_size == 1, 'original_run_lock_shape')
            else:
                files[name] = _owner.codec.raw_digest(obs.read(name))
    walk(directory)
    return {'run_ref': reference, 'files': files}, dirs


def _capture_campaign(_owner, root):
    """Actual fixed old authority, not caller-supplied initial quota numbers."""
    import _b_route_selector_recovery as selector
    root = Path(root).absolute()
    task = Path(_owner.__file__).absolute().parents[3]
    _owner.require(root == task / 'nx', 'this_campaign_artifact_root')
    obs = _owner.sources.Observations(root)
    anchor_raw = obs.read(_owner._CAP_ANCHOR)
    _owner.require(_owner.codec.raw_digest(anchor_raw) == _owner._CAP_ANCHOR_SHA, 'actual_root_pinned_cap_historical_os0_anchor')
    anchor = _owner.codec.strict_json_loads(anchor_raw)
    _owner.require(anchor['schema_version'] == 'newrouge.story25-post-capability.v16.cap-anchor'
        and anchor['qualified'] is True and anchor['released'] == 0, 'historical_fee_fact_not_current_cap_adoption')
    v11 = _owner._V9 + '/host-resume-v11'
    controls = {'terminal': v11 + '/native-stages/capability/terminal.json',
        'claim': v11 + '/native-stages/capability/claim.json', 'prepared': v11 + '/prepared-record.json',
        'prepare_claim': v11 + '/prepare-claim.json', 'root9_prepared': _owner._V9 + '/prepared-record.json',
        'original_claim': _owner._V9 + '/native-stages/capability/claim.json',
        'native_return': v11 + '/native-stages/capability/native-return.json',
        'supervisor_spec': v11 + '/supervisor-launch.json', 'supervisor_receipt': v11 + '/supervisor/exit.json',
        'supervisor_started': v11 + '/supervisor/started.json', 'supervisor_claim': v11 + '/supervisor/claim.json',
        'child_stdout': v11 + '/supervisor/child-stdout.txt', 'child_stderr': v11 + '/supervisor/child-stderr.txt'}
    _owner.require(set(anchor['pins']) == set(controls) and all(_owner.codec.raw_digest(obs.read(name)) == anchor['pins'][key]
        for key, name in controls.items()), 'complete_original_cap_os_control_bytes')
    receipt = _owner.codec.strict_json_loads(obs.files[controls['supervisor_receipt']])
    observation = anchor['trusted_executor_root_observation']
    _owner.require(type(receipt['os_exit_code']) is int and receipt['os_exit_code'] == 0
        and receipt['exit_source'] == 'held_subprocess_handle_wait' and receipt['source_pins_unchanged'] is True
        and observation['supervisor_receipt_sha256'] == anchor['pins']['supervisor_receipt']
        and observation['cap_terminal_sha256'] == anchor['pins']['terminal']
        and observation['cap_claim_sha256'] == anchor['pins']['claim'], 'retained_actual_held_os0_fact')
    task_pins = {}
    cap_manifest, cap_directories = _owner._tree_pins(root, _owner._OLD_CAP, obs)
    _owner.require(cap_manifest == anchor['native_manifest'], 'exact_actual_cap_native_snapshot')
    cap = _owner.codec.strict_json_loads(obs.files[_owner._OLD_CAP + '/run.json'])
    cap_calls = cap['capability_selection']['calls']
    _owner.require(type(anchor['native_count']) is int and len(cap_calls) == anchor['native_count']
        == cap['capability_selection']['total_invocations'], 'actual_retained_cap_profile_calls')
    retained = selector.capture_retained_selector(root)
    mvg = obs.json(_owner._OLD_MVG + '/run.json')
    selector.verify_retained_selector_capture(root, retained, current_state=mvg)
    funding = mvg['b_route_campaign_funding']
    _owner.require(funding['campaign_limit'] == 290 and funding['released'] == funding['subsequent_full_reservation'] == 0
        and type(funding['paid_or_unknown_before_run']) is int and funding['paid_or_unknown_before_run'] >= len(cap_calls),
        'actual_original_global_liabilities')
    result = _owner._CampaignCapture(root, obs, tuple(_owner.deepcopy(cap_calls)), tuple(_owner.deepcopy(mvg['capability_selection']['calls'])),
        retained, task_pins, cap_manifest, tuple(cap_directories), funding['paid_or_unknown_before_run'], _owner._SEAL)
    _owner._close_campaign(result)
    return result


def _close_campaign(_owner, capture):
    import _b_route_selector_recovery as selector
    _owner.require(type(capture) is _owner._CampaignCapture and capture.seal is _owner._SEAL, 'actual_campaign_capture')
    task = Path(_owner.__file__).absolute().parents[3]
    _owner.require(all(_owner.codec.raw_digest(_owner.path(task, Path(name).relative_to(task).as_posix()).read_bytes()) == digest
                for name, digest in capture.task_pins.items()), 'current_original_campaign_controls')
    capture.obs.verify()
    current, dirs = _owner._tree_pins(capture.root, _owner._OLD_CAP, _owner.sources.Observations(capture.root))
    _owner.require(current == capture.cap_manifest and tuple(dirs) == capture.cap_directories, 'original_cap_membership_changed')
    selector.verify_retained_selector_capture(capture.root, capture.mvg_capture,
        current_state=_owner.value(capture.root, _owner._OLD_MVG + '/run.json'))
