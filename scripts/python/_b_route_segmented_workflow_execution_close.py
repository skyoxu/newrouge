"""Segmented workflow execution close."""

from __future__ import annotations

from pathlib import Path


def _capture_execution_close(_owner, root, request, binding):
    import _b_route_planning_runtime as runtime
    import _b_route_segmented_runtime as authority
    _owner._require(binding["runner_info"].get("requested_reasoning_effort") == "high", "execution.high")
    response = runtime.verify_call(binding)
    execution = binding["host_execution"]
    _owner._require(execution.get("command_scope") == "original-logical-runner-argv", "execution.command_scope")
    authority.replay_runner_transport(root, execution.get("source_transport"), logical_command=execution["command"])
    workspace = Path(request["workspace"])
    _owner._require(workspace.resolve().is_relative_to(Path(root).resolve() / "logs/ci"), "execution.owned_workspace")
    output = Path(request["output_path"])
    pattern = _owner.re.compile(_owner.re.escape(output.name) + r"\.([0-9a-f]{32})\.(?:app-server|gemini-stream)\.jsonl")
    paths = list(workspace.iterdir())
    matches = [p for p in paths if pattern.fullmatch(p.name)]
    _owner._require(len(matches) == 1, "execution.exactly_one_protocol")
    protocol = matches[0]
    stderr = protocol.with_suffix(".stderr.txt")
    _owner._require(stderr.is_file(), "execution.paired_stderr")
    evidence = binding["receipt"].get("model_identity_evidence")
    _owner._require(type(evidence) is list and len(evidence) == 1, "execution.protocol_evidence")
    captured = _owner.base64.b64decode(evidence[0]["protocol_jsonl_base64"], validate=True)
    actual = _owner._read(workspace, protocol.name).replace(b"\r\n", b"\n")
    _owner._require(actual == captured.replace(b"\r\n", b"\n"), "execution.protocol_original_bytes")
    from _capability_input_integrity import REPORT_NAME
    names = {output.name, protocol.name, stderr.name}
    if (workspace / REPORT_NAME).exists():
        names.add(REPORT_NAME)
    inputs = {Path(request[key]).name for key in ("prompt_path", "schema_path")} | {"input.json"}
    _owner._require({p.name for p in paths} == inputs | names, "execution.unknown_workspace_artifact")
    files = {}
    for name in names:
        raw = _owner._read(workspace, name)
        files[name] = _owner._raw(raw)
    value = {"workspace": workspace.as_posix(), "files": files,
             "binding_digest": binding["binding_sha256"], "request_sha256": request["request_sha256"],
             "source_transport_digest": _owner.codec.canonical_digest(execution["source_transport"]),
             "response": response,
             "output_digest": binding["output_sha256"], "receipt_digest": _owner.codec.canonical_digest(binding["receipt"])}
    value["capture_digest"] = _owner._digest(value, "capture_digest")
    return _owner._ExecutionClose(value, _owner._SEAL)


def verify_execution_close(_owner, root, capture, *, workspace):
    _owner._require(type(capture) is _owner._ExecutionClose and capture in _owner._ISSUED, "execution_close.genuine_token")
    value = capture.as_dict()
    _owner._require(Path(value["workspace"]) == Path(workspace)
             and Path(workspace).resolve().is_relative_to(Path(root).resolve() / "logs/ci")
             and value["capture_digest"] == _owner._digest(value, "capture_digest"), "execution_close.identity")
    for name, digest in value["files"].items():
        _owner._require(_owner._raw(_owner._read(Path(workspace), name)) == digest, "execution_close.artifact_changed")
    return value
