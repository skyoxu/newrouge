"""Run the bounded selector tournament and replay paid turns."""

from __future__ import annotations

from pathlib import Path


def _run_tournament(m, runtime, run_dir, state, frozen, workspace, index_materials, attempt, output_name,
                    output_schema_path, output_schema, before_dispatch, effective_pause, runner_factory):
    # 3-turn Pairwise + Final Synthesis Tournament when 3-candidate materials exceed 70k / 96k
    aliases = list(index_materials["identity"]["candidates"].keys())
    ledger = state["capability_selection"]
    limit = state.get("mvg.run_invocation_limit", 192)

    sidecar_path = workspace / m.SELECTOR_FULL_SIDECAR_NAME
    if not sidecar_path.is_file():
        raise ValueError("b_route_segmented_selector_sidecar_missing")
    full_materials = m.load_json(sidecar_path)
    if m.canonical_sha(full_materials) != index_materials.get("full_materials_sha256"):
        raise ValueError("b_route_segmented_selector_sidecar_changed")

    attempts_list = ledger["current"]["selection_attempts"]
    target_attempt_len = (
        len(attempts_list)
        if any(row.get("attempt") == attempt for row in attempts_list)
        else (len(attempts_list) + 1)
    )
    reservation_ids: list[str] = []
    bindings_list: list[dict] = []

    def before_dispatch_dedup(request_identity=None):
        res = before_dispatch(request_identity=request_identity)
        while len(attempts_list) > target_attempt_len:
            attempts_list.pop()
        m.atomic_json(run_dir / "run.json", state)
        reservation_ids.append(res["reservation_id"])
        return res

    def replay(expected_binding_path, expected_prompt, expected_schema):
        return _replay_selector_call(m, runtime, run_dir, state, ledger, expected_binding_path,
                                    expected_prompt, expected_schema)

    def run_pair(pair_no, left, right, *, remaining_turns):
        return _dispatch_pair(m, state, frozen, index_materials, full_materials, workspace, attempt,
                              ledger, limit, effective_pause, runner_factory, before_dispatch_dedup,
                              replay, reservation_ids, bindings_list, pair_no, left, right, remaining_turns)
    total_turns = len(aliases)
    p1_parsed = run_pair(1, aliases[0], aliases[1], remaining_turns=total_turns)
    champ = p1_parsed["selected"]
    pairwise_verdicts: dict = {
        "pair_1": {"pair": [aliases[0], aliases[1]], "result": p1_parsed},
    }
    for idx, challenger in enumerate(aliases[2:], 2):
        pn_parsed = run_pair(
            idx, champ, challenger, remaining_turns=total_turns - (idx - 1)
        )
        pairwise_verdicts[f"pair_{idx}"] = {"pair": [champ, challenger], "result": pn_parsed}
        champ = pn_parsed["selected"]
    pairwise_verdicts["bracket_winner"] = champ

    return _finish_tournament(m, runtime, state, frozen, workspace, index_materials, attempt,
                              output_name, output_schema_path, output_schema, ledger, limit, effective_pause,
                              runner_factory, before_dispatch_dedup, reservation_ids, bindings_list, pairwise_verdicts, champ)



def _replay_selector_call(m, runtime, run_dir, state, ledger, expected_binding_path, expected_prompt, expected_schema):
    rel_binding = expected_binding_path.relative_to(run_dir).as_posix()
    matches = [
        row
        for row in ledger.get("calls", [])
        if (row.get("request_identity") or {}).get("execution_binding_path") == rel_binding
        and row.get("phase") == "selection"
    ]
    if not matches:
        return None
    if len(matches) != 1:
        raise ValueError("b_route_segmented_selector_duplicate_reservation")
    coord_row = matches[0]
    binding = m.verify_segmented_reserved_call(
        run_dir, coord_row, state=state, check_originals=False
    )
    if binding is None or (coord_row.get("outcome") or {}).get("status") != "completed":
        raise ValueError("b_route_segmented_selector_reserved_call_failed")
    req_id = coord_row.get("request_identity") or {}
    expected_ws_text = m.seg_input._runner_wrapper_text(
        expected_prompt, expected_schema, compact_schema_file=False
    )
    if (
        req_id.get("actual_request_sha256") != m.codec.raw_digest(expected_ws_text.encode("utf-8"))
        or req_id.get("selection_input_sha256") != ledger["current"].get("input_sha256")
        or not runtime.same_json(
            m.codec.strict_json_loads(Path(binding["schema_path"]).read_bytes()),
            expected_schema,
        )
    ):
        raise ValueError("b_route_segmented_selector_replay_changed")
    return coord_row, binding



def _dispatch_pair(m, state, frozen, index_materials, full_materials, workspace, attempt, ledger, limit,
                   effective_pause, runner_factory, before_dispatch_dedup, replay, reservation_ids, bindings_list,
                   pair_no, left, right, remaining_turns):
    from _mvg_capability_append import RunBudgetExhausted, SlicePauseRequested

    pair = [left, right]
    _, pair_prompt, pair_schema = m._build_pair_materials_and_prompt(
        state, frozen, index_materials, full_materials, pair_no, left, right
    )
    pair_dir = workspace / f"p{pair_no}"
    replayed = replay(
        pair_dir / f"execution-binding-{attempt}-o.json",
        pair_prompt,
        pair_schema,
    )
    if replayed is not None:
        coord_row, binding = replayed
        parsed = m.codec.strict_json_loads(Path(binding["output_path"]).read_bytes())
        errs = m._pairwise_selection_errors(pair, parsed)
        if errs:
            raise ValueError("b_route_pairwise_selection_output_invalid:" + ";".join(errs))
        reservation_ids.append(coord_row["reservation_id"])
        bindings_list.append(binding)
        return parsed
    if limit - ledger["total_invocations"] < remaining_turns:
        raise RunBudgetExhausted("run_blocked_budget_exhausted")
    if effective_pause is not None and effective_pause():
        raise SlicePauseRequested("b_route_slice_pause_requested")
    out_path, exec_res = runner_factory(pair_dir)(
        pair_prompt,
        attempt,
        output_name="o.json",
        output_schema_path=pair_dir / "output-schema.json",
        output_schema=pair_schema,
        before_dispatch=before_dispatch_dedup,
    )
    parsed = m.codec.strict_json_loads(out_path.read_bytes())
    errs = m._pairwise_selection_errors(pair, parsed)
    if errs:
        raise ValueError("b_route_pairwise_selection_output_invalid:" + ";".join(errs))
    bindings_list.append(exec_res["execution_binding"])
    return parsed



def _finish_tournament(m, runtime, state, frozen, workspace, index_materials, attempt, output_name, output_schema_path,
                       output_schema, ledger, limit, effective_pause, runner_factory, before_dispatch_dedup,
                       reservation_ids, bindings_list, pairwise_verdicts, champ):
    from _mvg_capability_append import RunBudgetExhausted, SlicePauseRequested

    synth_materials = m._build_tournament_synthesis_materials(index_materials, pairwise_verdicts)
    turn3_prompt = m.segmented_selector_prompt(synth_materials)
    turn3_ws_text = m.seg_input._runner_wrapper_text(
        turn3_prompt, output_schema, compact_schema_file=False
    )
    turn3_eff = max(
        len(turn3_ws_text.encode("utf-8")),
        int(runtime.measure_actual(frozen, turn3_ws_text, output_schema)["request_bytes"]),
    )
    m._assert_under_70k(turn3_eff, frozen, "selector-turn3-synthesis")

    if limit - ledger["total_invocations"] < 1:
        raise RunBudgetExhausted("run_blocked_budget_exhausted")
    if effective_pause is not None and effective_pause():
        raise SlicePauseRequested("b_route_slice_pause_requested")

    turn3_out_path, turn3_exec = runner_factory(workspace)(
        turn3_prompt,
        attempt,
        output_name=output_name,
        output_schema_path=output_schema_path,
        output_schema=output_schema,
        before_dispatch=before_dispatch_dedup,
    )
    turn3_parsed = m.codec.strict_json_loads(turn3_out_path.read_bytes())
    sel_errs = runtime.selection_errors(state, turn3_parsed)
    if sel_errs:
        raise ValueError("b_route_tournament_synthesis_output_invalid:" + ";".join(sel_errs))
    if turn3_parsed.get("selected") != champ:
        raise ValueError("b_route_tournament_synthesis_bracket_mismatch")
    bindings_list.append(turn3_exec["execution_binding"])

    manifest = {
        "schema_version": m.PAIRWISE_TOURNAMENT_SCHEMA,
        "segmented_selector_policy": m.SEGMENTED_SELECTOR_POLICY,
        "attempt": attempt,
        "full_materials_sha256": index_materials["full_materials_sha256"],
        "reservation_ids": reservation_ids,
        "bindings": bindings_list,
        "pairwise_verdicts": pairwise_verdicts,
        "bracket_winner": champ,
        "final_selected": turn3_parsed["selected"],
    }
    m.atomic_json(workspace / m.PAIRWISE_TOURNAMENT_MANIFEST_NAME, manifest)
    return turn3_out_path, turn3_exec


def make_segmented_selector_factory(m,
    root: Path, run_dir: Path, state: dict, config: dict, *, should_pause=None
):
    """Return selector_factory dispatching single <=70k call or 3-turn pairwise + synthesis tournament."""
    import _b_route_planning_runtime as runtime
    from _mvg_capability_append import SlicePauseRequested
    from _mvg_capability_worker import runner_invoke

    frozen = runtime.frozen_input(root, state)

    def selector_factory(workspace: Path, *, outcome):
        class HostMailbox:
            reservation = None

            def request(self, kind, **kwargs):
                if kind != "outcome":
                    raise ValueError("b_route_coordinator_mailbox_kind_invalid")
                return outcome(kwargs["reservation_id"], kwargs["outcome"])

        def invoke(
            prompt: str,
            attempt: int,
            *,
            output_name: str,
            output_schema_path: Path,
            output_schema: dict,
            before_dispatch,
        ):
            effective_pause = should_pause if should_pause is not None else m._ACTIVE_SHOULD_PAUSE.get()
            index_materials = m.wire.read_prompt(prompt, runtime.wire_delivery(state))
            if not index_materials.get("tournament_mode"):
                ws_text = m.seg_input._runner_wrapper_text(prompt, output_schema, compact_schema_file=False)
                eff_bytes = max(
                    len(ws_text.encode("utf-8")),
                    int(runtime.measure_actual(frozen, ws_text, output_schema)["request_bytes"]),
                )
                m._assert_under_70k(eff_bytes, frozen, "selector-single-turn")
                if effective_pause is not None and effective_pause():
                    raise SlicePauseRequested("b_route_slice_pause_requested")
                return runner_invoke(root, run_dir, state, workspace, config, HostMailbox())(
                    prompt,
                    attempt,
                    output_name=output_name,
                    output_schema_path=output_schema_path,
                    output_schema=output_schema,
                    before_dispatch=before_dispatch,
                )

            def runner_factory(candidate_workspace):
                return runner_invoke(root, run_dir, state, candidate_workspace, config, HostMailbox())

            return _run_tournament(m, runtime, run_dir, state, frozen, workspace, index_materials, attempt,
                                   output_name, output_schema_path, output_schema, before_dispatch,
                                   effective_pause, runner_factory)

        return invoke

    return selector_factory
