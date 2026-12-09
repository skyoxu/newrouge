"""Switch lifecycle checks."""

from __future__ import annotations

def _verify_switch_rehearsal_approval(
    _owner, request, operation_id, snapshot, prereq, sb, binding_digest, is_rehearsal,
):
    _owner._require(
        sb["default_route"] == "B",
        "default_route == 'B' for switch_default_to_b",
        sb["default_route"],
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=_owner.POLICY_PATH,
    )
    _owner._require(
        request.get("compensates") is None,
        "compensates must be null for switch_default_to_b",
        request.get("compensates"),
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=_owner.POLICY_PATH,
    )
    # Non-rehearsal live switch MUST bind a non-null verified rehearsal receipt!
    reh_ref = prereq.get("rehearsal_receipt_ref")
    reh_dg = prereq.get("rehearsal_receipt_digest")
    if not is_rehearsal:
        _owner._require(
            reh_ref is not None and reh_dg is not None,
            "non-null verified rehearsal_receipt_ref and rehearsal_receipt_digest for non-rehearsal switch_default_to_b",
            {"rehearsal_receipt_ref": reh_ref, "rehearsal_receipt_digest": reh_dg},
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            entity_id=operation_id,
            resume_ref=_owner.POLICY_PATH,
        )
    if reh_ref is not None:
        reh_raw = snapshot.read(reh_ref)
        _owner._require(
            reh_dg is not None and _owner.codec.raw_digest(reh_raw) == reh_dg,
            reh_dg,
            _owner.codec.raw_digest(reh_raw),
            _owner.codec.ReasonCode.INPUT_STALE,
            entity_id=operation_id,
            resume_ref=reh_ref,
        )
        reh_doc = _owner.codec.strict_json_loads(reh_raw)
        _owner._require(
            isinstance(reh_doc, dict)
            and reh_doc.get("schema_version") == _owner.REHEARSAL_RECEIPT_SCHEMA
            and reh_doc.get("ok") is True
            and reh_doc.get("rehearsal_binding_digest") == binding_digest
            and reh_doc.get("target_scope") == _owner.TARGET_SCOPE
            and reh_doc.get("contract_version") == _owner.CONTRACT_VERSION
            and reh_doc.get("compensation_preserved_post_edits") is True
            and reh_doc.get("compensation_preserved_task_status") is True
            and reh_doc.get("compensation_preserved_b_origins") is True,
            {"rehearsal_binding_digest": binding_digest, "ok": True},
            {
                "rehearsal_binding_digest": None if not isinstance(reh_doc, dict) else reh_doc.get("rehearsal_binding_digest"),
                "ok": None if not isinstance(reh_doc, dict) else reh_doc.get("ok"),
            },
            _owner.codec.ReasonCode.INPUT_STALE,
            entity_id=operation_id,
            resume_ref=reh_ref,
        )


def _verify_prior_switch_compensation_identity(_owner, request, operation_id, snapshot, sb):
    _owner._require(
        sb["default_route"] == "A",
        "default_route == 'A' for compensate_policy_switch",
        sb["default_route"],
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=_owner.POLICY_PATH,
    )
    comp = request.get("compensates")
    _owner._require(
        isinstance(comp, dict)
        and type(comp.get("operation_id")) is str
        and bool(comp.get("operation_id"))
        and comp.get("operation_id") != operation_id,
        "valid compensates relation referencing prior switch operation",
        comp,
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )
    prior_op_id = comp["operation_id"]
    _owner.codec.validate_business_id(prior_op_id)
    prior_commit_rel = f"docs/planning/b-route/commits/{prior_op_id}.json"
    prior_commit_raw = snapshot.read(prior_commit_rel)
    prior_vr = _owner.records.validate_record(prior_commit_raw, path=prior_commit_rel)
    _owner._require(
        prior_vr.ok,
        "schema-valid prior commit receipt for compensation",
        None if prior_vr.ok else prior_vr.diagnostic.to_dict(),
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=prior_commit_rel,
    )
    prior_commit_doc = _owner.codec.strict_json_loads(prior_commit_raw)
    _owner._require(
        isinstance(prior_commit_doc, dict)
        and prior_commit_doc.get("operation_id") == prior_op_id
        and _owner.TARGET_SCOPE in (prior_commit_doc.get("scopes") or [])
        and any(
            isinstance(t, dict) and t.get("path") == _owner.POLICY_PATH
            for t in (prior_commit_doc.get("targets") or [])
        ),
        "prior policy:default commit receipt matching compensates.operation_id",
        {"operation_id": prior_op_id, "scopes": None if not isinstance(prior_commit_doc, dict) else prior_commit_doc.get("scopes")},
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=prior_commit_rel,
    )
    _owner._require(
        comp.get("frozen_digest") == prior_commit_doc.get("operation_digest"),
        prior_commit_doc.get("operation_digest"),
        comp.get("frozen_digest"),
        _owner.codec.ReasonCode.DIGEST_MISMATCH,
        entity_id=operation_id,
        resume_ref=prior_commit_rel,
    )
    prior_op_rel = _owner.journal._operation_ref(prior_op_id)
    return comp, prior_op_id, prior_commit_rel, prior_commit_raw, prior_commit_doc, prior_op_rel


def _verify_archived_compensation_policy_image(
    _owner, root_path, operation_id, comp, prior_op_id, prior_commit_rel, prior_commit_raw,
    prior_commit_doc, prior_op_rel,
):
    if (root_path / prior_op_rel).is_file():
        prior_op = _owner.journal.read_operation(root_path, operation_id=prior_op_id)
        _owner._require(
            prior_op.get("schema_version") == _owner.OPERATION_SCHEMA
            and prior_op.get("frozen_digest") == prior_commit_doc.get("operation_digest")
            and comp == _owner._relation_for(prior_op),
            _owner._relation_for(prior_op) if prior_op.get("schema_version") == _owner.OPERATION_SCHEMA else _owner.OPERATION_SCHEMA,
            comp,
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
            entity_id=operation_id,
            resume_ref=prior_op_rel,
        )
    else:
        expected_effects = _owner.codec.canonical_digest(prior_commit_doc["targets"])
        expected_req_dg = _owner.codec.raw_digest(prior_commit_raw)
        _owner._require(
            comp.get("effects_digest") == expected_effects
            and comp.get("request_raw_digest") == expected_req_dg,
            {"effects_digest": expected_effects, "request_raw_digest": expected_req_dg},
            {"effects_digest": comp.get("effects_digest"), "request_raw_digest": comp.get("request_raw_digest")},
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
            entity_id=operation_id,
            resume_ref=prior_commit_rel,
        )
