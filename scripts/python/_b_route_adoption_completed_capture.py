"""Adoption completed capture."""

from __future__ import annotations

from pathlib import Path
import _b_route_adoption_native_handoff_capture as _native_handoff_capture


def capture_completed(_owner, root, material, review_ref):
    """Original candidate eligibility; host review is a distinct _run boundary."""
    if 'origin_profile' in material:
        from _b_route_qualified_origin import capture_target
        with capture_target(root, material, review_ref) as snapshot:
            yield snapshot
        return
    import _b_route_planning_runtime as runtime
    import _b_route_planning_input as planning
    import _b_route_protection as protection
    from _mvg_capability_checkpoint import coordinator_lock
    from _mvg_capability_recovery import operation_lock
    snapshot = _owner.Snapshot(root)
    run = runtime.run_location(snapshot.root, material['planner'], material['run_id'])
    state_raw = snapshot.read((run / 'run.json').relative_to(snapshot.root).as_posix())
    state = _owner.codec.strict_json_loads(state_raw)
    _owner.require(runtime.enabled(state) and state.get('selection_status') == 'selected',
            'complete selected 3B run', state.get('selection_status'), _owner.codec.ReasonCode.UNPUBLISHED)
    _owner.require(state.get('run_id') == material['run_id'] and
            runtime.descriptor(state)['planner'] == material['planner'] and state.get('input_stage') == '3b',
            'exact original run/planner/input-stage binding', material['run_id'])
    _owner.require(state.get('schema_version') in {runtime.RUN, runtime.CONTINUATION_RUN},
            'known native run version', state.get('schema_version'), _owner.codec.ReasonCode.SCHEMA_MISMATCH)
    recovery = state.get('recovery', {}).get('store')
    expected_store = (snapshot.root / 'logs/ci/mvg-recovery').resolve()
    _owner.require(type(recovery) is str and Path(recovery).resolve() == expected_store and expected_store.is_dir(),
            'original project-local recovery namespace', recovery, _owner.codec.ReasonCode.UNSAFE_PATH)
    with operation_lock(snapshot.root, state):
        with coordinator_lock(run):
            expected_handoff = (run / 'handoff.json').relative_to(snapshot.root).as_posix()
            _native_handoff_capture._capture_original_native_handoff(_owner,
                snapshot, run, state, state_raw, material, expected_handoff, runtime,
            )
            _native_handoff_capture._verify_original_native_admission(_owner, snapshot, material, review_ref, state, run, expected_handoff)
        # Protection is an original archive, never a declaration granting writes.
        snapshot.ref(material['protection_ref'])
        result = protection.verify_protection(snapshot.root, material['protection_ref']['path'])
        _owner.require(result['ok'] and result.get('capture_complete') is True,
                'complete verified original protection archive', result)
        snapshot.protection = _owner.codec.strict_json_loads(snapshot.read(material['protection_ref']['path']))
        snapshot.tree(str(Path(material['protection_ref']['path']).parent).replace('\\', '/'))
        for ref in material['authority_refs'] + material['lineage_refs']:
            snapshot.ref(ref)
        snapshot.proof_paths = set(snapshot.files)
        _owner._committed(snapshot)
        snapshot.verify()
        yield snapshot
