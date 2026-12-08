"""Segmented workflow completion contract."""

from __future__ import annotations

from pathlib import Path


def _completion(_owner, root, plan, results, candidate_proof):
    prefix = _owner._capture_prefix(root, plan, results)
    _owner._require(len(results) == len(plan["nodes"]), "completion.full_prefix")
    final = results[plan["nodes"][-1]["node_id"]]["response"]
    original = next(c["candidate_id"] for c in plan["manifest"]["candidates"] if c["label"] == final["selected_label"])
    value = {"schema_version": _owner.COMPLETION, "protocol": _owner.PROTOCOL, "run_id": plan["run_id"], "plan_digest": plan["plan_digest"],
             "results": [{"node_id": n["node_id"], "result_digest": results[n["node_id"]]["result_digest"]} for n in plan["nodes"]],
             "selected_original_candidate": original, "segmented_protocol_complete": True,
             "candidate_proof": candidate_proof, "legacy_all_materials_proof": False,
             "configured_reasoning_effort": "high", "provider_actual_reasoning": "unknown",
             "physical_model_identity": "unknown", "provider_model_identity": "unknown",
             "native_qualified": False, "readiness": False, "runtime_verified": False, "b_default_active": False}
    value["completion_digest"] = _owner._digest(value, "completion_digest")
    token = _owner._WorkflowCompletion(value, _owner._SEAL)
    _owner._COMPLETIONS[token] = prefix
    return token


def validate_completion(_owner, root, plan, completion):
    _owner._require(type(completion) is _owner._WorkflowCompletion and completion in _owner._COMPLETIONS, "completion.genuine_factory_token")
    values = _owner.verify_completed_prefix(root, plan, _owner._COMPLETIONS[completion])
    expected = [{"node_id": n["node_id"], "result_digest": values[n["node_id"]]["result_digest"]} for n in plan["nodes"]]
    value = completion.as_dict()
    _owner._require(value["schema_version"] == _owner.COMPLETION and value["protocol"] == _owner.PROTOCOL
             and value["plan_digest"] == plan["plan_digest"] and _owner._same(value["results"], expected)
             and value["completion_digest"] == _owner._digest(value, "completion_digest"), "completion.identity")
    _owner.verify_manifest(root, plan["manifest"])
    return value


def _capture_prefix(_owner, root, plan, results):
    value = {"root": Path(root).resolve().as_posix(), "plan_digest": plan["plan_digest"], "results": {}}
    for node in plan["nodes"][:len(results)]:
        _owner._require(node["node_id"] in results, "prefix.ordered_complete")
        token = results[node["node_id"]]
        value["results"][node["node_id"]] = _owner.validate_verified_result(plan, node, token["reservation"], token)
    _owner._require(len(value["results"]) == len(results), "prefix.foreign_node")
    return _owner._CompletedPrefix(value, _owner._SEAL)


def capture_completed_prefix(_owner, root, plan, results):
    """Only genuine, already protocol-verified result tokens can issue a prefix."""
    return _owner._capture_prefix(root, plan, results)


def verify_completed_prefix(_owner, root, plan, capture):
    _owner._require(type(capture) is _owner._CompletedPrefix and capture in _owner._ISSUED, "prefix.genuine_factory_token")
    value = capture.as_dict()
    _owner._require(value["root"] == Path(root).resolve().as_posix() and value["plan_digest"] == plan["plan_digest"], "prefix.identity")
    for result in value["results"].values():
        for path, digest in result["files"].items():
            _owner._require(_owner._raw(_owner._read(root, path)) == digest, "prefix.original_artifact_changed")
        _owner._require(_owner._same(result["policy_identity"], _owner.policy_identity(root)), "prefix.source_policy_changed")
    return value["results"]
