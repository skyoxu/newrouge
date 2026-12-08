"""Task preview source audit proof."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_task_preview_source_audit_alignment as _source_audit_alignment


def _verify_preview_current_proof(_owner, obs, audit_obs, audit_path, scope_id):
    proof = _owner.source_audit.verify_current_proof(audit_obs, audit_path, scope_id=scope_id)
    audit_obs.verify()
    _owner._mirror_audit_observations(obs, audit_obs)

    report = proof["report"]
    if report.get("planning_eligible") is not True:
        _owner._fail(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            owning_stage="3A",
            stage=_owner.codec.Stage.CONTENT,
            entity_id=scope_id,
            expected="3A audit report planning_eligible=true (real_model, zero semantic_blockers)",
            actual={
                "planning_eligible": report.get("planning_eligible"),
                "evidence_class": report.get("evidence_class"),
                "semantic_blockers": report.get("semantic_blockers"),
            },
            resume_ref=audit_path,
            path=audit_path,
        )

    accounted_ref = audit_obs.json(proof["prefix"] + "/proof.json")["accounted_ref"]
    accounted_state, _accounted_report = _owner.sources.load_accounted(audit_obs, accounted_ref)
    _owner._mirror_audit_observations(obs, audit_obs)
    return report, accounted_state


def _observe_preview_plan_source_identity(_owner, plan, obs, audit_path):
    src_id = plan["source_identity"]
    manifest_ref = src_id["manifest_ref"]
    ledger_ref = src_id["ledger_ref"]

    # Observe and verify every OwnedFile in plan.source_identity.
    for ref_name, owned_ref in (("manifest_ref", manifest_ref), ("ledger_ref", ledger_ref)):
        for file_entry in owned_ref["files"]:
            raw = obs.read(file_entry["path"])
            actual_digest = _owner.codec.raw_digest(raw)
            if actual_digest != file_entry["raw_digest"]:
                _owner._fail(
                    _owner.codec.ReasonCode.DIGEST_MISMATCH,
                    owning_stage="3A",
                    stage=_owner.codec.Stage.REFERENCE,
                    entity_id=file_entry["path"],
                    expected={"ref": ref_name, "raw_digest": file_entry["raw_digest"]},
                    actual={"ref": ref_name, "raw_digest": actual_digest},
                    resume_ref=audit_path,
                    path=file_entry["path"],
                )

    plan_manifest_path = manifest_ref["ref"].partition("#")[0]
    plan_ledger_path = ledger_ref["ref"].partition("#")[0]
    plan_manifest = obs.json(plan_manifest_path)
    plan_ledger = obs.json(plan_ledger_path)
    return src_id, manifest_ref, ledger_ref, plan_manifest, plan_ledger


def _verify_3a_and_source_identity(
    _owner, root: Path, obs: preflight.Observations, *, audit_ref: str, scope_id: str,
    plan: dict[str, Any], plan_path: str,
) -> tuple[sources.Observations, dict[str, Any]]:
    audit_path = _owner.preflight.path(audit_ref)
    audit_obs = _owner.sources.Observations(root)
    try:
        report, accounted_state = _verify_preview_current_proof(_owner, obs, audit_obs, audit_path, scope_id)
        src_id, manifest_ref, ledger_ref, plan_manifest, plan_ledger = _observe_preview_plan_source_identity(_owner,
            plan, obs, audit_path,
        )
        expected_manifest_digest = _source_audit_alignment._verify_preview_source_alignment(_owner,
            accounted_state, plan_manifest, plan_ledger, src_id, plan, plan_path, audit_path,
        )

        return audit_obs, {
            "audit_ref": audit_path,
            "scope_id": scope_id,
            "planning_eligible": True,
            "evidence_class": report.get("evidence_class"),
            "source_revision": src_id["source_revision"],
            "source_manifest_digest": expected_manifest_digest,
            "input_identity": report.get("input_identity"),
            "manifest_ref": manifest_ref,
            "ledger_ref": ledger_ref,
            "ledger_blocks": {row["block_id"]: row for row in plan_ledger.get("blocks", []) if isinstance(row, dict) and "block_id" in row},
        }
    except _owner.codec.CodecError as error:
        _owner._mirror_audit_observations(obs, audit_obs, ignore_errors=True)
        tagged = _owner._tag_diagnostic(error.diagnostic, owning_stage="3A", entity_id=scope_id, resume_ref=audit_path, path=audit_path)
        raise _owner.codec.CodecError(
            _owner.codec.Diagnostic(
                error.diagnostic.reason_code,
                error.diagnostic.stage or _owner.codec.Stage.CONTENT,
                tagged["entity_id"],
                tagged["expected"],
                tagged["actual"],
                tagged["resume_ref"],
            )
        ) from error
    except (OSError, ValueError, KeyError, TypeError) as error:
        _owner._mirror_audit_observations(obs, audit_obs, ignore_errors=True)
        _owner._fail(
            _owner.codec.ReasonCode.INPUT_STALE,
            owning_stage="3A",
            stage=_owner.codec.Stage.CONTENT,
            entity_id=scope_id,
            expected="valid current 3A source audit proof and plan.source_identity alignment",
            actual=f"{type(error).__name__}: {error}",
            resume_ref=audit_path,
            path=audit_path,
        )
