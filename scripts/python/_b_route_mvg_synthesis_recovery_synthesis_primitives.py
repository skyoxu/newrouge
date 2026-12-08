"""Mvg synthesis recovery synthesis primitives."""

from __future__ import annotations


def require(_owner, value, reason):
    if not value:
        raise ValueError("b_route_mvg_synthesis_recovery:" + reason)


def same(_owner, left, right):
    return _owner.codec.canonical_digest(left) == _owner.codec.canonical_digest(right)


def image(_owner, raw):
    return {"raw_digest": _owner.codec.raw_digest(raw), "bytes_base64": _owner.base64.b64encode(raw).decode("ascii")}


def image_bytes(_owner, value):
    _owner.require(type(value) is dict and set(value) == {"raw_digest", "bytes_base64"}, "image_shape")
    raw = _owner.base64.b64decode(value["bytes_base64"], validate=True)
    _owner.require(_owner.codec.raw_digest(raw) == value["raw_digest"], "image_digest")
    return raw


def read(_owner, root, reference):
    return _owner.codec.strict_json_loads(_owner.codec.read_reference_bytes(root, reference))


def _number(_owner, value):
    return type(value) in (int, float) and _owner.math.isfinite(value) and value >= 0


def _integer(_owner, value, expected):
    return type(value) is int and value == expected


def _active_recovery(_owner, state):
    epoch = state.get("b_route_execution_transition") or {}
    reference = state.get(_owner.REFERENCE)
    if epoch.get("schema_version") == _owner.MVG_EPOCH_SCHEMA:
        _owner.require(type(reference) is dict and bool(reference), "typed_epoch_requires_recovery_reference")
    if reference:
        _owner.require(type(reference) is dict, "recovery_reference_not_object")
        return True
    return False
