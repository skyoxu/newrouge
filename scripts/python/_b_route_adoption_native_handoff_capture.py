"""Adoption native handoff capture."""

from __future__ import annotations

from pathlib import Path
import _b_route_adoption_native_handoff_cache as _native_handoff_cache


def _capture_original_native_handoff(_owner, snapshot, run, state, state_raw, material, expected_handoff, runtime):
    if state['schema_version'] == runtime.CONTINUATION_RUN:
        with _owner._frozen_native_reader() as reader:
            snapshot.native_capture = reader.capture_completed(snapshot.root, planner=material['planner'],
                run_id=material['run_id'], state_raw=state_raw, expected_handoff_ref=material['handoff_ref'])
            _owner._reader_capture_source(reader, snapshot.native_capture)
        snapshot.handoff = _owner.deepcopy(snapshot.native_capture['handoff'])
        snapshot.prepared = _owner.deepcopy(snapshot.native_capture['prepared'])
    else:
        from _b_route_3b_segmented_input import load_prepared as load_3b_prepared
        from _mvg_capability_recovery import assert_active_chain
        runtime.validate_input(snapshot.root, run, state)
        handoff_file = _owner.safe_path(snapshot.root, expected_handoff)
        import zlib
        handoff_disk_digest = _owner.codec.raw_digest(handoff_file.read_bytes()) if handoff_file.is_file() else None
        cache_key = (
            str(snapshot.root.resolve()),
            str(run.resolve()),
            _owner.codec.raw_digest(state_raw),
            handoff_disk_digest,
        )
        cached_entry = _owner._VERIFIED_NATIVE_HANDOFF_CACHE.get(cache_key)
        cache_valid = (
            cached_entry is not None and len(cached_entry) == 6
            and _native_handoff_cache._reuse_verified_native_handoff(_owner, snapshot, state, run, cached_entry, expected_handoff, assert_active_chain, zlib)
        )
        if not cache_valid:
            _native_handoff_cache._rebuild_verified_native_handoff(_owner, snapshot, state, run, runtime, load_3b_prepared, cache_key, zlib)


def _verify_original_native_admission(_owner, snapshot, material, review_ref, state, run, expected_handoff):
    supplied = snapshot.ref(material['handoff_ref'])
    _owner.require(_owner.codec.canonical_digest(supplied) == _owner.codec.canonical_digest(snapshot.handoff),
            'exact current native handoff', material['handoff_ref']['path'])
    _owner.require(material['handoff_ref']['path'] == expected_handoff,
            expected_handoff, material['handoff_ref']['path'])
    review = snapshot.ref(review_ref)
    _owner.require(review_ref['path'] == state['selected_admission_review']['path'] and
            _owner.codec.canonical_digest(review) == _owner.codec.canonical_digest(snapshot.handoff['admission']),
            'original independently verified selected admission', review_ref['path'])
    snapshot.tree(run.relative_to(snapshot.root).as_posix())
    snapshot.tree(str(Path(snapshot.handoff['original_prepared_ref']).parent).replace('\\', '/'))
    for path in snapshot.prepared['inputs']['dependencies']['files']:
        snapshot.read(path, optional=True)
