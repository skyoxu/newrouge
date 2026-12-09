"""Task compilation commit verification."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_task_compilation_commit_input_facts as _commit_input_facts


def commit_context(_owner, root: Path, *, operation_id: str):
    """Initial apply admission context for shared _b_route_commit.execute."""
    root = Path(root).resolve()
    envelope = _owner.journal.read_operation(root, operation_id=operation_id)
    _owner._require(
        envelope["schema_version"] == _owner.OPERATION_SCHEMA and envelope["state"] == "reserved",
        "reserved task_compilation operation",
        operation_id,
        _owner.codec.ReasonCode.CONFLICT,
        operation_id=operation_id,
    )
    request = envelope["frozen"]["request"]
    snapshot, checked_frozen = _owner.build(
        root, request, allocations=envelope["frozen"]["allocations"]
    )
    # Compare status-invariant structure: live status may have advanced before apply lock.
    _owner._require(
        checked_frozen["allocations"] == envelope["frozen"]["allocations"]
        and checked_frozen["scope_ids"] == envelope["frozen"]["scope_ids"]
        and checked_frozen["compilation"]["triplet_before_projections"]
        == envelope["frozen"]["compilation"]["triplet_before_projections"]
        and checked_frozen["compilation"]["triplet_after_projections"]
        == envelope["frozen"]["compilation"]["triplet_after_projections"]
        and checked_frozen["compilation"]["preview_digest"]
        == envelope["frozen"]["compilation"]["preview_digest"],
        "unchanged reserved task compilation semantics before apply freeze",
        operation_id,
        _owner.codec.ReasonCode.INPUT_STALE,
        operation_id=operation_id,
    )
    for frozen_t, checked_t in zip(envelope["frozen"]["targets"], checked_frozen["targets"]):
        _owner._require(
            frozen_t["path"] == checked_t["path"]
            and frozen_t["verification_mode"] == checked_t["verification_mode"],
            "same target sequence before apply freeze",
            frozen_t["path"],
            _owner.codec.ReasonCode.INPUT_STALE,
        )
        if frozen_t["verification_mode"] == "immutable_bytes":
            _owner._require(
                frozen_t["before_raw_digest"] == checked_t["before_raw_digest"]
                and frozen_t["after_raw_digest"] == checked_t["after_raw_digest"],
                "unchanged immutable formal targets before apply freeze",
                frozen_t["path"],
                _owner.codec.ReasonCode.INPUT_STALE,
            )
        else:
            _owner._require(
                frozen_t["before_projection_digest"] == checked_t["before_projection_digest"]
                and frozen_t["after_projection_digest"] == checked_t["after_projection_digest"],
                "unchanged triplet definition projection before apply freeze",
                frozen_t["path"],
                _owner.codec.ReasonCode.INPUT_STALE,
            )
    snapshot.verify()
    yield snapshot, envelope


def verify_saved(_owner, root: Path, envelope: dict[str, Any]) -> None:
    """Re-verify saved request inputs and 3A current proof during unfinished apply/verify/publish/recover."""
    root = Path(root).resolve()
    _owner.journal._operation_validate(root, envelope)
    request = envelope["frozen"]["request"]
    _owner.op_scope._legacy_pending(root, None)
    for key in ("audit_ref", "preview_ref", "protection_ref", "manifest_ref", "change_intents_ref"):
        ref = request.get(key)
        if ref is None:
            continue
        raw = _owner._read_bytes(root, ref["path"])
        _owner._require(
            _owner.codec.raw_digest(raw) == ref["raw_digest"],
            ref["raw_digest"],
            ref["path"],
            _owner.codec.ReasonCode.INPUT_STALE,
        )
    audit_obs = _owner.sources.Observations(root)
    audit_proof = _owner.source_audit.verify_current_proof(
        audit_obs, request["audit_ref"]["path"], scope_id=request["scope_id"]
    )
    audit_obs.verify()
    audit_report = audit_proof.get("report") if isinstance(audit_proof, dict) else None
    _owner._require(
        isinstance(audit_report, dict) and audit_report.get("planning_eligible") is True,
        "planning_eligible=True 3A source audit proof",
        audit_report.get("semantic_blockers") if isinstance(audit_report, dict) else audit_proof,
        _owner.codec.ReasonCode.INPUT_STALE,
        resume_ref=request["audit_ref"]["path"],
    )
    cfg_rel = str(_owner.chapter3_task_scope.CONFIG).replace("\\", "/")
    cfg_auth = next((ref for ref in envelope["frozen"]["authority_refs"] if ref["path"] == cfg_rel), None)
    cfg_raw = _owner._read_bytes(root, cfg_rel, optional=True)
    if cfg_auth is not None:
        _owner._require(
            cfg_raw is not None and _owner.codec.raw_digest(cfg_raw) == cfg_auth["raw_digest"],
            cfg_auth["raw_digest"],
            cfg_rel,
            _owner.codec.ReasonCode.INPUT_STALE,
            resume_ref=cfg_rel,
        )
    else:
        _owner._require(
            cfg_raw is None,
            "absent legacy A chapter3-task-scope.json matching prepared state",
            cfg_rel,
            _owner.codec.ReasonCode.INPUT_STALE,
            resume_ref=cfg_rel,
        )
    if cfg_raw is not None:
        preview_doc = _owner.codec.strict_json_loads(_owner._read_bytes(root, request["preview_ref"]["path"]))
        _owner._check_chapter3_task_scope(
            root,
            view_deltas=preview_doc["view_deltas"],
            allocations=envelope["frozen"]["allocations"],
        )


def verify_observations(_owner, root: Path, envelope: dict[str, Any], intent: dict[str, Any], *, facts, published: bool) -> None:
    """Verify frozen commit.json observations; after commit.json freeze, ANY triplet edit blocks."""
    from _b_route_commit import _catalog_frame, _classify_target, _decode, _digest, _read, _sealed_targets
    import _b_route_adoption_review as review

    root = Path(root).absolute()
    _owner._require(
        intent["policy_identity"] == review.policy_identity(),
        "same reviewed task compilation rules",
        "policy changed",
        _owner.codec.ReasonCode.INPUT_STALE,
    )
    sealed = _sealed_targets(intent)
    permitted = {
        str(root / path): (
            {row["after_digest"]} if published else {row["before_digest"], row["after_digest"]}
        )
        for path, row in sealed.items()
    }
    permitted[str(root / _owner.records.CATALOG_PATH)] = {_digest(_decode(intent["catalog_before"]))}
    if intent["catalog_after"] is not None:
        permitted[str(root / _owner.records.CATALOG_PATH)].add(_digest(_decode(intent["catalog_after"])))

    _commit_input_facts._verify_compilation_input_facts(_owner, root, envelope, intent, facts, permitted, _read, _digest)

    for target in envelope["frozen"]["targets"]:
        checked = _classify_target(root, target, sealed=sealed)
        if published:
            _owner._require(
                checked["state"] == "after",
                "all sealed targets in after state once published",
                target["path"],
                _owner.codec.ReasonCode.CONFLICT,
            )
        facts.file(str(root / target["path"]), checked["actual_raw_digest"])

    _commit_input_facts._verify_compilation_catalog_facts(_owner,
        root, envelope, intent, facts, published, _read, _decode, _digest, _catalog_frame,
    )
