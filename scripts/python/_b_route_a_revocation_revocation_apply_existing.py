"""Revocation apply existing."""

from __future__ import annotations

def _verify_existing_revocation_producer_and_intent(_owner, root_path, operation_id, existing, action):
    _owner._require(
        existing.get("schema_version") == _owner.OPERATION_SCHEMA
        and existing.get("frozen", {}).get("producer") == _owner.PRODUCER
        and existing.get("frozen", {}).get("request", {}).get("action") == action,
        {"schema_version": _owner.OPERATION_SCHEMA, "producer": _owner.PRODUCER, "action": action},
        {
            "schema_version": existing.get("schema_version"),
            "producer": existing.get("frozen", {}).get("producer"),
            "action": existing.get("frozen", {}).get("request", {}).get("action"),
        },
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )
    local_intent = _owner.commit.validate_local(root_path, existing)
    return local_intent


def _resume_existing_revocation_publication(
    _owner, root_path, operation_id, before_pointers, existing, action,
):
    live_pol_raw = _owner._read_bytes(root_path, _owner.POLICY_PATH)
    expected_after_dg = existing["frozen"]["targets"][0]["after_raw_digest"]
    _owner._require(
        live_pol_raw is not None and _owner.codec.raw_digest(live_pol_raw) == expected_after_dg,
        expected_after_dg,
        _owner.codec.raw_digest(live_pol_raw) if live_pol_raw is not None else None,
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=_owner.POLICY_PATH,
    )
    rec = _owner.commit.recover(root_path, operation_id=operation_id)
    completion = _owner.evaluate_story_5_10_completion(root_path)
    return {
        "schema_version": _owner.REPORT_SCHEMA,
        "mode": "apply",
        "ok": True,
        "action": action,
        "operation_id": operation_id,
        "revocation_status": "committed_noop",
        "applied": True,
        "published": bool(rec.get("published")),
        "noop": True,
        "reason_code": _owner.codec.ReasonCode.OK.value,
        "story_5_10_completed": bool(completion["story_5_10_completed"]),
        "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
        "story_5_10_status": completion["story_5_10_status"],
        "completion_truth": completion,
        "commit_result": rec,
        "diagnostics": [],
        "invariants": {
            **_owner.STATIC_SAFETY_INVARIANTS,
            "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
            "publish_pointer_mutated": _owner._pointer_snapshot(root_path) != before_pointers,
        },
    }


def _recover_pending_revocation_intent(_owner, root_path, operation_id, before_pointers, existing, action):
    if existing["state"] == "prepared":
        _owner.reserve(root_path, operation_id=operation_id)
    rec = _owner.commit.recover(root_path, operation_id=operation_id)
    completion = _owner.evaluate_story_5_10_completion(root_path)
    return {
        "schema_version": _owner.REPORT_SCHEMA,
        "mode": "apply",
        "ok": True,
        "action": action,
        "operation_id": operation_id,
        "revocation_status": (
            "policy_revoked_committed" if action == "revoke_a_write_compatibility" else "policy_compensation_committed"
        ),
        "applied": True,
        "published": bool(rec.get("published")),
        "noop": bool(rec.get("noop")),
        "reason_code": _owner.codec.ReasonCode.OK.value,
        "receipt_path": f"docs/planning/b-route/commits/{operation_id}.json",
        "commit_result": rec,
        "story_5_10_completed": bool(completion["story_5_10_completed"]),
        "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
        "story_5_10_status": completion["story_5_10_status"],
        "completion_truth": completion,
        "diagnostics": [],
        "invariants": {
            **_owner.STATIC_SAFETY_INVARIANTS,
            "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
            "publish_pointer_mutated": _owner._pointer_snapshot(root_path) != before_pointers,
        },
    }


def _report_published_revocation_noop(_owner, root_path, operation_id, before_pointers, action):
    completion = _owner.evaluate_story_5_10_completion(root_path)
    return {
        "schema_version": _owner.REPORT_SCHEMA,
        "mode": "apply",
        "ok": True,
        "action": action,
        "operation_id": operation_id,
        "revocation_status": "committed_noop",
        "applied": True,
        "published": True,
        "noop": True,
        "reason_code": _owner.codec.ReasonCode.OK.value,
        "receipt_path": f"docs/planning/b-route/commits/{operation_id}.json",
        "story_5_10_completed": bool(completion["story_5_10_completed"]),
        "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
        "story_5_10_status": completion["story_5_10_status"],
        "completion_truth": completion,
        "diagnostics": [],
        "invariants": {
            **_owner.STATIC_SAFETY_INVARIANTS,
            "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
            "publish_pointer_mutated": _owner._pointer_snapshot(root_path) != before_pointers,
        },
    }
