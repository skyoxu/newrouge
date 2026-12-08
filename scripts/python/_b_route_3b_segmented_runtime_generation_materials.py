"""Build and measure bounded segmented generation requests."""

from __future__ import annotations

from pathlib import Path


def _finalize_materials_and_measure(m,
    state: dict,
    frozen: dict,
    materials: dict,
    provider_schema: dict,
    *,
    compact_schema_file: bool = False,
    work=None,
) -> tuple[dict, str, int]:
    """Seal materials_identity, render wire prompt, and measure full workspace_payload bytes."""
    import _b_route_planning_runtime as runtime

    payload = m.deepcopy(materials)
    payload["segmented_runtime_policy"] = m.SEGMENTED_RUNTIME_POLICY
    payload["wire_delivery"] = runtime.wire_delivery(state) or m.wire.CURRENT_SCHEMA
    payload["input_compact_policy"] = state.get("b_route_input_compact_policy") or m.compact.CURRENT_SCHEMA
    account_policy = runtime.issue_account_policy(state)
    if account_policy is not None:
        payload["issue_account_policy"] = account_policy
    business_policy = runtime.machine_business_policy(state)
    if business_policy is not None:
        payload["machine_business_policy"] = business_policy
    if payload["phase"] == "generation":
        payload["output_schema_policy"] = runtime.PROVIDER_SCHEMA_POLICY
    directive = runtime.reopen_directive(state, frozen, payload.get("generation", 1))
    if directive is not None:
        payload["reopen_context"] = directive
    payload["actual_output_schema"] = provider_schema
    payload.pop("materials_identity", None)
    payload["materials_identity"] = m.canonical_sha(payload)
    work = m.compact._work(work)
    prompt_text = runtime.materials_prompt(payload, work=work)
    ws_text = m.seg_input._runner_wrapper_text(
        prompt_text, provider_schema, compact_schema_file=compact_schema_file
    )
    ws_utf8_len = len(ws_text.encode("utf-8"))
    exact_req_bytes = len(
        m.json.dumps(
            {"prompt": ws_text, "output_schema": provider_schema},
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    )
    ws_bytes = max(ws_utf8_len, exact_req_bytes)
    mat_key = (
        m.codec.raw_digest(prompt_text.encode("utf-8")),
        m.canonical_sha(provider_schema),
        state.get("runtime_identity"),
        state.get("run_id"),
        runtime.wire_delivery(state),
        frozen.get("input_identity"),
        m.canonical_sha(frozen.get("reopen") or {}),
        m.canonical_sha(state.get("reopen") or {}),
    )
    m._bounded_put(m._VERIFIED_MATERIALS_CACHE, mat_key, m.deepcopy(payload), 256)
    return payload, prompt_text, ws_bytes


def _cached_generation_schemas(m) -> dict:
    with m._CACHE_LOCK:
        if m._GEN_SCHEMAS_CACHE is None:
            import _b_route_planning_runtime as runtime

            m._GEN_SCHEMAS_CACHE = runtime.generation_schemas()
        return m._GEN_SCHEMAS_CACHE


def _cached_generation_target(m) -> dict:
    with m._CACHE_LOCK:
        if m._GEN_TARGET_CACHE is None:
            import _b_route_planning_runtime as runtime

            m._GEN_TARGET_CACHE = runtime.generation_target()
        return m._GEN_TARGET_CACHE


def _fits_turn_budget(m, ws_bytes: int, frozen: dict) -> bool:
    reserved = int(frozen["inputs"]["contract"]["limits"]["reserved_tokens"])
    return ws_bytes <= m.MAX_WORKSPACE_PAYLOAD_BYTES and ws_bytes + reserved <= m.CONTEXT_TOKEN_LIMIT


def _assert_under_70k(m, ws_bytes: int, frozen: dict, label: str) -> None:
    reserved = int(frozen["inputs"]["contract"]["limits"]["reserved_tokens"])
    if ws_bytes > m.MAX_WORKSPACE_PAYLOAD_BYTES:
        raise ValueError(f"b_route_segmented_payload_exceeds_70k:{label}:{ws_bytes}")
    if ws_bytes + reserved > m.CONTEXT_TOKEN_LIMIT:
        raise ValueError(f"b_route_segmented_token_bound_exceeds_96k:{label}:{ws_bytes + reserved}")


def _generation_contract_for_request(m, root_req: dict) -> tuple[dict, dict]:
    if (
        root_req.get("stage") == "batch"
        or root_req.get("synthesis_role") in ("rolling_compaction", "tree_reduce")
        or bool(root_req.get("compact_contract_pin"))
    ):
        return (
            {
                "schema_version": m.seg_input.INTERMEDIATE_CONTRACT_PIN_SCHEMA,
                "content_contract_sha256": m.canonical_sha(m._cached_generation_schemas()),
            },
            {
                "schema_version": m.seg_input.INTERMEDIATE_TARGET_PIN_SCHEMA,
                "final_content_target_sha256": m.canonical_sha(m._cached_generation_target()),
            },
        )
    return m._cached_generation_schemas(), m._cached_generation_target()


def _build_generation_materials(m,
    state: dict,
    frozen: dict,
    *,
    base_seed: dict,
    slot: str,
    generation_no: int,
    execution_no: int,
    lineage_id: str,
    context: int,
    root_req: dict,
    prior_projection: dict | None = None,
    issue: dict | None = None,
    repair_scope: dict | None = None,
    work=None,
) -> tuple[dict, dict, str, int]:
    import _b_route_planning_runtime as runtime

    provider_schema = m.segmented_provider_generation_schema(
        frozen,
        stage=root_req["stage"],
        ordinal=root_req["ordinal"],
        parent_draft_identities=root_req["parent_draft_identities"],
    )
    seed_projection = {
        "schema_version": base_seed["schema_version"],
        "input_identity": base_seed["input_identity"],
        "seed_sha256": m.canonical_sha(base_seed),
        "formal_adoption": False,
    }
    content_contract, final_target = m._generation_contract_for_request(root_req)
    materials = {
        "schema_version": runtime.PROFILE,
        "phase": "generation",
        "root_request": root_req,
        "root_input_identity": frozen["input_identity"],
        "accepted_seed": seed_projection,
        "proposal": None,
        "prior_candidate": prior_projection,
        "repair_issue": m.deepcopy(issue) if issue is not None else None,
        "lineage_context": context,
        "content_contract": content_contract,
        "final_content_target": final_target,
        "runtime_identity": state["runtime_identity"],
        "run_id": state["run_id"],
        "slot": slot,
        "generation": generation_no,
        "execution": execution_no,
        "lineage_identity": lineage_id,
    }
    if issue is not None:
        materials["repair_scope_policy"] = runtime.REPAIR_SCOPE_POLICY
        materials["repair_scope"] = repair_scope
    sealed, prompt_text, ws_bytes = m._finalize_materials_and_measure(
        state, frozen, materials, provider_schema, compact_schema_file=False, work=work
    )
    return sealed, provider_schema, prompt_text, ws_bytes


def _authoritative_core_summary(m, frozen: dict) -> dict:
    """Compact lossless authoritative core (without 359 KB 3A intermediate logs)."""
    inputs = frozen["inputs"]
    gp = inputs["global_proof"]
    return {
        "input_identity": frozen["input_identity"],
        "contract_ref": inputs["contract_ref"],
        "contract": m.deepcopy(inputs["contract"]),
        "closure": m.deepcopy(inputs["closure"]),
        "constraints": [
            {"path": row["path"], "format": row["format"], "raw_digest": row["raw_digest"], "text": row["text"]}
            for row in inputs["constraints"]
        ],
        "contexts": [
            {
                **{
                    k: m.deepcopy(row[k])
                    for k in ("kind", "path", "required", "format", "absence", "raw_digest")
                    if k in row
                },
                **({"value": m.deepcopy(row["value"])} if "value" in row else ({"text": row["text"]} if "text" in row else {})),
            }
            for row in inputs["contexts"]
        ],
        "evidence": m.deepcopy(inputs["evidence"]),
        "global_proof_authority": {
            "audit_ref": gp["audit_ref"],
            "manifest": m.deepcopy(gp["manifest"]),
            "report": m.deepcopy(gp["report"]),
            "unresolved": m.deepcopy(gp["unresolved"]),
            "ledger": m.deepcopy(gp["ledger"]),
            "proposals": m.deepcopy(gp["proposals"]),
            "accounting": m.deepcopy(gp["accounting"]),
        },
        "dependencies_files": m.deepcopy(inputs["dependencies"]["files"]),
    }


def _slim_authoritative_projections(m, frozen: dict) -> dict:
    """Compact authoritative source-identity pins and verbatim requirements for Stage 3 synthesis."""
    inputs = frozen["inputs"]
    gp = inputs["global_proof"]
    deps = inputs["dependencies"]["files"]
    manifest_path = next(
        (
            k
            for k in sorted(deps)
            if any(tok in Path(k).name.lower() for tok in ("source-manifest", "source_manifest"))
        ),
        None,
    )
    ledger_path = next(
        (
            k
            for k in sorted(deps)
            if any(
                tok in Path(k).name.lower()
                for tok in ("source-blocks", "source-ledger", "source_blocks", "source_ledger")
            )
        ),
        None,
    )
    return {
        "source_identity_pins": {
            "manifest_path": manifest_path,
            "manifest_raw_digest": deps.get(manifest_path) if manifest_path else None,
            "ledger_path": ledger_path,
            "ledger_raw_digest": deps.get(ledger_path) if ledger_path else None,
            "source_revision": gp["manifest"]["source_revision"],
            "source_manifest_digest": gp["manifest"]["manifest_sha256"],
        },
        "verbatim_requirements": [
            {
                "requirement_id": row["proposal_id"],
                "source_block_ids": m.deepcopy(row["source_block_ids"]),
                "acceptance_intent": row["acceptance_intent"],
                "non_task_sinks": m.deepcopy(row["non_task_sinks"]),
                "prior_requirement_ids": m.deepcopy(row["prior_requirement_ids"]),
            }
            for row in gp["proposals"]["proposals"]
        ],
    }


def _compact_candidate_projection(m, proposal: dict) -> dict:
    """Project candidate without intermediate draft_chain blobs while binding digests."""
    prov = proposal["provenance"]
    return {
        "schema_version": proposal["schema_version"],
        "input_stage": proposal["input_stage"],
        "input_identity": proposal["input_identity"],
        "proposal_sha256": m.canonical_sha(proposal),
        "provenance_summary": {
            "kind": prov["kind"],
            "declaration": prov["declaration"],
            "upstream_model_history": prov["upstream_model_history"],
            "draft_count": len(prov["draft_chain"]),
            "draft_identities": [m.codec.canonical_digest(d) for d in prov["draft_chain"]],
            "final_draft_identity": prov["final_draft_identity"],
        },
        "content": m.deepcopy(proposal["content"]),
    }
