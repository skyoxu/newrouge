"""Selector recovery selector primitives."""

from __future__ import annotations

from pathlib import Path


def require(_owner, value, reason):
    if not value:
        raise ValueError("b_route_selector_recovery:" + reason)


def same(_owner, left, right):
    return _owner.codec.canonical_digest(left) == _owner.codec.canonical_digest(right)


def _closed_publication_images(_owner, value):
    _owner.require(value is None or type(value) is dict and set(value) <= set(_owner._TRANSACTIONS)
            and all(type(raw) is bytes for raw in value.values()), "closed_original_publication_images")
    return tuple(sorted((value or {}).items()))


def _publication_material_scope(_owner, root, images):
    """Carry raw input only; no verification result, witness or cache is shared."""
    material = _owner._closed_publication_images(images)
    _owner.require(_owner._PUBLICATION_MATERIALS.get() is None, "publication_material_action_already_active")
    token = _owner._PUBLICATION_MATERIALS.set((Path(root).resolve(), material))
    try:
        yield
    finally:
        _owner._PUBLICATION_MATERIALS.reset(token)


def _images_for_action(_owner, root, supplied):
    material = _owner._closed_publication_images(supplied)
    active = _owner._PUBLICATION_MATERIALS.get()
    if active is None:
        return dict(material) if supplied is not None else None
    _owner.require(active[0] == Path(root).resolve(), "publication_material_root_changed")
    _owner.require(supplied is None or material == active[1], "publication_material_action_changed")
    return dict(active[1])


def _integer(_owner, value, expected):
    return type(value) is int and value == expected


def _number(_owner, value):
    return type(value) in (int, float) and _owner.math.isfinite(value) and value >= 0


def read(_owner, root, reference):
    return _owner.codec.strict_json_loads(_owner.codec.read_reference_bytes(root, reference))


def is_selector_recovery(_owner, state):
    epoch = state.get("b_route_execution_transition") or {}
    reference = state.get(_owner.REFERENCE)
    if epoch.get("schema_version") == _owner.SELECTOR_EPOCH_SCHEMA:
        _owner.require(type(reference) is dict and bool(reference), "typed_epoch_requires_reference")
    if reference:
        _owner.require(type(reference) is dict, "reference_not_object")
        return True
    return False


def image(_owner, raw):
    return {"raw_digest": _owner.codec.raw_digest(raw), "bytes_base64": _owner.base64.b64encode(raw).decode("ascii")}


def image_bytes(_owner, value):
    _owner.require(type(value) is dict and set(value) == {"raw_digest", "bytes_base64"}, "image_shape")
    raw = _owner.base64.b64decode(value["bytes_base64"], validate=True)
    _owner.require(_owner.codec.raw_digest(raw) == value["raw_digest"], "image_changed")
    return raw
