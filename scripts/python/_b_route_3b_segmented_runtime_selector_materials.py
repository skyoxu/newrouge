"""Build full and bounded segmented selector materials."""

from __future__ import annotations

from pathlib import Path


def _bound_selector_files(m, base, proposals, aliases, workspace):
    disk_comp = m.sources.checked_path(workspace, "comparison-context.json").read_bytes()
    disk_seed = m.sources.checked_path(workspace, "accepted-seed.json").read_bytes()
    if m.canonical_sha(m.codec.strict_json_loads(disk_seed)) != m.canonical_sha(base):
        raise ValueError("b_route_segmented_selector_seed_artifact_changed")
    disk_props: dict[str, bytes] = {}
    for alias, label in aliases.items():
        disk_path = m.sources.checked_path(workspace, alias + ".json")
        raw_bytes = disk_path.read_bytes()
        if m.canonical_sha(m.codec.strict_json_loads(raw_bytes)) != m.canonical_sha(proposals[label]):
            raise ValueError("b_route_segmented_selector_candidate_artifact_changed:" + alias)
        disk_props[alias] = raw_bytes
    return disk_comp, disk_seed, disk_props


def _selector_file_projections(m, state, frozen, scope, base, proposals, aliases, disk_comp, disk_seed, disk_props, work):
    disk_comp_sha = m.canonical_sha(m.codec.strict_json_loads(disk_comp))
    encoded_comparison, _, files = m._segmented_selector_files(
        state, frozen, scope, base, proposals, aliases, level=0, work=work
    )
    if disk_comp_sha != m.canonical_sha(encoded_comparison):
        raise ValueError("b_route_segmented_selector_comparison_artifact_changed")
    files["comparison-context.json"]["raw_digest"] = m.codec.raw_digest(disk_comp)
    files["accepted-seed.json"]["raw_digest"] = m.codec.raw_digest(disk_seed)
    for alias, raw_bytes in disk_props.items():
        files[alias + ".json"]["raw_digest"] = m.codec.raw_digest(raw_bytes)
    return files


def _fit_selector_index(m, runtime, state, frozen, scope, public, proposals, aliases, files, disk_props, full_sha, schema, work):
    chosen_index = None
    last_bytes = 0
    for slim_flag, ultra_denom in ((False, False), (True, False), (True, True)):
        cand_index = {
            "wire_delivery": runtime.wire_delivery(state) or m.wire.CURRENT_SCHEMA,
            "phase": "selection",
            "tournament_mode": True,
            "segmented_selector_policy": m.SEGMENTED_SELECTOR_POLICY,
            "input_compact_policy": m.compact.ATOM_SCHEMA,
            "runtime_identity": state["runtime_identity"],
            "run_id": state["run_id"],
            "scope": m.deepcopy(scope),
            "identity": m.deepcopy(public),
            "full_materials_sha256": full_sha,
            "comparison_denominator": m._slim_comparison_denominator(frozen, ultra_slim=ultra_denom),
            "accepted_seed": m.deepcopy(files["accepted-seed.json"]),
            "candidate_summaries": {
                alias: m._candidate_tournament_digest(
                    proposals[label],
                    raw_digest=m.codec.raw_digest(disk_props[alias]),
                    slim=slim_flag,
                )
                for alias, label in aliases.items()
            },
        }
        cand_index["materials_identity"] = m.canonical_sha(cand_index)
        idx_prompt = m.segmented_selector_prompt(cand_index, work=work)
        idx_ws_text = m.seg_input._runner_wrapper_text(idx_prompt, schema, compact_schema_file=False)
        idx_ws_bytes = max(
            len(idx_ws_text.encode("utf-8")),
            int(runtime.measure_actual(frozen, idx_ws_text, schema)["request_bytes"]),
        )
        last_bytes = idx_ws_bytes
        if m._fits_turn_budget(idx_ws_bytes, frozen):
            chosen_index = cand_index
            break
    if chosen_index is None:
        m._assert_under_70k(last_bytes, frozen, "segmented_selector_tournament_index")
    return chosen_index


def _selector_authority_denominator(m, frozen: dict) -> dict:
    """Authoritative source/requirement denominator without 359 KB 3A process logs."""
    inputs = frozen["inputs"]
    gp = inputs["global_proof"]
    ledger_blocks = gp.get("ledger", {}).get("blocks", [])
    proposals_rows = gp.get("proposals", {}).get("proposals", [])
    return {
        "input_identity": frozen["input_identity"],
        "contract_ref": inputs["contract_ref"],
        "scope": m.deepcopy(inputs["contract"].get("scope")),
        "closure": m.deepcopy(inputs["closure"]),
        "source_inventory": m.deepcopy(inputs["source_inventory"]),
        "global_proof_denominator": {
            "audit_ref": gp["audit_ref"],
            "manifest": m.deepcopy(gp["manifest"]),
            "report": m.deepcopy(gp["report"]),
            "unresolved": m.deepcopy(gp["unresolved"]),
            "source_block_ids": [
                row["block_id"]
                for row in ledger_blocks
                if isinstance(row, dict) and "block_id" in row
            ],
            "proposal_ids": [
                row["proposal_id"]
                for row in proposals_rows
                if isinstance(row, dict) and "proposal_id" in row
            ],
        },
        "constraint_digests": [
            {k: row[k] for k in ("path", "format", "raw_digest") if k in row}
            for row in inputs["constraints"]
        ],
        "context_digests": [
            {k: row[k] for k in ("kind", "path", "raw_digest") if k in row}
            for row in inputs["contexts"]
        ],
        "evidence_digests": [
            {k: row[k] for k in ("path", "sha256") if k in row}
            for row in inputs["evidence"]
        ],
        "dependency_file_count": len(inputs["dependencies"]["files"]),
    }


def _candidate_selector_projection(m, proposal: dict, *, level: int = 0) -> dict:
    del level
    return m._compact_candidate_projection(proposal)


def _candidate_tournament_digest(m, proposal: dict, *, raw_digest: str, slim: bool = False) -> dict:
    base_proj = m._compact_candidate_projection(proposal)
    content = base_proj["content"]
    defs = content.get("definitions", {})
    counts = {
        "requirements": len(content.get("requirements", [])),
        "flows": len(defs.get("flows", [])),
        "commands": len(defs.get("commands", [])),
        "states": len(defs.get("states", [])),
        "coverage_table": len(content.get("coverage_table", [])),
        "implementation_objects": len(content.get("implementation_objects", [])),
        "unresolved": len(content.get("unresolved", [])),
    }
    summary = {
        "schema_version": base_proj["schema_version"],
        "input_stage": base_proj["input_stage"],
        "input_identity": base_proj["input_identity"],
        "proposal_sha256": base_proj["proposal_sha256"],
        "raw_digest": raw_digest,
        "provenance_summary": base_proj["provenance_summary"],
        "counts": counts,
    }
    if not slim:
        summary["structural_ids"] = {
            "requirement_ids": [
                r.get("requirement_id") for r in content.get("requirements", [])[:64] if isinstance(r, dict)
            ],
            "flow_ids": [f.get("id") for f in defs.get("flows", [])[:64] if isinstance(f, dict)],
            "command_ids": [c.get("id") for c in defs.get("commands", [])[:64] if isinstance(c, dict)],
            "state_ids": [s.get("id") for s in defs.get("states", [])[:64] if isinstance(s, dict)],
            "implementation_object_ids": [
                o.get("id") for o in content.get("implementation_objects", [])[:64] if isinstance(o, dict)
            ],
        }
    return summary


def complete_segmented_context(m, frozen: dict, scope: dict, base: dict, proposal: dict | None = None) -> dict:
    """Build compact lossless authoritative comparison context without 359 KB 3A logs."""
    seed_proj = {
        "schema_version": base["schema_version"],
        "input_identity": base["input_identity"],
        "seed_sha256": m.canonical_sha(base),
        "formal_adoption": False,
    }
    prop_summary = (
        {
            "proposal_sha256": m.canonical_sha(proposal),
            "final_draft_identity": proposal["provenance"]["final_draft_identity"],
        }
        if proposal is not None
        else None
    )
    return {
        "segmented_selector_policy": m.SEGMENTED_SELECTOR_POLICY,
        "frozen_authority": m._selector_authority_denominator(frozen),
        "scope": m.deepcopy(scope),
        "accepted_seed": seed_proj,
        "proposal_summary": prop_summary,
    }


def _segmented_selector_files(m,
    state: dict,
    frozen: dict,
    scope: dict,
    base: dict,
    proposals: dict,
    aliases: dict,
    *,
    level: int = 0,
    work=None,
) -> tuple[dict, dict[str, bytes], dict[str, dict]]:
    import _b_route_planning_runtime as runtime
    from _mvg_evidence_transport import MODEL_ENCODING

    runtime.check_selector_aliases(state, aliases)
    work = m.compact._work(work)
    comparison = {
        alias: m.complete_segmented_context(frozen, scope, base, proposals[label])
        for alias, label in aliases.items()
    }
    encoded_comparison = m.wire.factor_lossless_context(comparison, work=work)
    raw_comparison = (m.json.dumps(encoded_comparison, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    restored = m.wire.restore_lossless_context(m.codec.strict_json_loads(raw_comparison), work=work)
    if m.wire.text(restored, work=work) != m.wire.text(comparison, work=work):
        raise ValueError("b_route_segmented_selector_comparison_reconstruction_changed")

    raw_files: dict[str, bytes] = {"comparison-context.json": raw_comparison}
    files: dict[str, dict] = {
        "comparison-context.json": {
            "raw_digest": m.codec.raw_digest(raw_comparison),
            "decoded_from": MODEL_ENCODING,
            "value": restored,
        }
    }
    raw_seed = (m.json.dumps(base, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    raw_files["accepted-seed.json"] = raw_seed
    files["accepted-seed.json"] = {
        "raw_digest": m.codec.raw_digest(raw_seed),
        "value": {
            "schema_version": base["schema_version"],
            "input_identity": base["input_identity"],
            "seed_sha256": m.canonical_sha(base),
            "formal_adoption": False,
        },
    }
    for alias, label in aliases.items():
        raw_prop = (m.json.dumps(proposals[label], ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        raw_files[alias + ".json"] = raw_prop
        files[alias + ".json"] = {
            "raw_digest": m.codec.raw_digest(raw_prop),
            "value": m._candidate_selector_projection(proposals[label], level=level),
        }
    return encoded_comparison, raw_files, files


def _slim_comparison_denominator(m, frozen: dict, *, ultra_slim: bool = False) -> dict:
    denom = m._selector_authority_denominator(frozen)
    if not ultra_slim:
        return denom
    gp = denom["global_proof_denominator"]
    return {
        "input_identity": denom["input_identity"],
        "contract_ref": denom["contract_ref"],
        "scope": denom["scope"],
        "source_inventory_count": len(denom["source_inventory"]),
        "global_proof_denominator": {
            "audit_ref": gp["audit_ref"],
            "source_block_count": len(gp["source_block_ids"]),
            "proposal_count": len(gp["proposal_ids"]),
        },
        "dependency_file_count": denom["dependency_file_count"],
    }


def _segmented_selector_full_and_effective(m,
    state: dict,
    frozen: dict,
    scope: dict,
    public: dict,
    base: dict,
    proposals: dict,
    aliases: dict,
    workspace: Path,
    *,
    work=None,
    persist_sidecar: bool = True,
) -> tuple[dict, dict]:
    import _b_route_planning_runtime as runtime

    disk_comp, disk_seed, disk_props = _bound_selector_files(m, base, proposals, aliases, workspace)
    schema = runtime.selection_schema(state)
    files = _selector_file_projections(m, state, frozen, scope, base, proposals, aliases,
                                       disk_comp, disk_seed, disk_props, work)
    full_materials = {
        "wire_delivery": runtime.wire_delivery(state) or m.wire.CURRENT_SCHEMA,
        "phase": "selection",
        "segmented_selector_policy": m.SEGMENTED_SELECTOR_POLICY,
        "input_compact_policy": m.compact.ATOM_SCHEMA,
        "runtime_identity": state["runtime_identity"],
        "run_id": state["run_id"],
        "scope": m.deepcopy(scope),
        "identity": m.deepcopy(public),
        "files": files,
    }
    full_materials["materials_identity"] = m.canonical_sha(full_materials)
    full_prompt = m.segmented_selector_prompt(full_materials, work=work)
    full_ws_text = m.seg_input._runner_wrapper_text(full_prompt, schema, compact_schema_file=False)
    full_ws_bytes = max(
        len(full_ws_text.encode("utf-8")),
        int(runtime.measure_actual(frozen, full_ws_text, schema)["request_bytes"]),
    )
    if m._fits_turn_budget(full_ws_bytes, frozen):
        return full_materials, full_materials

    sidecar_path = workspace / m.SELECTOR_FULL_SIDECAR_NAME
    full_sha = m.canonical_sha(full_materials)
    if persist_sidecar:
        m.atomic_json(sidecar_path, full_materials)
    else:
        if not sidecar_path.is_file():
            raise ValueError("b_route_segmented_selector_sidecar_missing")
        if m.canonical_sha(m.load_json(sidecar_path)) != full_sha:
            raise ValueError("b_route_segmented_selector_sidecar_changed")

    chosen_index = _fit_selector_index(m, runtime, state, frozen, scope, public, proposals, aliases,
                                       files, disk_props, full_sha, schema, work)
    return chosen_index, full_materials


def segmented_selector_materials(m,
    state: dict,
    frozen: dict,
    scope: dict,
    public: dict,
    base: dict,
    proposals: dict,
    aliases: dict,
    workspace: Path,
    *,
    work=None,
    persist_sidecar: bool = True,
) -> dict:
    import _b_route_planning_runtime as runtime

    disk_comp = m.sources.checked_path(workspace, "comparison-context.json").read_bytes()
    disk_seed = m.sources.checked_path(workspace, "accepted-seed.json").read_bytes()
    disk_props = {
        alias: m.sources.checked_path(workspace, alias + ".json").read_bytes() for alias in aliases
    }
    mat_cache_key = None
    if work is None and not persist_sidecar:
        sidecar_path = workspace / m.SELECTOR_FULL_SIDECAR_NAME
        mat_cache_key = (
            state.get("runtime_identity"),
            state.get("run_id"),
            runtime.wire_delivery(state),
            frozen.get("input_identity"),
            m.canonical_sha(scope),
            m.canonical_sha(public),
            m.codec.raw_digest(disk_comp),
            m.codec.raw_digest(disk_seed),
            tuple((k, m.codec.raw_digest(v)) for k, v in sorted(disk_props.items())),
            m.file_sha(sidecar_path) if sidecar_path.is_file() else None,
        )
        cached_mat = m._cache_get(m._SELECTOR_MATERIALS_CACHE, mat_cache_key)
        if cached_mat is not None:
            return m.deepcopy(cached_mat)

    effective, _ = m._segmented_selector_full_and_effective(
        state,
        frozen,
        scope,
        public,
        base,
        proposals,
        aliases,
        workspace,
        work=work,
        persist_sidecar=persist_sidecar,
    )
    if mat_cache_key is not None:
        m._bounded_put(m._SELECTOR_MATERIALS_CACHE, mat_cache_key, m.deepcopy(effective), 16)
    return effective
