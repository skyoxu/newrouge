"""Freeze ordered source, evidence and proof parts."""

from __future__ import annotations

def decompose_inputs(m, inputs: dict) -> tuple[dict, list[dict], dict]:
    """Decompose canonical 3B inputs into (common_header, structured_units, host_frames).

    Eliminates duplicate cross_batch_obligations, retains dependencies.files for
    exact OwnedRef.raw_digest emission, keeps host-verified raw protocol frames
    out of model prompts while binding their exact digests, and splits structured
    domain collections deterministically without truncation or summarization.
    """
    input_identity = m.codec.canonical_digest(inputs)
    gp = inputs["global_proof"]

    identity_meta = {k: m.deepcopy(v) for k, v in gp["identity"].items() if k != "tools"}
    host_frames: dict = {
        "top_level_meta": {
            "schema_version": inputs["schema_version"],
            "input_stage": inputs["input_stage"],
            "rules_version": inputs["rules_version"],
            "codec_version": inputs["codec_version"],
            "delivery": m.deepcopy(inputs["delivery"]),
        },
        "global_proof_steps": m.deepcopy(gp["steps"]),
        "global_proof_identity_tools": m.deepcopy(gp["identity"].get("tools")),
        "raw_proof_inventory": m.deepcopy(inputs["raw_proof_inventory"]),
        "dependencies_rules": m.deepcopy(inputs["dependencies"]["rules"]),
        "constraints_raw": [],
        "contexts_raw": [],
        "overflow_dependencies_files": {},
    }

    dep_files, inline_dep_files, overflow_dep_items = _split_dependencies(m, inputs, host_frames)
    units: list[dict] = []
    _constraints(m, inputs, host_frames, units)
    _contexts(m, inputs, host_frames, units)
    _ledger_and_proposals(m, gp, units)
    _accounting(m, gp, units)
    _evidence_and_overflow(m, inputs, overflow_dep_items, units)
    _candidate_and_extractions(m, gp, units)
    _comparison(m, gp, units)
    units = _bound_units(m, units)

    host_frames["key_orders"] = {
        "inputs": list(inputs.keys()),
        "global_proof": list(gp.keys()),
        "global_proof_identity": list(gp["identity"].keys()),
        "dependencies": list(inputs["dependencies"].keys()),
        "dependencies_files_order": list(dep_files.keys()),
    }

    common_header = {
        "schema_version": m.SEGMENTED_TRANSPORT_SCHEMA,
        "input_identity": input_identity,
        "contract_ref": inputs["contract_ref"],
        "contract": m.deepcopy(inputs["contract"]),
        "closure": m.deepcopy(inputs["closure"]),
        "source_inventory": m.deepcopy(inputs["source_inventory"]),
        "global_proof_core": {
            "audit_ref": gp["audit_ref"],
            "report": m.deepcopy(gp["report"]),
            "manifest": m.deepcopy(gp["manifest"]),
            "unresolved": m.deepcopy(gp["unresolved"]),
            "identity": identity_meta,
        },
        "dependencies_files": inline_dep_files,
        "dependencies_globs": m.deepcopy(inputs["dependencies"]["globs"]),
        "host_frames_binding": {
            "host_frames_digest": m.codec.canonical_digest(host_frames),
            "steps_digest": m.codec.canonical_digest(gp["steps"]),
            "identity_tools_digest": m.codec.canonical_digest(gp["identity"].get("tools")),
            "raw_proof_inventory_digest": m.codec.canonical_digest(inputs["raw_proof_inventory"]),
            "rules_digest": m.codec.canonical_digest(inputs["dependencies"]["rules"]),
        },
    }
    return common_header, units, host_frames


def _split_dependencies(m, inputs, host_frames):
    dep_files = inputs["dependencies"]["files"]
    if m._compact_json_bytes(dep_files) <= m.MAX_INLINE_DEPENDENCY_FILES_BYTES:
        inline_dep_files = m.deepcopy(dep_files)
        overflow_dep_items: list[tuple[str, str | None]] = []
    else:
        inline_selected: set[str] = set()
        probe_inline: dict = {}
        for k in m._ordered_authority_dependency_paths(inputs):
            if k not in dep_files:
                continue
            cand_inline = {**probe_inline, k: m.deepcopy(dep_files[k])}
            if m._compact_json_bytes(cand_inline) <= m.MAX_INLINE_DEPENDENCY_FILES_BYTES:
                probe_inline = cand_inline
                inline_selected.add(k)
            else:
                continue
        inline_dep_files = {k: m.deepcopy(dep_files[k]) for k in dep_files if k in inline_selected}
        overflow_dep_items = [(k, m.deepcopy(v)) for k, v in dep_files.items() if k not in inline_selected]
        host_frames["overflow_dependencies_files"] = dict(overflow_dep_items)
    return dep_files, inline_dep_files, overflow_dep_items


def _constraints(m, inputs, host_frames, units):
    # 1. Constraints (preserve full text; archive redundant raw_base64 in host_frames)
    for idx, row in enumerate(inputs["constraints"]):
        host_frames["constraints_raw"].append(
            {"index": idx, "keys": list(row.keys()), "raw_base64": row["raw_base64"]}
        )
        chunks = m._split_utf8_text(row["text"])
        for part_idx, chunk in enumerate(chunks):
            units.append(
                {
                    "unit_kind": "constraint",
                    "item_index": idx,
                    "part_index": part_idx,
                    "part_count": len(chunks),
                    "entry": {
                        "path": row["path"],
                        "format": row["format"],
                        "raw_digest": row["raw_digest"],
                        "text": chunk,
                    },
                }
            )


def _contexts(m, inputs, host_frames, units):
    # 2. Contexts (preserve structured value or text; archive redundant raw_base64/text in host_frames)
    for idx, row in enumerate(inputs["contexts"]):
        raw_record = {"index": idx, "keys": list(row.keys())}
        for extra_key in ("raw_base64", "text"):
            if extra_key in row and ("value" in row or extra_key == "raw_base64"):
                raw_record[extra_key] = row[extra_key]
        host_frames["contexts_raw"].append(raw_record)
        base_entry = {
            k: m.deepcopy(row[k])
            for k in ("kind", "path", "required", "format", "absence", "raw_digest")
            if k in row
        }
        if "value" in row:
            val_text = m.json.dumps(row["value"], ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            if len(val_text.encode("utf-8")) <= m.MAX_UNIT_TEXT_CHUNK_BYTES:
                units.append(
                    {
                        "unit_kind": "context_value",
                        "item_index": idx,
                        "part_index": 0,
                        "part_count": 1,
                        "entry": {**base_entry, "value": m.deepcopy(row["value"])},
                    }
                )
            else:
                chunks = m._split_utf8_text(val_text)
                for part_idx, chunk in enumerate(chunks):
                    units.append(
                        {
                            "unit_kind": "context_value_chunk",
                            "item_index": idx,
                            "part_index": part_idx,
                            "part_count": len(chunks),
                            "entry": {**base_entry, "value_json_chunk": chunk},
                        }
                    )
        elif "text" in row:
            chunks = m._split_utf8_text(row["text"])
            for part_idx, chunk in enumerate(chunks):
                units.append(
                    {
                        "unit_kind": "context_text",
                        "item_index": idx,
                        "part_index": part_idx,
                        "part_count": len(chunks),
                        "entry": {**base_entry, "text": chunk},
                    }
                )
        else:
            units.append(
                {
                    "unit_kind": "context_absent",
                    "item_index": idx,
                    "part_index": 0,
                    "part_count": 1,
                    "entry": base_entry,
                }
            )


def _ledger_and_proposals(m, gp, units):
    # 3. Source ledger (header + individual blocks)
    ledger = gp["ledger"]
    ledger_header = {k: m.deepcopy(v) for k, v in ledger.items() if k != "blocks"}
    units.append({"unit_kind": "gp_ledger_header", "header": ledger_header, "key_order": list(ledger.keys())})
    for idx, block in enumerate(ledger["blocks"]):
        block_json = m.json.dumps(block, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        if len(block_json.encode("utf-8")) <= m.MAX_UNIT_TEXT_CHUNK_BYTES:
            units.append({"unit_kind": "gp_ledger_block", "item_index": idx, "item": m.deepcopy(block)})
        else:
            chunks = m._split_utf8_text(block_json)
            for part_idx, chunk in enumerate(chunks):
                units.append(
                    {
                        "unit_kind": "gp_ledger_block_chunk",
                        "item_index": idx,
                        "part_index": part_idx,
                        "part_count": len(chunks),
                        "item_json_chunk": chunk,
                    }
                )

    # 4. Proposals (header + individual proposals)
    proposals = gp["proposals"]
    proposals_header = {k: m.deepcopy(v) for k, v in proposals.items() if k != "proposals"}
    units.append({"unit_kind": "gp_proposals_header", "header": proposals_header, "key_order": list(proposals.keys())})
    for idx, item in enumerate(proposals["proposals"]):
        units.append({"unit_kind": "gp_proposal_item", "item_index": idx, "item": m.deepcopy(item)})



def _accounting(m, gp, units):
    # 5. Accounting (header + list slices by item)
    accounting = gp["accounting"]
    acc_lists = tuple(
        k
        for k in ("source_accounting", "file_accounting", "projection_checks", "edges")
        if isinstance(accounting.get(k), list)
    )
    acc_header = {k: m.deepcopy(v) for k, v in accounting.items() if k not in acc_lists}
    units.append(
        {
            "unit_kind": "gp_accounting_header",
            "header": acc_header,
            "key_order": list(accounting.keys()),
            "list_fields": list(acc_lists),
        }
    )
    for field in acc_lists:
        for idx, item in enumerate(accounting[field]):
            units.append(
                {"unit_kind": "gp_accounting_item", "field": field, "item_index": idx, "item": m.deepcopy(item)}
            )


def _evidence_and_overflow(m, inputs, overflow_dep_items, units):
    # 6. Evidence files (preserve full text along deterministic chunks)
    for idx, row in enumerate(inputs["evidence"]):
        chunks = m._split_utf8_text(row["text"])
        for part_idx, chunk in enumerate(chunks):
            units.append(
                {
                    "unit_kind": "evidence",
                    "item_index": idx,
                    "part_index": part_idx,
                    "part_count": len(chunks),
                    "key_order": list(row.keys()),
                    "entry": {"path": row["path"], "sha256": row["sha256"], "text": chunk},
                }
            )

    # 7. Overflow dependency file pins (if repo ever has >20 KB of dependency paths)
    if overflow_dep_items:
        slice_start = 0
        idx_dep = 0
        cur_entries: dict = {}
        while idx_dep < len(overflow_dep_items):
            dep_k, dep_v = overflow_dep_items[idx_dep]
            probe_entries = {**cur_entries, dep_k: dep_v}
            if cur_entries and (len(probe_entries) > 64 or m._compact_json_bytes(probe_entries) > m.MAX_UNIT_TEXT_CHUNK_BYTES):
                units.append(
                    {
                        "unit_kind": "dependency_files_slice",
                        "slice_start": slice_start,
                        "entries": cur_entries,
                    }
                )
                slice_start = idx_dep
                cur_entries = {dep_k: dep_v}
            else:
                cur_entries = probe_entries
            idx_dep += 1
        if cur_entries:
            units.append(
                {
                    "unit_kind": "dependency_files_slice",
                    "slice_start": slice_start,
                    "entries": cur_entries,
                }
            )


def _candidate_and_extractions(m, gp, units):
    # 8. Global proof candidate (header + list items)
    cand = gp["candidate"]
    cand_lists = tuple(
        k
        for k in ("batch_summaries", "block_results", "capabilities", "file_results")
        if isinstance(cand.get(k), list)
    )
    cand_header = {k: m.deepcopy(v) for k, v in cand.items() if k not in cand_lists}
    units.append(
        {
            "unit_kind": "gp_candidate_header",
            "header": cand_header,
            "key_order": list(cand.keys()),
            "list_fields": list(cand_lists),
        }
    )
    for field in cand_lists:
        for idx, item in enumerate(cand[field]):
            units.append(
                {"unit_kind": "gp_candidate_item", "field": field, "item_index": idx, "item": m.deepcopy(item)}
            )

    # 9. Global proof extractions (header + coverage items + obligation items)
    for ext_idx, ext in enumerate(gp["extractions"]):
        ext_lists = tuple(k for k in ("coverage", "obligations") if isinstance(ext.get(k), list))
        ext_header = {k: m.deepcopy(v) for k, v in ext.items() if k not in ext_lists}
        units.append(
            {
                "unit_kind": "gp_extraction_header",
                "extraction_index": ext_idx,
                "header": ext_header,
                "key_order": list(ext.keys()),
                "list_fields": list(ext_lists),
            }
        )
        for field in ext_lists:
            for idx, item in enumerate(ext[field]):
                units.append(
                    {
                        "unit_kind": "gp_extraction_item",
                        "extraction_index": ext_idx,
                        "field": field,
                        "item_index": idx,
                        "item": m.deepcopy(item),
                    }
                )


def _comparison(m, gp, units):
    # 10. Global proof comparison (header + review items)
    comp = gp["comparison"]
    comp_lists = tuple(
        k
        for k in ("file_reviews", "disposition_reviews", "obligation_reviews", "findings")
        if isinstance(comp.get(k), list)
    )
    comp_header = {k: m.deepcopy(v) for k, v in comp.items() if k not in comp_lists}
    units.append(
        {
            "unit_kind": "gp_comparison_header",
            "header": comp_header,
            "key_order": list(comp.keys()),
            "list_fields": list(comp_lists),
        }
    )
    for field in comp_lists:
        for idx, item in enumerate(comp[field]):
            units.append(
                {"unit_kind": "gp_comparison_item", "field": field, "item_index": idx, "item": m.deepcopy(item)}
            )


def _bound_units(m, units):
    # 11. Deterministically split any oversized structured unit (> MAX_UNIT_TEXT_CHUNK_BYTES)
    bounded_units: list[dict] = []
    chunk_group_seq = 0
    for unit in units:
        if m._compact_json_bytes(unit) <= m.MAX_UNIT_TEXT_CHUNK_BYTES:
            bounded_units.append(unit)
            continue
        raw_unit_json = m.json.dumps(unit, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        unit_sha256 = m.codec.raw_digest(raw_unit_json.encode("utf-8"))
        chunk_group_seq += 1
        json_chunks = m._split_utf8_text(raw_unit_json, max(4096, m.MAX_UNIT_TEXT_CHUNK_BYTES - 512))
        for part_idx, json_chunk in enumerate(json_chunks):
            bounded_units.append(
                {
                    "unit_kind": "structured_unit_chunk",
                    "chunk_group_id": chunk_group_seq,
                    "original_unit_kind": unit["unit_kind"],
                    "part_index": part_idx,
                    "part_count": len(json_chunks),
                    "unit_sha256": unit_sha256,
                    "json_chunk": json_chunk,
                }
            )
    return bounded_units
