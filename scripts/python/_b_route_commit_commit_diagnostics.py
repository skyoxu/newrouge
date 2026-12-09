"""Commit commit diagnostics."""

from __future__ import annotations


def _fail(_owner, expected, actual, code, resume):
    raise _owner.codec.CodecError(_owner.codec.Diagnostic(code, _owner.codec.Stage.BUNDLE,
        expected=expected, actual=actual, resume_ref=resume))


def _require(_owner, condition, expected, actual, code):
    if not condition:
        _owner._fail(expected, actual, code)


def _encode(_owner, raw):
    return None if raw is None else _owner.base64.b64encode(raw).decode('ascii')


def _decode(_owner, value):
    if value is None:
        return None
    try:
        return _owner.base64.b64decode(value, validate=True)
    except (ValueError, TypeError):
        _owner._fail('complete original bytes', 'invalid base64', _owner.codec.ReasonCode.INVALID_JSON)


def _digest(_owner, raw):
    return None if raw is None else _owner.codec.raw_digest(raw)


def _paths(_owner, operation_id):
    home = _owner.journal._operation_ref(operation_id).rsplit('/', 1)[0]
    return home + '/commit.json', home + '/commit.pending.json'


def _read(_owner, root, relative, *, optional):
    path = _owner.journal._operation_path(root, relative)
    if optional and not path.exists():
        return None
    return _owner.codec.read_reference_bytes(root, relative)
