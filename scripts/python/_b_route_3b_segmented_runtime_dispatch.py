"""Bind segmented calls to their measured execution inputs."""

from __future__ import annotations

from pathlib import Path


def _bind_dispatch_phase(m, runtime, root, run_dir, state, frozen, workspace, prompt_path, schema_path, schema, request):
    instruction = prompt_path.read_text(encoding="utf-8")
    if instruction.startswith("Use complete governed originals"):
        materials = m.verify_segmented_materials(
            {"prompt_path": str(prompt_path), "schema_path": str(schema_path)},
            state,
            frozen,
            readonly=True,
        )
        if materials["phase"] == "generation":
            if materials.get("repair_issue") is not None:
                r_scope = materials.get("repair_scope")
                prior_c = materials.get("prior_candidate")
                if (
                    materials.get("repair_scope_policy") != runtime.REPAIR_SCOPE_POLICY
                    or not isinstance(prior_c, dict)
                    or not isinstance(r_scope, dict)
                    or r_scope.get("policy") != runtime.REPAIR_SCOPE_POLICY
                    or r_scope.get("before_sha256") != prior_c.get("proposal_sha256")
                    or r_scope.get("issue_sha256") != m.canonical_sha(materials["repair_issue"])
                ):
                    raise ValueError("b_route_segmented_repair_dispatch_policy_invalid")
            elif (
                materials.get("prior_candidate") is not None
                or materials.get("repair_scope_policy") is not None
                or materials.get("repair_scope") is not None
            ):
                raise ValueError("b_route_generation_unbound_prior_candidate")
        request["fresh_lineage_identity"] = materials["lineage_identity"]
        request["synthesis"] = (
            materials["phase"] == "generation" and materials["root_request"]["stage"] == "synthesis"
        )
    else:
        materials = m.wire.read_prompt(instruction, runtime.wire_delivery(state))
        if materials.get("phase") == "selection":
            m.check_segmented_selector_materials(
                root, run_dir, state, materials, workspace.parents[2]
            )
            if instruction != m.segmented_selector_prompt(materials) or not runtime.same_json(
                schema, runtime.selection_schema(state)
            ):
                raise ValueError("b_route_segmented_selector_dispatch_changed")
            request["segmented_selector_policy"] = m.SEGMENTED_SELECTOR_POLICY
        elif materials.get("phase") == "selection_pair":
            pair = materials["identity"]["pair"]
            pair_no = materials["identity"]["pair_index"]
            comp_ws = workspace.parents[3]
            if workspace.parents[2].name != f"p{pair_no}":
                raise ValueError("b_route_segmented_selector_pair_workspace_changed")
            expected_index, full_materials, _ = m._reconstruct_selector_expected_and_full(
                root, run_dir, state, materials["identity"]["order_index"], comp_ws
            )
            if not expected_index.get("tournament_mode"):
                raise ValueError("b_route_segmented_selector_tournament_unactivated")
            expected_pair_mat, expected_pair_prompt, expected_pair_schema = m._build_pair_materials_and_prompt(
                state, frozen, expected_index, full_materials, pair_no, pair[0], pair[1]
            )
            if (
                m.wire.text(materials) != m.wire.text(expected_pair_mat)
                or instruction != expected_pair_prompt
                or not runtime.same_json(schema, expected_pair_schema)
            ):
                raise ValueError("b_route_segmented_selector_pair_dispatch_changed")
            request["segmented_selector_policy"] = m.SEGMENTED_SELECTOR_POLICY
        else:
            raise ValueError("b_route_segmented_dispatch_unknown_phase")


def prepare_segmented_dispatch(m,
    root: Path,
    run_dir: Path,
    state: dict,
    runner: Path,
    workspace: Path,
    prompt_path: Path,
    schema_path: Path,
    output_path: Path,
    attempt: int,
    binding_path: Path,
    *,
    timeout_sec: int,
) -> tuple[dict, str, dict]:
    """Enforce <= 70,000 UTF-8 bytes and <= 96,000 tokens on EVERY model dispatch."""
    import _b_route_planning_runtime as runtime
    from _mvg_capability_generation import dispatch_request_identity
    from openai_isolated_model_runner import workspace_payload

    runtime.require_live_high(state, runner)
    if Path(runner).name == "gemini_isolated_model_runner.py":
        gov_model = m._governed_gemini_model_for_root(root)
        info_model = state.get("runner_configuration", {}).get("backend_info", {}).get("model")
        if gov_model is not None and info_model != gov_model:
            raise ValueError(f"b_route_gemini_model_ungoverned:{info_model}:expected:{gov_model}")

    frozen = runtime.frozen_input(root, state)
    actual = workspace_payload(
        workspace,
        prompt_path=prompt_path,
        output_path=output_path,
        max_bytes=m.MAX_WORKSPACE_PAYLOAD_BYTES,
    )
    actual_bytes = len(actual.encode("utf-8"))
    schema = m.codec.strict_json_loads(schema_path.read_bytes())
    measurement = runtime.measure_actual(frozen, actual, schema)
    measurement["workspace_payload_utf8_bytes"] = actual_bytes
    measurement["max_workspace_payload_bytes"] = m.MAX_WORKSPACE_PAYLOAD_BYTES
    m._assert_under_70k(
        max(actual_bytes, int(measurement["request_bytes"])), frozen, "prepare_segmented_dispatch"
    )

    request = dispatch_request_identity(
        run_dir,
        runner,
        workspace=workspace,
        prompt_path=prompt_path,
        output_path=output_path,
        output_schema=schema_path,
        attempt=attempt,
    )
    request.update(
        planning_profile=runtime.descriptor(state)["profile"],
        runtime_identity=state["runtime_identity"],
        segmented_runtime_policy=m.SEGMENTED_RUNTIME_POLICY,
        execution_binding_path=binding_path.relative_to(run_dir).as_posix(),
        actual_request_sha256=m.codec.raw_digest(actual.encode("utf-8")),
        measurement=measurement,
        requested_timeout_sec=timeout_sec,
        runner_path=str(runner),
        runner_info_sha256=m.canonical_sha(state["runner_configuration"]["backend_info"]),
        wire_delivery=runtime.wire_delivery(state),
    )

    _bind_dispatch_phase(m, runtime, root, run_dir, state, frozen, workspace, prompt_path, schema_path, schema, request)
    request["request_sha256"] = m.canonical_sha(
        {k: v for k, v in request.items() if k != "request_sha256"}
    )
    return request, actual, measurement
