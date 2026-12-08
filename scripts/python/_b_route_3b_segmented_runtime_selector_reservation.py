"""Verify segmented selector reservations and tournament results."""

from __future__ import annotations

from pathlib import Path


def _candidate_sessions(m, runtime, root, state, candidate_proofs):
    seen_threads: set[str] = set()
    seen_turns: set[str] = set()
    prov_model: tuple[str, str] | None = None
    for label in runtime.labels(state):
        prf = candidate_proofs[label]
        for rec in prf.get("records", []):
            if rec.get("kind") == "adoption":
                continue
            cand_bindings = [
                *rec["delta"]["generation_calls"],
                *(rec["proof"].get("review_executions") or [rec["execution"]]),
            ]
            seen_threads, seen_turns, prov_model = m._enforce_disjoint_sessions(
                root,
                cand_bindings,
                seen_threads=seen_threads,
                seen_turns=seen_turns,
                expected_provider_model=prov_model,
                context_label=f"selector_candidate:{label}",
            )
    return seen_threads, seen_turns, prov_model


def _verify_single_selector(m, runtime, root, run_dir, state, scope, step, comparison_workspace, output,
                            binding, prompt, materials, expected_index, public, manifest_path,
                            seen_threads, seen_turns, prov_model, check_originals):
    if manifest_path.exists() or materials.get("tournament_mode") or materials.get("phase") != "selection":
        raise ValueError("b_route_segmented_selector_unexpected_tournament")
    sandbox = comparison_workspace / "llm-sandbox" / f"attempt-{step['attempt']}" / "selection"
    row = runtime.verify_bound_reservation(
        run_dir,
        state,
        binding,
        candidate_slot=None,
        scope_id=scope["capability_id"],
        phase="selection",
        generation=step.get("generation", 1),
        execution=step.get("execution", 1),
        expected_workspace=sandbox,
        expected_output=output,
        reservation_id=step["reservation_id"],
        check_originals=check_originals,
    )
    if (
        m.wire.text(materials) != m.wire.text(expected_index)
        or prompt != m.segmented_selector_prompt(materials)
        or row["request_identity"].get("selection_input_sha256") != step["input_sha256"]
        or not runtime.same_json(
            {"scope": materials["scope"], "identity": materials["identity"]},
            {"scope": scope, "identity": public},
        )
        or not runtime.same_json(
            m.codec.strict_json_loads(Path(binding["schema_path"]).read_bytes()),
            runtime.selection_schema(state),
        )
    ):
        raise ValueError("b_route_segmented_selector_reserved_materials_changed")
    m._enforce_disjoint_sessions(
        root,
        [binding],
        seen_threads=seen_threads,
        seen_turns=seen_turns,
        expected_provider_model=prov_model,
        context_label="selector_single_turn",
    )


def _read_tournament_manifest(m, runtime, step, binding, full_materials, manifest_path, sidecar_path):
    if not manifest_path.is_file() or not sidecar_path.is_file():
        raise ValueError("b_route_segmented_selector_tournament_manifest_missing")
    full_sha = m.canonical_sha(full_materials)
    if m.canonical_sha(m.load_json(sidecar_path)) != full_sha:
        raise ValueError("b_route_segmented_selector_sidecar_changed")
    manifest = m.load_json(manifest_path)
    aliases = list(step["aliases"].keys())
    bindings_list = manifest.get("bindings")
    reservation_ids = manifest.get("reservation_ids")
    if (
        manifest.get("schema_version") != m.PAIRWISE_TOURNAMENT_SCHEMA
        or manifest.get("segmented_selector_policy") != m.SEGMENTED_SELECTOR_POLICY
        or manifest.get("attempt") != step["attempt"]
        or manifest.get("full_materials_sha256") != full_sha
        or not isinstance(bindings_list, list)
        or not isinstance(reservation_ids, list)
        or len(bindings_list) != len(aliases)
        or len(reservation_ids) != len(aliases)
        or reservation_ids[-1] != step["reservation_id"]
        or not runtime.same_json(bindings_list[-1], binding)
    ):
        raise ValueError("b_route_segmented_selector_tournament_manifest_invalid")
    return manifest, aliases, bindings_list, reservation_ids


def _replay_selector_pairs(m, runtime, run_dir, state, scope, step, comparison_workspace,
                           aliases, bindings_list, reservation_ids, check_originals):
    replayed_verdicts: dict = {}
    champ = aliases[0]
    for pair_no, challenger in enumerate(aliases[1:], 1):
        b_pair = bindings_list[pair_no - 1]
        res_pair = reservation_ids[pair_no - 1]
        pair_sandbox = comparison_workspace / f"p{pair_no}" / "llm-sandbox" / f"attempt-{step['attempt']}" / "o"
        row_pair = runtime.verify_bound_reservation(
            run_dir,
            state,
            b_pair,
            candidate_slot=None,
            scope_id=scope["capability_id"],
            phase="selection",
            generation=step.get("generation", 1),
            execution=step.get("execution", 1),
            expected_workspace=pair_sandbox,
            expected_output=pair_sandbox / "o.json",
            reservation_id=res_pair,
            check_originals=check_originals,
        )
        if row_pair["request_identity"].get("selection_input_sha256") != step["input_sha256"]:
            raise ValueError("b_route_segmented_selector_pair_input_sha_changed")
        pair_mat = m._cached_read_prompt(
            Path(b_pair["prompt_path"]).read_text(encoding="utf-8"), runtime.wire_delivery(state)
        )
        expected_pair = [champ, challenger]
        if (
            pair_mat.get("phase") != "selection_pair"
            or pair_mat.get("identity", {}).get("pair") != expected_pair
            or pair_mat.get("identity", {}).get("pair_index") != pair_no
        ):
            raise ValueError("b_route_segmented_selector_bracket_inconsistent")
        pair_out = m._verified_call_output(b_pair)
        if m._pairwise_selection_errors(expected_pair, pair_out):
            raise ValueError("b_route_segmented_selector_pair_output_invalid")
        replayed_verdicts[f"pair_{pair_no}"] = {"pair": expected_pair, "result": pair_out}
        champ = pair_out["selected"]
    replayed_verdicts["bracket_winner"] = champ
    return champ, replayed_verdicts


def _verify_tournament_final(m, runtime, root, run_dir, state, scope, step, comparison_workspace, output,
                             binding, prompt, materials, expected_index, public, manifest, champ,
                             replayed_verdicts, bindings_list, seen_threads, seen_turns, prov_model,
                             check_originals):
    t3_sandbox = comparison_workspace / "llm-sandbox" / f"attempt-{step['attempt']}" / "selection"
    row_t3 = runtime.verify_bound_reservation(
        run_dir,
        state,
        binding,
        candidate_slot=None,
        scope_id=scope["capability_id"],
        phase="selection",
        generation=step.get("generation", 1),
        execution=step.get("execution", 1),
        expected_workspace=t3_sandbox,
        expected_output=output,
        reservation_id=step["reservation_id"],
        check_originals=check_originals,
    )
    expected_t3_materials = m._build_tournament_synthesis_materials(expected_index, replayed_verdicts)
    t3_out = m._verified_call_output(binding)
    if (
        m.wire.text(materials) != m.wire.text(expected_t3_materials)
        or prompt != m.segmented_selector_prompt(materials)
        or row_t3["request_identity"].get("selection_input_sha256") != step["input_sha256"]
        or not runtime.same_json(
            {"scope": materials["scope"], "identity": materials["identity"]},
            {"scope": scope, "identity": public},
        )
        or not runtime.same_json(
            m.codec.strict_json_loads(Path(binding["schema_path"]).read_bytes()),
            runtime.selection_schema(state),
        )
        or runtime.selection_errors(state, t3_out)
        or t3_out.get("selected") != champ
        or manifest.get("bracket_winner") != champ
        or manifest.get("final_selected") != champ
        or not runtime.same_json(manifest.get("pairwise_verdicts"), replayed_verdicts)
    ):
        raise ValueError("b_route_segmented_selector_tournament_synthesis_invalid")

    m._enforce_disjoint_sessions(
        root,
        bindings_list,
        seen_threads=seen_threads,
        seen_turns=seen_turns,
        expected_provider_model=prov_model,
        context_label="selector_tournament",
    )


def verify_segmented_selector_reservation(m,
    run_dir: Path,
    state: dict,
    scope: dict,
    index: int,
    step: dict,
    receipt: dict,
    comparison_workspace: Path,
    output: Path,
    *,
    check_originals: bool = True,
) -> None:
    import _b_route_planning_runtime as runtime

    root = run_dir.parents[3]
    binding = receipt["execution_binding"]
    prompt = Path(binding["prompt_path"]).read_text(encoding="utf-8")
    materials = m._cached_read_prompt(prompt, runtime.wire_delivery(state))
    expected_index, full_materials, candidate_proofs = m._reconstruct_selector_expected_and_full(
        root, run_dir, state, index, comparison_workspace, check_originals=check_originals
    )

    seen_threads, seen_turns, prov_model = _candidate_sessions(m, runtime, root, state, candidate_proofs)
    public = {key: value for key, value in step["input_identity"].items() if key != "candidates"}
    public["candidates"] = {
        alias: {key: value for key, value in cand.items() if key != "lineage"}
        for alias, cand in step["input_identity"]["candidates"].items()
    }
    tournament_required = bool(expected_index.get("tournament_mode"))
    manifest_path = comparison_workspace / m.PAIRWISE_TOURNAMENT_MANIFEST_NAME
    sidecar_path = comparison_workspace / m.SELECTOR_FULL_SIDECAR_NAME

    if not tournament_required:
        _verify_single_selector(m, runtime, root, run_dir, state, scope, step, comparison_workspace,
                                output, binding, prompt, materials, expected_index, public, manifest_path,
                                seen_threads, seen_turns, prov_model, check_originals)
        return
    manifest, aliases, bindings_list, reservation_ids = _read_tournament_manifest(
        m, runtime, step, binding, full_materials, manifest_path, sidecar_path)
    champ, replayed_verdicts = _replay_selector_pairs(m, runtime, run_dir, state, scope, step,
        comparison_workspace, aliases, bindings_list, reservation_ids, check_originals)
    _verify_tournament_final(m, runtime, root, run_dir, state, scope, step, comparison_workspace,
        output, binding, prompt, materials, expected_index, public, manifest, champ, replayed_verdicts,
        bindings_list, seen_threads, seen_turns, prov_model, check_originals)


def _verify_proof_binding(m, runtime, run_dir, state, record, workspace, local, slot, attempt, execution,
                          expected_lineage, review_binding_shas, binding, check_originals):
    output = Path(binding["output_path"])
    if not output.is_relative_to(workspace):
        raise ValueError("b_route_proof_candidate_workspace_changed")
    rows = [
        row
        for row in state["capability_selection"].get("calls", [])
        if row.get("request_identity", {}).get("output_path")
        == output.relative_to(run_dir).as_posix()
    ]
    if len(rows) != 1:
        raise ValueError("b_route_proof_charged_reservation_missing")
    request = rows[0]["request_identity"]
    number = request["attempt"]
    prompt_path = Path(binding["prompt_path"])
    if not prompt_path.is_relative_to(workspace):
        raise ValueError("b_route_proof_request_path_changed")
    prompt_path = m.sources.checked_path(run_dir, prompt_path.relative_to(run_dir).as_posix())
    materials = m._cached_read_prompt(
        prompt_path.read_text(encoding="utf-8"), runtime.wire_delivery(state), readonly=True
    )
    call_root = m.segmented_call_root(workspace, number)
    sandbox = call_root / "llm-sandbox" / f"attempt-{number}" / "r"
    if (
        Path(binding["prompt_path"]) != sandbox / f"prompt-{number}-r.txt"
        or Path(binding["schema_path"]) != sandbox / "output-schema.json"
    ):
        raise ValueError("b_route_proof_request_path_changed")
    phase = (
        "semantic"
        if binding["binding_sha256"] in review_binding_shas
        else ("repair" if materials.get("repair_issue") is not None else "generate")
    )
    row = runtime.verify_bound_reservation(
        run_dir,
        state,
        binding,
        candidate_slot=slot,
        scope_id=record["scope"]["capability_id"],
        phase=phase,
        generation=attempt,
        execution=execution,
        expected_workspace=sandbox,
        expected_output=sandbox / "r.json",
        check_originals=check_originals,
    )
    if (
        request["execution_binding_path"]
        != (call_root / f"execution-binding-{number}-r.json").relative_to(run_dir).as_posix()
        or request.get("fresh_lineage_identity") != expected_lineage
        or materials.get("lineage_identity") != expected_lineage
        or materials.get("lineage_context") != record["context"]
        or materials.get("slot") != slot
        or materials.get("generation") != attempt
        or materials.get("execution") != execution
        or not any(
            call.get("reservation_id") == row["reservation_id"]
            and call.get("number") == number
            and call.get("context") == record["context"]
            and call.get("phase") == phase
            for call in local.get("calls", [])
        )
    ):
        raise ValueError("b_route_proof_local_reservation_changed")


def verify_segmented_proof_reservations(m,
    root: Path, state: dict, proof: dict, *, admission: dict | None = None, check_originals: bool = True
) -> None:
    import _b_route_planning_runtime as runtime
    from _mvg_capability_selection import scope_workspace

    run_dir = runtime.run_location(root, runtime.descriptor(state)["planner"], state["run_id"])
    for index, record in enumerate(proof["records"]):
        if record.get("kind") == "adoption":
            continue
        line = record["delta"]["lineage"]
        slot, attempt, execution = line["slot"], line["generation"], line["execution"]
        if slot not in runtime.labels(state) or (
            admission is not None
            and (
                slot != admission["candidate"]
                or attempt != admission.get("generation", 1)
                or execution != admission.get("execution", 1)
            )
        ):
            raise ValueError("b_route_proof_candidate_slot_changed")
        expected_lineage = runtime.lineage_identity(
            state, proof["seed"], slot, record["context"], attempt, execution
        )
        if line["identity"] != expected_lineage or line["context"] != record["context"]:
            raise ValueError("b_route_proof_fresh_lineage_changed")
        workspace = scope_workspace(run_dir, slot, index, attempt, execution)
        local = m.load_json(workspace / "capability-append/append-ledger.json")
        review_bindings = record["proof"].get("review_executions") or [record["execution"]]
        if not review_bindings or not runtime.same_json(review_bindings[0], record["execution"]):
            raise ValueError("b_route_segmented_review_primary_binding_mismatch")
        review_binding_shas = {b["binding_sha256"] for b in review_bindings}

        for binding in [*record["delta"]["generation_calls"], *review_bindings]:
            _verify_proof_binding(m, runtime, run_dir, state, record, workspace, local, slot, attempt,
                                  execution, expected_lineage, review_binding_shas, binding, check_originals)
