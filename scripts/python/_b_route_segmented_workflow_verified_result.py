"""Segmented workflow verified result."""

from __future__ import annotations

from pathlib import Path


def validate_verified_result(_owner, plan, node, reservation, result):
    _owner._require(type(result) is _owner.VerifiedResult and result in _owner._ISSUED, "result.genuine_factory_token")
    value = result.as_dict()
    _owner._require(value["schema_version"] == _owner.RESULT and value["protocol"] == _owner.PROTOCOL
             and value["plan_digest"] == plan["plan_digest"] and value["node_id"] == node["node_id"]
             and _owner._same(value["reservation"], reservation)
             and value["result_digest"] == _owner._digest(value, "result_digest"), "result.identity")
    _owner.validate_paid_binding(Path(value["root"]), plan, node, reservation, value["binding"], request_sha256=value["request_sha256"])
    workspace = Path(reservation["workspace"])
    _owner._require(type(value.get("workspace_files")) is list
             and sorted(p.name for p in workspace.iterdir()) == value["workspace_files"], "result.workspace_inventory_changed")
    import _b_route_segmented_runtime as authority
    import _b_route_segmented_requests as requests
    execution = value["binding"]["host_execution"]
    _owner._require(execution.get("command_scope") == "original-logical-runner-argv", "result.command_scope")
    authority.replay_runner_transport(Path(value["root"]), execution.get("source_transport"), logical_command=execution["command"])
    envelope = requests.read_input_envelope(Path(value["root"]), Path(value["binding"]["workspace"]))
    physical_response = _owner.codec.strict_json_loads(_owner._read(workspace, "output.json"))
    _owner._require(_owner._same(_owner.decode_response_wire(physical_response, envelope), value["response"]), "result.original_response_wire")
    _owner._require(_owner._same(value["candidate_products"], envelope["candidate_products"]), "result.original_product_evidence")
    _owner.verify_response(plan, node, value["response"], candidate_products=value["candidate_products"], candidate_contract=envelope["candidate_contract"])
    for path, digest in value["files"].items():
        _owner._require(_owner._raw(_owner._read(Path(value["root"]), path)) == digest, "result.artifact_changed")
    return value


def replay_verified_result(_owner, root, plan, node, reservation, stored):
    """Resume replays captured original protocol; persisted booleans grant none."""
    _owner._require(type(stored) is dict and stored.get("schema_version") == _owner.RESULT
             and stored.get("result_digest") == _owner._digest(stored, "result_digest"), "resume.result")
    import _b_route_planning_runtime as runtime
    import _b_route_segmented_runtime as authority
    _owner._require(stored.get("root") == Path(root).resolve().as_posix(), "resume.root")
    _owner._require(_owner._same(stored.get("reservation"), reservation), "resume.original_paid_reservation")
    observed = _owner.validate_paid_binding(root, plan, node, reservation, stored["binding"], request_sha256=stored["request_sha256"])
    _owner._require(stored["binding"]["runner_info"].get("requested_reasoning_effort") == "high", "resume.high")
    execution = stored["binding"]["host_execution"]
    _owner._require(execution.get("command_scope") == "original-logical-runner-argv", "resume.logical_command_scope")
    authority.replay_runner_transport(root, execution.get("source_transport"), logical_command=execution["command"])
    from _planning_skill_common import _runner_prefix
    recorded_runner_path = reservation.get("model_identity", {}).get("runner", {}).get("path", "")
    official_name = (
        "gemini_isolated_model_runner.py"
        if Path(str(recorded_runner_path)).name == "gemini_isolated_model_runner.py"
        else "codex_isolated_model_runner.py"
    )
    official = Path(_owner.__file__).with_name(official_name)
    authority.replay_runner_transport(root, stored["runner_description_transport"],
                                     logical_command=[*_runner_prefix(official, suppress_bytecode=True), "--describe"])
    closed = _owner._capture_execution_close(root, observed, stored["binding"])
    _owner._require(sorted(p.name for p in Path(observed["workspace"]).iterdir()) == stored.get("workspace_files"), "resume.workspace_inventory_changed")
    response = _owner.decode_response_wire(closed["response"], observed["envelope"])
    _owner._require(_owner._same(response, stored["response"]), "resume.original_output")
    result = _owner.VerifiedResult(stored, _owner._SEAL)
    _owner.validate_verified_result(plan, node, reservation, result)
    _owner.verify_manifest(root, plan["manifest"])
    _owner._require(_owner._same(stored["policy_identity"], _owner.policy_identity(root)), "resume.source_policy_changed")
    return result
