"""Verify segmented call reservations and retained workspace evidence."""

from __future__ import annotations

from pathlib import Path


def _reserved_cache_lookup(m, runtime, root, run_dir, row, request, state):
    res_cache_key = None
    if row.get("outcome", {}).get("status") == "completed":
        try:
            resolved_probe = runtime._reserved_state(run_dir, row, state)
            ws_dir = m.sources.checked_path(run_dir, request["workspace"])
            b_file = m.sources.checked_path(run_dir, request["execution_binding_path"])
            o_file = m.sources.checked_path(run_dir, request["output_path"])
            p_file = m.sources.checked_path(run_dir, request["prompt_path"])
            s_file = m.sources.checked_path(run_dir, request["schema_path"])
            sidecar_file = run_dir / "dispatch-receipts" / f"dispatch-{row['number']}.json"
            prep_file = run_dir / "analysis-input/b-route-prepared.json"
            cd_file = b_file.parent / "canonical-draft.json"
            routing_file = root / "docs/workflows/llm-routing.json"
            if (
                ws_dir.is_dir()
                and b_file.is_file()
                and o_file.is_file()
                and p_file.is_file()
                and s_file.is_file()
                and p_file.read_bytes().startswith(b"Use complete governed originals")
            ):
                ws_sig = tuple(
                    (p.relative_to(ws_dir).as_posix(), m.file_sha(p))
                    for p in sorted(ws_dir.rglob("*"))
                    if p.is_file()
                )
                res_cache_key = (
                    str(run_dir.resolve()),
                    m.canonical_sha(row),
                    resolved_probe.get("runtime_identity"),
                    resolved_probe.get("run_id"),
                    runtime.wire_delivery(resolved_probe),
                    m.canonical_sha(resolved_probe.get("reopen_contexts") or []),
                    m.file_sha(sidecar_file) if sidecar_file.is_file() else None,
                    m.file_sha(b_file),
                    m.file_sha(o_file),
                    m.file_sha(p_file),
                    m.file_sha(s_file),
                    m.file_sha(prep_file) if prep_file.is_file() else None,
                    m.file_sha(cd_file) if cd_file.is_file() else None,
                    m.file_sha(routing_file) if routing_file.is_file() else None,
                    ws_sig,
                )
                if m._cache_get(m._VERIFIED_RESERVED_CALL_CACHE, res_cache_key) is True:
                    return res_cache_key, m.codec.strict_json_loads(b_file.read_bytes())
        except Exception:
            res_cache_key = None
    return res_cache_key, None


def _validate_reserved_paths(m, run_dir, row, request):
    if m.canonical_sha({k: v for k, v in request.items() if k != "request_sha256"}) != request["request_sha256"]:
        raise ValueError("b_route_dispatch_request_changed")
    workspace = m.sources.checked_path(run_dir, request["workspace"])
    m.sources.checked_path(run_dir, request["output_path"])
    for field in ("prompt_path", "schema_path", "execution_binding_path"):
        m.sources.checked_path(run_dir, request[field])
    for relative, digest in request["input_files"].items():
        path = m.sources.checked_path(workspace, relative)
        if m.file_sha(path) != digest:
            raise ValueError("b_route_dispatch_inputs_changed:" + relative)
    bound = row.get("outcome")
    if bound is None:
        raise ValueError("b_route_dispatch_outcome_unknown")
    sidecar = m.load_json(run_dir / "dispatch-receipts" / f"dispatch-{row['number']}.json", None)
    expected = {k: v for k, v in row.items() if k != "outcome"}
    if sidecar is not None and m.canonical_sha(sidecar) not in {
        m.canonical_sha(expected),
        m.canonical_sha({**expected, **bound}),
    }:
        raise ValueError("b_route_dispatch_outcome_changed")
    if bound.get("status") == "failed":
        if not bound.get("error_type") or not bound.get("error_class"):
            raise ValueError("b_route_dispatch_failure_invalid")
        return workspace, bound
    if bound.get("status") != "completed":
        raise ValueError("b_route_dispatch_outcome_unknown")
    return workspace, bound


def _load_reserved_execution(m, runtime, root, run_dir, row, request, workspace, bound, state):
    output = m.sources.checked_path(run_dir, request["output_path"])
    binding_path = m.sources.checked_path(run_dir, request["execution_binding_path"])
    binding = m.codec.strict_json_loads(binding_path.read_bytes())
    req_payload_bytes = len(binding["request_payload"].encode("utf-8"))
    if (
        Path(binding["workspace"]) != workspace
        or Path(binding["output_path"]) != output
        or Path(binding["prompt_path"]) != m.sources.checked_path(run_dir, request["prompt_path"])
        or Path(binding["schema_path"]) != m.sources.checked_path(run_dir, request["schema_path"])
        or m.codec.raw_digest(binding["request_payload"].encode("utf-8")) != request["actual_request_sha256"]
        or req_payload_bytes > m.MAX_WORKSPACE_PAYLOAD_BYTES
        or binding["measurement"] != request["measurement"]
        or m.file_sha(output) != bound.get("output_sha256")
        or m.canonical_sha(binding["runner_info"]) != request["runner_info_sha256"]
        or not runtime.same_json(
            bound.get("active_elapsed_seconds"), binding["host_execution"]["active_elapsed_seconds"]
        )
    ):
        raise ValueError("b_route_dispatch_binding_changed")
    m._binding_session_and_model(root, binding)
    raw_value = m._verified_call_output(binding, readonly=True)
    instruction = Path(binding["prompt_path"]).read_text(encoding="utf-8")
    state = runtime._reserved_state(run_dir, row, state)
    if request.get("wire_delivery") != runtime.wire_delivery(state):
        raise ValueError("b_route_reserved_wire_delivery_changed")
    frozen, frozen_sha = m._cached_json_and_sha(run_dir / "analysis-input/b-route-prepared.json")
    m._assert_under_70k(
        max(req_payload_bytes, int(binding["measurement"]["request_bytes"])),
        frozen,
        "verify_segmented_reserved_call",
    )
    return binding, binding_path, output, state, frozen, frozen_sha, raw_value, instruction


def _verify_reserved_phase(m, runtime, root, run_dir, state, frozen, binding, binding_path, workspace,
                           frozen_sha, raw_value, instruction, check_originals):
    if instruction.startswith("Use complete governed originals"):
        materials = m.verify_segmented_materials(binding, state, frozen, readonly=True)
        if materials["phase"] == "generation":
            desc = runtime.descriptor(state)
            if frozen_sha != desc["frozen_sha256"] or frozen["input_identity"] != desc["input_identity"]:
                raise ValueError("b_route_reserved_frozen_input_changed")
            canonical = m._cached_decode_generation_carrier(raw_value)
            if not runtime.same_json(m.load_json(binding_path.parent / "canonical-draft.json"), canonical):
                raise ValueError("b_route_generation_canonical_draft_changed")
    else:
        materials = m._cached_read_prompt(instruction, runtime.wire_delivery(state))
        if materials.get("phase") == "selection":
            m.check_segmented_selector_materials(
                root,
                run_dir,
                state,
                materials,
                workspace.parents[2],
                check_originals=check_originals,
            )
            if instruction != m.segmented_selector_prompt(materials) or not runtime.same_json(
                m.load_json(Path(binding["schema_path"])), runtime.selection_schema(state)
            ):
                raise ValueError("b_route_segmented_selector_reserved_changed")
            if runtime.selection_errors(state, raw_value):
                raise ValueError("b_route_segmented_selector_output_invalid")
            if materials.get("tournament_synthesis") and (
                raw_value.get("selected") != materials["pairwise_verdicts"].get("bracket_winner")
            ):
                raise ValueError("b_route_tournament_synthesis_bracket_mismatch")
        elif materials.get("phase") == "selection_pair":
            pair = materials["identity"]["pair"]
            pair_no = materials["identity"]["pair_index"]
            comp_ws = workspace.parents[3]
            if workspace.parents[2].name != f"p{pair_no}":
                raise ValueError("b_route_segmented_selector_pair_workspace_changed")
            expected_index, full_materials, _ = m._reconstruct_selector_expected_and_full(
                root,
                run_dir,
                state,
                materials["identity"]["order_index"],
                comp_ws,
                check_originals=check_originals,
            )
            if not expected_index.get("tournament_mode"):
                raise ValueError("b_route_segmented_selector_tournament_unactivated")
            expected_pair_mat, expected_pair_prompt, expected_pair_schema = m._build_pair_materials_and_prompt(
                state, frozen, expected_index, full_materials, pair_no, pair[0], pair[1]
            )
            if (
                m.wire.text(materials) != m.wire.text(expected_pair_mat)
                or instruction != expected_pair_prompt
                or not runtime.same_json(m.load_json(Path(binding["schema_path"])), expected_pair_schema)
                or m._pairwise_selection_errors(pair, raw_value)
            ):
                raise ValueError("b_route_segmented_selector_pair_reserved_changed")
        else:
            raise ValueError("b_route_segmented_reserved_unknown_phase")


def _verify_reserved_workspace(m, runtime, run_dir, request, binding, workspace, output):
    import base64
    from _capability_input_integrity import REPORT_NAME
    from _planning_skill_common import _runner_prefix

    expected_command = [
        *_runner_prefix(Path(request["runner_path"]), suppress_bytecode=True),
        "--workspace",
        str(workspace),
        "--prompt-file",
        str(m.sources.checked_path(run_dir, request["prompt_path"])),
        "--output",
        str(output),
        "--timeout-sec",
        str(request["timeout_sec"]),
        "--output-schema",
        str(m.sources.checked_path(run_dir, request["schema_path"])),
        "--model-request-budget",
        "1",
    ]
    if binding["host_execution"]["command"] != expected_command:
        raise ValueError("b_route_host_execution_command_changed")
    raw_proto = base64.b64decode(
        binding["receipt"]["model_identity_evidence"][0]["protocol_jsonl_base64"], validate=True
    )
    allowed = set(request["input_files"]) | {output.name, REPORT_NAME}
    for path in workspace.rglob("*"):
        if path.is_file() and path.relative_to(workspace).as_posix() not in allowed:
            if (
                path.name not in binding["generated_outputs"]
                or not runtime.execution_output_name(path.name, output.name)
                or (
                    path.name.endswith((".app-server.jsonl", ".gemini-stream.jsonl"))
                    and path.read_bytes().replace(b"\r\n", b"\n") != raw_proto
                )
            ):
                raise ValueError("b_route_dispatch_unreserved_input_or_output:" + path.name)


def verify_segmented_reserved_call(m,
    run_dir: Path, row: dict, *, state: dict | None = None, check_originals: bool = True
):
    import _b_route_planning_runtime as runtime
    root = run_dir.parents[3]
    request = row["request_identity"]
    res_cache_key, cached = _reserved_cache_lookup(m, runtime, root, run_dir, row, request, state)
    if cached is not None:
        return cached
    workspace, bound = _validate_reserved_paths(m, run_dir, row, request)
    if bound.get("status") == "failed":
        return None
    binding, binding_path, output, state, frozen, frozen_sha, raw_value, instruction = _load_reserved_execution(
        m, runtime, root, run_dir, row, request, workspace, bound, state)
    _verify_reserved_phase(m, runtime, root, run_dir, state, frozen, binding, binding_path, workspace,
                           frozen_sha, raw_value, instruction, check_originals)
    _verify_reserved_workspace(m, runtime, run_dir, request, binding, workspace, output)
    if res_cache_key is not None:
        m._bounded_put(m._VERIFIED_RESERVED_CALL_CACHE, res_cache_key, True, 256)
    return binding


def _governed_gemini_model_for_root(m, root: Path) -> str | None:
    import os
    from _gemini_cli_protocol import FORBIDDEN_MODEL_ALIASES

    routing_path = None
    if os.environ.get("NEWROGUE_ALLOW_TEST_MODEL_OVERRIDE") == "1":
        env_routing = str(os.environ.get("NEWROGUE_LLM_ROUTING_PATH") or "").strip()
        if env_routing:
            routing_path = Path(env_routing).resolve()
    if routing_path is None and root is not None:
        cand = Path(root) / "docs/workflows/llm-routing.json"
        if cand.is_file():
            routing_path = cand.resolve()
    if routing_path is None:
        repo_routing = (Path(m.__file__).resolve().parents[2] / "docs/workflows/llm-routing.json")
        if repo_routing.is_file():
            routing_path = repo_routing
    if routing_path is None or not routing_path.is_file():
        return None
    routing = m.codec.strict_json_loads(routing_path.read_bytes())
    plane_b = routing.get("plane_b") if isinstance(routing, dict) else None
    runners = plane_b.get("runners") if isinstance(plane_b, dict) else None
    gemini_cfg = runners.get("gemini") if isinstance(runners, dict) else None
    model = str(gemini_cfg.get("model") or "").strip() if isinstance(gemini_cfg, dict) else ""
    if not model or any(ch.isspace() for ch in model) or model.casefold() in FORBIDDEN_MODEL_ALIASES:
        raise ValueError("b_route_governed_gemini_model_missing")
    return model


def _binding_session_and_model(m, root: Path, binding: dict) -> tuple[str, str, str, str]:
    receipt = binding.get("receipt")
    if not isinstance(receipt, dict):
        raise ValueError("b_route_binding_receipt_missing")
    evidence_list = receipt.get("model_identity_evidence")
    if not isinstance(evidence_list, list) or len(evidence_list) != 1 or not isinstance(evidence_list[0], dict):
        raise ValueError("b_route_binding_evidence_invalid")
    ev = evidence_list[0]
    thread_id = ev.get("thread_id") or ev.get("session_id")
    turn_id = ev.get("turn_id")
    provider = str(ev.get("model_provider") or receipt.get("model_provider") or "")
    model = str(ev.get("model") or receipt.get("model") or "")
    if not isinstance(thread_id, str) or not thread_id.strip():
        raise ValueError("b_route_binding_thread_id_missing")
    if not isinstance(turn_id, str) or not turn_id.strip():
        raise ValueError("b_route_binding_turn_id_missing")
    runner_info = binding.get("runner_info") or {}
    runner_name = Path(str(runner_info.get("runner") or "")).name
    if provider.casefold() == "google" or runner_name == "gemini_isolated_model_runner.py":
        gov_model = m._governed_gemini_model_for_root(root)
        if gov_model is not None and (model != gov_model or runner_info.get("model") != gov_model):
            raise ValueError(f"b_route_gemini_model_ungoverned:{model}:expected:{gov_model}")
    return thread_id, turn_id, provider, model


def _enforce_disjoint_sessions(m,
    root: Path,
    bindings: list[dict],
    *,
    seen_threads: set[str] | None = None,
    seen_turns: set[str] | None = None,
    expected_provider_model: tuple[str, str] | None = None,
    context_label: str,
) -> tuple[set[str], set[str], tuple[str, str] | None]:
    threads = set() if seen_threads is None else seen_threads
    turns = set() if seen_turns is None else seen_turns
    prov_model = expected_provider_model
    for binding in bindings:
        tid, uid, prov, mod = m._binding_session_and_model(root, binding)
        if tid in threads:
            raise ValueError(f"b_route_reused_session_thread:{context_label}:{tid}")
        if uid in turns:
            raise ValueError(f"b_route_reused_session_turn:{context_label}:{uid}")
        threads.add(tid)
        turns.add(uid)
        if prov_model is None:
            prov_model = (prov, mod)
        elif prov_model != (prov, mod):
            raise ValueError(
                f"b_route_inconsistent_model:{context_label}:{prov}/{mod}:expected:{prov_model[0]}/{prov_model[1]}"
            )
    return threads, turns, prov_model
