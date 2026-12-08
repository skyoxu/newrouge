"""Knowledge projection declared mvg nodes."""

from __future__ import annotations

from typing import Any


def _project_mvg_manifest_nodes(_owner, ctx, task_index, add, edge):
    manifests: list[dict[str, Any]] = []
    for rel in ctx.reader.list(_owner.MVG_MANIFEST_DIR, "*.json"):
        raw = ctx.reader.read(rel)
        doc = _owner._load_document(ctx, rel)
        if not isinstance(doc, dict):
            continue
        coverage = doc.get("coverage")
        manifest = {"path": rel, "sha256": _owner._sha256(raw) if raw else None, "mvg_id": doc.get("mvg_id"),
                    "schema_version": doc.get("schema_version"),
                    "coverage_mode": coverage.get("mode") if isinstance(coverage, dict) else None,
                    "flow_ids": [], "planned_flow_ids": [], "flow_tests": {}, "status": "valid"}
        if doc.get("schema_version") != _owner.MVG_SCHEMA:
            manifest["status"] = "unsupported_schema"
            ctx.issue("invalid_evidence", _owner.codec.ReasonCode.UNKNOWN_SCHEMA, _owner.codec.Stage.SCHEMA, rel, _owner.MVG_SCHEMA,
                      doc.get("schema_version"), rel, blocking=False, subject={"kind": "manifest", "id": rel})
        tests = {_owner._id(test.get("id")): test for test in _owner._rows(doc, "tests") if _owner._id(test.get("id")) is not None}
        for flow in _owner._rows(doc, "flows"):
            fid = _owner._id(flow.get("id"))
            if fid is None:
                continue
            planned = str(flow.get("status") or flow.get("state") or "").lower() == "planned"
            (manifest["planned_flow_ids"] if planned else manifest["flow_ids"]).append(fid)
            task_ids = _owner._ids(flow.get("task_ids"))
            fnode = add(_owner._node("flow", fid, source="mvg_manifest", original_locator=f"{rel}#/flows/{fid}",
                              task_ids=task_ids))
            fnode.setdefault("manifests", []).append(rel)
            if fnode.get("source") == "mvg_manifest":
                if planned:
                    fnode.update(planning_state="planned_future", implementation_state="planned_unimplemented",
                                 planned_only=True)
                else:
                    fnode["implementation_state"] = _owner._aggregate_implementation(
                        [task_index[t]["node"]["implementation_state"] for t in task_ids if t in task_index])
                for tid in task_ids:
                    edge(("flow", fid), ("task", tid), "owned_by")
            required: list[str] = []
            for test_id in _owner._ids(flow.get("test_ids")):
                test = tests.get(test_id, {})
                test_path = test.get("path")
                exists = bool(type(test_path) is str and ctx.exists_any(test_path))
                state = str(test.get("state") or "").lower()
                if planned or state == "planned":
                    klass = "out_of_scope_future"
                elif test.get("kind") == "manual" or _owner.normalize_evidence_level(test.get("evidence_level")) == "manual_independent":
                    klass = "manual_checks"
                else:
                    klass = "existing_required"
                    required.append(test_id)
                oid = f"{fid}:{test_id}"
                add(_owner._node("obligation", oid, obligation_class=klass, flow_id=fid, test_id=test_id,
                          test_path=test_path, resource_exists=exists, planned_only=not exists,
                          declared_evidence_level=_owner.normalize_evidence_level(test.get("evidence_level")),
                          planning_state="planned_future" if klass == "out_of_scope_future" else fnode["planning_state"],
                          implementation_state="planned_unimplemented" if not exists else fnode["implementation_state"],
                          manifest=rel, original_locator=f"{rel}#/tests/{test_id}"))
                edge(("flow", fid), ("obligation", oid), "verified_by")
            manifest["flow_tests"][fid] = required
            contracts, scenes = _owner._resource_refs({"source_paths": flow.get("source_paths"),
                                                "handoffs": flow.get("handoffs")})
            for path in sorted(contracts):
                edge(("flow", fid), ("contract", path), "uses_contract")
            for path in sorted(scenes):
                edge(("flow", fid), ("scene", path), "uses_scene")
        manifests.append(manifest)
    return manifests


def _project_verified_binding_obligations(_owner, binding_obligations, layers, add, edge):
    for obligation, binding, path in binding_obligations:
        oid = _owner._id(obligation.get("id"))
        if oid is None:
            continue
        test_ids = _owner._ids(obligation.get("test_ids"))
        known = {n["test_id"] for n in layers["obligations"] if n.get("test_id")}
        klass = "existing_required" if test_ids and all(t in known for t in test_ids) else "current_new"
        if obligation.get("verification_refs") and not test_ids:
            klass = "other_verification"
        onode = add(_owner._node("obligation", f"binding:{oid}", obligation_class=klass, test_ids=test_ids,
                          requirement_ids=_owner._ids(obligation.get("requirement_ids")),
                          flow_ids=_owner._ids(obligation.get("flow_ids")), plan_id=_owner._id(binding.get("plan_id")),
                          planning_state=_owner._binding_planning_state({str(binding.get("stage"))}) or "3c_compiled",
                          implementation_state="pending", original_locator=f"{path}#/obligations/{oid}"))
        for fid in onode["flow_ids"]:
            edge(("flow", fid), ("obligation", onode["id"]), "verified_by")
