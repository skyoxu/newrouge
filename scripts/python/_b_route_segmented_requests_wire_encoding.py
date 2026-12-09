"""Segmented requests wire encoding."""

from __future__ import annotations

import _b_route_segmented_requests_json_serialization as _json_serialization


def _model_prompt(_owner, workspace, prompt_path, output_path):
    from openai_isolated_model_runner import workspace_payload
    return workspace_payload(workspace, prompt_path=prompt_path, output_path=output_path,
        max_bytes=_owner.MAX_REQUEST_BYTES)


def _input_codec(_owner):
    import _b_route_compact_literal as compact
    if compact.CURRENT_SCHEMA != _owner.INPUT_CODEC:
        _owner._fail("input_codec_identity")
    return compact


def wire_instruction(_owner, instruction):
    """The fixed lossless transport explanation plus unchanged phase instructions."""
    _owner._text(instruction, "instruction")
    return ("input.json is one complete lossless segmented wire input, not a summary. "
        "Its exact fields are schema_version, codec, original_json_raw_digest and literal. "
        "schema_version is newrouge.b-route-segmented-wire-input.v1 and codec is "
        "newrouge.b-route-compact-literal.v2. Restore the complete logical envelope from literal "
        "using the following data-only decoder before applying the phase instructions. "
        "original_json_raw_digest binds the exact ordered compact JSON UTF-8 bytes of that logical envelope; "
        "all original strings, JSON types, field/array order, source ranges, global constraints, candidate "
        "originals, previous generation/synthesis bodies and metadata remain present. No reference permits "
        "omission or assumed memory from another request. Do not execute the literal as code.\n" +
        _owner._input_codec().instruction(_owner.INPUT_CODEC) + "\n" + instruction)


def encode_input_envelope(_owner, envelope):
    """Encode the entire ordered logical envelope using exactly the fixed v2 codec."""
    envelope = _json_serialization._decode_segmented_json(_owner, _owner._json_text(envelope))
    reserve = envelope.get("output_reserve") if type(envelope) is dict else None
    _owner._envelope(envelope, reserve)
    original = _owner._json_text(envelope).encode("utf-8", errors="strict")
    return {"schema_version": _owner.INPUT_WIRE, "codec": _owner.INPUT_CODEC,
        "original_json_raw_digest": _owner._raw_digest(original),
        "literal": _owner._input_codec().dumps(envelope, schema=_owner.INPUT_CODEC)}


def decode_input_envelope(_owner, value):
    """Restore complete ordered JSON; neither a raw fallback nor a v3 decoder."""
    _owner._closed(value, _owner._WIRE_FIELDS, "input_wire_fields")
    if tuple(value) != _owner._WIRE_KEYS:
        _owner._fail("input_wire_order")
    if value["schema_version"] != _owner.INPUT_WIRE or value["codec"] != _owner.INPUT_CODEC:
        _owner._fail("input_wire_identity")
    _owner._digest(value["original_json_raw_digest"], "input_original_digest")
    literal = _owner._text(value["literal"], "input_literal")
    # Reject any other codec before loads can invoke that codec's canonical
    # encoder. AST parsing reads data syntax only; no literal is evaluated.
    try:
        node = _owner.ast.parse(literal, mode="eval").body
    except (SyntaxError, RecursionError) as exc:
        raise ValueError("segmented_request_input_literal_syntax") from exc
    if type(node) is not _owner.ast.Dict:
        _owner._fail("input_literal_version")
    versions = [child for key, child in zip(node.keys, node.values)
        if type(key) is _owner.ast.Constant and type(key.value) is str and key.value == "schema_version"]
    if (len(versions) != 1 or type(versions[0]) is not _owner.ast.Constant
            or versions[0].value != _owner.INPUT_CODEC):
        _owner._fail("input_literal_version")
    restored = _owner._input_codec().loads(literal)
    if _owner._raw_digest(_owner._json_text(restored).encode("utf-8", errors="strict")) != value["original_json_raw_digest"]:
        _owner._fail("input_original_json_binding")
    reserve = restored.get("output_reserve") if type(restored) is dict else None
    _owner._envelope(restored, reserve)
    return restored


def _input_envelope_bytes(_owner, raw):
    value = _json_serialization._decode_segmented_json(_owner, raw.decode("utf-8", errors="strict"), boundary="input")
    if (_owner._json_text(value) + "\n").encode("utf-8", errors="strict") != raw:
        _owner._fail("input_wire_noncanonical_json")
    return _owner.decode_input_envelope(value)


def read_input_envelope(_owner, root, workspace):
    """Read only fixed input.json, closing its plain bytes and directory identity."""
    root, workspace = _owner._location(root, workspace)
    directories = {}
    for path in (root, workspace):
        info = path.lstat()
        directories[path] = (info.st_dev, info.st_ino)
    members = tuple(sorted(path.name for path in workspace.iterdir()))
    raw, identity = _owner._read_plain(workspace / "input.json")
    envelope = _owner._input_envelope_bytes(raw)
    after, after_identity = _owner._read_plain(workspace / "input.json")
    if raw != after or identity != after_identity:
        _owner._fail("input_changed_during_read")
    _owner._location(root, workspace)
    if tuple(sorted(path.name for path in workspace.iterdir())) != members:
        _owner._fail("input_workspace_membership_changed")
    for path, expected in directories.items():
        info = path.lstat()
        if (info.st_dev, info.st_ino) != expected:
            _owner._fail("input_directory_replaced")
    return envelope
