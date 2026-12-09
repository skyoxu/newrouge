"""Preflight primitives."""

from __future__ import annotations

def fail(_owner, code, path, expected, actual, entity):
    raise _owner.codec.CodecError(_owner.codec.Diagnostic(code, _owner.codec.Stage.BUNDLE,
        str(entity) if entity is not None else None,
        {"path": path, "value": expected}, {"path": path, "value": actual}, path))


def shape(_owner, value, fields, path):
    if type(value) is not dict or set(value) != set(fields):
        _owner.fail(_owner.codec.ReasonCode.INVALID_TYPE, path, sorted(fields), "missing or unknown fields")


def text(_owner, value, path):
    if type(value) is not str or not value.strip() or value != value.strip():
        _owner.fail(_owner.codec.ReasonCode.INVALID_TYPE, path, "nonempty unpadded string", value)
    return value


def path(_owner, value):
    try:
        _owner.inventory.canonical_path(value, allow_logs=True)
    except (TypeError, ValueError):
        _owner.fail(_owner.codec.ReasonCode.UNSAFE_PATH, str(value), "canonical repository-relative POSIX path", value)
    return value


def digest(_owner, value, location):
    return _owner.protection._checked_digest(value, location)
