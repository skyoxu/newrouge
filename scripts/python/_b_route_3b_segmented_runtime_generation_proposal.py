"""Build segmented proposals through rolling batches and bounded repair."""

from __future__ import annotations

import _b_route_3b_segmented_runtime_generation_synthesis as _generation_synthesis


def propose(m, calls, scope, accepted, prior, issue, context, call):
    calls.runtime.validate_input(calls.root, calls.workspace, calls.state)
    live_ledger = m.load_json(calls.workspace / "capability-append/append-ledger.json", {})
    live_current = live_ledger.get("current") or {}
    if "propose_start_call" in live_current:
        calls.count[0] = int(live_current["propose_start_call"])
    slot = calls.state["runtime_slot"]
    generation_no = calls.state.get("capability_selection", {}).get("generation", 1)
    execution_no = calls.state.get("runtime_execution", 1)
    lineage_id = calls.runtime.lineage_identity(calls.state, calls.base, slot, context, generation_no, execution_no)
    batches = calls.frozen["transport"]["batches"]


    def build_materials(req, **kwargs):
        with calls.runtime.request_resources() as work:
            return m._build_generation_materials(
                calls.state, calls.frozen, base_seed=accepted, slot=slot, generation_no=generation_no,
                execution_no=execution_no, lineage_id=lineage_id, context=context,
                root_req=req, work=work, **kwargs,
            )

    if prior is not None and issue is not None:
        drafts, executions = _repair_proposal(m, calls, build_materials, prior, issue, live_current, call)
    else:
        calls.repair_origin[0] = None
        calls.check_cost("inspect", len(batches))
        drafts, executions, window_terminals = _generate_batches(m, calls, build_materials, batches, call)
        _generation_synthesis.synthesize(m, calls, build_materials, drafts, executions, window_terminals, call)

    proposal = {
        "schema_version": m.candidate.SCHEMA,
        "input_stage": "3b",
        "input_identity": calls.frozen["input_identity"],
        "provenance": {
            "kind": "model_draft",
            "declaration": "Complete original model draft chain; execution separately replayed",
            "upstream_model_history": "declared_model",
            "draft_chain": drafts,
            "final_draft_identity": m.codec.canonical_digest(drafts[-1]),
        },
        "content": m.deepcopy(drafts[-1]["content"]),
    }
    calls.last_generation_calls_by_proposal[m.canonical_sha(proposal)] = list(executions)
    return {
        "candidate": proposal,
        "generation_calls": executions,
        "lineage": {
            "context": context,
            "identity": lineage_id,
            "slot": slot,
            "generation": generation_no,
            "execution": execution_no,
        },
    }


def _repair_proposal(m, calls, build_materials, prior, issue, live_current, call):
    # Stage 4: Bounded segmented single-delta repair without duplicating historical draft_chain
    calls.repair_origin[0] = (
        (prior, calls.runtime.obligations(prior, calls.frozen), calls.runtime.semantic_domain(prior, calls.frozen)[0], issue)
        if issue.get("account_policy") is not None
        else None
    )
    calls.check_cost("inspect", 1)
    prior_sha = m.canonical_sha(prior)
    prior_calls = calls.last_generation_calls_by_proposal.get(prior_sha)
    if prior_calls is None:
        cur_delta = live_current.get("delta") or {}
        if (
            isinstance(cur_delta.get("generation_calls"), list)
            and m.canonical_sha(live_current.get("proposal")) == prior_sha
            and len(cur_delta["generation_calls"]) == len(prior["provenance"]["draft_chain"])
        ):
            prior_calls = list(cur_delta["generation_calls"])
    if prior_calls is None:
        raise ValueError("b_route_segmented_repair_prior_calls_missing")
    prior_chain = m.deepcopy(prior["provenance"]["draft_chain"])
    parent_ids = m.planning.validate_draft_chain(calls.frozen, prior_chain)
    repair_ordinal = len(prior_chain) + 1
    repair_scope = calls.runtime.repair_scope_metadata(prior, calls.frozen, issue)
    prior_proj = m._compact_candidate_projection(prior)
    root_req = {
        "schema_version": m.seg_input.SEGMENTED_REQUEST_SCHEMA,
        "input_identity": calls.frozen["input_identity"],
        "stage": "synthesis",
        "synthesis_role": "bounded_repair",
        "ordinal": repair_ordinal,
        "common_header": calls.frozen["transport"]["common_header"],
        "parent_draft_identities": parent_ids,
    }

    def _build_repair_rung(rung_req: dict, rung_prior: dict):
        # Each escalation rung gets its own bounded request work account.
        return build_materials(rung_req, prior_projection=rung_prior, issue=issue, repair_scope=repair_scope)

    sealed, prov_schema, prompt_text, ws_bytes = _measure_repair_rungs(
        m, calls.frozen, prior, issue, root_req, prior_proj, _build_repair_rung
    )
    m._assert_under_70k(ws_bytes, calls.frozen, f"repair-{repair_ordinal}")
    # execute_call returns the raw decoded carrier both on fresh dispatch and on
    # slice-resume replay (sealed r.json and canonical-draft.json stay raw), so the
    # same deterministic rehydration applies on every path.
    raw_repair_draft, repair_binding = calls.execute_call(
        sealed, prov_schema, prompt_text, "repair", call
    )
    repair_draft = m._expected_repair_draft(
        raw_repair_draft, prior["content"], sealed["root_request"]
    )
    drafts = [*prior_chain, repair_draft]
    m.planning.validate_draft_chain(calls.frozen, drafts)
    executions = [*prior_calls, repair_binding]
    return drafts, executions


def _measure_repair_rungs(m, frozen, prior, issue, root_req, prior_proj, _build_repair_rung):
    sealed, prov_schema, prompt_text, ws_bytes = _build_repair_rung(root_req, prior_proj)
    if not m._fits_turn_budget(ws_bytes, frozen):
        slim_hdr = {
            k: v
            for k, v in frozen["transport"]["common_header"].items()
            if k in ("input_identity", "contract_ref", "contract", "source_inventory")
        }
        slim_req = {**root_req, "common_header": slim_hdr}
        sealed, prov_schema, prompt_text, ws_bytes = _build_repair_rung(slim_req, prior_proj)
    if not m._fits_turn_budget(ws_bytes, frozen):
        slim_hdr = {
            k: v
            for k, v in frozen["transport"]["common_header"].items()
            if k in ("input_identity", "contract_ref", "contract", "source_inventory")
        }
        slim_req = {**root_req, "common_header": slim_hdr, "slim_repair_fallback": True}
        slim_prior = m._slim_repair_prior_projection(prior, frozen, issue)
        sealed, prov_schema, prompt_text, ws_bytes = _build_repair_rung(slim_req, slim_prior)
    if not m._fits_turn_budget(ws_bytes, frozen):
        slim_req = {**slim_req, "compact_contract_pin": True}
        sealed, prov_schema, prompt_text, ws_bytes = _build_repair_rung(slim_req, slim_prior)
    if not m._fits_turn_budget(ws_bytes, frozen):
        slim_req = {**slim_req, "slim_repair_subfield": True}
        slim_prior = m._slim_repair_prior_projection(prior, frozen, issue, subfield_slim=True)
        sealed, prov_schema, prompt_text, ws_bytes = _build_repair_rung(slim_req, slim_prior)
    return sealed, prov_schema, prompt_text, ws_bytes


def _generate_batches(m, calls, build_materials, batches, call):
    drafts: list[dict] = []
    executions: list[dict] = []
    window_terminals: list[dict] = []
    rolling_draft: dict | None = None
    window_index = 1

    for batch in batches:
        ordinal = batch["ordinal"]
        parent_ids = [m.codec.canonical_digest(d) for d in drafts]
        rolling_state = None
        if rolling_draft is not None:
            rolling_state = {
                "window_index": window_index,
                "previous_ordinal": rolling_draft["ordinal"],
                "previous_draft_identity": m.codec.canonical_digest(rolling_draft),
                "completed_window_identities": [
                    m.codec.canonical_digest(w) for w in window_terminals
                ],
                "rolling_content": rolling_draft["content"],
            }
        elif window_terminals:
            rolling_state = {
                "window_index": window_index,
                "completed_window_identities": [
                    m.codec.canonical_digest(w) for w in window_terminals
                ],
            }

        def make_batch_call(rs, *, include_budget_hint: bool = True):
            return _build_batch_call(m, build_materials, calls.frozen, batch, ordinal, parent_ids, rs, include_budget_hint)

        sealed, prov_schema, prompt_text, ws_bytes = make_batch_call(rolling_state, include_budget_hint=True)
        if not m._fits_turn_budget(ws_bytes, calls.frozen) and rolling_draft is not None:
            # Roll over window immediately so payload stays strictly <= 70,000 bytes and <= 96,000 tokens
            window_terminals.append(rolling_draft)
            rolling_draft = None
            window_index += 1
            rolling_state = {
                "window_index": window_index,
                "completed_window_identities": [
                    m.codec.canonical_digest(w) for w in window_terminals
                ],
            }
            sealed, prov_schema, prompt_text, ws_bytes = make_batch_call(rolling_state, include_budget_hint=True)
        if not m._fits_turn_budget(ws_bytes, calls.frozen):
            sealed, prov_schema, prompt_text, ws_bytes = make_batch_call(rolling_state, include_budget_hint=False)
        m._assert_under_70k(ws_bytes, calls.frozen, f"batch-{ordinal}")
        draft, binding = calls.execute_call(sealed, prov_schema, prompt_text, "generate", call)
        drafts.append(draft)
        m.planning.validate_draft_chain(calls.frozen, drafts)
        executions.append(binding)

        if m._compact_bytes_len(draft["content"]) > m.MAX_ROLLING_DRAFT_BYTES:
            window_terminals.append(draft)
            rolling_draft = None
            window_index += 1
        else:
            rolling_draft = draft

    if rolling_draft is not None:
        window_terminals.append(rolling_draft)
    return drafts, executions, window_terminals


def _batch_budget_hint(m) -> dict:
    return {
        "target_compact_bytes": m.MAX_INTERMEDIATE_DRAFT_BYTES,
        "rule": (
            "Emit concise structured planning index strictly preserving exact source_identity "
            "(manifest_ref, ledger_ref, source_revision, source_manifest_digest), exact "
            "proposals/requirements fields (id, source_block_ids, acceptance_intent, "
            "non_task_sinks, prior_requirement_ids), file paths/raw_digest, and flow/entity/"
            "boundary/handoff/obligation IDs; omit long scenario transcripts and duplicate prose."
        ),
    }


def _build_batch_call(m, build_materials, frozen, batch, ordinal, parent_ids, rs, include_budget_hint):
    req = {
        "schema_version": m.seg_input.SEGMENTED_REQUEST_SCHEMA,
        "input_identity": frozen["input_identity"],
        "stage": "batch",
        "ordinal": ordinal,
        "common_header": frozen["transport"]["common_header"],
        "batch_parts": batch["parts"],
        "rolling_state": rs,
        "parent_draft_identities": parent_ids,
    }
    if include_budget_hint:
        req["intermediate_draft_budget"] = _batch_budget_hint(m)
    return build_materials(req)
