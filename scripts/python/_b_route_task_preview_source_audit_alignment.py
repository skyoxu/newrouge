"""Task preview source audit alignment."""

from __future__ import annotations


def _verify_preview_source_alignment(_owner, accounted_state, plan_manifest, plan_ledger, src_id, plan, plan_path, audit_path):
    audit_manifest = accounted_state["manifest"]
    audit_ledger = accounted_state["ledger"]

    if (
        audit_manifest.get("source_revision") != src_id["source_revision"]
        or audit_ledger.get("source_revision") != src_id["source_revision"]
        or plan_manifest.get("source_revision") != src_id["source_revision"]
        or plan_ledger.get("source_revision") != src_id["source_revision"]
    ):
        _owner._fail(
            _owner.codec.ReasonCode.REVISION_MISMATCH,
            owning_stage="3A",
            stage=_owner.codec.Stage.REFERENCE,
            entity_id=plan["plan_id"],
            expected={"plan_source_revision": src_id["source_revision"]},
            actual={
                "audit_manifest_revision": audit_manifest.get("source_revision"),
                "audit_ledger_revision": audit_ledger.get("source_revision"),
                "plan_manifest_revision": plan_manifest.get("source_revision"),
                "plan_ledger_revision": plan_ledger.get("source_revision"),
            },
            resume_ref=audit_path,
            path=plan_path,
        )

    expected_manifest_digest = src_id["source_manifest_digest"]
    if (
        audit_manifest.get("manifest_sha256") != expected_manifest_digest
        or audit_ledger.get("source_manifest_sha256") != expected_manifest_digest
        or plan_manifest.get("manifest_sha256") != expected_manifest_digest
        or plan_ledger.get("source_manifest_sha256") != expected_manifest_digest
    ):
        _owner._fail(
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
            owning_stage="3A",
            stage=_owner.codec.Stage.REFERENCE,
            entity_id=plan["plan_id"],
            expected={"source_manifest_digest": expected_manifest_digest},
            actual={
                "audit_manifest_sha256": audit_manifest.get("manifest_sha256"),
                "audit_ledger_source_manifest_sha256": audit_ledger.get("source_manifest_sha256"),
                "plan_manifest_sha256": plan_manifest.get("manifest_sha256"),
                "plan_ledger_source_manifest_sha256": plan_ledger.get("source_manifest_sha256"),
            },
            resume_ref=audit_path,
            path=plan_path,
        )

    if (
        _owner.codec.canonical_digest(audit_manifest.get("sources")) != _owner.codec.canonical_digest(plan_manifest.get("sources"))
        or _owner.codec.canonical_digest(audit_ledger.get("blocks")) != _owner.codec.canonical_digest(plan_ledger.get("blocks"))
    ):
        _owner._fail(
            _owner.codec.ReasonCode.INPUT_STALE,
            owning_stage="3A",
            stage=_owner.codec.Stage.REFERENCE,
            entity_id=plan["plan_id"],
            expected="3A audited manifest sources and ledger blocks match committed plan.source_identity",
            actual="source manifest or ledger content differs between 3A proof and 3B plan",
            resume_ref=audit_path,
            path=plan_path,
        )
    return expected_manifest_digest
