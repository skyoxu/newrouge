"""Segmented workflow workflow reservation."""

from __future__ import annotations

from pathlib import Path


def _reserve_original_workflow_turn(_owner, root, run_dir, plan, node, results, session, policy, requests):
    _owner.verify_manifest(root, plan["manifest"])
    _owner._require(_owner._same(policy, _owner.policy_identity(root)), "source_policy.changed")
    envelope = _owner._envelope(root, plan, node, results, run_dir=run_dir)
    request = requests.render_request(root, envelope=envelope, schema=_owner.output_schema(envelope),
                instruction=_owner.phase_instruction(node["phase"], node["final"]),
                workspace=session.workspace(node), output_reserve=node["output_reserve"])
    requests.verify_rendered_request(root, request)
    input_archive_ref = requests.archive_request_inputs(root, request)
    timeout = session.timeout(node)
    prompt_ref = {"path": Path(request["prompt_path"]).relative_to(root).as_posix(),
                  "schema_version": "newrouge.b-route-segmented-prompt.v1",
                  "raw_digest": _owner._raw(Path(request["prompt_path"]).read_bytes())}
    schema_ref = {"path": Path(request["schema_path"]).relative_to(root).as_posix(),
                  "schema_version": "newrouge.b-route-segmented-output-schema.v1",
                  "raw_digest": _owner._raw(Path(request["schema_path"]).read_bytes())}
    identity = {"protocol": _owner.PROTOCOL, "plan_digest": plan["plan_digest"], "node_id": node["node_id"],
                "phase": node["phase"], "request_sha256": request["request_sha256"],
                "input_measurement": request["measurement"], "output_reserve": node["output_reserve"],
                "source_hashes": _owner.deepcopy(policy), "schema_digest": request["schema_digest"],
                "request_ref": prompt_ref, "schema_ref": schema_ref, "input_archive_ref": input_archive_ref,
                "timeout_sec": timeout}
    reservation = session.reserve(node, identity, rendered_request=request,
                                  completed_prefix=_owner._capture_prefix(root, plan, results))
    return envelope, request, reservation
