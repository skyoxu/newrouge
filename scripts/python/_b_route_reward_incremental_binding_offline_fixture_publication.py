"""Offline fixture publication."""

from __future__ import annotations

def _write_offline_reward_plan(
    _owner, wroot, plan_id, block_ids, manifest_rel, ledger_rel, manifest_raw, ledger_raw, manifest_doc,
    proof_raw,
):
    req_id = "RQ-probe0001"
    flow_id = "FLOW-probe0001"
    plan_doc = {
        "schema_version": "newrouge.b-route-plan.v1",
        "plan_id": plan_id,
        "revision": 1,
        "lineage": {"previous_plan_ref": None, "change_summary": "Probe 3B plan.", "identity_alignment": []},
        "source_identity": {
            "manifest_ref": {"owner": "source_manifest", "ref": manifest_rel, "files": [{"path": manifest_rel, "raw_digest": _owner.codec.raw_digest(manifest_raw)}]},
            "ledger_ref": {"owner": "source_ledger", "ref": ledger_rel, "files": [{"path": ledger_rel, "raw_digest": _owner.codec.raw_digest(ledger_raw)}]},
            "source_revision": manifest_doc["source_revision"],
            "source_manifest_digest": manifest_doc["manifest_sha256"],
        },
        "requirements": [{
            "requirement_id": req_id,
            "source_block_ids": block_ids,
            "acceptance_intent": "Verify confirm command writes once.",
            "non_task_sinks": [],
            "prior_requirement_ids": ["FR-T0001"],
        }],
        "definitions": {
            "flows": [{
                "id": flow_id,
                "requirement_ids": [req_id],
                "entry": "combat_win",
                "entry_condition": "player_won_combat",
                "success_end": "map_ready",
                "branches": [
                    {"kind": "failure", "rationale": "Failure branch.", "description": "Reject invalid index."},
                    {"kind": "cancel", "rationale": "Cancel branch.", "description": "Skip reward."},
                    {"kind": "return", "rationale": "Return branch.", "description": "Return to map."},
                ],
                "handoffs": [{
                    "id": f"ho:{flow_id}",
                    "responsibility": "Deliver selected reward to run state.",
                    "state_uses": [],
                    "result": "reward_applied",
                }],
                "state_owners": [],
                "parts": [
                    {"kind": "domain_rules", "applicability": "applicable", "rationale": "Core command.", "responsibilities": ["Implement confirm command."]},
                    {"kind": "csharp_adapter", "applicability": "not_applicable", "rationale": "Core slice.", "responsibilities": []},
                    {"kind": "binding", "applicability": "not_applicable", "rationale": "Reuse contract.", "responsibilities": []},
                    {"kind": "scene", "applicability": "not_applicable", "rationale": "No scene delta.", "responsibilities": []},
                ],
                "observable_result": "Single writeback.",
                "verification_targets": ["Game.Core.Tests/ProbeTests.cs"],
                "loops": [],
            }],
            "commands": [],
            "states": [],
        },
        "logical_references": [],
        "requirement_verification": [{"requirement_id": req_id, "disposition": "flow", "flow_id": flow_id, "rationale": "Verified on flow.", "sink_id": None, "verification_ref": None, "authority_ref": None, "evidence_ids": []}],
        "requirement_route_memberships": [{"requirement_id": req_id, "flow_id": flow_id, "observable_role": "Confirm command."}],
        "requirement_evidence": [],
        "evidence_source_refs": [],
        "coverage_table": [{"requirement_id": req_id, "disposition": "flow", "flow_id": flow_id, "rationale": "Verified on flow.", "sink_id": None, "verification_ref": None, "authority_ref": None}],
        "applicability": [{"requirement_id": req_id, "disposition": "flow", "rationale": "Verified on flow.", "other_verification_refs": []}],
        "adoption_proof_refs": [{"owner": "planning_proof", "ref": "logs/ci/adopt-proof.json", "files": [{"path": "logs/ci/adopt-proof.json", "raw_digest": _owner.codec.raw_digest(proof_raw)}]}],
    }
    plan_rel = f"docs/planning/b-route/plans/{plan_id}/1.json"
    plan_raw = _owner.commit_projection.serialized(plan_doc)
    _owner._write_temp_file(wroot, plan_rel, plan_raw)
    plan_ref = _owner.commit_projection.reference(plan_rel, plan_raw)
    return req_id, flow_id, plan_rel, plan_raw, plan_ref


def _write_offline_policy_and_origins(_owner, wroot, auth_note_raw, adr_raw):
    policy_doc = {
        "schema_version": "newrouge.b-route-policy.v1",
        "policy_id": "policy",
        "policy_revision": 1,
        "switch_boundary": {
            "default_route": "A",
            "a_write_allowed": True,
            "allowed_a_operations": ["run-single-task-chapter6"],
            "authority_refs": [{"owner": "authority", "ref": "docs/workflows/auth.md", "files": [{"path": "docs/workflows/auth.md", "raw_digest": _owner.codec.raw_digest(auth_note_raw)}]}],
        },
        "frozen_a_refs": [{"owner": "frozen_a_inventory", "ref": "docs/adr/ADR-0004-probe.md", "files": [{"path": "docs/adr/ADR-0004-probe.md", "raw_digest": _owner.codec.raw_digest(adr_raw)}]}],
    }
    policy_raw = _owner.commit_projection.serialized(policy_doc)
    _owner._write_temp_file(wroot, _owner.POLICY_PATH, policy_raw)
    policy_ref = _owner.commit_projection.reference(_owner.POLICY_PATH, policy_raw)

    origins_doc = {
        "schema_version": "newrouge.b-route-origins.v1",
        "origins_id": "task-origins",
        "revision": 1,
        "tasks": [],
        "frozen_legacy_refs": [],
    }
    origins_raw = _owner.commit_projection.serialized(origins_doc)
    _owner._write_temp_file(wroot, _owner.ORIGINS_PATH, origins_raw)
    origins_ref = _owner.commit_projection.reference(_owner.ORIGINS_PATH, origins_raw)
    return policy_raw, policy_ref, origins_raw, origins_ref


def _write_offline_commit_and_catalog(
    _owner, wroot, scope_id, manifest_rel, ledger_rel, manifest_raw, ledger_raw, auth_note_raw, adr_raw,
    proof_raw, flow_id, plan_rel, plan_raw, plan_ref, policy_raw, policy_ref, origins_raw, origins_ref,
):
    rcpt_doc = {
        "schema_version": "newrouge.b-route-commit.v1",
        "operation_id": "OP-probe-adopt",
        "revision": 1,
        "operation_digest": _owner.codec.canonical_digest({"op": "OP-probe-adopt"}),
        "scopes": [scope_id],
        "authority": [
            {"path": p, "before_digest": _owner.codec.raw_digest(b), "after_digest": _owner.codec.raw_digest(b)}
            for p, b in [
                ("docs/workflows/auth.md", auth_note_raw),
                ("docs/adr/ADR-0004-probe.md", adr_raw),
                (manifest_rel, manifest_raw),
                (ledger_rel, ledger_raw),
                ("logs/ci/adopt-proof.json", proof_raw),
            ]
        ],
        "targets": [
            {"path": p, "before_digest": None, "after_digest": _owner.codec.raw_digest(b), "verification_mode": "immutable_bytes", "codec_version": None, "projection_digest": _owner.codec.raw_digest(b)}
            for p, b in [(_owner.POLICY_PATH, policy_raw), (_owner.ORIGINS_PATH, origins_raw), (plan_rel, plan_raw)]
        ],
        "plan_refs": [plan_ref],
        "binding_refs": [],
        "resolved_definitions": [],
        "result": {"target_paths": [_owner.POLICY_PATH, _owner.ORIGINS_PATH, plan_rel], "scope_ids": [scope_id]},
    }
    rcpt_rel = "docs/planning/b-route/commits/OP-probe-adopt.json"
    rcpt_raw = _owner.commit_projection.serialized(rcpt_doc)
    _owner._write_temp_file(wroot, rcpt_rel, rcpt_raw)
    rcpt_ref = _owner.commit_projection.reference(rcpt_rel, rcpt_raw)

    cat_doc = {
        "schema_version": "newrouge.b-route-catalog.v1",
        "catalog_id": "catalog",
        "revision": 1,
        "policy_ref": policy_ref,
        "origins_ref": origins_ref,
        "scope_heads": [{"scope_id": scope_id, "plan_refs": [plan_ref], "binding_refs": [], "receipt_ref": rcpt_ref}],
        "definition_owners": [{"kind": "flow", "definition_id": flow_id, "plan_ref": plan_ref}],
        "task_index": [],
    }
    _owner._write_temp_file(wroot, _owner.CATALOG_PATH, _owner.commit_projection.serialized(cat_doc))
