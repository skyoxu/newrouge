"""Adoption native handoff cache."""

from __future__ import annotations

from pathlib import Path


def _reuse_verified_native_handoff(_owner, snapshot, state, run, cached_entry, expected_handoff, assert_active_chain, zlib):
    cached_h_z, cached_p_z, observed_pins, cached_dirs, cached_h_dig, cached_p_dig = cached_entry
    assert_active_chain(snapshot.root, state, run)
    pins_match = True
    for dir_rel, expected_members in cached_dirs.items():
        dir_path = _owner.safe_path(snapshot.root, dir_rel)
        actual_members = []
        if dir_path.exists():
            if not dir_path.is_dir():
                pins_match = False
                break
            for member in sorted(dir_path.rglob('*')):
                _owner.require(not member.is_symlink() and not (getattr(member.lstat(), 'st_file_attributes', 0) & 0x400),
                        'plain proof path', str(member), _owner.codec.ReasonCode.UNSAFE_PATH)
                if member.is_file():
                    actual_members.append(member.relative_to(snapshot.root).as_posix())
        if tuple(actual_members) != expected_members:
            pins_match = False
            break
    if pins_match:
        for rel_path, expected_dig in observed_pins.items():
            pin_path = _owner.safe_path(snapshot.root, rel_path)
            if expected_dig is None:
                if pin_path.exists():
                    pins_match = False
                    break
            else:
                if not pin_path.is_file():
                    pins_match = False
                    break
                if _owner.codec.raw_digest(pin_path.read_bytes()) != expected_dig:
                    pins_match = False
                    break
    if pins_match:
        cached_handoff = _owner.codec.strict_json_loads(zlib.decompress(cached_h_z))
        cached_prepared = _owner.codec.strict_json_loads(zlib.decompress(cached_p_z))
        _owner.require(_owner.codec.canonical_digest(cached_handoff) == cached_h_dig
                and _owner.codec.canonical_digest(cached_prepared) == cached_p_dig,
                'unchanged cached handoff and prepared payloads', expected_handoff)
        for rel_path, expected_dig in observed_pins.items():
            snapshot.files[rel_path] = expected_dig
        for dir_rel, expected_members in cached_dirs.items():
            snapshot.directories[dir_rel] = list(expected_members)
        snapshot.handoff = cached_handoff
        snapshot.prepared = cached_prepared
        return True
    return False


def _rebuild_verified_native_handoff(_owner, snapshot, state, run, runtime, load_3b_prepared, cache_key, zlib):
    snapshot.handoff = runtime.handoff(snapshot.root, run, state)
    snapshot.prepared = load_3b_prepared(snapshot.root, snapshot.handoff['original_prepared_ref'])
    observed_pins = {}
    run_rel = run.relative_to(snapshot.root).as_posix()
    prep_dir_rel = str(Path(snapshot.handoff['original_prepared_ref']).parent).replace('\\', '/')
    snapshot.tree(run_rel)
    snapshot.tree(prep_dir_rel)
    for dep_rel in snapshot.prepared['inputs']['dependencies']['files']:
        snapshot.read(dep_rel, optional=True)
    for p, d in snapshot.files.items():
        observed_pins[p] = d
    cached_dirs = {k: tuple(v) for k, v in snapshot.directories.items()}
    _owner._VERIFIED_NATIVE_HANDOFF_CACHE.clear()
    _owner._VERIFIED_NATIVE_HANDOFF_CACHE[cache_key] = (
        zlib.compress(
            _owner.json.dumps(
                snapshot.handoff,
                ensure_ascii=False,
                separators=(',', ':'),
                allow_nan=False,
            ).encode('utf-8'),
            level=1,
        ),
        zlib.compress(
            _owner.json.dumps(
                snapshot.prepared,
                ensure_ascii=False,
                separators=(',', ':'),
                allow_nan=False,
            ).encode('utf-8'),
            level=1,
        ),
        observed_pins,
        cached_dirs,
        _owner.codec.canonical_digest(snapshot.handoff),
        _owner.codec.canonical_digest(snapshot.prepared),
    )
