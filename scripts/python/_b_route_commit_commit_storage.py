"""Commit commit storage."""

from __future__ import annotations

from pathlib import Path


def _checkpoint(_owner, name):
    """Fault-test seam only; no environment switch or production skip path."""


def _write(_owner, root, relative, raw):
    """Only the short physical replacement holds original metadata/WRITER."""
    from _b_route_operation_scope import writer_boundary
    observed = _owner._read(root, relative, optional=True)
    boundary = _owner._BOUNDARY.get()
    def recheck():
        _owner._require(_owner._read(root, relative, optional=True) == observed,
                 'same target at atomic replacement boundary', relative, _owner.codec.ReasonCode.INPUT_STALE)
        if boundary is not None:
            boundary()
    with writer_boundary(root, recheck=recheck):
        _owner._replace(root, relative, raw)
        if boundary is not None:
            boundary.facts[str(root / relative)] = _owner.codec.raw_digest(raw)
            for name, members in boundary.directories.items():
                directory = Path(name)
                if root / relative != directory and (root / relative).is_relative_to(directory):
                    members.add((root / relative).relative_to(directory).parts[0])
            for name, members in boundary.trees.items():
                if (root / relative).is_relative_to(root / name):
                    members.add(relative)


def _replace(_owner, root, relative, raw):
    """Flush complete bytes before one atomic replacement; never repair others."""
    path = _owner.journal._operation_path(root, relative)
    _owner.journal._operation_no_reparse(path)
    if _owner.os.name == 'nt':
        _owner._require(_owner.atomic_json_win32_paths_fit(path), 'Win32 commit path capacity', relative,
                 _owner.codec.ReasonCode.UNSAFE_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    _owner.journal._operation_no_reparse(path)
    temporary = _owner.atomic_json_temp_path(path, _owner.uuid.uuid4().hex)
    try:
        with temporary.open('xb') as stream:
            stream.write(raw)
            stream.flush()
            _owner.os.fsync(stream.fileno())
        # Shared leases exclude managed writers. Arbitrary external editors
        # are not a database transaction; the caller rechecks before this call.
        _owner.os.replace(temporary, path)
        with path.open('r+b') as stream:
            _owner.os.fsync(stream.fileno())
    finally:
        if temporary.exists():
            temporary.unlink()
    _owner._require(_owner._read(root, relative) == raw, 'unchanged replaced bytes', relative)


def _save(_owner, root, intent, phase, **changes):
    if phase is not None:
        _owner._require(_owner.PHASES.index(phase) >= _owner.PHASES.index(intent['phase']), 'monotonic commit lifecycle', phase)
    value = _owner._seal({**intent, **changes, 'phase': phase or intent['phase']})
    _owner._write(root, _owner._paths(value['operation_id'])[0], _owner.projection.serialized(value))
    return value


def _task_join(_owner, root):
    import _b_route_adoption as adoption
    return adoption._task_context(adoption.Snapshot(root))


def _receipt_path(_owner, envelope):
    return _owner.records.BASE + 'commits/' + envelope['operation_id'] + '.json'


def _candidates(_owner, root, envelope, *, before_files):
    return {row['path']: _owner._target_after_raw(envelope, row, before_files=before_files) for row in envelope['frozen']['targets']}


def _draft(_owner, root, envelope, catalog_before, *, before_files, target_overrides):
    frozen = envelope['frozen']
    candidates = _owner._candidates(root, envelope, before_files=before_files)
    bundle = _owner.records._Bundle(candidates, root, _owner.records.CATALOG_PATH, None, _owner._target_task_join(root, envelope, before_files))
    owners = {} if catalog_before is None else {(row['kind'], row['definition_id']): row
        for row in _owner.codec.strict_json_loads(catalog_before)['definition_owners']}
    plan_ids = {row['after_payload']['plan_id'] for row in frozen['targets']
                if row['schema_version'] == 'newrouge.b-route-plan.v1'}
    owners = {key: row for key, row in owners.items() if row['plan_ref']['entity_id'] not in plan_ids}
    receipt = _owner.projection.receipt_for_frozen(operation_id=envelope['operation_id'], frozen=frozen,
        resolved_definitions=[], catalog_before=catalog_before, target_overrides=target_overrides)
    for ref in receipt['plan_refs']:
        plan = bundle.reference(ref)
        for plural, kind in (('flows', 'flow'), ('commands', 'command'), ('states', 'state')):
            for row in plan['definitions'][plural]:
                key = kind, row['id']
                owner = {'kind': kind, 'definition_id': row['id'], 'plan_ref': ref}
                _owner._require(key not in owners or owners[key] == owner, 'one definition owner', list(key))
                owners[key] = owner
    resolved = bundle.closure(receipt['plan_refs'], receipt['binding_refs'], owners, _owner._receipt_path(envelope))
    return _owner.projection.receipt_for_frozen(operation_id=envelope['operation_id'], frozen=frozen,
        resolved_definitions=[resolved[key] for key in sorted(resolved)], catalog_before=catalog_before,
        target_overrides=target_overrides)


def _observations(_owner, root, snapshot):
    files = {str(root / name): value for name, value in snapshot.files.items()}
    directories = {}
    if snapshot.native_capture is not None:
        for name, value in snapshot.native_capture['files'].items():
            _owner._require(name not in files or files[name] == value, 'one observed source image', name)
            files[name] = value
        directories = _owner.deepcopy(snapshot.native_capture['directories'])
    return files, directories, _owner.deepcopy(snapshot.directories)
