"""Build and pack bounded admission review requests."""

from __future__ import annotations


def _build_review_slice(m, runtime, state, frozen, all_obligations, all_sources, source_by_id, directive, prop_sha,
                        proposal_proj, seed_proj, review_common_hdr, prior_projection, issue, slot,
                        generation_no, execution_no, lineage_id, context, start, end, seg_idx, level):
    seg_obs = m.deepcopy(all_obligations[start:end])
    needed_src_ids = {sid for ob in seg_obs for sid in ob["source_block_ids"]}
    seg_srcs = [m.deepcopy(source_by_id[sid]) for sid in sorted(needed_src_ids) if sid in source_by_id]
    if not seg_srcs and all_sources:
        seg_srcs = [m.deepcopy(all_sources[0])]
    seg_directive = directive if start == 0 else None
    schema = m.segmented_indexed_review_schema(
        state,
        frozen,
        proposal_sha256=prop_sha,
        seg_obligations=seg_obs,
        seg_sources=seg_srcs,
        directive=seg_directive,
    )
    use_scoped = level >= 1
    active_prop = (
        m._scoped_review_proposal(
            proposal_proj,
            seg_obs,
            directive=seg_directive,
            level=level,
            seg_sources=seg_srcs,
        )
        if use_scoped
        else proposal_proj
    )
    if prior_projection is None or level == 0:
        active_prior = prior_projection
    elif level == 1:
        active_prior = m._scoped_review_proposal(
            prior_projection, seg_obs, directive=seg_directive, level=1
        )
    else:
        active_prior = m._scoped_review_prior(prior_projection, issue, level=level)
    root_req = {
        "schema_version": m.seg_input.SEGMENTED_REQUEST_SCHEMA,
        "input_identity": frozen["input_identity"],
        "stage": "independent_admission",
        "segment_index": seg_idx,
        "obligation_range": [start, end],
        "total_obligations": len(all_obligations),
        "scoped_proposal_projection": use_scoped,
        "common_header": review_common_hdr if use_scoped else frozen["transport"]["common_header"],
    }
    if level >= 2:
        root_req["projection_level"] = level
    materials = {
        "schema_version": runtime.PROFILE,
        "phase": "independent_admission",
        "root_request": root_req,
        "root_input_identity": frozen["input_identity"],
        "accepted_seed": seed_proj,
        "proposal": active_prop,
        "prior_candidate": active_prior,
        "repair_issue": m.deepcopy(issue) if issue is not None else None,
        "lineage_context": context,
        "obligations": seg_obs,
        "qualified_sources": seg_srcs,
        "review_source_policy": runtime.REVIEW_SOURCE_POLICY,
        "runtime_identity": state["runtime_identity"],
        "run_id": state["run_id"],
        "slot": slot,
        "generation": generation_no,
        "execution": execution_no,
        "lineage_identity": lineage_id,
    }
    if seg_directive is not None:
        materials["reopen_context"] = m.deepcopy(seg_directive)
    sealed, prompt_text, ws_bytes = m._finalize_materials_and_measure(
        state, frozen, materials, schema, compact_schema_file=True
    )
    return sealed, schema, prompt_text, ws_bytes, seg_obs, seg_srcs



def _pack_review_segments(m, total, full_bytes, reserved, frozen, build_slice):
    segments = []
    idx = 0
    sticky_level = 0
    eff_limit = min(m.MAX_WORKSPACE_PAYLOAD_BYTES, m.CONTEXT_TOKEN_LIMIT - reserved)
    while idx < total:
        seg_no = len(segments) + 1
        use_level = min(sticky_level, 2)
        s_mat, s_sch, s_prm, s_bytes, s_obs, s_srcs = build_slice(
            idx, idx + 1, seg_no, level=use_level
        )
        if not m._fits_turn_budget(s_bytes, frozen):
            for cand_level in (1, 2, 3):
                if cand_level <= use_level:
                    continue
                use_level = cand_level
                s_mat, s_sch, s_prm, s_bytes, s_obs, s_srcs = build_slice(
                    idx, idx + 1, seg_no, level=use_level
                )
                if m._fits_turn_budget(s_bytes, frozen):
                    break
            sticky_level = max(sticky_level, min(use_level, 2))
        m._assert_under_70k(s_bytes, frozen, f"review-seg-{seg_no}-single")
        best_end = idx + 1
        best_pack = (s_mat, s_sch, s_prm, s_obs, s_srcs)

        if idx + 1 < total and use_level < 3:
            per_ob_est = max(80.0, (full_bytes - s_bytes) / max(1, total - 1))
            est_more = max(1, int(max(0, eff_limit - s_bytes) / per_ob_est * 0.9))
            guess = min(total, idx + 1 + est_more)
            g_mat, g_sch, g_prm, g_bytes, g_obs, g_srcs = build_slice(
                idx, guess, seg_no, level=use_level
            )
            if m._fits_turn_budget(g_bytes, frozen):
                best_end = guess
                best_pack = (g_mat, g_sch, g_prm, g_obs, g_srcs)
                low = guess + 1
                high = total
                step = max(2, est_more // 2)
                while guess + step <= total:
                    probe_end = min(guess + step, total)
                    c_mat, c_sch, c_prm, c_bytes, c_obs, c_srcs = build_slice(
                        idx, probe_end, seg_no, level=use_level
                    )
                    if m._fits_turn_budget(c_bytes, frozen):
                        best_end = probe_end
                        best_pack = (c_mat, c_sch, c_prm, c_obs, c_srcs)
                        low = probe_end + 1
                        if probe_end == total:
                            high = total - 1
                            break
                        step *= 2
                    else:
                        high = probe_end - 1
                        break
            else:
                low = idx + 2
                high = guess - 1
            while low <= high:
                mid = (low + high) // 2
                c_mat, c_sch, c_prm, c_bytes, c_obs, c_srcs = build_slice(
                    idx, mid, seg_no, level=use_level
                )
                if m._fits_turn_budget(c_bytes, frozen):
                    best_end = mid
                    best_pack = (c_mat, c_sch, c_prm, c_obs, c_srcs)
                    low = mid + 1
                else:
                    high = mid - 1
        segments.append(best_pack)
        idx = best_end
    return segments


def _plan_review_segments(m,
    state: dict,
    frozen: dict,
    *,
    base_seed: dict,
    proposal: dict,
    slot: str,
    generation_no: int,
    execution_no: int,
    lineage_id: str,
    context: int,
    prior_projection: dict | None,
    issue: dict | None,
) -> list[tuple[dict, dict, str, list[dict], list[dict]]]:
    """Deterministically partition obligations/qualified_sources so every review call <= 70,000 bytes."""
    import _b_route_planning_runtime as runtime

    all_obligations = runtime.obligations(proposal, frozen)
    all_sources = runtime.qualified_sources(proposal, frozen)
    source_by_id = {row["id"]: row for row in all_sources}
    directive = runtime.reopen_directive(state, frozen, generation_no)
    prop_sha = m.canonical_sha(proposal)
    proposal_proj = m._compact_candidate_projection(proposal)
    seed_proj = {
        "schema_version": base_seed["schema_version"],
        "input_identity": base_seed["input_identity"],
        "seed_sha256": m.canonical_sha(base_seed),
        "formal_adoption": False,
    }
    review_common_hdr = {
        k: v
        for k, v in frozen["transport"]["common_header"].items()
        if k in ("input_identity", "contract_ref", "source_inventory")
    }
    reserved = int(frozen["inputs"]["contract"]["limits"]["reserved_tokens"])

    def build_slice(start, end, seg_idx, *, level=0):
        return _build_review_slice(m, runtime, state, frozen, all_obligations, all_sources, source_by_id, directive,
            prop_sha, proposal_proj, seed_proj, review_common_hdr, prior_projection, issue, slot,
            generation_no, execution_no, lineage_id, context, start, end, seg_idx, level)
    total = len(all_obligations)
    if total == 0:
        return []

    # Fast path: check if entire review fits in a single segment with full proposal
    full_mat, full_sch, full_prm, full_bytes, full_obs, full_srcs = build_slice(
        0, total, 1, level=0
    )
    if m._fits_turn_budget(full_bytes, frozen):
        return [(full_mat, full_sch, full_prm, full_obs, full_srcs)]
    return _pack_review_segments(m, total, full_bytes, reserved, frozen, build_slice)
