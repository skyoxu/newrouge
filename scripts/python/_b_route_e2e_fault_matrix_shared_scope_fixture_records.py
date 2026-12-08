"""Shared scope fixture records."""

from __future__ import annotations

from typing import Any


def _seed_shared_scope_source_set(_owner, source_root, root):
    _owner._copy_repo_schemas_and_adr(source_root, root)
    _owner._git(root, "init", "-q")
    _owner._git(root, "config", "user.email", "e2e@example.invalid")
    _owner._git(root, "config", "user.name", "E2E")
    _owner._put_bytes(root, ".gitignore", "logs/\n")

    gdd_s1 = _owner._put_bytes(root, "docs/gdd/scope1.md", "# Scope 1\n\nShared task baseline.\n")
    gdd_s2 = _owner._put_bytes(root, "docs/gdd/scope2.md", "# Scope 2\n\nSecond scope joining shared task.\n")
    gdd_s3 = _owner._put_bytes(root, "docs/gdd/scope3.md", "# Scope 3\n\nUnrelated scope.\n")
    other_v_raw = _owner._put_bytes(root, "docs/testing/nonflow-static-rule.md", "# Static Rule\n\nDeterministic check.\n")
    contract_1 = _owner._put_bytes(root, "Game.Core/Contracts/E2E/Scope1Contract.cs", "public sealed class Scope1Contract { public int V = 1; }\n")
    contract_3 = _owner._put_bytes(root, "Game.Core/Contracts/E2E/Scope3Contract.cs", "public sealed class Scope3Contract { public int V = 1; }\n")
    _owner._put_bytes(root, "Game.Core.Tests/E2E/Scope1Tests.cs", "public class Scope1Tests { [Fact] public void Ok() {} }\n")
    _owner._put_bytes(root, "Game.Core.Tests/E2E/Scope3Tests.cs", "public class Scope3Tests { [Fact] public void Ok() {} }\n")

    def _source_artifacts(tag: str, gdd_rel: str, gdd_raw: bytes, blk_id: str) -> dict[str, Any]:
        dg = _owner.codec.raw_digest(gdd_raw)
        m_rel = f"docs/planning/sources/{tag}-manifest.json"
        l_rel = f"docs/planning/sources/{tag}-ledger.json"
        p_rel = f"docs/planning/sources/{tag}-proof.json"
        m_raw = _owner._put_json(root, m_rel, {
            "schema_version": "chapter3.source-manifest.v1",
            "source_revision": f"{tag}-rev-1",
            "manifest_sha256": dg,
            "sources": [{"path": gdd_rel, "raw_digest": dg}],
        })
        l_raw = _owner._put_json(root, l_rel, {
            "schema_version": "chapter3.source-blocks.v1",
            "source_revision": f"{tag}-rev-1",
            "source_manifest_sha256": dg,
            "blocks": [{"block_id": blk_id, "path": gdd_rel}],
        })
        p_raw = _owner._put_json(root, p_rel, {"schema_version": "e2e.proof.v1", "verdict": "approved"})
        return {
            "gdd_rel": gdd_rel, "gdd_raw": gdd_raw, "gdd_dg": dg,
            "source_revision": f"{tag}-rev-1",
            "m_rel": m_rel, "m_raw": m_raw,
            "l_rel": l_rel, "l_raw": l_raw,
            "p_rel": p_rel, "p_raw": p_raw,
            "blk_id": blk_id,
        }

    src1 = _source_artifacts("s1", "docs/gdd/scope1.md", gdd_s1, "BLK-S1")
    src2 = _source_artifacts("s2", "docs/gdd/scope2.md", gdd_s2, "BLK-S2")
    src3 = _source_artifacts("s3", "docs/gdd/scope3.md", gdd_s3, "BLK-S3")
    return other_v_raw, contract_1, contract_3, src1, src2, src3


def _write_shared_scope_mvg_manifest(_owner, root, mvg_rel):
    mvg_raw = _owner._put_json(root, mvg_rel, {
        "schema_version": "newrouge.mvg-integration.v1", "mvg_id": "e2e-shared",
        "coverage": {
            "mode": "full", "scope_id": "e2e-shared",
            "required_flow_ids": ["flow-s1", "flow-s3", "flow-s-base"],
            "blocking_task_ids": [],
            "excluded_claims": ["Manual playtest checks require explicit signoff"],
        },
        "flows": [
            {
                "id": "flow-s1", "outcome": "Scope 1 flow passes",
                "task_ids": [101],
                "requirement_ids": ["REQ-S1"],
                "source_paths": ["Game.Core/Contracts/E2E/Scope1Contract.cs"],
                "test_ids": ["t-s1"],
                "handoffs": [{
                    "producer_task": 101,
                    "consumer_task": 101,
                    "owner_task": 101,
                    "contract_ref": "Game.Core/Contracts/E2E/Scope1Contract.cs",
                    "behavior": "Scope 1 contract handoff",
                    "test_ids": ["t-s1"],
                }],
            },
            {
                "id": "flow-s3",
                "outcome": "Scope 3 flow passes",
                "task_ids": [301],
                "requirement_ids": ["REQ-S3"],
                "source_paths": ["Game.Core/Contracts/E2E/Scope3Contract.cs"],
                "test_ids": ["t-s3"],
                "handoffs": [{
                    "producer_task": 301,
                    "consumer_task": 301,
                    "owner_task": 301,
                    "contract_ref": "Game.Core/Contracts/E2E/Scope3Contract.cs",
                    "behavior": "Scope 3 contract handoff",
                    "test_ids": ["t-s3"],
                }],
            },
            {
                "id": "flow-s-base",
                "outcome": "Baseline third flow for full MVG mode",
                "task_ids": [301],
                "requirement_ids": ["REQ-S3"],
                "source_paths": ["Game.Core/Contracts/E2E/Scope3Contract.cs"],
                "test_ids": ["t-s3"],
                "handoffs": [{
                    "producer_task": 301,
                    "consumer_task": 301,
                    "owner_task": 301,
                    "contract_ref": "Game.Core/Contracts/E2E/Scope3Contract.cs",
                    "behavior": "Baseline third flow handoff",
                    "test_ids": ["t-s3"],
                }],
            },
        ],
        "tests": [
            {
                "id": "t-s1",
                "kind": "dotnet",
                "state": "implemented",
                "evidence_level": "domain-integration",
                "path": "Game.Core.Tests/E2E/Scope1Tests.cs",
                "selector": "Scope1Tests",
                "min_tests": 1,
            },
            {
                "id": "t-s3",
                "kind": "dotnet",
                "state": "implemented",
                "evidence_level": "domain-integration",
                "path": "Game.Core.Tests/E2E/Scope3Tests.cs",
                "selector": "Scope3Tests",
                "min_tests": 1,
            },
        ],
    })
    return mvg_raw


def _write_shared_scope_task_views(_owner, root):
    _owner._put_json(root, ".taskmaster/tasks/tasks.json", {
        "master": {
            "tasks": [
                {"id": 101, "title": "Shared Multi-Scope Task", "status": "in-progress", "dependencies": []},
                {"id": 200, "title": "Dedicated Integration Owner Task", "status": "in-progress", "dependencies": []},
                {"id": 301, "title": "Unrelated Scope3 Task", "status": "in-progress", "dependencies": []},
                {"id": 401, "title": "Legal Non-Flow Static Task", "status": "done", "dependencies": []},
            ]
        }
    })
    _owner._put_json(root, ".taskmaster/tasks/tasks_back.json", [
        {"id": "NG-0101", "taskmaster_id": 101, "title": "Shared Multi-Scope Task", "status": "in-progress", "contractRefs": ["Game.Core/Contracts/E2E/Scope1Contract.cs"], "test_refs": ["Game.Core.Tests/E2E/Scope1Tests.cs"], "acceptance": ["Scope 1 baseline Refs: Game.Core.Tests/E2E/Scope1Tests.cs"]},
        {"id": "NG-0200", "taskmaster_id": 200, "title": "Dedicated Integration Owner Task", "status": "in-progress", "contractRefs": [], "test_refs": [], "acceptance": ["Integration owner"]},
        {"id": "NG-0301", "taskmaster_id": 301, "title": "Unrelated Scope3 Task", "status": "in-progress", "contractRefs": ["Game.Core/Contracts/E2E/Scope3Contract.cs"], "test_refs": ["Game.Core.Tests/E2E/Scope3Tests.cs"], "acceptance": ["Scope 3 baseline Refs: Game.Core.Tests/E2E/Scope3Tests.cs"]},
        {"id": "NG-0401", "taskmaster_id": 401, "title": "Legal Non-Flow Static Task", "status": "done", "contractRefs": [], "test_refs": [], "acceptance": ["Static verification Refs: docs/testing/nonflow-static-rule.md"]},
    ])
    _owner._put_json(root, ".taskmaster/tasks/tasks_gameplay.json", [])


def _create_shared_scope_plan_builder(_owner, root, ov_owned):
    def _build_flow_plan(plan_id: str, flow_id: str, req_id: str, src: dict[str, Any], *, nonflow: bool = False) -> tuple[str, bytes, dict[str, Any]]:
        if nonflow:
            rv = [{
                "requirement_id": req_id, "disposition": "other_verification",
                "flow_id": None, "sink_id": "sink:static-rule",
                "verification_ref": "docs/testing/nonflow-static-rule.md",
                "authority_ref": None, "rationale": "Static audit rule without fake flow.", "evidence_ids": [],
            }]
            flows = []
            memberships = []
            app_list = [{
                "requirement_id": req_id, "disposition": "other_verification",
                "rationale": "Static audit rule without fake flow.",
                "other_verification_refs": [_owner.copy.deepcopy(ov_owned)],
            }]
            ev_refs = [_owner.copy.deepcopy(ov_owned)]
        else:
            rv = [{
                "requirement_id": req_id, "disposition": "flow",
                "flow_id": flow_id, "sink_id": None,
                "verification_ref": None, "authority_ref": None,
                "rationale": f"Verified by {flow_id}.", "evidence_ids": [],
            }]
            flows = [{
                "id": flow_id, "requirement_ids": [req_id],
                "entry": f"enter:{flow_id}", "entry_condition": f"ready:{flow_id}", "success_end": f"done:{flow_id}",
                "branches": [
                    {"kind": "failure", "rationale": "Fail.", "description": "Abort."},
                    {"kind": "cancel", "rationale": "Cancel.", "description": "Return."},
                    {"kind": "return", "rationale": "Return.", "description": "Exit."},
                ],
                "handoffs": [], "state_owners": [],
                "parts": _owner._four_parts(domain=True, adapter=True, binding=True, scene=False),
                "observable_result": f"observed:{flow_id}",
                "verification_targets": [f"mvg:{flow_id}"], "loops": [],
            }]
            memberships = [{"requirement_id": req_id, "flow_id": flow_id, "observable_role": "primary"}]
            app_list = [{"requirement_id": req_id, "disposition": "flow", "rationale": f"Verified by {flow_id}.", "other_verification_refs": []}]
            ev_refs = []
        doc = {
            "schema_version": "newrouge.b-route-plan.v1",
            "plan_id": plan_id,
            "revision": 1,
            "source_identity": {
                "manifest_ref": _owner._owned_ref("source_manifest", src["m_rel"], [(src["m_rel"], src["m_raw"])]),
                "ledger_ref": _owner._owned_ref("source_ledger", src["l_rel"], [(src["l_rel"], src["l_raw"])]),
                "source_revision": src["source_revision"],
                "source_manifest_digest": src["gdd_dg"],
            },
            "requirements": [{
                "requirement_id": req_id,
                "source_block_ids": [src["blk_id"]],
                "acceptance_intent": f"Deliver {req_id}.",
                "non_task_sinks": ["sink:static-rule"] if nonflow else [],
            }],
            "definitions": {"flows": flows, "commands": [], "states": []},
            "logical_references": [],
            "requirement_verification": rv,
            "requirement_route_memberships": memberships,
            "requirement_evidence": [],
            "evidence_source_refs": ev_refs,
            "coverage_table": [{k: v for k, v in r.items() if k != "evidence_ids"} for r in rv],
            "applicability": app_list,
            "adoption_proof_refs": [_owner._owned_ref("planning_proof", src["p_rel"], [(src["p_rel"], src["p_raw"])])],
            "lineage": {"previous_plan_ref": None, "change_summary": f"Committed {plan_id}.", "identity_alignment": []},
        }
        rel = f"docs/planning/b-route/plans/{plan_id}/1.json"
        raw = _owner._put_json(root, rel, doc)
        return rel, raw, _owner._typed_ref(rel, "newrouge.b-route-plan.v1", plan_id, 1, raw)
    return _build_flow_plan


def _create_shared_scope_binding_builder(_owner, root, mvg_owned, ov_owned):
    def _build_binding(
        plan_id: str,
        plan_ref: dict[str, Any],
        task_id: int,
        biz_id: str,
        req_id: str,
        flow_id: str | None,
        *,
        contract_rel: str | None = None,
        contract_raw: bytes | None = None,
        test_id: str | None = None,
        nonflow: bool = False,
    ) -> tuple[str, bytes, dict[str, Any]]:
        obl_id = f"OBL-{plan_id}-1"
        s5_meta = {
            "stage": "5",
            "category": "current_new",
            "task_ids": [task_id],
            "newly_assigned_task_ids": [],
            "manifest_flow_ids": [] if nonflow else [flow_id],
            "non_catalog_flow_ids": [],
            "out_of_scope_future_flow_ids": [],
            "planned_test_ids": [],
            "has_new_obligation": False,
            "requires_reverification_on_done": False,
            "dedup_key": f"{plan_id}:{obl_id}",
        }
        s4_meta = {"stage": "4", "task_ids": [task_id], "test_ids": [test_id] if test_id else []}
        contract_bindings = []
        if contract_rel and contract_raw is not None:
            contract_bindings.append({
                "contract_ref": _owner._owned_ref("contract", contract_rel, [(contract_rel, contract_raw)]),
                "flow_ids": [flow_id] if flow_id else [],
                "task_ids": [task_id],
            })
        doc = {
            "schema_version": "newrouge.b-route-binding.v1",
            "plan_id": plan_id,
            "plan_ref": plan_ref,
            "binding_revision": 1,
            "stage": "5",
            "parts": _owner._four_parts(domain=True, adapter=not nonflow, binding=not nonflow, scene=False),
            "manifest_refs": [] if nonflow else [_owner.copy.deepcopy(mvg_owned)],
            "other_verification_refs": [_owner.copy.deepcopy(ov_owned)] if nonflow else [],
            "task_mappings": [{
                "task_id": task_id,
                "view_refs": [{"view": "back", "business_id": biz_id}],
                "requirement_ids": [req_id],
                "flow_ids": [] if nonflow else [flow_id],
                "part_kinds": ["domain_rules"],
                "roles": ["producer", "consumer"] if not nonflow else ["producer"],
                "obligation_ids": [obl_id],
            }],
            "implementation_objects": [],
            "obligations": [{
                "id": obl_id,
                "requirement_ids": [req_id],
                "flow_ids": [] if nonflow else [flow_id],
                "test_ids": [test_id] if test_id else [],
                "responsibility": _owner._stage5_resp(f"Obligation for {plan_id}.", s5_meta, s4_meta),
                "verification_refs": [_owner.copy.deepcopy(ov_owned)] if nonflow else [_owner.copy.deepcopy(mvg_owned)],
            }],
        }
        rel = f"docs/planning/b-route/bindings/{plan_id}/1.json"
        raw = _owner._put_json(root, rel, doc)
        return rel, raw, _owner._typed_ref(rel, "newrouge.b-route-binding.v1", plan_id, 1, raw)
    return _build_binding
