"""Mvg synthesis recovery original synthesis evidence."""

from __future__ import annotations


def _verify_original(_owner, root, run, state, append):
    """Execute existing native owners, not a diagnosis file or synthetic approval."""
    import _b_route_planning_runtime as runtime
    from _mvg_capability_selection import candidate_artifacts
    frozen = runtime.frozen_input(root, state)
    scopes = runtime.scopes(state, run / "analysis-input")
    accepted = runtime.seed(state, run / "analysis-input")
    _owner.require(_owner.same(accepted, append["accepted"]), "original_seed_changed")
    admission = state["capability_selection"]["current"]["admissions"]["candidate-1"]
    candidate_artifacts(root, run, state, scopes, 0, accepted, [], admission, check_originals=True)
    _owner.require(len(frozen["transport"]["batches"]) == 1, "original_single_batch_changed")
    drafts, bindings = [], []
    for index in (5, 6):
        row = state["capability_selection"]["calls"][index]
        binding = runtime.verify_reserved_call(run, row)
        material = runtime.bound_materials(binding, state, frozen)
        draft = runtime.decode_generation_output(frozen, material, runtime.verify_call(binding))
        draft_ref = _owner.WORKSPACE + f"/capability-append/c{index - 4}/canonical-draft.json"
        _owner.require(_owner.same(draft, _owner.read(run, draft_ref)), "original_canonical_draft_changed")
        expected_root = _owner.json_request(runtime, frozen, drafts, index == 5, state)
        _owner.require(material["phase"] == "generation" and material["slot"] == "candidate-2"
                and material["generation"] == material["execution"] == material["lineage_context"] == 1
                and material["prior_candidate"] is material["repair_issue"] is None
                and _owner.same(material["root_request"], expected_root) and _owner.same(material["accepted_seed"], accepted)
                and material["lineage_identity"] == runtime.lineage_identity(state, accepted, "candidate-2", 1, 1, 1),
                "original_complete_request_changed")
        drafts.append(draft)
        bindings.append(binding)
        runtime.planning.validate_draft_chain(frozen, drafts)
    proposal = _owner._candidate(runtime, frozen, drafts)
    errors = list(runtime.candidate.schemas.validator(runtime.candidate.SCHEMA, auxiliary=True).iter_errors(proposal))
    _owner.require(bool(errors) and all("/" + "/".join(map(str, error.absolute_path)) == _owner.REJECTION_POINTER
            and error.validator in {"pattern", "minLength"} for error in errors), "different_or_missing_schema_rejection")
    row = drafts[-1]["content"]["evidence_source_refs"][0]["files"][0]
    expected_digest = frozen["inputs"]["dependencies"]["files"][row["path"]]
    _owner.require(_owner.re.fullmatch(r"sha256:[0-9a-f]{64}", expected_digest) is not None
            and expected_digest != row["raw_digest"], "original_authoritative_source_digest_missing")
    rejection = {"json_pointer": _owner.REJECTION_POINTER, "source_path": row["path"],
                 "observed_raw_digest": row["raw_digest"], "expected_raw_digest": expected_digest}
    rejection["structural_observations"] = _owner.graph_observations(drafts[-1])
    _owner.require([row["entity_id"] for row in rejection["structural_observations"]] == ["profile-to-harness"],
            "known_original_graph_observation_changed")
    return frozen, drafts, bindings, rejection


def json_request(_owner, runtime, frozen, drafts, batch, state):
    return _owner.codec.strict_json_loads(runtime.request_attempt(frozen, batch=1 if batch else None,
        drafts=drafts, delivery=runtime.wire_delivery(state))["payload"].encode("utf-8"))
