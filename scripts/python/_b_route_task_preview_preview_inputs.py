"""Task preview preview inputs."""

from __future__ import annotations


def _validate_preview_delta_inputs(
    _owner, result, root_path, obs, plan, plan_ref, protection_ref, manifest_ref,
    change_intents_ref, flows_by_id, ledger_blocks,
):
    dispositions = _owner._verify_plan_dispositions(plan, plan_ref["path"])
    result["requirement_accounting"] = {
        "authoritative_dispositions": dispositions["verifications"],
        "route_memberships": dispositions["route_memberships"],
        "shared_evidence": dispositions["shared_evidence"],
        "dispositions_summary": dispositions["dispositions_summary"],
    }

    # 4. Join current Taskmaster triplet via TaskJoinContext.
    triplet = _owner._load_triplet(obs)

    # 5. Optional protection archive, cumulative MVG manifest baseline, and explicit change-intents.
    result["protection"] = _owner._verify_optional_protection(root_path, obs, protection_ref)
    manifest_info = _owner._load_optional_manifest(obs, manifest_ref)
    if manifest_info is not None:
        result["manifest_baseline"] = {
            "path": manifest_info["path"],
            "raw_digest": manifest_info["raw_digest"],
            "canonical_digest": manifest_info["canonical_digest"],
            "flow_count": len(manifest_info["document"].get("flows", [])),
            "test_count": len(manifest_info["document"].get("tests", [])),
        }
    change_intents = _owner._validate_change_intents(
        obs,
        change_intents_ref,
        plan=plan,
        flows_by_id=flows_by_id,
        triplet=triplet,
        manifest_info=manifest_info,
        ledger_blocks=ledger_blocks,
    )
    return dispositions, triplet, manifest_info, change_intents
