"""Switch start materials."""

from __future__ import annotations

from typing import Any


def _read_switch_request_snapshot(_owner, root, request):
    root_path = _owner.Path(root).resolve()
    _owner.journal.validate_operation_request(request)
    _owner._require(
        request.get("schema_version") == _owner.REQUEST_SCHEMA and request.get("producer") == _owner.PRODUCER,
        _owner.REQUEST_SCHEMA,
        request.get("schema_version"),
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
        entity_id=request.get("operation_id"),
    )
    operation_id = request["operation_id"]
    action = request["action"]
    candidate_policy = request["candidate_policy"]
    _owner._require(
        _owner.codec.canonical_digest(candidate_policy) == request["candidate_policy_digest"],
        request["candidate_policy_digest"],
        _owner.codec.canonical_digest(candidate_policy),
        _owner.codec.ReasonCode.DIGEST_MISMATCH,
        entity_id=operation_id,
    )
    _owner._require(
        request["target_scope"] == _owner.TARGET_SCOPE and request["contract_version"] == _owner.CONTRACT_VERSION,
        {"target_scope": _owner.TARGET_SCOPE, "contract_version": _owner.CONTRACT_VERSION},
        {"target_scope": request["target_scope"], "contract_version": request["contract_version"]},
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
        entity_id=operation_id,
    )

    snapshot = _owner.adoption.Snapshot(root_path)
    task_join = _owner.adoption._task_context(snapshot)
    policy_raw = snapshot.read(_owner.POLICY_PATH)
    origins_raw = snapshot.read(_owner.ORIGINS_PATH)
    catalog_raw = snapshot.read(_owner.CATALOG_PATH)
    adr_raw = snapshot.read(_owner.ADR_0040_PATH)
    ev_raw = snapshot.read(_owner.REWARD_DUAL_PATH_EVIDENCE_PATH)
    return root_path, operation_id, action, candidate_policy, snapshot, task_join, policy_raw, origins_raw, catalog_raw, adr_raw, ev_raw


def _verify_switch_request_preimages_and_evidence(
    _owner, request, operation_id, policy_raw, origins_raw, catalog_raw, ev_raw,
):
    expected_before = request["expected_before"]
    _owner._require(
        _owner.codec.raw_digest(policy_raw) == expected_before["policy_raw_digest"],
        expected_before["policy_raw_digest"],
        _owner.codec.raw_digest(policy_raw),
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
        resume_ref=_owner.POLICY_PATH,
    )
    _owner._require(
        _owner.codec.raw_digest(origins_raw) == expected_before["origins_raw_digest"],
        expected_before["origins_raw_digest"],
        _owner.codec.raw_digest(origins_raw),
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
        resume_ref=_owner.ORIGINS_PATH,
    )
    _owner._require(
        _owner.codec.raw_digest(catalog_raw) == expected_before["catalog_raw_digest"],
        expected_before["catalog_raw_digest"],
        _owner.codec.raw_digest(catalog_raw),
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
        resume_ref=_owner.CATALOG_PATH,
    )

    prereq = request["prerequisites"]
    _owner._require(
        prereq["consumer_alignment_ok"] is True and prereq["e2e_recovery_ready"] is True,
        {"consumer_alignment_ok": True, "e2e_recovery_ready": True},
        prereq,
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )
    _owner._require(
        prereq["reward_dual_path_evidence_path"] == _owner.REWARD_DUAL_PATH_EVIDENCE_PATH
        and _owner.codec.raw_digest(ev_raw) == prereq["reward_dual_path_evidence_digest"],
        prereq["reward_dual_path_evidence_digest"],
        _owner.codec.raw_digest(ev_raw),
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
        resume_ref=_owner.REWARD_DUAL_PATH_EVIDENCE_PATH,
    )
    ev_doc = _owner.codec.strict_json_loads(ev_raw)
    ev_diags: list[dict[str, _owner.Any]] = []
    ev_real = _owner._check_real_windows_godot_evidence(ev_doc, ev_diags)
    _owner._require(
        ev_real["ok"] is True,
        "real Windows + Godot 4.5.1 + C# reward dual-path evidence",
        ev_diags or ev_real,
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=_owner.REWARD_DUAL_PATH_EVIDENCE_PATH,
    )
    return prereq


def _check_switch_candidate_policy_and_boundary(
    _owner, root_path, operation_id, candidate_policy, task_join, policy_raw, origins_raw, catalog_raw,
    read_operation_id,
):
    current_policy = _owner.codec.strict_json_loads(policy_raw)
    current_origins = _owner.codec.strict_json_loads(origins_raw)
    current_catalog = _owner.codec.strict_json_loads(catalog_raw)

    # Validate current committed bundle before applying policy transition
    with _owner.commit.read_operation_context(read_operation_id):
        _owner.records.published_bundle(root_path, catalog_raw=catalog_raw, task_join=task_join)

    # Validate candidate policy monotonicity and boundary preservation
    _owner._require(
        candidate_policy["policy_id"] == current_policy["policy_id"]
        and candidate_policy["policy_revision"] == current_policy["policy_revision"] + 1,
        {
            "policy_id": current_policy["policy_id"],
            "policy_revision": current_policy["policy_revision"] + 1,
        },
        {
            "policy_id": candidate_policy["policy_id"],
            "policy_revision": candidate_policy["policy_revision"],
        },
        _owner.codec.ReasonCode.REVISION_MISMATCH,
        entity_id=operation_id,
        resume_ref=_owner.POLICY_PATH,
    )
    _owner._require(
        candidate_policy["frozen_a_refs"] == current_policy["frozen_a_refs"],
        "preserved policy.frozen_a_refs",
        "frozen_a_refs_changed",
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=_owner.POLICY_PATH,
    )
    sb = candidate_policy["switch_boundary"]
    _owner._require(
        sb["a_write_allowed"] is True
        and list(sb["allowed_a_operations"]) == list(_owner.ALLOWED_A_OPERATIONS),
        {"a_write_allowed": True, "allowed_a_operations": list(_owner.ALLOWED_A_OPERATIONS)},
        sb,
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=_owner.POLICY_PATH,
    )

    binding_digest = _owner.compute_rehearsal_binding_digest(
        candidate_policy,
        target_scope=_owner.TARGET_SCOPE,
        contract_version=_owner.CONTRACT_VERSION,
    )

    is_rehearsal = root_path in _owner._ACTIVE_REHEARSAL_ROOTS
    return current_origins, sb, binding_digest, is_rehearsal
