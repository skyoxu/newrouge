"""Replay segmented generation and bounded repair evidence."""

from __future__ import annotations

import _b_route_3b_segmented_runtime_review_codec as _repair_review
from pathlib import Path


def _replay_generation(m, runtime, root, state, frozen, record, drafts, generation_calls, check_originals):
    saw_repair = False
    generation_origin_verified = False
    last_repair_frame_full: dict | None = None
    origin_work = runtime._RepairOriginWork(state)

    for idx, (draft, binding) in enumerate(zip(drafts, generation_calls)):

        materials, req = _verify_generation_binding(m, state, frozen, record, drafts, idx, draft, binding)
        if materials.get("repair_issue") is not None:
            saw_repair = True
            last_repair_frame_full = _replay_repair_step(
                m, runtime, root, state, frozen, drafts, idx, draft, binding, materials, req, origin_work, check_originals
            )
            generation_origin_verified = True
        else:
            if saw_repair:
                raise ValueError("b_route_segmented_non_repair_after_repair_forbidden")
            runtime.check_repair_policy(materials, required=True, frozen=frozen)
    return generation_origin_verified, last_repair_frame_full


def _verify_generation_binding(m, state, frozen, record, drafts, idx, draft, binding):
    materials = m.verify_segmented_materials(binding, state, frozen, readonly=True)
    raw_decoded_draft = m._cached_decode_generation_carrier(m._verified_call_output(binding, readonly=True))
    if materials.get("repair_issue") is not None and idx >= 1:
        expected_draft = m._expected_repair_draft(
            raw_decoded_draft,
            m._proposal_from_draft_prefix(frozen, drafts[:idx])["content"],
            materials["root_request"],
        )
    else:
        expected_draft = raw_decoded_draft
    if m.canonical_sha(expected_draft) != m.canonical_sha(draft):
        raise ValueError("b_route_generation_draft_execution_changed")
    req_bytes = len(binding["request_payload"].encode("utf-8"))
    m._assert_under_70k(
        max(req_bytes, int(binding["measurement"]["request_bytes"])),
        frozen,
        f"segmented_generation_replay_{idx + 1}",
    )
    req = materials["root_request"]
    expected_parents = [m.codec.canonical_digest(d) for d in drafts[:idx]]
    if (
        req["ordinal"] != idx + 1
        or req["parent_draft_identities"] != expected_parents
        or materials["lineage_identity"] != record["delta"]["lineage"]["identity"]
        or materials["lineage_context"] != record["context"]
    ):
        raise ValueError("b_route_segmented_generation_chain_mismatch")
    return materials, req


def _replay_repair_step(m, runtime, root, state, frozen, drafts, idx, draft, binding, materials, req,
                        origin_work, check_originals):
    if (
        idx < 1
        or draft["stage"] != "synthesis"
        or req.get("synthesis_role") != "bounded_repair"
        or not isinstance(materials.get("prior_candidate"), dict)
    ):
        raise ValueError("b_route_segmented_repair_step_invalid")
    prior_full = m._proposal_from_draft_prefix(frozen, drafts[:idx])
    after_full = m._proposal_from_draft_prefix(frozen, drafts[: idx + 1])
    if not req.get("slim_repair_fallback") and not runtime.same_json(
        after_full["content"], draft["content"]
    ):
        raise ValueError("b_route_segmented_unsolicited_repair_stub")
    expected_prior_proj = (
        m._slim_repair_prior_projection(
            prior_full,
            frozen,
            materials["repair_issue"],
            subfield_slim=bool(req.get("slim_repair_subfield")),
        )
        if req.get("slim_repair_fallback")
        else m._compact_candidate_projection(prior_full)
    )
    if not runtime.same_json(materials["prior_candidate"], expected_prior_proj):
        raise ValueError("b_route_segmented_repair_prior_projection_changed")
    full_mat = {**materials, "prior_candidate": prior_full}
    runtime.check_repair_policy(full_mat, required=True, frozen=frozen)
    scope_errs = runtime.repair_scope_errors(
        root,
        state,
        prior_full,
        after_full,
        materials["repair_issue"],
        check_originals=check_originals,
    )
    if scope_errs:
        raise ValueError("b_route_repair_replay_rejected:" + ";".join(scope_errs))
    m._verify_segmented_repair_origin(
        root,
        state,
        frozen,
        prior_full,
        materials,
        binding,
        _work=origin_work,
        check_originals=check_originals,
    )
    return {
        "prior_candidate": prior_full,
        "repair_issue": materials["repair_issue"],
        "repair_scope_policy": materials["repair_scope_policy"],
        "repair_scope": materials["repair_scope"],
    }


def _proposal_from_draft_prefix(m, frozen: dict, draft_prefix: list[dict]) -> dict:
    return {
        "schema_version": m.candidate.SCHEMA,
        "input_stage": "3b",
        "input_identity": frozen["input_identity"],
        "provenance": {
            "kind": "model_draft",
            "declaration": "Complete original model draft chain; execution separately replayed",
            "upstream_model_history": "declared_model",
            "draft_chain": m.deepcopy(draft_prefix),
            "final_draft_identity": m.codec.canonical_digest(draft_prefix[-1]),
        },
        "content": m.deepcopy(draft_prefix[-1]["content"]),
    }


def _current_paid_call(runtime, root, state, binding, _work):
    run_dir = runtime.run_location(root, runtime.descriptor(state)["planner"], state["run_id"])
    calls = state["capability_selection"]["calls"]
    if type(calls) is not list or len(calls) > _work.run_limit:
        raise ValueError("b_route_repair_origin_run_limit")
    _work.spend(len(calls))
    matches = [
        row
        for row in calls
        if run_dir / row["request_identity"]["output_path"] == Path(binding["output_path"])
    ]
    if len(matches) != 1:
        raise ValueError("b_route_repair_current_reservation_missing")
    current = matches[0]
    _work.check_calls(calls, current.get("candidate"))
    return run_dir, calls, current


def _prior_paid_calls(m, run_dir, state, frozen, calls, current, materials, _work, check_originals):
    earlier: list[tuple[int, dict, dict]] = []
    for row in calls:
        _work.spend()
        if (
            row["number"] >= current["number"]
            or row.get("candidate") != current.get("candidate")
            or row.get("generation", 1) != current.get("generation", 1)
            or row.get("execution", 1) != current.get("execution", 1)
            or (row.get("outcome") or {}).get("status") != "completed"
        ):
            continue
        req = row["request_identity"]
        if req.get("fresh_lineage_identity") != materials["lineage_identity"]:
            continue
        _work.spend()
        retained = m.verify_segmented_reserved_call(
            run_dir, row, state=state, check_originals=check_originals
        )
        data = m.verify_segmented_materials(retained, state, frozen, readonly=True)
        if data.get("lineage_context") == materials["lineage_context"]:
            earlier.append((row["number"], retained, data))
    return earlier


def _bind_paid_generation(m, runtime, drafts, earlier, _work):
    final_binding = None
    final_materials = None
    for d_idx, draft in enumerate(drafts):
        _work.spend()
        expected_parents = [m.codec.canonical_digest(d) for d in drafts[:d_idx]]
        found = []
        stub_errors: list[str] = []
        for _, retained, data in earlier:
            _work.spend()
            if data["phase"] != "generation":
                continue
            decoded = m._cached_decode_generation_carrier(m._verified_call_output(retained, readonly=True))
            req = data["root_request"]
            if req.get("ordinal") != d_idx + 1 or req.get("parent_draft_identities") != expected_parents:
                continue
            if data.get("repair_issue") is not None and d_idx >= 1:
                try:
                    decoded = m._expected_repair_draft(
                        decoded,
                        drafts[d_idx - 1]["content"],
                        req,
                    )
                except (ValueError, KeyError, TypeError) as exc:
                    msg = str(exc)
                    if msg.startswith("b_route_segmented_"):
                        stub_errors.append(msg)
                    continue
            if runtime.same_json(decoded, draft):
                found.append((retained, data))
        if not found:
            if stub_errors:
                raise ValueError(stub_errors[0])
            raise ValueError("b_route_repair_prior_not_original_paid_output")
        final_binding, final_materials = found[0]
    return final_binding, final_materials


def _prior_repair_frame(m, runtime, root, state, frozen, drafts, final_binding, final_materials,
                        prior_full, seen, _work, check_originals):
    prior_gen_verified = False
    prior_frame_full = None
    if final_materials.get("repair_issue") is not None:
        if len(drafts) < 2:
            raise ValueError("b_route_repair_prior_chain_too_short")
        before_prior = m._proposal_from_draft_prefix(frozen, drafts[:-1])
        runtime.check_repair_policy(
            {**final_materials, "prior_candidate": before_prior},
            required=True,
            frozen=frozen,
        )
        if runtime.repair_scope_errors(
            root,
            state,
            before_prior,
            prior_full,
            final_materials["repair_issue"],
            check_originals=check_originals,
        ):
            raise ValueError("b_route_repair_prior_scope_invalid")
        m._verify_segmented_repair_origin(
            root,
            state,
            frozen,
            before_prior,
            final_materials,
            final_binding,
            seen=seen,
            _work=_work,
            check_originals=check_originals,
        )
        prior_gen_verified = True
        prior_frame_full = {
            "prior_candidate": before_prior,
            "repair_issue": final_materials["repair_issue"],
            "repair_scope_policy": final_materials["repair_scope_policy"],
            "repair_scope": final_materials["repair_scope"],
        }
    return prior_gen_verified, prior_frame_full


def _verify_segmented_repair_origin(m,
    root: Path,
    state: dict,
    frozen: dict,
    prior_full: dict,
    materials: dict,
    binding: dict,
    *,
    seen: set[str] | None = None,
    _work=None,
    check_originals: bool = True,
) -> None:
    """Close segmented Stage 4 repair prior_candidate and repair_issue against earlier paid reservations."""
    import _b_route_planning_runtime as runtime

    seen = set() if seen is None else seen
    _work = runtime._RepairOriginWork(state) if _work is None else _work
    _work.enter()
    identity = binding["binding_sha256"]
    if identity in seen or len(seen) >= 64:
        raise ValueError("b_route_repair_origin_cycle_or_limit")
    seen.add(identity)
    try:

        run_dir, calls, current = _current_paid_call(runtime, root, state, binding, _work)
        issue = materials["repair_issue"]
        drafts = prior_full["provenance"]["draft_chain"]
        if type(drafts) is not list or not drafts or len(drafts) > 64:
            raise ValueError("b_route_repair_origin_draft_limit")
        m.planning.validate_draft_chain(frozen, drafts)
        if not runtime.same_json(prior_full["content"], drafts[-1]["content"]):
            raise ValueError("b_route_repair_prior_content_changed")

        earlier = _prior_paid_calls(m, run_dir, state, frozen, calls, current, materials, _work, check_originals)
        final_binding, final_materials = _bind_paid_generation(m, runtime, drafts, earlier, _work)
        prior_gen_verified, prior_frame_full = _prior_repair_frame(
            m, runtime, root, state, frozen, drafts, final_binding, final_materials, prior_full,
            seen, _work, check_originals,
        )
        if issue.get("path") == "semantic-review":
            issues = _repair_review._prior_review_issues(
                m, runtime, state, frozen, materials, prior_full, earlier, prior_frame_full, prior_gen_verified,
            )
        else:
            issues = runtime.admission_machine(root, state, prior_full, check_originals=check_originals)
        if not any(runtime.same_json(row, issue) for row in issues):
            raise ValueError("b_route_repair_issue_not_original_host_finding")
    finally:
        seen.remove(identity)
