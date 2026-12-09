"""Segmented runtime primitives."""

from __future__ import annotations

from pathlib import Path


def _core(_owner):
    import _b_route_segmented_workflow as core
    return core


def require(_owner, value, reason):
    if not value:
        raise _owner._core().SegmentedBlocked('segmented_runtime:' + reason)


def closed(_owner, value, keys, reason):
    _owner.require(type(value) is dict and set(value) == set(keys), reason)


def role(_owner, path):
    _owner.codec.validate_reference_path(path)
    _owner.require(not any(p.casefold() in {'.codex', '.gemini', '.aws', '.ssh', 'sessions', 'archived_sessions', 'credentials', 'auth'}
                    or p.casefold().startswith('.env') for p in path.split('/'))
        and Path(path).name.casefold() not in {'auth.json', 'oauth_creds.json', 'google_accounts.json', 'credentials.json', 'credentials.toml', 'id_rsa', 'id_ed25519'},
        'sensitive_role_before_io')
    return path


def reference(_owner, value):
    _owner.closed(value, ('path', 'schema_version', 'raw_digest'), 'closed_reference')
    _owner.role(value['path'])
    _owner.require(type(value['schema_version']) is str and bool(value['schema_version'])
        and type(value['raw_digest']) is str and _owner.re.fullmatch('sha256:[0-9a-f]{64}', value['raw_digest']), 'typed_raw_reference')
    return _owner.deepcopy(value)


def path(_owner, root, name, *, missing):
    _owner.role(name)
    root = Path(root).absolute()
    target = root.joinpath(*name.split('/'))
    _owner.require(target.is_relative_to(root), 'contained_path')
    for item in reversed((target, *target.parents)):
        try:
            info = item.lstat()
        except FileNotFoundError:
            _owner.require(missing, 'missing_path:' + name)
            continue
        _owner.require(not _owner.stat.S_ISLNK(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & 0x400, 'no_reparse')
        _owner.require(_owner.stat.S_ISDIR(info.st_mode) or (item == target and _owner.stat.S_ISREG(info.st_mode) and info.st_nlink == 1), 'plain_single_link')
    return target


def raw(_owner, root, name):
    return _owner.path(root, name).read_bytes()


def value(_owner, root, name):
    return _owner.codec.strict_json_loads(_owner.raw(root, name))


def wire(_owner, value):
    return (_owner.json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + '\n').encode('utf-8')


def ref_for(_owner, name, schema, data):
    return {'path': name, 'schema_version': schema, 'raw_digest': _owner.codec.raw_digest(data)}


def read_ref(_owner, obs, ref):
    ref = _owner.reference(ref)
    data = obs.read(ref['path'])
    _owner.require(_owner.codec.raw_digest(data) == ref['raw_digest'], 'reference_raw_changed')
    result = _owner.codec.strict_json_loads(data)
    _owner.require(type(result) is dict and result.get('schema_version') == ref['schema_version'], 'reference_schema')
    return data, result
