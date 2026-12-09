"""Clone fixture."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _seed_probe_repository_authority(_owner, tmp_root, source_root):
    adr_rel = _owner.task_resolver.ADR_0040
    adr_raw = _owner._put_file(tmp_root, adr_rel, _owner._safe_read_bytes(source_root, adr_rel, allow_logs=False))

    schemas_dir, schemas_err = _owner._safe_dir_ready(source_root, "docs/planning/b-route/schemas")
    if schemas_err is not None:
        raise ValueError(f"Unsafe schemas directory: {schemas_err['actual']}")
    if schemas_dir is not None:
        for schema_file in sorted(schemas_dir.glob("*.schema.json")):
            rel_s = f"docs/planning/b-route/schemas/{schema_file.name}"
            _owner._put_file(tmp_root, rel_s, _owner._safe_read_bytes(source_root, rel_s, allow_logs=False))
    excl_rel = "knowledge/policies/source-exclusions.v1.json"
    excl_ok, _, _ = _owner._safe_existing_file(source_root, excl_rel, allow_logs=False)
    if excl_ok:
        _owner._put_file(tmp_root, excl_rel, _owner._safe_read_bytes(source_root, excl_rel, allow_logs=False))
    return adr_rel, adr_raw, excl_rel


def _seed_probe_registered_sources(_owner, tmp_root):
    gdd_rel = "docs/gdd/probe-domain.md"
    gdd_raw = _owner._put_file(tmp_root, gdd_rel, "# Probe Domain\n\nDeterministic probe source.\n")
    other_v_rel = "docs/testing/probe-static-check.md"
    other_v_raw = _owner._put_file(tmp_root, other_v_rel, "# Probe Static Verification\n\nDeterministic non-flow rule.\n")
    manifest_rel = "docs/planning/sources/probe-manifest.json"
    ledger_rel = "docs/planning/sources/probe-ledger.json"
    proof_rel = "docs/planning/sources/probe-proof.json"
    gdd_dg = _owner.codec.raw_digest(gdd_raw)
    manifest_raw = _owner._put_file(tmp_root, manifest_rel, _owner._encoded_json({
        "schema_version": "chapter3.source-manifest.v1",
        "source_revision": "probe-rev-1",
        "manifest_sha256": gdd_dg,
        "sources": [{"path": gdd_rel, "raw_digest": gdd_dg}],
    }))
    ledger_raw = _owner._put_file(tmp_root, ledger_rel, _owner._encoded_json({
        "schema_version": "chapter3.source-blocks.v1",
        "source_revision": "probe-rev-1",
        "source_manifest_sha256": gdd_dg,
        "blocks": [
            {"block_id": "BLK-P-1", "path": gdd_rel},
            {"block_id": "BLK-P-2", "path": gdd_rel},
            {"block_id": "BLK-P-NF", "path": gdd_rel},
        ],
    }))
    proof_raw = _owner._put_file(tmp_root, proof_rel, _owner._encoded_json({"schema_version": "probe.proof.v1", "verdict": "approved"}))

    m_ref = _owner._owned_ref("source_manifest", manifest_rel, [(manifest_rel, manifest_raw)])
    l_ref = _owner._owned_ref("source_ledger", ledger_rel, [(ledger_rel, ledger_raw)])
    p_ref = _owner._owned_ref("planning_proof", proof_rel, [(proof_rel, proof_raw)])
    ov_ref = _owner._owned_ref("other_verification", other_v_rel, [(other_v_rel, other_v_raw)])
    src_ref = _owner._owned_ref("authority", gdd_rel, [(gdd_rel, gdd_raw)])
    return other_v_rel, manifest_rel, ledger_rel, proof_rel, gdd_dg, manifest_raw, ledger_raw, proof_raw, m_ref, l_ref, p_ref, ov_ref, src_ref


def _seed_probe_task_views(_owner, tmp_root, frozen_a_scope_ids):
    master_tasks = [
        {"id": 101, "title": "Shared Probe Task", "status": "pending", "dependencies": []},
        {"id": 201, "title": "Frozen A Probe Task", "status": "pending", "dependencies": []},
        {"id": 202, "title": "Unregistered Task", "status": "pending", "dependencies": []},
    ]
    back_tasks = [
        {"id": "NG-0101", "taskmaster_id": 101, "title": "Shared Probe Task", "status": "pending"},
        {"id": "NG-0201", "taskmaster_id": 201, "title": "Frozen A Probe Task", "status": "pending"},
        {"id": "NG-0202", "taskmaster_id": 202, "title": "Unregistered Task", "status": "pending"},
    ]
    _owner._put_file(tmp_root, _owner.task_resolver.TRIPLET["master"], _owner._encoded_json({"master": {"tasks": master_tasks}}))
    _owner._put_file(tmp_root, _owner.task_resolver.TRIPLET["back"], _owner._encoded_json(back_tasks))
    _owner._put_file(tmp_root, _owner.task_resolver.TRIPLET["gameplay"], _owner._encoded_json([]))

    frozen_a_refs: list[dict[str, _owner.Any]] = []
    if frozen_a_scope_ids:
        scope_rel = _owner.task_resolver.CHAPTER3_TASK_SCOPE
        scope_raw = _owner._put_file(tmp_root, scope_rel, _owner._encoded_json({
            "schema_version": "chapter3.task-scope.v1",
            "mode": "reconcile-existing-only",
            "master_path": _owner.task_resolver.TRIPLET["master"],
            "expected_master_task_count": len(master_tasks),
            "allowed_numeric_task_ids": list(frozen_a_scope_ids),
        }))
        frozen_a_refs.append(_owner._owned_ref("authority", scope_rel, [(scope_rel, scope_raw)]))
    return frozen_a_refs


def _define_probe_plan_builder(_owner, other_v_rel, gdd_dg, m_ref, l_ref, p_ref, ov_ref):
    def _make_plan(plan_id: str, flow_id: str, req_id: str, blk_id: str, *, with_non_flow: bool = False) -> dict[str, Any]:
        reqs = [{
            "requirement_id": req_id,
            "source_block_ids": [blk_id],
            "acceptance_intent": f"Deliver {req_id}.",
            "non_task_sinks": [],
        }]
        rv = [{
            "requirement_id": req_id,
            "disposition": "flow",
            "flow_id": flow_id,
            "rationale": f"Covered by {flow_id}.",
            "sink_id": None,
            "verification_ref": None,
            "authority_ref": None,
            "evidence_ids": [],
        }]
        ev_refs: list[dict[str, _owner.Any]] = []
        app = [{
            "requirement_id": req_id,
            "disposition": "flow",
            "rationale": f"Covered by {flow_id}.",
            "other_verification_refs": [],
        }]
        if with_non_flow:
            reqs.append({
                "requirement_id": "REQ-NONFLOW-PROBE",
                "source_block_ids": ["BLK-P-NF"],
                "acceptance_intent": "Static non-flow invariant.",
                "non_task_sinks": ["static-probe-check"],
            })
            rv.append({
                "requirement_id": "REQ-NONFLOW-PROBE",
                "disposition": "other_verification",
                "flow_id": None,
                "rationale": "Verified by deterministic static check.",
                "sink_id": "static-probe-check",
                "verification_ref": other_v_rel,
                "authority_ref": None,
                "evidence_ids": [],
            })
            ev_refs.append(ov_ref)
            app.append({
                "requirement_id": "REQ-NONFLOW-PROBE",
                "disposition": "other_verification",
                "rationale": "Verified by deterministic static check.",
                "other_verification_refs": [ov_ref],
            })
        return {
            "schema_version": "newrouge.b-route-plan.v1",
            "plan_id": plan_id,
            "revision": 1,
            "source_identity": {
                "manifest_ref": m_ref,
                "ledger_ref": l_ref,
                "source_revision": "probe-rev-1",
                "source_manifest_digest": gdd_dg,
            },
            "requirements": reqs,
            "definitions": {"flows": [_owner._probe_flow(flow_id, [req_id])], "commands": [], "states": []},
            "logical_references": [],
            "requirement_verification": rv,
            "requirement_route_memberships": [{"requirement_id": req_id, "flow_id": flow_id, "observable_role": "primary"}],
            "requirement_evidence": [],
            "evidence_source_refs": ev_refs,
            "coverage_table": [{k: v for k, v in row.items() if k != "evidence_ids"} for row in rv],
            "applicability": app,
            "adoption_proof_refs": [p_ref],
            "lineage": {"previous_plan_ref": None, "change_summary": f"Probe {plan_id}.", "identity_alignment": []},
        }
    return _make_plan


def _seed_probe_policy(
    _owner, adr_rel, adr_raw, tmp_root, frozen_a_refs, _make_plan, include_non_flow_req,
    multi_plan_shared_task,
):
    plans_spec: list[tuple[str, dict[str, _owner.Any]]] = [
        ("docs/planning/b-route/plans/plan-alpha/1.json",
         _make_plan("plan-alpha", "flow-alpha", "REQ-ALPHA-1", "BLK-P-1", with_non_flow=include_non_flow_req)),
    ]
    if multi_plan_shared_task:
        plans_spec.append((
            "docs/planning/b-route/plans/plan-beta/1.json",
            _make_plan("plan-beta", "flow-beta", "REQ-BETA-1", "BLK-P-2", with_non_flow=False),
        ))

    policy_doc = {
        "schema_version": "newrouge.b-route-policy.v1",
        "policy_id": "policy-probe",
        "policy_revision": 1,
        "switch_boundary": {
            "default_route": "A",
            "a_write_allowed": True,
            "allowed_a_operations": ["implement", "resume", "route"],
            "authority_refs": [_owner._owned_ref("adr", adr_rel, [(adr_rel, adr_raw)])],
        },
        "frozen_a_refs": frozen_a_refs,
    }
    policy_raw = _owner._put_file(tmp_root, _owner.task_resolver.POLICY_PATH, _owner._encoded_json(policy_doc))
    policy_ref = _owner._typed_ref(_owner.task_resolver.POLICY_PATH, "newrouge.b-route-policy.v1", "policy-probe", 1, policy_raw)
    return plans_spec, policy_doc, policy_raw, policy_ref


def _seed_probe_plans_and_bindings(
    _owner, tmp_root, ov_ref, plans_spec, include_non_flow_req, include_task_bindings,
):
    plan_refs: dict[str, dict[str, _owner.Any]] = {}
    plan_raws: dict[str, bytes] = {}
    definition_owners: list[dict[str, _owner.Any]] = []
    for rel, pdoc in plans_spec:
        raw = _owner._put_file(tmp_root, rel, _owner._encoded_json(pdoc))
        plan_raws[rel] = raw
        pref = _owner._typed_ref(rel, "newrouge.b-route-plan.v1", pdoc["plan_id"], 1, raw)
        plan_refs[rel] = pref
        for flow in pdoc["definitions"]["flows"]:
            definition_owners.append({"kind": "flow", "definition_id": flow["id"], "plan_ref": pref})

    binding_refs: dict[str, dict[str, _owner.Any]] = {}
    binding_raws: dict[str, bytes] = {}
    if include_task_bindings:
        for rel, pdoc in plans_spec:
            pid = pdoc["plan_id"]
            fid = pdoc["definitions"]["flows"][0]["id"]
            rid = pdoc["requirements"][0]["requirement_id"]
            brel = f"docs/planning/b-route/bindings/{pid}/1.json"
            bdoc = {
                "schema_version": "newrouge.b-route-binding.v1",
                "plan_id": pid,
                "binding_revision": 1,
                "plan_ref": plan_refs[rel],
                "stage": "3C",
                "task_mappings": [{
                    "task_id": 101,
                    "view_refs": [{"view": "back", "business_id": "NG-0101"}],
                    "requirement_ids": [rid],
                    "flow_ids": [fid],
                    "part_kinds": ["domain_rules"],
                    "roles": ["producer"],
                    "obligation_ids": [],
                }],
                "parts": _owner._probe_four_parts(),
                "implementation_objects": [],
                "obligations": [],
                "manifest_refs": [],
                "other_verification_refs": [ov_ref] if (pid == "plan-alpha" and include_non_flow_req) else [],
            }
            braw = _owner._put_file(tmp_root, brel, _owner._encoded_json(bdoc))
            binding_raws[brel] = braw
            binding_refs[brel] = _owner._typed_ref(brel, "newrouge.b-route-binding.v1", pid, 1, braw)
    return plan_refs, plan_raws, definition_owners, binding_refs, binding_raws


def _seed_probe_origins_and_target_images(
    _owner, tmp_root, src_ref, policy_raw, plan_refs, plan_raws, binding_refs, binding_raws,
    include_task_bindings,
):
    origins_tasks = (
        [{
            "task_id": 101,
            "source_refs": [src_ref],
            "plan_refs": list(plan_refs.values()),
            "binding_refs": list(binding_refs.values()),
        }]
        if include_task_bindings
        else []
    )
    origins_doc = {
        "schema_version": "newrouge.b-route-origins.v1",
        "origins_id": "task-origins",
        "revision": 1,
        "tasks": origins_tasks,
        "frozen_legacy_refs": [],
    }
    origins_raw = _owner._put_file(tmp_root, _owner.task_resolver.ORIGINS_PATH, _owner._encoded_json(origins_doc))
    origins_ref = _owner._typed_ref(_owner.task_resolver.ORIGINS_PATH, "newrouge.b-route-origins.v1", "task-origins", 1, origins_raw)

    targets = []
    for rel, raw in [
        (_owner.task_resolver.POLICY_PATH, policy_raw),
        (_owner.task_resolver.ORIGINS_PATH, origins_raw),
        *plan_raws.items(),
        *binding_raws.items(),
    ]:
        dg = _owner.codec.raw_digest(raw)
        targets.append({
            "path": rel,
            "before_digest": None,
            "after_digest": dg,
            "projection_digest": dg,
            "verification_mode": "immutable_bytes",
            "codec_version": None,
        })
    return origins_tasks, origins_ref, targets


def _seed_probe_receipt(
    _owner, tmp_root, manifest_rel, ledger_rel, proof_rel, manifest_raw, ledger_raw, proof_raw,
    plan_refs, binding_refs, targets,
):
    op_id = "op-probe-alignment-001"
    receipt_rel = f"docs/planning/b-route/commits/{op_id}.json"
    receipt_doc = {
        "schema_version": "newrouge.b-route-commit.v1",
        "operation_id": op_id,
        "revision": 1,
        "operation_digest": _owner.codec.canonical_digest({"op": op_id}),
        "scopes": ["scope-probe"],
        "authority": [
            {"path": manifest_rel, "before_digest": _owner.codec.raw_digest(manifest_raw), "after_digest": _owner.codec.raw_digest(manifest_raw)},
            {"path": ledger_rel, "before_digest": _owner.codec.raw_digest(ledger_raw), "after_digest": _owner.codec.raw_digest(ledger_raw)},
            {"path": proof_rel, "before_digest": _owner.codec.raw_digest(proof_raw), "after_digest": _owner.codec.raw_digest(proof_raw)},
        ],
        "targets": targets,
        "plan_refs": list(plan_refs.values()),
        "binding_refs": list(binding_refs.values()),
        "resolved_definitions": [],
        "result": {"target_paths": [row["path"] for row in targets], "scope_ids": ["scope-probe"]},
    }
    receipt_raw = _owner._put_file(tmp_root, receipt_rel, _owner._encoded_json(receipt_doc))
    receipt_ref = _owner._typed_ref(receipt_rel, "newrouge.b-route-commit.v1", op_id, 1, receipt_raw)
    return receipt_rel, receipt_ref


def _seed_probe_catalog(
    _owner, tmp_root, manifest_rel, plans_spec, policy_doc, policy_ref, plan_refs, definition_owners,
    binding_refs, origins_tasks, origins_ref, receipt_rel, receipt_ref,
):
    catalog_doc = {
        "schema_version": "newrouge.b-route-catalog.v1",
        "catalog_id": "catalog",
        "revision": 1,
        "policy_ref": policy_ref,
        "origins_ref": origins_ref,
        "scope_heads": [{
            "scope_id": "scope-probe",
            "plan_refs": list(plan_refs.values()),
            "binding_refs": list(binding_refs.values()),
            "receipt_ref": receipt_ref,
        }],
        "definition_owners": definition_owners,
        "task_index": [
            {"task_id": row["task_id"], "plan_refs": row["plan_refs"], "binding_refs": row["binding_refs"]}
            for row in origins_tasks
        ],
    }
    catalog_raw = _owner._put_file(tmp_root, _owner.task_resolver.CATALOG_PATH, _owner._encoded_json(catalog_doc))
    return {
        "plans": plans_spec,
        "plan_refs": plan_refs,
        "binding_refs": binding_refs,
        "policy_doc": policy_doc,
        "catalog_doc": catalog_doc,
        "catalog_raw": catalog_raw,
        "receipt_ref": receipt_ref,
        "receipt_rel": receipt_rel,
        "manifest_rel": manifest_rel,
    }


def _build_minimal_committed_b_repo(_owner, tmp_root: Path, source_root: Path, *, include_task_bindings: bool, multi_plan_shared_task: bool, include_non_flow_req: bool, frozen_a_scope_ids: list[int] | None) -> dict[str, Any]:
    """Materialize a minimal schema-valid committed B-route repo (zero logs/** needed)."""
    adr_rel, adr_raw, excl_rel = _seed_probe_repository_authority(_owner, tmp_root, source_root)

    other_v_rel, manifest_rel, ledger_rel, proof_rel, gdd_dg, manifest_raw, ledger_raw, proof_raw, m_ref, l_ref, p_ref, ov_ref, src_ref = _seed_probe_registered_sources(
        _owner, tmp_root,
    )

    frozen_a_refs = _seed_probe_task_views(_owner, tmp_root, frozen_a_scope_ids)

    _make_plan = _define_probe_plan_builder(_owner, other_v_rel, gdd_dg, m_ref, l_ref, p_ref, ov_ref)

    plans_spec, policy_doc, policy_raw, policy_ref = _seed_probe_policy(
        _owner, adr_rel, adr_raw, tmp_root, frozen_a_refs, _make_plan, include_non_flow_req,
        multi_plan_shared_task,
    )

    plan_refs, plan_raws, definition_owners, binding_refs, binding_raws = _seed_probe_plans_and_bindings(
        _owner, tmp_root, ov_ref, plans_spec, include_non_flow_req, include_task_bindings,
    )

    origins_tasks, origins_ref, targets = _seed_probe_origins_and_target_images(
        _owner, tmp_root, src_ref, policy_raw, plan_refs, plan_raws, binding_refs, binding_raws,
        include_task_bindings,
    )

    receipt_rel, receipt_ref = _seed_probe_receipt(
        _owner, tmp_root, manifest_rel, ledger_rel, proof_rel, manifest_raw, ledger_raw, proof_raw,
        plan_refs, binding_refs, targets,
    )

    return _seed_probe_catalog(
        _owner, tmp_root, manifest_rel, plans_spec, policy_doc, policy_ref, plan_refs, definition_owners,
        binding_refs, origins_tasks, origins_ref, receipt_rel, receipt_ref,
    )


def _validate_probe_bundle(_owner, tmp_root: Path) -> records.BundleValidation:
    bundle_map = {
        p.relative_to(tmp_root).as_posix(): p.read_bytes()
        for p in (tmp_root / "docs/planning/b-route").rglob("*.json")
        if "schemas/" not in p.relative_to(tmp_root).as_posix()
    }
    task_join = _owner.records.TaskJoinContext(
        master=_owner.codec.strict_json_loads((tmp_root / _owner.task_resolver.TRIPLET["master"]).read_bytes()),
        back=_owner.codec.strict_json_loads((tmp_root / _owner.task_resolver.TRIPLET["back"]).read_bytes()),
        gameplay=_owner.codec.strict_json_loads((tmp_root / _owner.task_resolver.TRIPLET["gameplay"]).read_bytes()),
    )
    return _owner.records.validate_bundle(bundle_map, root=tmp_root, task_join=task_join)
