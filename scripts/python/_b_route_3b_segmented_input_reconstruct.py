"""Reconstruct canonical planning inputs from transport parts."""

from __future__ import annotations

def reconstruct_inputs(m, common_header: dict, batches: list[dict], host_frames: dict) -> dict:
    """Deterministically reconstruct the exact canonical inputs dict from segments."""
    if m.codec.canonical_digest(host_frames) != common_header["host_frames_binding"]["host_frames_digest"]:
        raise ValueError("b_route_segmented_host_frames_digest_mismatch")

    units = _reassemble_units(m, batches)
    constraints = _restore_constraints(m, units, host_frames)
    contexts = _restore_contexts(m, units, host_frames)
    ledger = _restore_ledger(m, units)
    proposals, accounting = _restore_proposals_and_accounting(m, units)
    evidence = _restore_evidence(m, units)
    dep_files = _restore_dependencies(m, units, common_header, host_frames)
    gp_candidate, extractions = _restore_candidate_and_extractions(m, units)
    comparison = _restore_comparison(m, units)

    # Identity & Global Proof
    core = common_header["global_proof_core"]
    identity_raw = {**m.deepcopy(core["identity"])}
    if "tools" in host_frames["key_orders"]["global_proof_identity"]:
        identity_raw["tools"] = m.deepcopy(host_frames["global_proof_identity_tools"])
    gp_identity = m._ordered_dict(identity_raw, host_frames["key_orders"]["global_proof_identity"])

    gp = m._ordered_dict(
        {
            "audit_ref": core["audit_ref"],
            "report": m.deepcopy(core["report"]),
            "identity": gp_identity,
            "comparison": comparison,
            "extractions": extractions,
            "steps": m.deepcopy(host_frames["global_proof_steps"]),
            "ledger": ledger,
            "manifest": m.deepcopy(core["manifest"]),
            "accounting": accounting,
            "proposals": proposals,
            "candidate": gp_candidate,
            "unresolved": m.deepcopy(core["unresolved"]),
        },
        host_frames["key_orders"]["global_proof"],
    )

    dependencies = m._ordered_dict(
        {
            "files": dep_files,
            "globs": m.deepcopy(common_header["dependencies_globs"]),
            "rules": m.deepcopy(host_frames["dependencies_rules"]),
        },
        host_frames["key_orders"]["dependencies"],
    )

    top_meta = host_frames["top_level_meta"]
    reconstructed = m._ordered_dict(
        {
            "schema_version": top_meta["schema_version"],
            "input_stage": top_meta["input_stage"],
            "rules_version": top_meta["rules_version"],
            "codec_version": top_meta["codec_version"],
            "contract_ref": common_header["contract_ref"],
            "contract": m.deepcopy(common_header["contract"]),
            "delivery": m.deepcopy(top_meta["delivery"]),
            "closure": m.deepcopy(common_header["closure"]),
            "constraints": constraints,
            "contexts": contexts,
            "global_proof": gp,
            "raw_proof_inventory": m.deepcopy(host_frames["raw_proof_inventory"]),
            "source_inventory": m.deepcopy(common_header["source_inventory"]),
            "evidence": evidence,
            "dependencies": dependencies,
        },
        host_frames["key_orders"]["inputs"],
    )
    return reconstructed


def _reassemble_units(m, batches):
    raw_units = [unit for batch in batches for unit in batch["parts"]]
    chunk_groups: dict[int, list[dict]] = {}
    for unit in raw_units:
        if unit.get("unit_kind") == "structured_unit_chunk":
            chunk_groups.setdefault(int(unit["chunk_group_id"]), []).append(unit)
    reassembled_groups: dict[int, dict] = {}
    for gid, group in chunk_groups.items():
        ordered_group = sorted(group, key=lambda u: int(u["part_index"]))
        expected_count = int(ordered_group[0]["part_count"])
        expected_sha = ordered_group[0]["unit_sha256"]
        if len(ordered_group) != expected_count or [int(u["part_index"]) for u in ordered_group] != list(range(expected_count)):
            raise ValueError("b_route_segmented_structured_chunk_incomplete")
        if any(u["unit_sha256"] != expected_sha for u in ordered_group):
            raise ValueError("b_route_segmented_structured_chunk_sha_mismatch")
        joined_bytes = "".join(u["json_chunk"] for u in ordered_group).encode("utf-8")
        if m.codec.raw_digest(joined_bytes) != expected_sha:
            raise ValueError("b_route_segmented_structured_chunk_digest_mismatch")
        reassembled_groups[gid] = m.codec.strict_json_loads(joined_bytes)

    units: list[dict] = []
    emitted_groups: set[int] = set()
    for unit in raw_units:
        if unit.get("unit_kind") == "structured_unit_chunk":
            gid = int(unit["chunk_group_id"])
            if gid not in emitted_groups:
                emitted_groups.add(gid)
                units.append(reassembled_groups[gid])
        else:
            units.append(unit)
    return units


def _restore_constraints(m, units, host_frames):
    # Constraints
    constraint_parts: dict[int, list[tuple[int, dict]]] = {}
    for unit in units:
        if unit["unit_kind"] == "constraint":
            constraint_parts.setdefault(unit["item_index"], []).append((unit["part_index"], unit["entry"]))
    constraints = []
    for raw_meta in host_frames["constraints_raw"]:
        idx = raw_meta["index"]
        parts = sorted(constraint_parts[idx], key=lambda item: item[0])
        first = parts[0][1]
        merged = {
            "path": first["path"],
            "format": first["format"],
            "raw_digest": first["raw_digest"],
            "raw_base64": raw_meta["raw_base64"],
            "text": "".join(part["text"] for _, part in parts),
        }
        constraints.append(m._ordered_dict(merged, raw_meta["keys"]))
    return constraints


def _restore_contexts(m, units, host_frames):
    # Contexts
    context_units: dict[int, list[dict]] = {}
    for unit in units:
        if unit["unit_kind"].startswith("context_"):
            context_units.setdefault(unit["item_index"], []).append(unit)
    contexts = []
    for raw_meta in host_frames["contexts_raw"]:
        idx = raw_meta["index"]
        group = sorted(context_units[idx], key=lambda u: u["part_index"])
        kind = group[0]["unit_kind"]
        merged = m.deepcopy(group[0]["entry"])
        if kind == "context_value_chunk":
            merged.pop("value_json_chunk", None)
            raw_val = "".join(u["entry"]["value_json_chunk"] for u in group)
            merged["value"] = m.codec.strict_json_loads(raw_val.encode("utf-8"))
        elif kind == "context_text":
            merged["text"] = "".join(u["entry"]["text"] for u in group)
        for extra_key in ("raw_base64", "text"):
            if extra_key in raw_meta:
                merged[extra_key] = raw_meta[extra_key]
        contexts.append(m._ordered_dict(merged, raw_meta["keys"]))
    return contexts


def _restore_ledger(m, units):
    # Ledger
    ledger_header_unit = next(u for u in units if u["unit_kind"] == "gp_ledger_header")
    ledger_blocks_map: dict[int, object] = {}
    ledger_chunks: dict[int, list[tuple[int, str]]] = {}
    for unit in units:
        if unit["unit_kind"] == "gp_ledger_block":
            ledger_blocks_map[unit["item_index"]] = m.deepcopy(unit["item"])
        elif unit["unit_kind"] == "gp_ledger_block_chunk":
            ledger_chunks.setdefault(unit["item_index"], []).append((unit["part_index"], unit["item_json_chunk"]))
    for idx, parts in ledger_chunks.items():
        ordered = "".join(chunk for _, chunk in sorted(parts, key=lambda p: p[0]))
        ledger_blocks_map[idx] = m.codec.strict_json_loads(ordered.encode("utf-8"))
    ledger = m._ordered_dict(
        {
            **m.deepcopy(ledger_header_unit["header"]),
            "blocks": [ledger_blocks_map[i] for i in sorted(ledger_blocks_map)],
        },
        ledger_header_unit["key_order"],
    )
    return ledger


def _restore_proposals_and_accounting(m, units):
    # Proposals
    prop_header_unit = next(u for u in units if u["unit_kind"] == "gp_proposals_header")
    prop_items = [
        m.deepcopy(u["item"])
        for u in sorted((u for u in units if u["unit_kind"] == "gp_proposal_item"), key=lambda u: u["item_index"])
    ]
    proposals = m._ordered_dict(
        {**m.deepcopy(prop_header_unit["header"]), "proposals": prop_items},
        prop_header_unit["key_order"],
    )

    # Accounting
    acc_header_unit = next(u for u in units if u["unit_kind"] == "gp_accounting_header")
    acc_data = m.deepcopy(acc_header_unit["header"])
    for field in acc_header_unit["list_fields"]:
        acc_data[field] = []
    for unit in sorted(
        (u for u in units if u["unit_kind"] == "gp_accounting_item"),
        key=lambda u: (u["field"], u["item_index"]),
    ):
        acc_data[unit["field"]].append(m.deepcopy(unit["item"]))
    accounting = m._ordered_dict(acc_data, acc_header_unit["key_order"])
    return proposals, accounting


def _restore_evidence(m, units):
    # Evidence
    evidence_groups: dict[int, list[dict]] = {}
    for unit in units:
        if unit["unit_kind"] == "evidence":
            evidence_groups.setdefault(unit["item_index"], []).append(unit)
    evidence = []
    for idx in sorted(evidence_groups):
        group = sorted(evidence_groups[idx], key=lambda u: u["part_index"])
        first = group[0]["entry"]
        merged = {
            "path": first["path"],
            "sha256": first["sha256"],
            "text": "".join(u["entry"]["text"] for u in group),
        }
        evidence.append(m._ordered_dict(merged, group[0]["key_order"]))
    return evidence


def _restore_dependencies(m, units, common_header, host_frames):
    # Dependencies files
    merged_dep_files = dict(common_header["dependencies_files"])
    for unit in sorted(
        (u for u in units if u["unit_kind"] == "dependency_files_slice"), key=lambda u: u["slice_start"]
    ):
        merged_dep_files.update(m.deepcopy(unit["entries"]))
    dep_files = m._ordered_dict(merged_dep_files, host_frames["key_orders"]["dependencies_files_order"])
    return dep_files


def _restore_candidate_and_extractions(m, units):
    # Candidate
    cand_header_unit = next(u for u in units if u["unit_kind"] == "gp_candidate_header")
    cand_data = m.deepcopy(cand_header_unit["header"])
    for field in cand_header_unit["list_fields"]:
        cand_data[field] = []
    for unit in sorted(
        (u for u in units if u["unit_kind"] == "gp_candidate_item"),
        key=lambda u: (u["field"], u["item_index"]),
    ):
        cand_data[unit["field"]].append(m.deepcopy(unit["item"]))
    gp_candidate = m._ordered_dict(cand_data, cand_header_unit["key_order"])

    # Extractions
    ext_headers = sorted(
        (u for u in units if u["unit_kind"] == "gp_extraction_header"),
        key=lambda u: u["extraction_index"],
    )
    extractions = []
    for ext_h in ext_headers:
        ext_idx = ext_h["extraction_index"]
        ext_data = m.deepcopy(ext_h["header"])
        for field in ext_h["list_fields"]:
            ext_data[field] = []
        for unit in sorted(
            (
                u
                for u in units
                if u["unit_kind"] == "gp_extraction_item" and u["extraction_index"] == ext_idx
            ),
            key=lambda u: (u["field"], u["item_index"]),
        ):
            ext_data[unit["field"]].append(m.deepcopy(unit["item"]))
        extractions.append(m._ordered_dict(ext_data, ext_h["key_order"]))
    return gp_candidate, extractions


def _restore_comparison(m, units):
    # Comparison
    comp_header_unit = next(u for u in units if u["unit_kind"] == "gp_comparison_header")
    comp_data = m.deepcopy(comp_header_unit["header"])
    for field in comp_header_unit["list_fields"]:
        comp_data[field] = []
    for unit in sorted(
        (u for u in units if u["unit_kind"] == "gp_comparison_item"),
        key=lambda u: (u["field"], u["item_index"]),
    ):
        comp_data[unit["field"]].append(m.deepcopy(unit["item"]))
    comparison = m._ordered_dict(comp_data, comp_header_unit["key_order"])
    return comparison
