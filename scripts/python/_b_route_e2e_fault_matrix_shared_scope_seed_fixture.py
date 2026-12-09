"""Shared scope seed fixture."""

from __future__ import annotations

from _b_route_e2e_fault_matrix_shared_scope_fixture_records import _create_shared_scope_binding_builder
from _b_route_e2e_fault_matrix_shared_scope_fixture_records import _create_shared_scope_plan_builder
from _b_route_e2e_fault_matrix_shared_scope_fixture_records import _seed_shared_scope_source_set
from _b_route_e2e_fault_matrix_shared_scope_fixture_records import _write_shared_scope_mvg_manifest
from _b_route_e2e_fault_matrix_shared_scope_fixture_records import _write_shared_scope_task_views
from pathlib import Path
from typing import Any


def _seed_shared_scope_task_origins(
    _owner, root, contract_1, contract_3, src1, src3, _build_flow_plan, _build_binding,
):
    p1_rel, p1_raw, p1_ref = _build_flow_plan("plan-s1", "flow-s1", "REQ-S1", src1)
    b1_rel, b1_raw, b1_ref = _build_binding("plan-s1", p1_ref, 101, "NG-0101", "REQ-S1", "flow-s1",
                                            contract_rel="Game.Core/Contracts/E2E/Scope1Contract.cs", contract_raw=contract_1, test_id="t-s1")
    p3_rel, p3_raw, p3_ref = _build_flow_plan("plan-s3", "flow-s3", "REQ-S3", src3)
    b3_rel, b3_raw, b3_ref = _build_binding("plan-s3", p3_ref, 301, "NG-0301", "REQ-S3", "flow-s3",
                                            contract_rel="Game.Core/Contracts/E2E/Scope3Contract.cs", contract_raw=contract_3, test_id="t-s3")
    p4_rel, p4_raw, p4_ref = _build_flow_plan("plan-nonflow", None, "REQ-NF", src3, nonflow=True)
    b4_rel, b4_raw, b4_ref = _build_binding("plan-nonflow", p4_ref, 401, "NG-0401", "REQ-NF", None, nonflow=True)

    adr_raw = (root / _owner.task_resolver.ADR_0040).read_bytes()
    policy_rel = "docs/planning/b-route/policy.v1.json"
    policy_raw = _owner._put_json(root, policy_rel, {
        "schema_version": "newrouge.b-route-policy.v1",
        "policy_id": "policy",
        "policy_revision": 1,
        "switch_boundary": {
            "default_route": "A",
            "a_write_allowed": True,
            "allowed_a_operations": ["inspect", "read"],
            "authority_refs": [_owner._owned_ref("authority", _owner.task_resolver.ADR_0040, [(_owner.task_resolver.ADR_0040, adr_raw)])],
        },
        "frozen_a_refs": [],
    })
    policy_ref = _owner._typed_ref(policy_rel, "newrouge.b-route-policy.v1", "policy", 1, policy_raw)

    origins_rel = "docs/planning/b-route/task-origins.v1.json"
    origins_raw = _owner._put_json(root, origins_rel, {
        "schema_version": "newrouge.b-route-origins.v1",
        "origins_id": "task-origins",
        "revision": 1,
        "tasks": [
            {
                "task_id": 101,
                "source_refs": [_owner._owned_ref("source_manifest", src1["m_rel"], [(src1["m_rel"], src1["m_raw"])])],
                "plan_refs": [p1_ref],
                "binding_refs": [b1_ref],
            },
            {
                "task_id": 301,
                "source_refs": [_owner._owned_ref("source_manifest", src3["m_rel"], [(src3["m_rel"], src3["m_raw"])])],
                "plan_refs": [p3_ref],
                "binding_refs": [b3_ref],
            },
            {
                "task_id": 401,
                "source_refs": [_owner._owned_ref("source_manifest", src3["m_rel"], [(src3["m_rel"], src3["m_raw"])])],
                "plan_refs": [p4_ref],
                "binding_refs": [b4_ref],
            },
        ],
        "frozen_legacy_refs": [],
    })
    origins_ref = _owner._typed_ref(origins_rel, "newrouge.b-route-origins.v1", "task-origins", 1, origins_raw)
    return p1_rel, p1_raw, p1_ref, b1_rel, b1_raw, b1_ref, p3_rel, p3_raw, p3_ref, b3_rel, b3_raw, b3_ref, p4_rel, p4_raw, p4_ref, b4_rel, b4_raw, b4_ref, adr_raw, policy_rel, policy_raw, policy_ref, origins_rel, origins_raw, origins_ref


def _create_shared_scope_commit_builder(_owner, root, adr_raw):
    def _write_commit(op_id: str, scope_id: str, plan_rel: str, plan_raw: bytes, plan_ref: dict, bind_rel: str, bind_raw: bytes, bind_ref: dict, src: dict[str, Any], extra_targets: list[tuple[str, bytes]] = ()) -> dict[str, Any]:
        targets = [
            {"path": plan_rel, "before_digest": None, "after_digest": _owner.codec.raw_digest(plan_raw), "verification_mode": "immutable_bytes", "codec_version": None, "projection_digest": _owner.codec.raw_digest(plan_raw)},
            {"path": bind_rel, "before_digest": None, "after_digest": _owner.codec.raw_digest(bind_raw), "verification_mode": "immutable_bytes", "codec_version": None, "projection_digest": _owner.codec.raw_digest(bind_raw)},
        ]
        for ep, er in extra_targets:
            targets.append({"path": ep, "before_digest": None, "after_digest": _owner.codec.raw_digest(er), "verification_mode": "immutable_bytes", "codec_version": None, "projection_digest": _owner.codec.raw_digest(er)})
        c_rel = f"docs/planning/b-route/commits/{op_id}.json"
        c_raw = _owner._put_json(root, c_rel, {
            "schema_version": "newrouge.b-route-commit.v1",
            "operation_id": op_id,
            "revision": 1,
            "operation_digest": _owner.codec.canonical_digest({"op": op_id, "scope": scope_id}),
            "scopes": [scope_id],
            "authority": [
                {"path": src["m_rel"], "before_digest": _owner.codec.raw_digest(src["m_raw"]), "after_digest": _owner.codec.raw_digest(src["m_raw"])},
                {"path": src["l_rel"], "before_digest": _owner.codec.raw_digest(src["l_raw"]), "after_digest": _owner.codec.raw_digest(src["l_raw"])},
                {"path": src["p_rel"], "before_digest": _owner.codec.raw_digest(src["p_raw"]), "after_digest": _owner.codec.raw_digest(src["p_raw"])},
                {"path": _owner.task_resolver.ADR_0040, "before_digest": _owner.codec.raw_digest(adr_raw), "after_digest": _owner.codec.raw_digest(adr_raw)},
            ],
            "targets": targets,
            "plan_refs": [plan_ref],
            "binding_refs": [bind_ref],
            "resolved_definitions": [],
            "result": {"target_paths": [t["path"] for t in targets], "scope_ids": [scope_id]},
        })
        return _owner._typed_ref(c_rel, "newrouge.b-route-commit.v1", op_id, 1, c_raw)
    return _write_commit


def _seed_shared_scope_catalog(
    _owner, root, src1, src2, src3, p1_rel, p1_raw, p1_ref, _build_flow_plan, b1_rel, b1_raw, b1_ref,
    _build_binding, p3_rel, p3_raw, p3_ref, b3_rel, b3_raw, b3_ref, p4_rel, p4_raw, p4_ref, b4_rel,
    b4_raw, b4_ref, policy_rel, policy_raw, policy_ref, origins_rel, origins_raw, origins_ref,
    _write_commit,
):
    c1_ref = _write_commit("OP-S1", "scope-s1", p1_rel, p1_raw, p1_ref, b1_rel, b1_raw, b1_ref, src1, [(policy_rel, policy_raw), (origins_rel, origins_raw)])
    c3_ref = _write_commit("OP-S3", "scope-s3", p3_rel, p3_raw, p3_ref, b3_rel, b3_raw, b3_ref, src3)
    c4_ref = _write_commit("OP-NF", "scope-nonflow", p4_rel, p4_raw, p4_ref, b4_rel, b4_raw, b4_ref, src3)

    _owner._put_json(root, _owner.records.CATALOG_PATH, {
        "schema_version": "newrouge.b-route-catalog.v1",
        "catalog_id": "catalog",
        "revision": 1,
        "policy_ref": policy_ref,
        "origins_ref": origins_ref,
        "scope_heads": [
            {"scope_id": "scope-s1", "plan_refs": [p1_ref], "binding_refs": [b1_ref], "receipt_ref": c1_ref},
            {"scope_id": "scope-s3", "plan_refs": [p3_ref], "binding_refs": [b3_ref], "receipt_ref": c3_ref},
            {"scope_id": "scope-nonflow", "plan_refs": [p4_ref], "binding_refs": [b4_ref], "receipt_ref": c4_ref},
        ],
        "definition_owners": [
            {"kind": "flow", "definition_id": "flow-s1", "plan_ref": _owner.copy.deepcopy(p1_ref)},
            {"kind": "flow", "definition_id": "flow-s3", "plan_ref": _owner.copy.deepcopy(p3_ref)},
        ],
        "task_index": [
            {"task_id": 101, "plan_refs": [p1_ref], "binding_refs": [b1_ref]},
            {"task_id": 301, "plan_refs": [p3_ref], "binding_refs": [b3_ref]},
            {"task_id": 401, "plan_refs": [p4_ref], "binding_refs": [b4_ref]},
        ],
    })
    _owner._git(root, "add", "-A")
    _owner._git(root, "commit", "-q", "-m", "seed shared scope repo")
    return {"src1": src1, "src2": src2, "src3": src3, "build_plan": _build_flow_plan, "build_binding": _build_binding, "write_commit": _write_commit}


def _seed_shared_scope_repo(_owner, root: Path, source_root: Path) -> dict[str, Any]:
    """Seed a committed B-route repo with Scope 1 (Task 101), Scope 3 unrelated (Task 301),
    dedicated integration-owner (Task 200), and legal non-Flow plan (Task 401)."""
    other_v_raw, contract_1, contract_3, src1, src2, src3 = _seed_shared_scope_source_set(
        _owner, source_root, root,
    )

    mvg_rel = "docs/testing/mvg/e2e-shared.json"
    mvg_raw = _write_shared_scope_mvg_manifest(_owner, root, mvg_rel)
    mvg_owned = _owner._owned_ref("manifest", mvg_rel, [(mvg_rel, mvg_raw)])
    ov_owned = _owner._owned_ref("other_verification", "docs/testing/nonflow-static-rule.md", [("docs/testing/nonflow-static-rule.md", other_v_raw)])

    _write_shared_scope_task_views(_owner, root)

    _build_flow_plan = _create_shared_scope_plan_builder(_owner, root, ov_owned)

    _build_binding = _create_shared_scope_binding_builder(_owner, root, mvg_owned, ov_owned)

    p1_rel, p1_raw, p1_ref, b1_rel, b1_raw, b1_ref, p3_rel, p3_raw, p3_ref, b3_rel, b3_raw, b3_ref, p4_rel, p4_raw, p4_ref, b4_rel, b4_raw, b4_ref, adr_raw, policy_rel, policy_raw, policy_ref, origins_rel, origins_raw, origins_ref = _seed_shared_scope_task_origins(
        _owner, root, contract_1, contract_3, src1, src3, _build_flow_plan, _build_binding,
    )

    _write_commit = _create_shared_scope_commit_builder(_owner, root, adr_raw)

    return _seed_shared_scope_catalog(
        _owner, root, src1, src2, src3, p1_rel, p1_raw, p1_ref, _build_flow_plan, b1_rel, b1_raw, b1_ref,
        _build_binding, p3_rel, p3_raw, p3_ref, b3_rel, b3_raw, b3_ref, p4_rel, p4_raw, p4_ref, b4_rel,
        b4_raw, b4_ref, policy_rel, policy_raw, policy_ref, origins_rel, origins_raw, origins_ref,
        _write_commit,
    )
