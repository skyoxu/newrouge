"""Adoption adoption diagnostics."""

from __future__ import annotations

from pathlib import Path


def fail(_owner, reason, expected, actual, operation_id, resume_ref):
    raise _owner.codec.CodecError(_owner.codec.Diagnostic(reason, _owner.codec.Stage.BUNDLE,
        operation_id, expected, actual, resume_ref))


def require(_owner, value, expected, actual, reason):
    if not value:
        _owner.fail(reason, expected, actual)


def operation_ref(_owner, operation_id):
    _owner.codec.validate_business_id(operation_id)
    key = _owner.hashlib.sha256(operation_id.encode('utf-8')).hexdigest()
    return 'logs/ci/b-route-operations/operations/' + key + '/operation.json'


def safe_path(_owner, root, name):
    _owner.codec.validate_reference_path(name)
    _owner.require(not any(p.lower() in {'.codex', '.aws', '.ssh', 'sessions', 'credentials'}
                    for p in name.split('/')), 'project evidence path', name,
            _owner.codec.ReasonCode.UNSAFE_PATH)
    return _owner.sources.checked_path(Path(root).resolve(), name)
