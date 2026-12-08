"""Compensation native probe."""

from __future__ import annotations

from typing import Any


def _seed_compensation_native_artifacts(_owner, td):
    ws = _owner.Path(td).resolve()
    (ws / ".synthetic-story27-fixture").write_bytes(b"owned synthetic commit fixture\n")
    src_md = b"# Requirement\nPreserve the result.\n"
    src_bind = [{"path": "sources/input.md", "source_type": "markdown", "sha256": _owner.codec.raw_digest(src_md)}]
    native_dg = _owner.codec.canonical_digest(src_bind)
    src_rev = "source-set:" + native_dg[7:31]
    artifacts: dict[str, bytes] = {
        "sources/input.md": src_md,
        "sources/manifest.json": _owner.projection.serialized({
            "schema_version": "chapter3.source-manifest.v1", "source_revision": src_rev,
            "manifest_sha256": native_dg, "sources": src_bind,
        }),
        "sources/ledger.json": _owner.projection.serialized({
            "schema_version": "newrouge.source-blocks.v1", "source_revision": src_rev,
            "source_manifest_sha256": native_dg,
            "blocks": [{"block_id": "BLOCK-1", "source_path": "sources/input.md"}],
        }),
        "logs/proof/admission.json": _owner.projection.serialized({"schema_version": "synthetic.admission.v1"}),
        "logs/proof/protection.json": _owner.projection.serialized({"schema_version": "synthetic.protection.v1"}),
        "logs/ci/mvg-planning/a/run.json": _owner.projection.serialized({
            "schema_version": "synthetic.native-lock-fixture.v1", "run_id": "a",
            "recovery": {"store": str(ws / "logs/ci/mvg-recovery")},
        }),
    }
    (ws / "logs/ci/mvg-recovery").mkdir(parents=True, exist_ok=True)
    owned = lambda owner, ref: {"owner": owner, "ref": ref, "files": [{"path": ref, "raw_digest": _owner.codec.raw_digest(artifacts[ref])}]}
    return ws, native_dg, src_rev, artifacts, owned


def _build_native_compensation_fixture_plan(_owner, ws, native_dg, src_rev, artifacts, owned):
    verif = {"requirement_id": "REQ-one", "disposition": "source_gap", "flow_id": None,
             "rationale": "The missing source remains explicit", "sink_id": None,
             "verification_ref": None, "authority_ref": None, "evidence_ids": []}
    content = {
        "source_identity": {"manifest_ref": owned("source_manifest", "sources/manifest.json"),
            "ledger_ref": owned("source_ledger", "sources/ledger.json"),
            "source_revision": src_rev, "source_manifest_digest": native_dg},
        "requirements": [{"requirement_id": "REQ-one", "source_block_ids": ["BLOCK-1"],
            "acceptance_intent": "Preserve the result", "non_task_sinks": ["sink-1"], "prior_requirement_ids": []}],
        "definitions": {"flows": [], "commands": [], "states": []},
        "logical_references": [], "requirement_verification": [verif],
        "requirement_route_memberships": [], "requirement_evidence": [], "evidence_source_refs": [],
        "coverage_table": [{k: v for k, v in verif.items() if k != "evidence_ids"}],
        "applicability": [{"requirement_id": "REQ-one", "disposition": "source_gap",
            "rationale": verif["rationale"], "other_verification_refs": []}],
        "out_of_scope_requirement_ids": [], "selected_dependencies": [], "unresolved": [], "implementation_objects": [],
    }
    handoff_rel = "logs/proof/handoff-one.json"
    artifacts[handoff_rel] = _owner.projection.serialized({"schema_version": "synthetic.handoff.v1", "proposal": {"content": content}})
    for name, raw in artifacts.items():
        p = ws / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(raw)
    for name, doc in (
        (".taskmaster/tasks/tasks.json", {"master": {"tasks": [{"id": 11, "status": "done", "title": "Existing task"}]}}),
        (".taskmaster/tasks/tasks_back.json", [{"id": "BACK-11", "taskmaster_id": 11, "status": "done"}]),
        (".taskmaster/tasks/tasks_gameplay.json", [{"id": "GAME-11", "taskmaster_id": 11, "status": "done"}]),
    ):
        p = ws / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(_owner.projection.serialized(doc))
    projected = _owner.adoption_projection.project_content(
        content, {"plan_id": "PLAN-TPL", "plan_revision": 123, "requirements": {"REQ-one": "RQ-TPL"}, "flows": {}}
    )
    tpl_plan = {
        "schema_version": _owner.adoption.PLAN, "plan_id": {"$allocation": "plan_id"}, "revision": {"$allocation": "plan_revision"},
        **{k: ([{"requirement_id": {"$allocation": "requirement:REQ-one"}, **{fk: fv for fk, fv in r.items() if fk != "requirement_id"}} for r in v]
               if k in ("requirements", "requirement_verification", "coverage_table", "applicability") else v)
           for k, v in projected.items()},
        "adoption_proof_refs": [owned("planning_proof", "logs/proof/admission.json")],
        "lineage": {"previous_plan_ref": None, "change_summary": "Initial declaration", "identity_alignment": []},
        "native_candidate_ref": {"owner": "planning_proof", "ref": handoff_rel + "#/proposal/content",
            "files": [{"path": handoff_rel, "raw_digest": _owner.codec.raw_digest(artifacts[handoff_rel])}]},
    }
    return handoff_rel, tpl_plan


def _build_native_initial_adoption_request(_owner, artifacts, handoff_rel, tpl_plan):
    pol = {"schema_version": "newrouge.b-route-policy.v1", "policy_id": "policy-1", "policy_revision": 1,
        "switch_boundary": {"default_route": "A", "a_write_allowed": True, "allowed_a_operations": ["resume-task"], "authority_refs": []},
        "frozen_a_refs": []}
    orig = {"schema_version": "newrouge.b-route-origins.v1", "origins_id": "task-origins", "revision": 1, "tasks": [], "frozen_legacy_refs": []}
    ref_meta = lambda r: {"path": r, "schema_version": _owner.codec.strict_json_loads(artifacts[r])["schema_version"], "raw_digest": _owner.codec.raw_digest(artifacts[r])}
    req1 = {
        "schema_version": "newrouge.b-route-adoption-request.v1", "operation_id": "OP-one",
        "material": {"planner": "mvg", "run_id": "a", "handoff_ref": ref_meta(handoff_rel),
            "protection_ref": ref_meta("logs/proof/protection.json"), "authority_refs": [], "lineage_refs": [],
            "identity_alignment": {"plan": {"mode": "new"}, "binding": {"mode": "none"},
                "requirements": [{"candidate_id": "REQ-one", "mode": "allocate", "rationale": "Synthetic correspondence"}],
                "flows": [], "tasks": []},
            "target_templates": [
                {"path_template": "docs/planning/b-route/plans/{plan_id}/{plan_revision}.json",
                 "schema_version": _owner.adoption.PLAN, "before_raw_digest": None, "after_payload": tpl_plan, "verification_mode": "immutable_bytes"},
                {"path_template": _owner.POLICY_PATH, "schema_version": pol["schema_version"], "before_raw_digest": None, "after_payload": pol, "verification_mode": "immutable_bytes"},
                {"path_template": _owner.ORIGINS_PATH, "schema_version": orig["schema_version"], "before_raw_digest": None, "after_payload": orig, "verification_mode": "immutable_bytes"},
            ]},
        "review_ref": ref_meta("logs/proof/admission.json"),
    }
    return req1


def _define_native_adoption_replay(_owner, ws, artifacts, req1):
    @_owner.patch.object(_owner.adoption, "capture_completed")
    def _run_op1(mock_cap):
        from contextlib import contextmanager
        @contextmanager
        def _cap(r, mat, rref):
            snap = _owner.adoption.Snapshot(r)
            for n in artifacts:
                snap.read(n)
            for rf in (mat["handoff_ref"], mat["protection_ref"], rref):
                snap.ref(rf)
            snap.handoff = snap.ref(mat["handoff_ref"])
            snap.prepared = {"inputs": {"dependencies": {"files": {n: _owner.codec.raw_digest(b) for n, b in artifacts.items()}}}}
            snap.protection = {"tasks": []}
            snap.proof_paths = set(snap.files)
            _owner.adoption._committed(snap)
            yield snap
        mock_cap.side_effect = _cap
        r1_rel = "request-OP-one.json"
        (ws / r1_rel).write_bytes(_owner.projection.serialized(req1))
        _owner.adoption.prepare_review(ws, operation_id="OP-one", request_ref=r1_rel)
        _owner._complete_synthetic_review_protocol(ws, "OP-one", thread_id="review-OP-one")
        req1["host_review_ref"] = _owner.adoption.complete_review(ws, operation_id="OP-one")["host_review_ref"]
        (ws / r1_rel).write_bytes(_owner.projection.serialized(req1))
        _owner.adoption.prepare(ws, operation_id="OP-one", request_ref=r1_rel)
        _owner.adoption.reserve(ws, operation_id="OP-one")
        _owner.commit.execute(ws, operation_id="OP-one", stage="apply")
        _owner.commit.execute(ws, operation_id="OP-one", stage="verify")
        return _owner.commit.execute(ws, operation_id="OP-one", stage="publish")
    return _run_op1


def _verify_real_compensation_producer(_owner) -> dict[str, Any]:
    """Exercise real _b_route_compensation.build + adoption review/prepare/reserve + commit.recover."""
    with _owner.tempfile.TemporaryDirectory(prefix="nr5-") as td:
        ws, native_dg, src_rev, artifacts, owned = _seed_compensation_native_artifacts(_owner, td)
        handoff_rel, tpl_plan = _build_native_compensation_fixture_plan(
            _owner, ws, native_dg, src_rev, artifacts, owned,
        )
        req1 = _build_native_initial_adoption_request(_owner, artifacts, handoff_rel, tpl_plan)
        _run_op1 = _define_native_adoption_replay(_owner, ws, artifacts, req1)
        _run_op1()
        return _owner._finish_real_compensation_probe(ws, owned)
