"""Revocation saved transition."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def commit_context(_owner, root: Path, *, operation_id: str):
    """Initial apply admission context for shared _b_route_commit.execute.

    Always re-verifies Story 5.9 A-exit eligibility in real time under shared
    business scope leases at the actual apply boundary (never trusting cached allow).
    """
    root = _owner.observability._validate_root(root)
    envelope = _owner.journal.read_operation(root, operation_id=operation_id)
    _owner._require(
        envelope["schema_version"] == _owner.OPERATION_SCHEMA
        and envelope.get("frozen", {}).get("producer") == _owner.PRODUCER
        and envelope["state"] == "reserved",
        "reserved a_revocation operation",
        operation_id,
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )
    _owner._reject_source_or_non_policy_targets(envelope["frozen"]["targets"], operation_id=operation_id)
    snapshot, checked_frozen = _owner.build(
        root,
        envelope["frozen"]["request"],
        read_operation_id=operation_id,
        gate_report=None,
        require_scope_leases=True,
    )
    _owner._require(
        checked_frozen["allocations"] == envelope["frozen"]["allocations"]
        and checked_frozen["scope_ids"] == envelope["frozen"]["scope_ids"]
        and checked_frozen["targets"] == envelope["frozen"]["targets"]
        and checked_frozen["revocation_meta"] == envelope["frozen"]["revocation_meta"],
        "unchanged reserved a_revocation semantics before apply freeze",
        operation_id,
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
    )
    snapshot.verify()
    yield snapshot, envelope


def verify_saved(_owner, root: Path, envelope: dict[str, Any]) -> None:
    """Re-verify saved a_revocation operation envelope during unfinished commit/recover."""
    root = _owner.observability._validate_root(root)
    _owner.journal._operation_validate(root, envelope)
    _owner.op_scope._legacy_pending(root, None)
    op_id = envelope.get("operation_id")
    _owner._require(
        envelope["schema_version"] == _owner.OPERATION_SCHEMA
        and envelope["frozen"]["producer"] == _owner.PRODUCER,
        _owner.OPERATION_SCHEMA,
        envelope["schema_version"],
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
        entity_id=op_id,
    )
    _owner._reject_source_or_non_policy_targets(
        envelope["frozen"]["targets"], operation_id=op_id,
    )
    target = envelope["frozen"]["targets"][0]
    live_pol_raw = _owner._read_bytes(root, _owner.POLICY_PATH)
    assert live_pol_raw is not None
    live_pol_dg = _owner.codec.raw_digest(live_pol_raw)
    _owner._require(
        live_pol_dg in (target["before_raw_digest"], target["after_raw_digest"]),
        [target["before_raw_digest"], target["after_raw_digest"]],
        live_pol_dg,
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=op_id,
        resume_ref=_owner.POLICY_PATH,
    )
    for ref in envelope["frozen"]["authority_refs"]:
        if ref["path"] in (_owner.CATALOG_PATH, _owner.POLICY_PATH):
            continue
        raw_auth = _owner._read_bytes(root, ref["path"], optional=False)
        assert raw_auth is not None
        _owner._require(
            _owner.codec.raw_digest(raw_auth) == ref["raw_digest"],
            ref["raw_digest"],
            _owner.codec.raw_digest(raw_auth),
            _owner.codec.ReasonCode.INPUT_STALE,
            entity_id=op_id,
            resume_ref=ref["path"],
        )
    if envelope["frozen"]["request"]["action"] == "revoke_a_write_compatibility":
        local_intent = _owner.commit.validate_local(root, envelope)
        inflight_before: dict[str, bytes] | None = None
        if local_intent is not None:
            inflight_before = {
                _owner.POLICY_PATH: _owner.base64.b64decode(local_intent["before_files"][_owner.POLICY_PATH], validate=True),
                _owner.CATALOG_PATH: _owner.base64.b64decode(local_intent["before_files"][_owner.CATALOG_PATH], validate=True),
            }
        _owner._verify_live_gate_for_revocation(
            root,
            operation_id=str(op_id),
            request=envelope["frozen"]["request"],
            read_operation_id=str(op_id),
            require_scope_leases=False,
            _inflight_before_candidates=inflight_before,
        )
