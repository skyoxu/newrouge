"""Execution validation."""

from __future__ import annotations

def require(_owner, condition, expected, actual, code):
    if not condition:
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(code, _owner.codec.Stage.BUNDLE, expected=expected, actual=actual))


def shape(_owner, value, fields, label):
    _owner.require(type(value) is dict and set(value) == set(fields), list(fields), label, _owner.codec.ReasonCode.UNKNOWN_FIELD)
