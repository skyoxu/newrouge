"""Segmented requests public rendering."""

from __future__ import annotations

from pathlib import Path
import _b_route_segmented_requests_json_serialization as _json_serialization


def render_request(_owner, root, *, envelope, schema, instruction, workspace, output_reserve):
    """Create three new input files and bound the exact native JSON wrapper."""
    # Take a JSON snapshot before deriving any file, digest or measurement.
    envelope = _json_serialization._decode_segmented_json(_owner, _owner._json_text(envelope))
    schema = _json_serialization._decode_segmented_json(_owner, _owner._json_text(schema))
    _owner._envelope(envelope, output_reserve)
    if type(schema) is not dict:
        _owner._fail("schema_not_object")
    _owner._text(instruction, "instruction")
    root, workspace = _owner._location(root, workspace)
    if workspace.exists():
        _owner._fail("workspace_already_exists")
    inputs = {"prompt.txt": _owner.wire_instruction(instruction).encode("utf-8"),
        "input.json": (_owner._json_text(_owner.encode_input_envelope(envelope)) + "\n").encode("utf-8"),
        "output-schema.json": (_owner._json_text(schema) + "\n").encode("utf-8")}
    workspace.mkdir(parents=True, exist_ok=False)
    _owner._location(root, workspace)
    for name, raw in inputs.items():
        with (workspace / name).open("xb") as stream:
            stream.write(raw)
            stream.flush()
            _owner.os.fsync(stream.fileno())
    prompt_path, schema_path, output_path = (workspace / name for name in
        ("prompt.txt", "output-schema.json", "output.json"))
    if {path.name for path in workspace.iterdir()} != _owner._INPUT_NAMES:
        _owner._fail("unexpected_workspace_member")
    pins = {}
    for name, raw in inputs.items():
        observed, identity = _owner._read_plain(workspace / name)
        if observed != raw:
            _owner._fail("input_changed")
        pins[name] = (raw, identity)
    model_prompt = _owner._model_prompt(workspace, prompt_path, output_path)
    _owner._text(model_prompt, "model_prompt")
    full_request = _owner._json_text({"prompt": model_prompt, "output_schema": schema})
    report = _owner._measure(full_request, output_reserve)
    _owner._measurement(report, full_request, output_reserve)
    value = _owner.RenderedRequest(_owner._SEAL, {"workspace": workspace, "prompt_path": prompt_path,
        "output_path": output_path, "schema_path": schema_path, "model_prompt": model_prompt,
        "full_request": full_request, "request_sha256": _owner._raw_digest(full_request.encode("utf-8")),
        "measurement": report, "envelope_digest": _owner._identity(envelope), "schema_digest": _owner._identity(schema)})
    directories = {}
    for path in (root, workspace):
        info = path.lstat()
        directories[path] = (info.st_dev, info.st_ino)
    _owner._ISSUED[value] = {"root": root, "workspace": workspace, "pins": pins,
        "schema": _owner.deepcopy(schema), "reserve": output_reserve, "directories": directories}
    _owner.verify_rendered_request(root, value)
    return value


def verify_rendered_request(_owner, root, request, *, execution_close):
    """Close original inputs; post-execution files require the core's typed grant."""
    if type(request) is not _owner.RenderedRequest or request not in _owner._ISSUED:
        _owner._fail("request_not_issued")
    state = _owner._ISSUED[request]
    root, workspace = _owner._location(root, state["workspace"])
    if root != state["root"]:
        _owner._fail("request_root_changed")
    for path, identity in state["directories"].items():
        current = path.lstat()
        if (current.st_dev, current.st_ino) != identity:
            _owner._fail("request_directory_replaced")
    artifact = None
    if execution_close is not None:
        from _b_route_segmented_workflow import verify_execution_close
        artifact = verify_execution_close(root, execution_close, workspace=workspace)
        if (type(artifact) is not dict or type(artifact.get("files")) is not dict
                or artifact.get("request_sha256") != request["request_sha256"]):
            _owner._fail("execution_close_binding")
    extra = {} if artifact is None else artifact["files"]
    if (any(type(name) is not str or Path(name).name != name or name in _owner._INPUT_NAMES
            for name in extra) or artifact is not None and "output.json" not in extra):
        _owner._fail("execution_close_file_roles")
    if artifact is not None:
        for name in ("binding_digest", "receipt_digest", "output_digest"):
            _owner._digest(artifact.get(name), "execution_close_" + name)
        if artifact["output_digest"] != extra["output.json"]:
            _owner._fail("execution_close_output_binding")
    expected = _owner._INPUT_NAMES | set(extra)
    if {path.name for path in workspace.iterdir()} != expected:
        _owner._fail("unexpected_workspace_member")
    for name, (raw, identity) in state["pins"].items():
        current, current_identity = _owner._read_plain(workspace / name)
        if current != raw or current_identity != identity:
            _owner._fail("input_changed")
    for name, expected_digest in extra.items():
        _owner._digest(expected_digest, "execution_close_digest")
        current, _identity_value = _owner._read_plain(workspace / name)
        if _owner._raw_digest(current) != expected_digest:
            _owner._fail("execution_artifact_changed")
    if artifact is None:
        current_prompt = _owner._model_prompt(workspace, request["prompt_path"], request["output_path"])
        if current_prompt != request["model_prompt"]:
            _owner._fail("model_prompt_changed")
    current_request = _owner._json_text({"prompt": request["model_prompt"], "output_schema": state["schema"]})
    if current_request != request["full_request"]:
        _owner._fail("final_wrapper_changed")
    _owner._measurement(request["measurement"], current_request, state["reserve"])
    if {path.name for path in workspace.iterdir()} != expected:
        _owner._fail("workspace_membership_changed")
    return _owner.deepcopy(artifact)
