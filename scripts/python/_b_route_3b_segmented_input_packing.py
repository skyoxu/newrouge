"""Measure and pack canonical transport batches."""

from __future__ import annotations

def _estimate_batch_workspace_bytes(m,
    inputs: dict,
    common_header: dict,
    parts: list[dict],
    ordinal: int,
    *,
    include_rolling_reserve: bool = True,
    schema_cache: dict | None = None,
) -> tuple[int, dict]:
    """Measure exact wire-encoded batch workspace_payload bytes + token bound."""
    import _b_route_planning_runtime as runtime

    schema_cache, parent_ids, provider_schema = _ordinal_provider_schema(m, runtime, inputs, common_header, ordinal, schema_cache)
    materials = _batch_materials(m, runtime, common_header, parts, ordinal, include_rolling_reserve,
                                 schema_cache, parent_ids, provider_schema)
    work = m.compact._work(None)
    prompt_text = runtime.materials_prompt(materials, work=work)
    ws_payload = m._runner_wrapper_text(prompt_text, provider_schema)
    ws_bytes = len(ws_payload.encode("utf-8"))
    req_json = m.json.dumps(
        {"prompt": ws_payload, "output_schema": provider_schema},
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )
    exact_req_bytes = len(req_json.encode("utf-8"))
    reserved_tokens = int(inputs["contract"]["limits"]["reserved_tokens"])
    eff_max_bytes = min(m.MAX_WORKSPACE_PAYLOAD_BYTES, int(inputs["contract"]["limits"]["max_bytes"]))
    eff_token_limit = min(m.CONTEXT_TOKEN_LIMIT, int(inputs["contract"]["limits"]["max_input_tokens"]))
    effective_bytes = max(ws_bytes, exact_req_bytes)
    token_upper_bound = effective_bytes + reserved_tokens
    report = {
        "workspace_payload_utf8_bytes": ws_bytes,
        "request_bytes_upper_bound": effective_bytes,
        "max_workspace_payload_bytes": eff_max_bytes,
        "utf8_byte_upper_bound": effective_bytes,
        "reserved_tokens": reserved_tokens,
        "token_plus_reserved_upper_bound": token_upper_bound,
        "context_token_limit": eff_token_limit,
    }
    return effective_bytes, report


def plan_segmented_batches(m, inputs: dict) -> dict:
    """Deterministically pack structured units so every segment is <= 70,000 UTF-8 bytes."""
    cache_key = m.codec.canonical_digest(inputs)
    cached = m._PLAN_BATCHES_CACHE.get(cache_key)
    if cached is not None:
        return m.deepcopy(cached)

    import _b_route_planning_runtime as runtime

    common_header, units, host_frames = m.decompose_inputs(inputs)
    if not units:
        raise ValueError("b_route_segmented_units_empty")

    schema_cache = {
        "content_contract": {
            "schema_version": m.INTERMEDIATE_CONTRACT_PIN_SCHEMA,
            "content_contract_sha256": m.codec.canonical_digest(runtime.generation_schemas()).split(":", 1)[1],
        },
        "final_content_target": {
            "schema_version": m.INTERMEDIATE_TARGET_PIN_SCHEMA,
            "final_content_target_sha256": m.codec.canonical_digest(runtime.generation_target()).split(":", 1)[1],
        },
        "base_provider_schema": runtime.compile_provider_schema(
            runtime.generation_carrier_schema(m.deepcopy(inputs["delivery"]["output_schema"]))
        ),
    }

    eff_max_bytes = min(m.MAX_WORKSPACE_PAYLOAD_BYTES, int(inputs["contract"]["limits"]["max_bytes"]))
    eff_token_limit = min(m.CONTEXT_TOKEN_LIMIT, int(inputs["contract"]["limits"]["max_input_tokens"]))

    batches = _pack_units(m, inputs, common_header, units, schema_cache, eff_max_bytes, eff_token_limit)
    total_units = len(units)
    reconstructed = m.reconstruct_inputs(common_header, batches, host_frames)
    if reconstructed != inputs or m.codec.canonical_digest(reconstructed) != m.codec.canonical_digest(inputs):
        raise ValueError("b_route_segmented_reconstruction_mismatch")

    result = {
        "schema_version": m.SEGMENTED_TRANSPORT_SCHEMA,
        "max_workspace_payload_bytes": eff_max_bytes,
        "context_token_limit": eff_token_limit,
        "common_header": common_header,
        "batches": batches,
        "host_frames": host_frames,
        "reconstruction": {
            "lossless": True,
            "input_identity": m.codec.canonical_digest(inputs),
            "batch_count": len(batches),
            "unit_count": total_units,
            "duplicate_cross_batch_obligations_eliminated": True,
            "dependencies_files_inline_count": len(common_header["dependencies_files"]),
        },
    }
    if len(m._PLAN_BATCHES_CACHE) >= 8:
        m._PLAN_BATCHES_CACHE.pop(next(iter(m._PLAN_BATCHES_CACHE)), None)
    m._PLAN_BATCHES_CACHE[cache_key] = m.deepcopy(result)
    return result


def _ordinal_provider_schema(m, runtime, inputs, common_header, ordinal, schema_cache):
    if schema_cache is None:
        schema_cache = {
            "content_contract": {
                "schema_version": m.INTERMEDIATE_CONTRACT_PIN_SCHEMA,
                "content_contract_sha256": m.codec.canonical_digest(runtime.generation_schemas()).split(":", 1)[1],
            },
            "final_content_target": {
                "schema_version": m.INTERMEDIATE_TARGET_PIN_SCHEMA,
                "final_content_target_sha256": m.codec.canonical_digest(runtime.generation_target()).split(":", 1)[1],
            },
            "base_provider_schema": runtime.compile_provider_schema(
                runtime.generation_carrier_schema(m.deepcopy(inputs["delivery"]["output_schema"]))
            ),
        }
    parent_ids = [f"sha256:{i:064x}" for i in range(max(ordinal - 1, 0))]
    ordinal_schemas = schema_cache.setdefault("ordinal_schemas", {})
    if ordinal not in ordinal_schemas:
        compiled = m.deepcopy(schema_cache["base_provider_schema"])
        compiled["properties"]["input_identity"]["const"] = common_header["input_identity"]
        compiled["properties"]["stage"]["const"] = "batch"
        compiled["properties"]["ordinal"]["const"] = ordinal
        compiled["properties"]["parent_draft_identities"] = runtime.compile_provider_schema(
            {
                **m.deepcopy(inputs["delivery"]["output_schema"]["properties"]["parent_draft_identities"]),
                "const": parent_ids,
            }
        )
        ordinal_schemas[ordinal] = compiled
    provider_schema = ordinal_schemas[ordinal]
    return schema_cache, parent_ids, provider_schema


def _batch_materials(m, runtime, common_header, parts, ordinal, include_rolling_reserve, schema_cache, parent_ids, provider_schema):
    rolling_placeholder = (
        {"rolling_reserve_padding": "x" * m.ROLLING_STATE_RESERVE_BYTES} if include_rolling_reserve else None
    )
    root_req = {
        "schema_version": m.SEGMENTED_REQUEST_SCHEMA,
        "input_identity": common_header["input_identity"],
        "stage": "batch",
        "ordinal": ordinal,
        "common_header": common_header,
        "batch_parts": parts,
        "rolling_state": rolling_placeholder,
        "parent_draft_identities": parent_ids,
    }
    seed_val = {
        "schema_version": "newrouge.b-route-read-only-seed.v1",
        "input_identity": common_header["input_identity"],
        "seed_sha256": "0" * 64,
        "formal_adoption": False,
    }
    materials = {
        "schema_version": runtime.PROFILE,
        "phase": "generation",
        "segmented_runtime_policy": "newrouge.b-route-3b-segmented-runtime.v1",
        "root_request": root_req,
        "root_input_identity": common_header["input_identity"],
        "accepted_seed": seed_val,
        "proposal": None,
        "prior_candidate": None,
        "repair_issue": None,
        "lineage_context": 1,
        "wire_delivery": m.wire.CURRENT_SCHEMA,
        "input_compact_policy": m.compact.CURRENT_SCHEMA,
        "output_schema_policy": runtime.PROVIDER_SCHEMA_POLICY,
        "machine_business_policy": runtime.MACHINE_BUSINESS_POLICY,
        "issue_account_policy": "newrouge.b-route-issue-account.v1",
        "content_contract": schema_cache["content_contract"],
        "final_content_target": schema_cache["final_content_target"],
        "runtime_identity": "0" * 64,
        "run_id": "preflight-run",
        "slot": "candidate-1",
        "generation": 1,
        "execution": 1,
        "lineage_identity": "0" * 64,
        "actual_output_schema": provider_schema,
        "materials_identity": "0" * 64,
    }
    return materials


def _pack_units(m, inputs, common_header, units, schema_cache, eff_max_bytes, eff_token_limit):
    unit_raw_sizes = [
        len(m.json.dumps(u, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8"))
        for u in units
    ]
    base_bytes, _ = m._estimate_batch_workspace_bytes(
        inputs,
        common_header,
        [],
        1,
        include_rolling_reserve=True,
        schema_cache=schema_cache,
    )
    avail_compressed = max(1, eff_max_bytes - base_bytes)
    est_ratio = 3.8

    batches: list[dict] = []
    idx = 0
    total_units = len(units)
    while idx < total_units:
        ordinal = len(batches) + 1
        def measure(parts):
            return m._estimate_batch_workspace_bytes(
                inputs, common_header, parts, ordinal, include_rolling_reserve=True, schema_cache=schema_cache)
        best_end, best_report, best_bytes = _choose_batch(m, units, idx, unit_raw_sizes, avail_compressed, est_ratio,
                                                         eff_max_bytes, eff_token_limit, measure)
        chosen_raw = sum(unit_raw_sizes[idx:best_end])
        delta_comp = max(512, best_bytes - base_bytes)
        est_ratio = max(1.05, min(8.5, 0.4 * est_ratio + 0.6 * (chosen_raw / delta_comp)))

        chosen_parts = m.deepcopy(units[idx:best_end])
        actual_base_bytes = best_report["request_bytes_upper_bound"]
        batches.append(
            {
                "ordinal": ordinal,
                "unit_count": len(chosen_parts),
                "parts": chosen_parts,
                "input_report": {
                    **best_report,
                    "base_without_rolling_reserve_bytes": actual_base_bytes,
                    "rolling_reserve_bytes": m.ROLLING_STATE_RESERVE_BYTES,
                },
            }
        )
        idx = best_end
    return batches


def _choose_batch(m, units, idx, unit_raw_sizes, avail_compressed, est_ratio, eff_max_bytes, eff_token_limit, measure):
    total_units = len(units)
    target_raw = max(int(avail_compressed * est_ratio * 0.92), unit_raw_sizes[idx])
    guess = idx + 1
    acc_raw = unit_raw_sizes[idx]
    while guess < total_units and acc_raw + unit_raw_sizes[guess] <= target_raw:
        acc_raw += unit_raw_sizes[guess]
        guess += 1

    g_bytes, g_report = measure(units[idx:guess])
    g_fits = (
        g_bytes <= eff_max_bytes
        and g_report["token_plus_reserved_upper_bound"] <= eff_token_limit
    )
    if g_fits and (guess == total_units or g_bytes >= eff_max_bytes - 2800):
        return guess, g_report, g_bytes
    else:
        if g_fits:
            best_end = guess
            best_report = g_report
            best_bytes = g_bytes
            low = guess + 1
            high = total_units
        else:
            if guess == idx + 1:
                raise m.planning.CapacityBlocked(
                    f"b_route_segmented_atomic_unit_exceeds_70k:unit={units[idx]['unit_kind']}:bytes={g_bytes}:limit={eff_max_bytes}",
                    None,
                    g_report,
                )
            single_bytes, single_report = measure([units[idx]])
            if (
                single_bytes > eff_max_bytes
                or single_report["token_plus_reserved_upper_bound"] > eff_token_limit
            ):
                raise m.planning.CapacityBlocked(
                    f"b_route_segmented_atomic_unit_exceeds_70k:unit={units[idx]['unit_kind']}:bytes={single_bytes}:limit={eff_max_bytes}",
                    None,
                    single_report,
                )
            best_end = idx + 1
            best_report = single_report
            best_bytes = single_bytes
            low = idx + 2
            high = guess - 1
    return _search_batch(units, idx, low, high, best_end, best_report, best_bytes, eff_max_bytes, eff_token_limit, measure)


def _search_batch(units, idx, low, high, best_end, best_report, best_bytes, eff_max_bytes, eff_token_limit, measure):
    while low <= high:
        mid = (low + high) // 2
        cand_bytes, cand_report = measure(units[idx:mid])
        if (
            cand_bytes <= eff_max_bytes
            and cand_report["token_plus_reserved_upper_bound"] <= eff_token_limit
        ):
            best_end = mid
            best_report = cand_report
            best_bytes = cand_bytes
            low = mid + 1
            if best_bytes >= eff_max_bytes - 2200:
                break
        else:
            high = mid - 1
    return best_end, best_report, best_bytes
