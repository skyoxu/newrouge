"""Build pairwise candidate comparison requests and prompts."""

from __future__ import annotations


def _pairwise_changed_sections(m, sections, left, right, max_changed_bytes):
    shared_identical_counts: dict[str, int] = {}
    changed_left: dict[str, list] = {}
    changed_right: dict[str, list] = {}
    overflow_changed_digests: dict[str, list[dict]] = {}
    used_bytes = 0

    for sec_name, l_rows, r_rows, key_field in sections:
        l_map = {
            str(r.get(key_field, f"idx_{i}")): r
            for i, r in enumerate(l_rows)
            if isinstance(r, dict)
        }
        r_map = {
            str(r.get(key_field, f"idx_{i}")): r
            for i, r in enumerate(r_rows)
            if isinstance(r, dict)
        }
        all_ids = sorted(set(l_map) | set(r_map))
        identical_count = 0
        for item_id in all_ids:
            lv = l_map.get(item_id)
            rv = r_map.get(item_id)
            l_sha = m.canonical_sha(lv) if lv is not None else None
            r_sha = m.canonical_sha(rv) if rv is not None else None
            if l_sha == r_sha:
                identical_count += 1
                continue
            entry_pair = {"id": item_id, left: lv, right: rv}
            item_bytes = m._compact_bytes_len(entry_pair)
            if used_bytes + item_bytes <= max_changed_bytes:
                if lv is not None:
                    changed_left.setdefault(sec_name, []).append(m.deepcopy(lv))
                if rv is not None:
                    changed_right.setdefault(sec_name, []).append(m.deepcopy(rv))
                used_bytes += item_bytes
            else:
                overflow_changed_digests.setdefault(sec_name, []).append(
                    {"id": item_id, left + "_sha256": l_sha, right + "_sha256": r_sha}
                )
        shared_identical_counts[sec_name] = identical_count
    return shared_identical_counts, changed_left, changed_right, overflow_changed_digests


def _pairwise_selection_schema(m, pair: list[str]) -> dict:
    row = {
        "type": "object",
        "properties": {
            "candidate": {"type": "string", "enum": list(pair)},
            "rank": {"type": "integer", "minimum": 1, "maximum": 2},
            "verdict": {"type": "string", "const": "viable"},
            "rationale": {"type": "string", "minLength": 1},
        },
        "required": ["candidate", "rank", "verdict", "rationale"],
        "additionalProperties": False,
    }
    fields = {
        "status": {"type": "string", "const": "selected"},
        "selected": {"type": "string", "enum": list(pair)},
        "candidate_reviews": {"type": "array", "items": row, "minItems": 2, "maxItems": 2},
    }
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def _pairwise_selection_errors(m, pair: list[str], selection: dict) -> list[str]:
    import jsonschema

    if not isinstance(selection, dict):
        return ["b_route_pairwise_selection_not_object"]
    errors = list(jsonschema.Draft202012Validator(m._pairwise_selection_schema(pair)).iter_errors(selection))
    rows = selection.get("candidate_reviews", [])
    if (
        errors
        or {row.get("candidate") for row in rows if isinstance(row, dict)} != set(pair)
        or {row.get("rank") for row in rows if isinstance(row, dict)} != {1, 2}
        or any(
            row["rank"] != 1
            for row in rows
            if isinstance(row, dict) and row.get("candidate") == selection.get("selected")
        )
    ):
        return ["b_route_pairwise_selection_invalid"]
    return []


def _pairwise_diff_projection(m,
    left: str,
    left_entry: dict,
    right: str,
    right_entry: dict,
    *,
    max_changed_bytes: int,
) -> dict:
    left_val = left_entry["value"]
    right_val = right_entry["value"]
    left_content = left_val["content"]
    right_content = right_val["content"]
    left_defs = left_content.get("definitions", {})
    right_defs = right_content.get("definitions", {})

    sections = (
        ("flows", left_defs.get("flows", []), right_defs.get("flows", []), "id"),
        ("requirements", left_content.get("requirements", []), right_content.get("requirements", []), "requirement_id"),
        ("commands", left_defs.get("commands", []), right_defs.get("commands", []), "id"),
        ("states", left_defs.get("states", []), right_defs.get("states", []), "id"),
        (
            "coverage_table",
            left_content.get("coverage_table", []),
            right_content.get("coverage_table", []),
            "requirement_id",
        ),
        (
            "implementation_objects",
            left_content.get("implementation_objects", []),
            right_content.get("implementation_objects", []),
            "id",
        ),
    )

    shared_identical_counts, changed_left, changed_right, overflow_changed_digests = (
        _pairwise_changed_sections(m, sections, left, right, max_changed_bytes))
    return {
        "projection_mode": "lossless_summary_plus_changed_definitions",
        "candidates": {
            left: {
                "raw_digest": left_entry["raw_digest"],
                "proposal_sha256": left_val["proposal_sha256"],
                "provenance_summary": m.deepcopy(left_val["provenance_summary"]),
                "changed_sections": changed_left,
                "unresolved": m.deepcopy(left_content.get("unresolved", [])[:16]),
            },
            right: {
                "raw_digest": right_entry["raw_digest"],
                "proposal_sha256": right_val["proposal_sha256"],
                "provenance_summary": m.deepcopy(right_val["provenance_summary"]),
                "changed_sections": changed_right,
                "unresolved": m.deepcopy(right_content.get("unresolved", [])[:16]),
            },
        },
        "shared_identical_counts": shared_identical_counts,
        "overflow_changed_digests": overflow_changed_digests,
    }


def _render_pair_prompt(m, pair_mat: dict, *, work=None) -> str:
    left, right = pair_mat["identity"]["pair"]
    instruction = (
        f"Compare only admitted candidates {left} and {right} against comparison_denominator "
        "(bound to full_materials_sha256). accepted-seed.json is read-only context and never a candidate. "
        "All candidates passed machine and independent semantic admission; return only viable reviews, "
        "no additional hard veto. Blind labels convey no quality. Return strict pairwise selection JSON "
        "with unique consecutive ranks 1..2; the winner ranks 1. No tools."
    )
    return m.wire.render(
        instruction,
        pair_mat,
        pair_mat["wire_delivery"],
        compact_schema=m.compact.ATOM_SCHEMA,
        work=work,
    )


def _build_pair_materials_and_prompt(m,
    state: dict,
    frozen: dict,
    index_materials: dict,
    full_materials: dict,
    pair_no: int,
    left: str,
    right: str,
    *,
    work=None,
) -> tuple[dict, str, dict]:
    import _b_route_planning_runtime as runtime

    pair = [left, right]
    pair_schema = m._pairwise_selection_schema(pair)
    full_pair_files = {
        "accepted-seed.json": m.deepcopy(full_materials["files"]["accepted-seed.json"]),
        left + ".json": m.deepcopy(full_materials["files"][left + ".json"]),
        right + ".json": m.deepcopy(full_materials["files"][right + ".json"]),
    }

    def measure_candidate_pair(files_obj: dict, denom_obj: dict) -> tuple[dict, str, int]:
        mat = {
            "wire_delivery": index_materials["wire_delivery"],
            "phase": "selection_pair",
            "segmented_selector_policy": m.SEGMENTED_SELECTOR_POLICY,
            "input_compact_policy": m.compact.ATOM_SCHEMA,
            "runtime_identity": state["runtime_identity"],
            "run_id": state["run_id"],
            "scope": m.deepcopy(index_materials["scope"]),
            "identity": {
                **m.deepcopy(index_materials["identity"]),
                "pair": pair,
                "pair_index": pair_no,
            },
            "full_materials_sha256": index_materials["full_materials_sha256"],
            "comparison_denominator": m.deepcopy(denom_obj),
            "files": files_obj,
        }
        mat["materials_identity"] = m.canonical_sha(mat)
        prm = m._render_pair_prompt(mat, work=work)
        ws_text = m.seg_input._runner_wrapper_text(prm, pair_schema, compact_schema_file=False)
        eff = max(
            len(ws_text.encode("utf-8")),
            int(runtime.measure_actual(frozen, ws_text, pair_schema)["request_bytes"]),
        )
        return mat, prm, eff

    p_mat, p_prm, p_eff = measure_candidate_pair(
        full_pair_files, index_materials["comparison_denominator"]
    )
    if m._fits_turn_budget(p_eff, frozen):
        return p_mat, p_prm, pair_schema

    for ultra_denom, budget_cap in ((False, 36_000), (True, 28_000), (True, 16_000), (True, 6_000)):
        denom = m._slim_comparison_denominator(frozen, ultra_slim=ultra_denom)
        diff_proj = m._pairwise_diff_projection(
            left,
            full_materials["files"][left + ".json"],
            right,
            full_materials["files"][right + ".json"],
            max_changed_bytes=budget_cap,
        )
        compact_files = {
            "accepted-seed.json": m.deepcopy(full_materials["files"]["accepted-seed.json"]),
            "pair-diff.json": diff_proj,
            "candidate-summaries.json": {
                left: m.deepcopy(index_materials["candidate_summaries"][left]),
                right: m.deepcopy(index_materials["candidate_summaries"][right]),
            },
        }
        p_mat, p_prm, p_eff = measure_candidate_pair(compact_files, denom)
        if m._fits_turn_budget(p_eff, frozen):
            return p_mat, p_prm, pair_schema

    m._assert_under_70k(p_eff, frozen, f"selector-pair-{pair_no}")
    return p_mat, p_prm, pair_schema
