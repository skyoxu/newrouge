"""Build generation and review carrier schemas and decode indexed reviews."""

from __future__ import annotations




def _decode_review_rows(raw_value, seg_obligations, seg_sources):
    rows = raw_value["checks"]
    seen_ids = set()
    decoded_checks = []
    for row in sorted(rows, key=lambda item: item["id"]):
        idx = row["id"]
        if idx in seen_ids or not (0 <= idx < len(seg_obligations)):
            raise ValueError("b_route_segmented_review_duplicate_or_oob_id")
        seen_ids.add(idx)
        src_indices = row["source_block_ids"]
        if len(set(src_indices)) != len(src_indices):
            raise ValueError("b_route_segmented_review_duplicate_source_index")
        obligation = seg_obligations[idx]
        permitted = set(obligation["source_block_ids"])
        cited = []
        for s_idx in src_indices:
            if not (0 <= s_idx < len(seg_sources)):
                raise ValueError("b_route_segmented_review_oob_source_index")
            src_id = seg_sources[s_idx]["id"]
            if src_id not in permitted:
                raise ValueError("b_route_segmented_review_unpermitted_source")
            cited.append(src_id)
        if not row["rationale"].strip():
            raise ValueError("b_route_segmented_review_empty_rationale")
        decoded_checks.append(
            {
                "id": obligation["id"],
                "verdict": row["verdict"],
                "rationale": row["rationale"],
                "source_block_ids": cited,
            }
        )
    if len(seen_ids) != len(seg_obligations):
        raise ValueError("b_route_segmented_review_incomplete_slice")
    return decoded_checks


def segmented_generation_carrier_schema(m,
    frozen: dict, *, stage: str, ordinal: int, parent_draft_identities: list[str]
) -> dict:
    import _b_route_planning_runtime as runtime

    schema = m.deepcopy(frozen["inputs"]["delivery"]["output_schema"])
    schema["properties"]["input_identity"]["const"] = frozen["input_identity"]
    schema["properties"]["stage"]["const"] = stage
    schema["properties"]["ordinal"]["const"] = ordinal
    schema["properties"]["parent_draft_identities"]["const"] = list(parent_draft_identities)
    return runtime.generation_carrier_schema(schema)


def segmented_provider_generation_schema(m,
    frozen: dict, *, stage: str, ordinal: int, parent_draft_identities: list[str]
) -> dict:
    import _b_route_planning_runtime as runtime

    ident = frozen["input_identity"]
    base_compiled = m._cache_get(m._COMPILED_BASE_SCHEMA_CACHE, ident)
    if base_compiled is None:
        base_compiled = runtime.compile_provider_schema(
            runtime.generation_carrier_schema(m.deepcopy(frozen["inputs"]["delivery"]["output_schema"]))
        )
        m._bounded_put(m._COMPILED_BASE_SCHEMA_CACHE, ident, base_compiled, 64)
    compiled = m.deepcopy(base_compiled)
    compiled["properties"]["input_identity"]["const"] = ident
    compiled["properties"]["stage"]["const"] = stage
    compiled["properties"]["ordinal"]["const"] = ordinal
    compiled["properties"]["parent_draft_identities"] = runtime.compile_provider_schema(
        {
            **m.deepcopy(frozen["inputs"]["delivery"]["output_schema"]["properties"]["parent_draft_identities"]),
            "const": list(parent_draft_identities),
        }
    )
    return compiled


def segmented_indexed_review_schema(m,
    state: dict,
    frozen: dict,
    *,
    proposal_sha256: str,
    seg_obligations: list[dict],
    seg_sources: list[dict],
    directive: dict | None = None,
) -> dict:
    """Build compact provider schema for a deterministic slice of obligations/sources."""
    import _b_route_planning_runtime as runtime

    ob_count = len(seg_obligations)
    src_count = len(seg_sources)
    check_row = {
        "type": "object",
        "properties": {
            "id": {"type": "integer", "minimum": 0, "maximum": max(ob_count - 1, 0)},
            "verdict": {"type": "string", "enum": ["approved", "blocked"]},
            "rationale": {"type": "string", "minLength": 1},
            "source_block_ids": {
                "type": "array",
                "minItems": 1,
                "maxItems": max(src_count, 1),
                "items": {"type": "integer", "minimum": 0, "maximum": max(src_count - 1, 0)},
            },
        },
        "required": ["id", "verdict", "rationale", "source_block_ids"],
        "additionalProperties": False,
    }
    props: dict = {
        "schema_version": {"type": "string", "const": runtime.INDEXED_REVIEW},
        "input_identity": {"type": "string", "const": runtime.descriptor(state)["input_identity"]},
        "runtime_identity": {"type": "string", "const": state["runtime_identity"]},
        "proposal_sha256": {"type": "string", "const": proposal_sha256},
        "verdict": {
            "type": "string",
            "enum": ["approved", "blocked"],
            "description": "blocked iff any item in checks (or reopen_reviews) has verdict=='blocked'; otherwise approved.",
        },
        "findings": {
            "type": "array",
            "items": {"type": "string", "minLength": 1},
            "description": "Exact deduplicated verbatim rationale strings copied from checks (and reopen_reviews) whose verdict=='blocked'; [] when approved.",
        },
        "checks": {
            "type": "array",
            "minItems": ob_count,
            "maxItems": ob_count,
            "items": check_row,
        },
    }
    if directive is not None:
        variants = [
            {
                "type": "object",
                "properties": {
                    "conflict_id": {"type": "string", "const": issue["id"]},
                    "plan_sha256": {"type": "string", "const": directive["plan"]["sha256"]},
                    "verdict": {"type": "string", "enum": ["resolved", "blocked"]},
                    "rationale": {"type": "string", "minLength": 1},
                },
                "required": ["conflict_id", "plan_sha256", "verdict", "rationale"],
                "additionalProperties": False,
            }
            for issue in directive["conflicts"]
            if issue["id"] in directive["resolution_required_conflict_ids"]
        ]
        props["reopen_reviews"] = {
            "type": "array",
            "items": {"anyOf": variants}
            if variants
            else {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
            "minItems": len(variants),
            "maxItems": len(variants),
        }
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def decode_segmented_review_slice(m,
    state: dict,
    frozen: dict,
    raw_value: dict,
    seg_obligations: list[dict],
    seg_sources: list[dict],
    *,
    proposal_sha256: str,
    directive: dict | None = None,
) -> dict:
    """Validate and decode one indexed review segment into canonical obligation checks."""
    import jsonschema

    schema = m.segmented_indexed_review_schema(
        state,
        frozen,
        proposal_sha256=proposal_sha256,
        seg_obligations=seg_obligations,
        seg_sources=seg_sources,
        directive=directive,
    )
    errors = list(jsonschema.Draft202012Validator(schema).iter_errors(raw_value))
    if errors:
        raise ValueError("b_route_segmented_review_schema_invalid:" + ";".join(e.message for e in errors))
    decoded_checks = _decode_review_rows(raw_value, seg_obligations, seg_sources)
    reopen_blocked = (
        [r["rationale"] for r in raw_value.get("reopen_reviews", []) if r["verdict"] == "blocked"]
        if directive is not None
        else []
    )
    blocked_rationales = list(
        dict.fromkeys([c["rationale"] for c in decoded_checks if c["verdict"] == "blocked"] + reopen_blocked)
    )
    findings = raw_value["findings"]
    if (
        len(set(findings)) != len(findings)
        or any(not f.strip() for f in findings)
        or bool(findings) != bool(blocked_rationales)
        or (raw_value["verdict"] == "blocked") != bool(blocked_rationales)
    ):
        raise ValueError("b_route_segmented_review_findings_mismatch")
    result = {
        "checks": decoded_checks,
        "findings": blocked_rationales,
        "verdict": raw_value["verdict"],
    }
    if directive is not None:
        result["reopen_reviews"] = m.deepcopy(raw_value["reopen_reviews"])
    return result


def _prior_review_issues(m, runtime, state, frozen, materials, prior_full, earlier,
                         prior_frame_full, prior_gen_verified):
    prior_sha = m.canonical_sha(prior_full)
    directive = runtime.reopen_directive(state, frozen, materials.get("generation", 1))
    full_obs = runtime.obligations(prior_full, frozen)
    rev_rows = [
        (num, retained, data)
        for num, retained, data in earlier
        if data["phase"] == "independent_admission"
        and data["proposal"]["proposal_sha256"] == prior_sha
    ]
    # Group contiguous/ordered review segments covering [0..len(full_obs))
    issues: list[dict] = []
    by_start: dict[int, list[tuple[int, dict, dict]]] = {}
    for num, retained, data in rev_rows:
        start_idx = data["root_request"]["obligation_range"][0]
        by_start.setdefault(start_idx, []).append((num, retained, data))

    for _, start_ret, start_data in by_start.get(0, []):
        chain_segs = _contiguous_reviews(start_ret, start_data, by_start, len(full_obs))
        if chain_segs is None:
            continue
        agg_checks, agg_reopen = _decode_prior_reviews(
            m, runtime, state, frozen, chain_segs, prior_frame_full, prior_gen_verified, prior_sha, directive
        )
        if [c["id"] for c in agg_checks] != [ob["id"] for ob in full_obs]:
            continue
        reopen_blk = [r["rationale"] for r in (agg_reopen or []) if r["verdict"] == "blocked"]
        blk_findings = list(
            dict.fromkeys([c["rationale"] for c in agg_checks if c["verdict"] == "blocked"] + reopen_blk)
        )
        agg_rev = {
            "schema_version": runtime.REVIEW,
            "input_identity": runtime.descriptor(state)["input_identity"],
            "runtime_identity": state["runtime_identity"],
            "proposal_sha256": prior_sha,
            "verdict": "blocked" if blk_findings else "approved",
            "findings": blk_findings,
            "checks": agg_checks,
        }
        if agg_reopen is not None:
            agg_rev["reopen_reviews"] = agg_reopen
        first_data = chain_segs[0][1]
        origin_val = (
            runtime.review_account_origin(
                {**first_data, "prior_candidate": prior_frame_full["prior_candidate"]},
                frozen,
            )
            if (
                first_data.get("prior_candidate") is not None
                and prior_frame_full is not None
            )
            else runtime.review_account_origin(first_data, frozen)
        )
        issues.extend(
            runtime.account_review_issues(state, prior_full, frozen, agg_rev, origin=origin_val)
        )
    return issues


def _contiguous_reviews(start_ret, start_data, by_start, total):
    chain_segs = [(start_ret, start_data)]
    cursor = start_data["root_request"]["obligation_range"][1]
    while cursor < total:
        next_candidates = [
            (r, d)
            for n, r, d in by_start.get(cursor, [])
            if d["root_request"]["total_obligations"] == total
        ]
        if not next_candidates:
            break
        nxt_ret, nxt_data = next_candidates[-1]
        chain_segs.append((nxt_ret, nxt_data))
        cursor = nxt_data["root_request"]["obligation_range"][1]
    if cursor != total:
        return None
    return chain_segs


def _decode_prior_reviews(m, runtime, state, frozen, chain_segs, prior_frame_full, prior_gen_verified, prior_sha, directive):
    agg_checks: list[dict] = []
    agg_reopen = None
    for s_idx, (s_ret, s_data) in enumerate(chain_segs):
        if runtime.issue_account_policy(state) is not None:
            if prior_frame_full is not None and prior_frame_full["repair_issue"].get("account_policy") is not None:
                prior_base_proj = m._compact_candidate_projection(prior_frame_full["prior_candidate"])
                s_scoped, s_level = m._validated_review_projection_level(s_data["root_request"])
                if not s_scoped:
                    expected_s_prior = prior_base_proj
                elif s_level == 1:
                    expected_s_prior = m._scoped_review_proposal(
                        prior_base_proj,
                        s_data["obligations"],
                        directive=directive if s_idx == 0 else None,
                        level=1,
                    )
                else:
                    expected_s_prior = m._scoped_review_prior(
                        prior_base_proj,
                        prior_frame_full["repair_issue"],
                        level=s_level,
                    )
                if not runtime.same_json(s_data.get("prior_candidate"), expected_s_prior):
                    raise ValueError("b_route_review_issue_account_origin_changed")
                runtime.check_review_origin_frame(
                    {**s_data, "prior_candidate": prior_frame_full["prior_candidate"]},
                    prior_frame_full,
                    generation_verified=prior_gen_verified,
                )
            else:
                runtime.check_review_origin_frame(
                    s_data, prior_frame_full, generation_verified=prior_gen_verified
                )
        dec = m.decode_segmented_review_slice(
            state,
            frozen,
            m._verified_call_output(s_ret, readonly=True),
            s_data["obligations"],
            s_data["qualified_sources"],
            proposal_sha256=prior_sha,
            directive=directive if s_idx == 0 else None,
        )
        agg_checks.extend(dec["checks"])
        if "reopen_reviews" in dec:
            agg_reopen = dec["reopen_reviews"]
    return agg_checks, agg_reopen
