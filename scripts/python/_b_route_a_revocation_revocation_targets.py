"""Revocation targets."""

from __future__ import annotations

def _build_revocation_target_and_authority_refs(
    _owner, operation_id, action, candidate_policy, snapshot, policy_raw, origins_raw, catalog_raw,
    current_origins, sb,
):
    preserved_b_task_ids = sorted(
        row["task_id"]
        for row in current_origins.get("tasks", [])
        if isinstance(row, dict) and type(row.get("task_id")) is int
    )
    _owner._require(
        all(tid in preserved_b_task_ids for tid in _owner.EXPECTED_B_TASK_IDS),
        list(_owner.EXPECTED_B_TASK_IDS),
        preserved_b_task_ids,
        _owner.codec.ReasonCode.MAPPING_MISMATCH,
        entity_id=operation_id,
        resume_ref=_owner.ORIGINS_PATH,
    )

    after_policy_raw = _owner.projection.serialized(candidate_policy)
    target = {
        "path": _owner.POLICY_PATH,
        "schema_version": _owner.CONTRACT_VERSION,
        "before_raw_digest": _owner.codec.raw_digest(policy_raw),
        "after_payload": _owner.deepcopy(candidate_policy),
        "after_raw_digest": _owner.codec.raw_digest(after_policy_raw),
        "verification_mode": "immutable_bytes",
    }
    _owner._reject_source_or_non_policy_targets([target], operation_id=operation_id)

    authority_refs_map: dict[str, tuple[str, str]] = {
        _owner.CATALOG_PATH: ("newrouge.b-route-catalog.v1", _owner.codec.raw_digest(catalog_raw)),
        _owner.ORIGINS_PATH: ("newrouge.b-route-origins.v1", _owner.codec.raw_digest(origins_raw)),
    }
    allow_opt_logs = action != "revoke_a_write_compatibility"
    for auth_ref in sb.get("authority_refs", []):
        for fentry in auth_ref.get("files", []):
            fpath = fentry["path"]
            fraw = snapshot.read(fpath, optional=(allow_opt_logs and fpath.startswith("logs/")))
            if fraw is not None:
                _owner._require(
                    _owner.codec.raw_digest(fraw) == fentry["raw_digest"],
                    fentry["raw_digest"],
                    _owner.codec.raw_digest(fraw),
                    _owner.codec.ReasonCode.INPUT_STALE,
                    entity_id=operation_id,
                    resume_ref=fpath,
                )
                sv = (
                    "newrouge.adr-markdown.v1"
                    if fpath.endswith(".md")
                    else (
                        "newrouge.b-route-reward-dual-path-evidence.v1"
                        if fpath == _owner.REWARD_DUAL_PATH_EVIDENCE_PATH
                        else _owner.a_exit_gate.CLOSURE_PROOF_SCHEMA
                    )
                )
                authority_refs_map[fpath] = (sv, fentry["raw_digest"])
    return preserved_b_task_ids, after_policy_raw, target, authority_refs_map, allow_opt_logs


def _complete_revocation_scope_and_prior_gate_refs(
    _owner, root_path, request, operation_id, candidate_policy, snapshot, catalog_raw, authority_refs_map,
    allow_opt_logs,
):
    for fref in candidate_policy.get("frozen_a_refs", []):
        for fentry in fref.get("files", []):
            fpath = fentry["path"]
            fraw = snapshot.read(fpath, optional=(allow_opt_logs and fpath.startswith("logs/")))
            if fraw is not None:
                _owner._require(
                    _owner.codec.raw_digest(fraw) == fentry["raw_digest"],
                    fentry["raw_digest"],
                    _owner.codec.raw_digest(fraw),
                    _owner.codec.ReasonCode.INPUT_STALE,
                    entity_id=operation_id,
                    resume_ref=fpath,
                )
                authority_refs_map[fpath] = ("newrouge.b-route-frozen-a-snapshot.v1", fentry["raw_digest"])

    prior_ref = request["gate_binding"].get("prior_eligibility_ref")
    prior_dg = request["gate_binding"].get("prior_eligibility_digest")
    if prior_ref is not None:
        prior_raw = snapshot.read(prior_ref)
        _owner._require(
            prior_dg is not None and _owner.codec.raw_digest(prior_raw) == prior_dg,
            prior_dg,
            _owner.codec.raw_digest(prior_raw),
            _owner.codec.ReasonCode.INPUT_STALE,
            entity_id=operation_id,
            resume_ref=prior_ref,
        )
        authority_refs_map[prior_ref] = (_owner.a_exit_gate.SCHEMA_VERSION, prior_dg)

    applicable_lease_scopes = sorted(_owner.a_exit_gate._lease_scopes(root_path))
    policy_scopes = set(_owner._policy_scope_ids())
    current_cat_doc = _owner.codec.strict_json_loads(catalog_raw)
    existing_non_policy_heads = {
        head["scope_id"]
        for head in current_cat_doc.get("scope_heads", [])
        if isinstance(head, dict)
        and type(head.get("scope_id")) is str
        and head["scope_id"] not in policy_scopes
    }
    scope_ids = sorted((policy_scopes | set(applicable_lease_scopes)) - existing_non_policy_heads)
    for head in current_cat_doc.get("scope_heads", []):
        if isinstance(head, dict) and head.get("scope_id") in scope_ids:
            rref = head.get("receipt_ref") or {}
            rpath = rref.get("path")
            if type(rpath) is str and rpath not in authority_refs_map:
                rraw = snapshot.read(rpath)
                authority_refs_map[rpath] = ("newrouge.b-route-commit.v1", _owner.codec.raw_digest(rraw))
    return applicable_lease_scopes, scope_ids
