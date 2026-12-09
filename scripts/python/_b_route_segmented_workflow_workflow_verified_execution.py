"""Segmented workflow workflow verified execution."""

from __future__ import annotations

from pathlib import Path


def _execute_reserved_workflow_turn(
    _owner, root, run_dir, plan, node, results, session, policy, envelope, request, reservation,
    runner, info, description_provenance, requests, runtime, authority, receipt_from,
    run_isolated_model, atomic_json,
):
    settled = False
    try:
        workspace = Path(request["workspace"])
        # Execution evidence lives outside the model-visible sandbox.
        host_path = workspace.parent / (workspace.name + "-execution.json")
        _owner._require(not host_path.exists(), "execution.previous_host_artifact")
        requests.verify_rendered_request(root, request)
        with authority.source_only_runner(root, runner) as call_transport:
            run_isolated_model(runner, workspace=workspace, prompt_path=Path(request["prompt_path"]),
                               output_path=Path(request["output_path"]), output_schema=Path(request["schema_path"]),
                               timeout_sec=reservation["timeout_sec"], wall_timeout_sec=reservation["timeout_sec"] + 30,
                               model_request_budget=1, execution_log=host_path, suppress_bytecode=True)
        execution = _owner.codec.strict_json_loads(host_path.read_bytes())
        execution["source_transport"] = authority.verify_runner_transport(root, call_transport,
                                                logical_command=execution["command"])
        execution["command_scope"] = "original-logical-runner-argv"
        atomic_json(host_path, execution)
        receipt = receipt_from(execution)
        binding = runtime.capture_binding(workspace, Path(request["prompt_path"]), Path(request["schema_path"]),
                      Path(request["output_path"]), request["model_prompt"], request["measurement"], host_path, info, receipt)
        close = _owner._capture_execution_close(root, request, binding)
        _owner._fresh_turn(root, run_dir, plan, results, binding)
        requests.verify_rendered_request(root, request, execution_close=close)
        # The original verifier already replayed this same immutable
        # output in _capture_execution_close, not a second paid call.
        output_raw = Path(request["output_path"]).read_bytes()
        from _capability_input_integrity import measure_request
        measure_request(output_raw.decode("utf-8", errors="strict"), max_bytes=1024 * 1024,
                        max_input_tokens=node["output_reserve"], reserved_tokens=0)
        response = _owner.verify_response(plan, node, _owner.decode_response_wire(_owner.codec.strict_json_loads(output_raw), envelope), candidate_products=envelope["candidate_products"],
                                   candidate_contract=envelope["candidate_contract"])
        _owner.verify_manifest(root, plan["manifest"])
        _owner._require(_owner._same(policy, _owner.policy_identity(root)), "source_policy.changed_during_dispatch")
        expected_names = {"prompt.txt", "input.json", "output-schema.json"} | set(close["files"])
        _owner._require({p.name for p in workspace.iterdir()} == expected_names, "execution.workspace_changed_before_publication")
        files = {(workspace / name).relative_to(root).as_posix(): _owner._raw(_owner._read(workspace, name)) for name in expected_names}
        files[host_path.relative_to(root).as_posix()] = _owner._raw(host_path.read_bytes())
        value = {"schema_version": _owner.RESULT, "protocol": _owner.PROTOCOL, "root": root.as_posix(),
                 "plan_digest": plan["plan_digest"], "node_id": node["node_id"],
                 "reservation": _owner.deepcopy(reservation), "request_sha256": request["request_sha256"],
                 "response": response, "candidate_products": _owner.deepcopy(envelope["candidate_products"]),
                 "runner_description_transport": description_provenance,
                 "workspace_files": sorted(expected_names),
                 "binding": binding, "files": files, "policy_identity": _owner.deepcopy(policy)}
        value["result_digest"] = _owner._digest(value, "result_digest")
        result = _owner.VerifiedResult(value, _owner._SEAL)
        session.complete(reservation, result)
        settled = True
        _owner.validate_verified_result(plan, node, reservation, result)
        results[node["node_id"]] = result
    except BaseException as exc:
        if not settled:
            try:
                session.fail(reservation, {"reason": type(exc).__name__, "message": str(exc)})
            except Exception as close_error:
                # A stale authority or interrupted publication must not
                # overwrite the original failure or unlock a retry.
                exc.add_note("segmented_failure_publication_blocked:" + str(close_error))
        raise
