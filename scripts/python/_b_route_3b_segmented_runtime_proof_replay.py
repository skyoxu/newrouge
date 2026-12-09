"""Verify segmented admission proof and reuse sealed proof results."""

from __future__ import annotations

import _b_route_3b_segmented_runtime_proof_generation as _proof_generation
from pathlib import Path


def _verify_adopted_proof(m, runtime, root, state, proposal, proof, expected_scopes, records, record, check_originals):
    from _b_route_completed_reuse import replay_delta
    from _mvg_capability_recovery import verify_adoption_record

    run_dir = runtime.run_location(root, runtime.descriptor(state)["planner"], state["run_id"])
    if (
        m.canonical_sha(proof)
        != m.canonical_sha(runtime.admission_proof(state, proof["seed"], expected_scopes, records, proposal))
        or record.get("scope") != expected_scopes[0]
        or record.get("base_sha256") != m.canonical_sha(proof["seed"])
        or record.get("proposal_sha256") != m.canonical_sha(proposal)
        or record.get("record_sha256")
        != m.canonical_sha({key: value for key, value in record.items() if key != "record_sha256"})
        or m.canonical_sha(
            replay_delta(
                root,
                state,
                run_dir / "analysis-input",
                proof["seed"],
                record["delta"],
                expected_scopes[0],
                check_originals=check_originals,
            )
        )
        != m.canonical_sha(proposal)
    ):
        raise ValueError("b_route_adoption_chain_changed")
    verify_adoption_record(
        root,
        state,
        run_dir / "analysis-input",
        expected_scopes[0],
        proof["seed"],
        proposal,
        record,
        check_originals=check_originals,
    )
    return []


def _check_admission_chain(m, runtime, root, state, proposal, proof, frozen, expected_scopes, records,
                           record, check_originals):
    if (
        m.canonical_sha(proof)
        != m.canonical_sha(runtime.admission_proof(state, proof["seed"], expected_scopes, records, proposal))
        or record["scope"] != expected_scopes[0]
        or record["base_sha256"] != m.canonical_sha(proof["seed"])
        or record["proposal_sha256"] != m.canonical_sha(proposal)
        or record["record_sha256"] != m.canonical_sha({k: v for k, v in record.items() if k != "record_sha256"})
        or m.canonical_sha(runtime.merge(proof["seed"], record["delta"])) != m.canonical_sha(proposal)
    ):
        raise ValueError("b_route_admission_chain_changed")
    if proposal["provenance"]["kind"] != "model_draft":
        raise ValueError("b_route_admission_requires_real_model_draft")
    directive = runtime.reopen_directive(state, frozen, record["delta"]["lineage"]["generation"])
    if record["proof"].get("reopen_context") != directive:
        raise ValueError("b_route_admission_reopen_context_changed")

    m.verify_segmented_proof_reservations(root, state, proof, check_originals=check_originals)
    return directive


def _cached_proof_errors(m, root, state, frozen, proposal, proof, check_originals):
    routing_file = Path(root) / "docs/workflows/llm-routing.json"
    routing_sha = m.file_sha(routing_file) if routing_file.is_file() else None
    prop_sha = m.canonical_sha(proposal)
    prf_sha = m.canonical_sha(proof)
    frozen_reopen_sha = m.canonical_sha(frozen.get("reopen") or {})
    state_reopen_sha = m.canonical_sha(state.get("reopen") or {})
    proof_cache_key = (
        str(root),
        state.get("runtime_identity"),
        state.get("run_id"),
        frozen["input_identity"],
        check_originals,
        prop_sha,
        prf_sha,
        frozen_reopen_sha,
        state_reopen_sha,
        routing_sha,
    )
    cached_errs = m._cache_get(m._PROOF_ERRORS_CACHE, proof_cache_key)
    if cached_errs is None and not check_originals:
        cached_errs = m._cache_get(
            m._PROOF_ERRORS_CACHE,
            (
                str(root),
                state.get("runtime_identity"),
                state.get("run_id"),
                frozen["input_identity"],
                True,
                prop_sha,
                prf_sha,
                frozen_reopen_sha,
                state_reopen_sha,
                routing_sha,
            )
        )
    return proof_cache_key, cached_errs


def segmented_proof_errors(m,
    root: Path, state: dict, proposal: dict, proof: dict, *, check_originals: bool = True
) -> list[str]:
    """Replay segmented admission proof, draft chain, repairs, session disjointness, and full review denominator."""
    import _b_route_planning_runtime as runtime

    try:
        frozen = runtime.frozen_input(root, state, check_originals=check_originals)
        expected_scopes = [runtime.scope_value(frozen)]
        records = proof["records"]
        if len(records) != 1 or proof["scopes"] != expected_scopes:
            raise ValueError("b_route_admission_scope_invalid")
        record = records[0]
        if record.get("kind") == "adoption":

            return _verify_adopted_proof(m, runtime, root, state, proposal, proof, expected_scopes, records, record, check_originals)

        directive = _check_admission_chain(m, runtime, root, state, proposal, proof, frozen,
                                           expected_scopes, records, record, check_originals)
        proof_cache_key, cached_errs = _cached_proof_errors(m, root, state, frozen, proposal, proof, check_originals)
        if cached_errs is not None:
            return list(cached_errs)

        generation_calls = record["delta"]["generation_calls"]
        drafts = proposal["provenance"]["draft_chain"]
        if len(generation_calls) != len(drafts):
            raise ValueError("b_route_generation_execution_incomplete")
        m.planning.validate_draft_chain(frozen, drafts)

        review_bindings = record["proof"].get("review_executions") or [record["execution"]]
        m._enforce_disjoint_sessions(
            root,
            [*generation_calls, *review_bindings],
            context_label="candidate_proof",
        )

        generation_origin_verified, last_repair_frame_full = _proof_generation._replay_generation(
            m, runtime, root, state, frozen, record, drafts, generation_calls, check_originals
        )
        prop_sha, replayed_checks, replayed_reopen, first_review_materials = _replay_reviews(
            m, runtime, state, frozen, proposal, record, review_bindings, directive,
            generation_origin_verified, last_repair_frame_full,
        )
        final_errs = _verify_full_review(
            m, runtime, root, state, frozen, proposal, record, prop_sha, replayed_checks, replayed_reopen,
            first_review_materials, last_repair_frame_full, check_originals,
        )
        m._bounded_put(m._PROOF_ERRORS_CACHE, proof_cache_key, list(final_errs), 32)
        return final_errs
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, IndexError) as exc:
        return ["b_route_admission_invalid:" + str(exc)]


def _replay_reviews(m, runtime, state, frozen, proposal, record, review_bindings, directive,
                    generation_origin_verified, last_repair_frame_full):
    prop_sha = m.canonical_sha(proposal)
    proposal_proj = m._compact_candidate_projection(proposal)
    replayed_checks: list[dict] = []
    replayed_reopen = None
    first_review_materials: dict | None = None
    for seg_idx, rev_binding in enumerate(review_bindings):
        rev_req_bytes = len(rev_binding["request_payload"].encode("utf-8"))
        m._assert_under_70k(
            max(rev_req_bytes, int(rev_binding["measurement"]["request_bytes"])),
            frozen,
            f"segmented_review_replay_{seg_idx + 1}",
        )
        rev_mat = m.verify_segmented_materials(rev_binding, state, frozen, readonly=True)
        if seg_idx == 0:
            first_review_materials = rev_mat
        seg_directive = directive if seg_idx == 0 else None
        scoped_flag, proj_level = m._validated_review_projection_level(rev_mat["root_request"])
        expected_rev_prop = (
            m._scoped_review_proposal(
                proposal_proj,
                rev_mat["obligations"],
                directive=seg_directive,
                level=proj_level,
                seg_sources=rev_mat["qualified_sources"],
            )
            if scoped_flag
            else proposal_proj
        )
        if (
            rev_mat["phase"] != "independent_admission"
            or rev_mat["proposal"]["proposal_sha256"] != prop_sha
            or not runtime.same_json(rev_mat["proposal"], expected_rev_prop)
            or rev_mat["lineage_identity"] != record["delta"]["lineage"]["identity"]
        ):
            raise ValueError("b_route_segmented_review_materials_mismatch")


        _check_review_origin(m, runtime, state, rev_mat, scoped_flag, proj_level, seg_directive,
                             generation_origin_verified, last_repair_frame_full)

        decoded_slice = m.decode_segmented_review_slice(
            state,
            frozen,
            m._verified_call_output(rev_binding, readonly=True),
            rev_mat["obligations"],
            rev_mat["qualified_sources"],
            proposal_sha256=prop_sha,
            directive=seg_directive,
        )
        replayed_checks.extend(decoded_slice["checks"])
        if "reopen_reviews" in decoded_slice:
            replayed_reopen = decoded_slice["reopen_reviews"]
    return prop_sha, replayed_checks, replayed_reopen, first_review_materials


def _check_review_origin(m, runtime, state, rev_mat, scoped_flag, proj_level, seg_directive,
                         generation_origin_verified, last_repair_frame_full):
    if runtime.issue_account_policy(state) is not None:
        if (
            last_repair_frame_full is not None
            and last_repair_frame_full["repair_issue"].get("account_policy") is not None
        ):
            prior_base_proj = m._compact_candidate_projection(last_repair_frame_full["prior_candidate"])
            if not scoped_flag:
                expected_rev_prior = prior_base_proj
            elif proj_level == 1:
                expected_rev_prior = m._scoped_review_proposal(
                    prior_base_proj, rev_mat["obligations"], directive=seg_directive, level=1
                )
            else:
                expected_rev_prior = m._scoped_review_prior(
                    prior_base_proj, last_repair_frame_full["repair_issue"], level=proj_level
                )
            if not runtime.same_json(rev_mat.get("prior_candidate"), expected_rev_prior):
                raise ValueError("b_route_review_issue_account_origin_changed")
            runtime.check_review_origin_frame(
                {**rev_mat, "prior_candidate": last_repair_frame_full["prior_candidate"]},
                last_repair_frame_full,
                generation_verified=generation_origin_verified,
            )
        else:
            runtime.check_review_origin_frame(
                rev_mat, last_repair_frame_full, generation_verified=generation_origin_verified
            )


def _verify_full_review(m, runtime, root, state, frozen, proposal, record, prop_sha, replayed_checks,
                        replayed_reopen, first_review_materials, last_repair_frame_full, check_originals):
    full_obligations = runtime.obligations(proposal, frozen)
    if [c["id"] for c in replayed_checks] != [ob["id"] for ob in full_obligations]:
        raise ValueError("b_route_segmented_replayed_review_denominator_mismatch")
    reopen_blocked = [
        r["rationale"] for r in (replayed_reopen or []) if r["verdict"] == "blocked"
    ]
    blocked_findings = list(
        dict.fromkeys(
            [c["rationale"] for c in replayed_checks if c["verdict"] == "blocked"]
            + reopen_blocked
        )
    )
    expected_review = {
        "schema_version": runtime.REVIEW,
        "input_identity": runtime.descriptor(state)["input_identity"],
        "runtime_identity": state["runtime_identity"],
        "proposal_sha256": prop_sha,
        "verdict": "blocked" if blocked_findings else "approved",
        "findings": blocked_findings,
        "checks": replayed_checks,
    }
    if replayed_reopen is not None:
        expected_review["reopen_reviews"] = replayed_reopen
    if (
        record["proof"]["runtime_identity"] != state["runtime_identity"]
        or record["proof"]["obligations"] != full_obligations
        or record["proof"]["lineage_context"] != record["context"]
        or record["delta"]["lineage"]["context"] != record["context"]
        or m.canonical_sha(expected_review) != m.canonical_sha(record["proof"]["review"])
    ):
        raise ValueError("b_route_independent_proof_execution_changed")

    review_origin = (
        runtime.review_account_origin(
            {**first_review_materials, "prior_candidate": last_repair_frame_full["prior_candidate"]},
            frozen,
        )
        if (
            first_review_materials is not None
            and first_review_materials.get("prior_candidate") is not None
            and last_repair_frame_full is not None
        )
        else (
            runtime.review_account_origin(first_review_materials, frozen)
            if first_review_materials is not None
            else None
        )
    )
    final_errs = runtime.admission_machine(
        root, state, proposal, check_originals=check_originals
    ) + runtime.account_review_issues(
        state, proposal, frozen, record["proof"]["review"], origin=review_origin
    )
    return final_errs
