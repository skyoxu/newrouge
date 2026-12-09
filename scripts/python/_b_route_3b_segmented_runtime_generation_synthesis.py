"""Reduce and synthesize segmented rolling draft windows."""

from __future__ import annotations




def synthesize(m, calls, build_materials, drafts, executions, window_terminals, call):
    # Stage 3: Tree-reduce / compact window terminals until final synthesis fits <= 70k / 96k
    active_windows = [
        {"ordinal": w["ordinal"], "identity": m.codec.canonical_digest(w), "content": w["content"]}
        for w in window_terminals
    ]
    auth_core = m._authoritative_core_summary(calls.frozen)
    slim_proj = m._slim_authoritative_projections(calls.frozen)

    def make_synth_call(win_items, role, auth_mode, *, target_compact_bytes=None):
        return _make_synth_call(m, build_materials, calls.frozen, drafts, auth_core, slim_proj,
                                win_items, role, auth_mode, target_compact_bytes=target_compact_bytes)

    def _try_final_synthesis(win_items: list[dict]):
        for mode in ("full", "slim", False):
            cand = make_synth_call(win_items, "final_synthesis", mode)
            if m._fits_turn_budget(cand[3], calls.frozen):
                return cand
        return None

    empty_final_bytes = make_synth_call([], "final_synthesis", False)[3]
    reserved_toks = int(calls.frozen["inputs"]["contract"]["limits"]["reserved_tokens"])
    eff_budget = min(m.MAX_WORKSPACE_PAYLOAD_BYTES, m.CONTEXT_TOKEN_LIMIT - reserved_toks)
    hard_final_window_cap = max(8_000, eff_budget - empty_final_bytes - 4_000)
    default_compact_target = max(8_000, min(m.MAX_INTERMEDIATE_DRAFT_BYTES, int(hard_final_window_cap * 0.72)))

    active_windows, ready_final = _reduce_windows(
        m, calls, drafts, executions, call, make_synth_call, _try_final_synthesis,
        active_windows, default_compact_target
    )
    if ready_final is not None:
        final_sealed, final_sch, final_prm, final_bytes = ready_final
    else:
        for mode in ("full", "slim", False):
            final_sealed, final_sch, final_prm, final_bytes = make_synth_call(
                active_windows, "final_synthesis", mode
            )
            if m._fits_turn_budget(final_bytes, calls.frozen):
                break
    m._assert_under_70k(final_bytes, calls.frozen, f"final-synthesis-{len(drafts) + 1}")
    synth_draft, synth_binding = calls.execute_call(
        final_sealed, final_sch, final_prm, "generate", call
    )
    drafts.append(synth_draft)
    m.planning.validate_draft_chain(calls.frozen, drafts)
    executions.append(synth_binding)


def _make_synth_call(m, build_materials, frozen, drafts, auth_core, slim_proj, win_items: list[dict],
                     role: str, auth_mode: bool | str, *, target_compact_bytes: int | None = None):
    synth_ordinal = len(drafts) + 1
    parent_ids = [m.codec.canonical_digest(d) for d in drafts]
    hdr = (
        {
            k: v
            for k, v in frozen["transport"]["common_header"].items()
            if k in ("input_identity", "contract_ref", "source_inventory")
        }
        if role == "tree_reduce"
        else frozen["transport"]["common_header"]
    )
    req = {
        "schema_version": m.seg_input.SEGMENTED_REQUEST_SCHEMA,
        "input_identity": frozen["input_identity"],
        "stage": "synthesis",
        "synthesis_role": role,
        "ordinal": synth_ordinal,
        "common_header": hdr,
        "window_drafts": win_items,
        "parent_draft_identities": parent_ids,
    }
    if role == "tree_reduce":
        req["compaction_target"] = {
            "target_compact_bytes": int(target_compact_bytes or m.MAX_INTERMEDIATE_DRAFT_BYTES),
            "hard_max_compact_bytes": m.MAX_STAGE3_SHARD_BYTES,
            "purpose": (
                "Deduplicate and compact window_drafts so final_synthesis fits alongside the 38KB "
                "candidate schema closure. Preserve exact source_identity paths/digests/revision, "
                "exact proposals/requirements fields, file paths/raw_digest, and concise flow/"
                "entity/boundary/handoff/obligation IDs; drop verbose scenario transcripts and duplicate prose."
            ),
        }
    if auth_mode is True or auth_mode == "full":
        req["authoritative_core"] = auth_core
    elif auth_mode == "slim":
        req["authoritative_projections"] = slim_proj
    elif auth_mode not in (False, "none"):
        raise ValueError(f"b_route_segmented_unknown_auth_mode:{auth_mode}")
    return build_materials(req)


def _reduce_windows(m, calls, drafts, executions, call, make_synth_call, _try_final_synthesis,
                    active_windows, default_compact_target):
    MAX_STAGE3_REDUCE_ROUNDS = 16
    reduce_rounds = 0
    single_compact_attempts = 0
    ready_final = _try_final_synthesis(active_windows)
    while ready_final is None:
        if reduce_rounds >= MAX_STAGE3_REDUCE_ROUNDS:
            break
        reduce_rounds += 1
        group_start = 0
        group_end = 0
        best_reduce = None


        if len(active_windows) > 1:
            group_start, group_end, best_reduce = _fitting_window_group(
                m, calls.frozen, active_windows, make_synth_call, default_compact_target
            )

        if best_reduce is None:
            # Either len == 1 still > final_synthesis budget, or every pair > tree_reduce 70k budget.
            # Compact the largest single window (or shard it deterministically if > tree_reduce budget).
            single_compact_attempts += 1
            target_idx = max(
                range(len(active_windows)),
                key=lambda i: m._compact_bytes_len(active_windows[i]["content"]),
            )
            target_b = (
                default_compact_target
                if single_compact_attempts == 1
                else max(6_000, default_compact_target // min(single_compact_attempts, 3))
            )
            cand_single = make_synth_call(
                [active_windows[target_idx]],
                "tree_reduce",
                False,
                target_compact_bytes=target_b,
            )
            if m._fits_turn_budget(cand_single[3], calls.frozen):
                group_start, group_end = target_idx, target_idx + 1
                best_reduce = cand_single
            else:
                shards = _shard_oversized_window(m,
                    active_windows[target_idx], max_chunk_bytes=m.MAX_STAGE3_SHARD_BYTES
                )
                if len(shards) > 1:
                    active_windows = [
                        *active_windows[:target_idx],
                        *shards,
                        *active_windows[target_idx + 1 :],
                    ]
                    ready_final = _try_final_synthesis(active_windows)
                    continue
                group_start, group_end = target_idx, target_idx + 1
                best_reduce = cand_single

        active_windows, ready_final = _apply_reduction(
            m, calls, drafts, executions, call, _try_final_synthesis, active_windows,
            group_start, group_end, best_reduce, single_compact_attempts
        )
    return active_windows, ready_final


def _fitting_window_group(m, frozen, active_windows, make_synth_call, default_compact_target):
    group_start, group_end, best_reduce = 0, 0, None
    # Prefer largest prefix >= 2 fitting tree_reduce; otherwise check any adjacent pair >= 2
    for k in range(2, len(active_windows) + 1):
        cand_k = make_synth_call(
            active_windows[:k],
            "tree_reduce",
            False,
            target_compact_bytes=default_compact_target,
        )
        if m._fits_turn_budget(cand_k[3], frozen):
            group_start, group_end = 0, k
            best_reduce = cand_k
        else:
            break
    if best_reduce is None:
        for start_i in range(1, len(active_windows) - 1):
            cand_pair = make_synth_call(
                active_windows[start_i : start_i + 2],
                "tree_reduce",
                False,
                target_compact_bytes=default_compact_target,
            )
            if m._fits_turn_budget(cand_pair[3], frozen):
                group_start, group_end = start_i, start_i + 2
                best_reduce = cand_pair
                break
    return group_start, group_end, best_reduce


def _apply_reduction(m, calls, drafts, executions, call, _try_final_synthesis, active_windows,
                     group_start, group_end, best_reduce, single_compact_attempts):
    r_sealed, r_sch, r_prm, r_bytes = best_reduce
    m._assert_under_70k(r_bytes, calls.frozen, f"tree-reduce-{len(drafts) + 1}")
    prev_slice_bytes = sum(
        m._compact_bytes_len(w["content"]) for w in active_windows[group_start:group_end]
    )
    reduced_draft, reduced_binding = calls.execute_call(
        r_sealed, r_sch, r_prm, "generate", call
    )
    drafts.append(reduced_draft)
    m.planning.validate_draft_chain(calls.frozen, drafts)
    executions.append(reduced_binding)
    new_win = {
        "ordinal": reduced_draft["ordinal"],
        "identity": m.codec.canonical_digest(reduced_draft),
        "content": reduced_draft["content"],
    }
    active_windows = [
        *active_windows[:group_start],
        new_win,
        *active_windows[group_end:],
    ]
    ready_final = _try_final_synthesis(active_windows)
    if (
        ready_final is None
        and group_end - group_start == 1
        and len(active_windows) == 1
        and m._compact_bytes_len(new_win["content"]) >= prev_slice_bytes
        and single_compact_attempts >= 2
    ):
        shard_cap = max(8_000, min(m.MAX_STAGE3_SHARD_BYTES, prev_slice_bytes // 3))
        shards = _shard_oversized_window(m, new_win, max_chunk_bytes=shard_cap)
        if len(shards) > 1:
            active_windows = shards
    return active_windows, ready_final


def _shard_value_chunks(m, key: str, val, max_chunk_bytes: int) -> list[dict]:
    if isinstance(val, list) and len(val) > 1:
        chunks: list[dict] = []
        cur_items: list = []
        start_idx = 0
        for idx, item in enumerate(val):
            cand = {key: [*cur_items, item], "_sharded_key": key, "_slice": [start_idx, idx + 1]}
            if cur_items and m._compact_bytes_len(cand) > max_chunk_bytes:
                chunks.append({key: cur_items, "_sharded_key": key, "_slice": [start_idx, idx]})
                cur_items = [item]
                start_idx = idx
            else:
                cur_items.append(item)
        if cur_items:
            chunks.append({key: cur_items, "_sharded_key": key, "_slice": [start_idx, len(val)]})
        if len(chunks) > 1:
            return chunks
    if isinstance(val, dict) and val:
        sub_shards = _shard_dict_chunks(m, val, max_chunk_bytes=max_chunk_bytes)
        if len(sub_shards) > 1:
            return [{key: sub, "_sharded_key": key} for sub in sub_shards]
    if isinstance(val, str) and len(val) > 1:
        text_chunks: list[dict] = []
        pos = 0
        total_len = len(val)
        while pos < total_len:
            lo, hi, best = 1, total_len - pos, 1
            while lo <= hi:
                mid = (lo + hi) // 2
                probe = {key: val[pos : pos + mid], "_sharded_key": key, "_char_range": [pos, pos + mid]}
                if m._compact_bytes_len(probe) <= max_chunk_bytes:
                    best = mid
                    lo = mid + 1
                else:
                    hi = mid - 1
            text_chunks.append({key: val[pos : pos + best], "_sharded_key": key, "_char_range": [pos, pos + best]})
            pos += best
        if len(text_chunks) > 1:
            return text_chunks
    return [{key: val}]


def _shard_dict_chunks(m, obj: dict, *, max_chunk_bytes: int) -> list[dict]:
    chunks: list[dict] = []
    cur: dict = {}
    for k, v in obj.items():
        cand = {**cur, k: v}
        if m._compact_bytes_len(cand) <= max_chunk_bytes:
            cur = cand
            continue
        if cur:
            chunks.append(cur)
            cur = {}
        single = {k: v}
        if m._compact_bytes_len(single) <= max_chunk_bytes:
            cur = single
        else:
            sub_parts = _shard_value_chunks(m, k, v, max_chunk_bytes)
            if len(sub_parts) > 1:
                chunks.extend(sub_parts)
            else:
                chunks.append(single)
    if cur:
        chunks.append(cur)
    return chunks


def _shard_oversized_window(m, win: dict, *, max_chunk_bytes: int) -> list[dict]:
    content_obj = win["content"]
    if not isinstance(content_obj, dict) or m._compact_bytes_len(content_obj) <= max_chunk_bytes:
        return [win]
    raw_chunks = _shard_dict_chunks(m, content_obj, max_chunk_bytes=max_chunk_bytes)
    if len(raw_chunks) <= 1:
        return [win]
    total_shards = len(raw_chunks)
    return [
        {
            "ordinal": win["ordinal"],
            "identity": win["identity"],
            **({"parent_shard": win["shard"]} if "shard" in win else {}),
            "shard": f"{s_idx}/{total_shards}",
            "content": chunk,
        }
        for s_idx, chunk in enumerate(raw_chunks, 1)
    ]
