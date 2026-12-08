"""Adoption review review primitives."""

from __future__ import annotations

from pathlib import Path


def require(_owner, value, expected, actual, code):
    if not value:
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(code, _owner.codec.Stage.BUNDLE, expected=expected, actual=actual))


def shape(_owner, value, keys, label):
    _owner.require(type(value) is dict and set(value) == set(keys), list(keys), label, _owner.codec.ReasonCode.UNKNOWN_FIELD)


def text(_owner, value):
    return _owner.json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def raw(_owner, value):
    return (_owner.json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + '\n').encode('utf-8')


def request_body(_owner, request):
    return {k: _owner.deepcopy(v) for k, v in request.items() if k != 'host_review_ref'}


def location(_owner, operation_id):
    _owner.codec.validate_business_id(operation_id)
    return _owner.BASE + '/' + _owner.hashlib.sha256(operation_id.encode('utf-8')).hexdigest()


def initialize_namespace(_owner, root):
    """Create only the fixed review parent before a managed native capture."""
    from _b_route_operation_leases import _directory as checked_directory
    from _b_route_operation_scope import _directory
    return _directory(checked_directory(Path(root).absolute()), _owner.BASE)


def _is_segmented_support_relpath(_owner, rel_name):
    if rel_name == 'segmented-plan.json':
        return True
    parts = rel_name.split('/')
    if len(parts) == 3 and parts[0] == 's' and len(parts[1]) == 3 and parts[1].isdigit():
        return parts[2] in ('req.txt', 'exec.json')
    if len(parts) == 4 and parts[0] == 's' and len(parts[1]) == 3 and parts[1].isdigit() and parts[2] == 'w':
        return parts[3] in ('p.txt', 's.json', 'o.json')
    return False


def bind_review_support(_owner, snapshot, references, operation_id):
    """Read exact review outputs in their own lane, after target freezing."""
    dual = hasattr(snapshot, 'origin_capsule')
    home = _owner.location(operation_id)
    if dual:
        _owner.require(hasattr(snapshot, '_review_target_dependencies'),
                'target body frozen before review support', operation_id)
        allowed = {home + '/' + name for name in [*_owner.support_names('semantic'), 'review.json']}
    for ref in references:
        if dual:
            name = ref['path']
            rel = name[len(home) + 1:] if name.startswith(home + '/') else ''
            _owner.require((name in allowed or _owner._is_segmented_support_relpath(rel))
                    and name not in snapshot._review_target_dependencies,
                    'only disjoint current-operation review support', name)
        snapshot.ref(ref)
        if dual:
            snapshot._review_support_dependencies[name] = snapshot.files[name]


def _target_dependencies(_owner, snapshot):
    if not hasattr(snapshot, '_review_target_dependencies'):
        snapshot._review_target_dependencies = _owner.deepcopy(snapshot.files)
        snapshot._review_support_dependencies = {}
    _owner.require(snapshot.files == {**snapshot._review_target_dependencies,
                              **snapshot._review_support_dependencies},
            'same target body plus explicitly bound review support', 'dependency drift')
    return _owner.deepcopy(snapshot._review_target_dependencies)
