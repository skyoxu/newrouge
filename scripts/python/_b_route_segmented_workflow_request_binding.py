"""Segmented workflow request binding."""

from __future__ import annotations

from pathlib import Path


def validate_request_identity(_owner, root, plan, node, identity, workspace, witness, *, rendered_request, completed_prefix):
    """Charge only the genuine final-render token and its current original bytes."""
    import _b_route_segmented_requests as requests
    _owner._keys(identity, "protocol request_sha256 plan_digest node_id phase input_measurement output_reserve source_hashes schema_digest request_ref schema_ref input_archive_ref timeout_sec", "request_identity")
    requests.verify_rendered_request(root, rendered_request)
    _owner._require(Path(rendered_request["workspace"]) == Path(workspace)
             and identity["protocol"] == _owner.PROTOCOL and identity["plan_digest"] == plan["plan_digest"]
             and identity["node_id"] == node["node_id"] and identity["phase"] == node["phase"]
             and type(identity["output_reserve"]) is int and identity["output_reserve"] == node["output_reserve"]
             and identity["request_sha256"] == rendered_request["request_sha256"]
             and _owner._same(identity["input_measurement"], rendered_request["measurement"])
             and identity["schema_digest"] == rendered_request["schema_digest"]
             and _owner._same(identity["source_hashes"], _owner.policy_identity(root))
             and type(identity["timeout_sec"]) is int and identity["timeout_sec"] > 0,
             "request_identity.final_render")
    envelope = requests.read_input_envelope(root, workspace)
    prefix_values = _owner.verify_completed_prefix(root, plan, completed_prefix)
    _owner._require(len(prefix_values) == node["ordinal"], "request_identity.actual_prefix_length")
    prefix_tokens = {key: _owner.VerifiedResult(value, _owner._SEAL) for key, value in prefix_values.items()}
    expected_envelope = _owner._envelope(root, plan, node, prefix_tokens,
                                 run_dir=Path(root) / Path(witness["run_path"]).parent)
    _owner._require(_owner._same(envelope, expected_envelope), "request_identity.full_current_envelope")
    _owner._require(envelope["plan_digest"] == plan["plan_digest"] and envelope["node_id"] == node["node_id"]
             and envelope["protocol"] == _owner.PROTOCOL and envelope["phase"] == node["phase"]
             and envelope["ordinal"] == node["ordinal"]
             and envelope["candidate_labels"] == node["candidate_labels"]
             and _owner._same(envelope["obligations"], [o for o in plan["obligations"] if o["obligation_id"] in node["obligation_ids"]]),
             "request_identity.envelope")
    _owner._require(_owner._same(_owner.codec.strict_json_loads(Path(rendered_request["schema_path"]).read_bytes()), _owner.output_schema(envelope))
             and Path(rendered_request["prompt_path"]).read_text(encoding="utf-8") == requests.wire_instruction(_owner.phase_instruction(node["phase"], node["final"])),
             "request_identity.original_instruction_schema")
    _owner._require(witness["run_id"] == plan["run_id"] and witness["plan_digest"] == plan["plan_digest"], "request_identity.native_run")
    for key, target_key in (("request_ref", "prompt_path"), ("schema_ref", "schema_path")):
        reference = identity[key]
        _owner._keys(reference, "path schema_version raw_digest", "request_identity." + key)
        expected_schema = ("newrouge.b-route-segmented-prompt.v1" if key == "request_ref"
                           else "newrouge.b-route-segmented-output-schema.v1")
        _owner._require(_owner._safe(root, reference["path"]) == Path(rendered_request[target_key])
                 and reference["raw_digest"] == _owner._raw(_owner._read(root, reference["path"]))
                 and reference["schema_version"] == expected_schema, "request_identity.reference_bytes")
    requests.verify_rendered_request(root, rendered_request)
    observed = requests.verify_request_archive(root, archive_ref=identity["input_archive_ref"],
                                               workspace=workspace, request_identity=identity)
    _owner._require(observed["model_prompt"] == rendered_request["model_prompt"]
             and observed["full_request"] == rendered_request["full_request"], "request_identity.original_archive_render")
    return _owner.deepcopy(identity)


def validate_paid_binding(_owner, root, plan, node, reservation, binding, *, request_sha256):
    """Close real request evidence to the immutable already-paid reservation.

    The input-only archive is permanent, outside the model workspace, and fixed
    before reserve. The request owner invokes the unchanged official serializer
    there and compares the original workspace's three actual input byte strings;
    no generated sidecar is moved, masked or treated as an input.
    """
    import _b_route_segmented_requests as requests
    import _b_route_segmented_runtime as authority
    from _planning_skill_common import _runner_prefix
    _owner._require(type(reservation) is dict and type(reservation.get("request_identity")) is dict
             and type(reservation.get("workspace")) is str and type(reservation.get("model_identity")) is dict,
             "paid_binding.original_reservation_required")
    # This observer reads the actual original ledger/registry/claim, not another
    # caller-supplied copy. A charged reservation does not by itself grant any
    # completed/semantic status; the original protocol and all gates still run.
    authority.assert_paid_reservation(root, plan, node, reservation)
    identity = reservation["request_identity"]
    _owner._keys(identity, "protocol request_sha256 plan_digest node_id phase input_measurement output_reserve source_hashes schema_digest request_ref schema_ref input_archive_ref timeout_sec", "paid_binding.request_identity")
    _owner._require(identity["protocol"] == _owner.PROTOCOL and identity["plan_digest"] == plan["plan_digest"]
             and identity["node_id"] == node["node_id"] and identity["phase"] == node["phase"]
             and reservation.get("phase") == node["phase"] and reservation.get("run_id") == plan["run_id"]
             and type(reservation.get("timeout_sec")) is int and reservation["timeout_sec"] > 0
             and reservation["timeout_sec"] == identity["timeout_sec"]
             and type(identity["output_reserve"]) is int and identity["output_reserve"] == node["output_reserve"],
             "paid_binding.claim_identity")
    workspace = Path(reservation["workspace"])
    _owner._require(workspace.is_absolute() and ".." not in workspace.parts, "paid_binding.workspace_path")
    observed = requests.verify_request_archive(root, archive_ref=identity["input_archive_ref"],
                                               workspace=workspace, request_identity=identity)
    expected_paths = {"workspace": workspace, "prompt_path": workspace / "prompt.txt",
                      "schema_path": workspace / "output-schema.json", "output_path": workspace / "output.json"}
    for key, expected in expected_paths.items():
        value = binding.get(key)
        _owner._require(type(value) is str and Path(value).is_absolute() and ".." not in Path(value).parts
                 and Path(value) == expected, "paid_binding.original_paths")
    _owner._require(binding.get("request_payload") == observed["model_prompt"]
             and _owner._raw(observed["full_request"].encode("utf-8")) == identity["request_sha256"] == request_sha256
             and _owner._same(binding.get("measurement"), identity["input_measurement"])
             and _owner._same(observed["measurement"], identity["input_measurement"])
             and _owner.codec.canonical_digest(observed["schema"]) == identity["schema_digest"]
             and _owner._same(observed["schema"], _owner.output_schema(observed["envelope"])), "paid_binding.actual_request_changed")
    _owner._require(observed["envelope"]["protocol"] == _owner.PROTOCOL
             and observed["envelope"]["plan_digest"] == plan["plan_digest"]
             and observed["envelope"]["node_id"] == node["node_id"]
             and observed["envelope"]["phase"] == node["phase"], "paid_binding.original_envelope")
    native_runner = reservation["model_identity"].get("runner")
    runner_script = (
        "gemini_isolated_model_runner.py"
        if type(native_runner) is dict
        and type(native_runner.get("path")) is str
        and Path(native_runner["path"]).name == "gemini_isolated_model_runner.py"
        else "codex_isolated_model_runner.py"
    )
    runner = _owner._safe(Path(_owner.__file__).resolve().parents[2], "scripts/python/" + runner_script)
    _owner._require(type(native_runner) is dict and type(native_runner.get("path")) is str
             and Path(native_runner["path"]) == runner and native_runner.get("raw_digest") == _owner._raw(runner.read_bytes())
             and _owner._same(binding.get("runner_info"), native_runner.get("description")), "paid_binding.original_official_runner")
    expected_command = [*_runner_prefix(runner, suppress_bytecode=True), "--workspace", str(workspace),
                        "--prompt-file", str(expected_paths["prompt_path"]), "--output", str(expected_paths["output_path"]),
                        "--timeout-sec", str(reservation["timeout_sec"]), "--output-schema", str(expected_paths["schema_path"]),
                        "--model-request-budget", "1"]
    execution = binding.get("host_execution")
    _owner._require(type(execution) is dict and execution.get("command_scope") == "original-logical-runner-argv"
             and _owner._same(execution.get("command"), expected_command), "paid_binding.original_execution_argv")
    authority.replay_runner_transport(root, execution.get("source_transport"), logical_command=expected_command)
    return observed
