"""Segmented requests json serialization."""

from __future__ import annotations

from json import JSONDecodeError
import _b_route_codec as codec


def _decode_segmented_json(_owner, text, *, boundary=None):
    try:
        return codec.strict_json_loads(text)
    except codec.CodecError as error:
        reason = error.diagnostic.reason_code
        if boundary is not None and reason == codec.ReasonCode.DUPLICATE_KEY:
            _owner._fail(f"duplicate_{boundary}_json_key")
        if reason == codec.ReasonCode.NON_FINITE_NUMBER:
            if boundary is not None and error.diagnostic.actual == "nonfinite literal":
                _owner._fail(f"nonfinite_{boundary}_json")
            _owner._fail("nonfinite_json")
        if isinstance(error.__context__, JSONDecodeError):
            raise error.__context__ from None
        raise


def _fail(_owner, code):
    raise ValueError("segmented_request_" + code)


def _json_text(_owner, value):
    active = set()
    def check(node):
        kind = type(node)
        if kind in (dict, list):
            if id(node) in active:
                _owner._fail("cyclic_json")
            active.add(id(node))
            if kind is dict:
                if any(type(key) is not str for key in node):
                    _owner._fail("nonstring_json_key")
                for child in node.values():
                    check(child)
            else:
                for child in node:
                    check(child)
            active.remove(id(node))
        elif node is not None and kind not in (str, int, bool, float):
            _owner._fail("non_json_value")
        elif kind is float and not _owner.math.isfinite(node):
            _owner._fail("nonfinite_json")
    check(value)
    return _owner.json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _raw_digest(_owner, data):
    return "sha256:" + _owner.hashlib.sha256(data).hexdigest()


def _identity(_owner, value):
    _owner._json_text(value)
    return _owner._raw_digest(_owner.json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False).encode("utf-8"))


def _text(_owner, value, label):
    if type(value) is not str or not value:
        _owner._fail(label)
    value.encode("utf-8", errors="strict")
    return value


def _digest(_owner, value, label):
    if type(value) is not str or not _owner._DIGEST.fullmatch(value):
        _owner._fail(label)


def _closed(_owner, value, keys, label):
    if type(value) is not dict or set(value) != set(keys):
        _owner._fail(label)


def _strings(_owner, value, label, *, empty):
    if type(value) is not list or not empty and not value:
        _owner._fail(label)
    for item in value:
        _owner._text(item, label)
    if len(set(value)) != len(value):
        _owner._fail(label + "_duplicate")


def _reference(_owner, row):
    _owner._closed(row, {"segment_id", "material_id", "start", "end", "raw_digest", "order", "parent_digest"}, "segment_ref_fields")
    ident = _owner._text(row["segment_id"], "segment_id")
    _owner._text(row["material_id"], "material_id")
    for field in ("start", "end", "order"):
        if type(row[field]) is not int or row[field] < 0:
            _owner._fail("segment_" + field)
    if row["end"] < row["start"]:
        _owner._fail("segment_range")
    _owner._digest(row["raw_digest"], "segment_digest")
    _owner._digest(row["parent_digest"], "segment_parent_digest")
    return ident
