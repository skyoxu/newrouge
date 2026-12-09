"""Verification scope binding obligations."""

from __future__ import annotations


def _build_flows_without_tests(_owner, self, flows):
    for fid in sorted(flows):
        if self.tests_of_flow(fid):
            continue
        in_scope = fid in self.scope["flows"]
        tier = "current_new" if in_scope else "out_of_scope_future"
        reasons = ["current_delivery_boundary" if in_scope else "impacted_outside_current_delivery_without_baseline_regression",
                   "flow_without_declared_tests"]
        owner_pid = self.owner_plan([fid])
        self.add(_owner._make_obligation(
            oid=f"flow:{fid}", tier=tier, evidence="unimplemented", kind="pending_implementation",
            level="unimplemented", flow_ids=[fid], requirement_ids=self.flow_requirements(fid),
            task_ids=self.flow_tasks(fid), test_ids=[], ov_refs=[],
            owner={"owner_plan_id": owner_pid, "kind": "flow", "id": fid},
            authority=_owner._authority(self.ctx, owner_pid, None), reasons=reasons,
            missing=[f"flow_test_declaration:{fid}"], evidence_digest=_owner._flow_evidence(self.ctx, self.index, fid)))


def _build_binding_obligations(_owner, self, flows):
    for obl in self.index.binding_obligations:
        if obl["test_ids"]:
            continue
        key = f"{obl['plan_id']}:{obl['id']}"
        relevant = key in self.impacted["impacted_obligations"] or set(obl["flow_ids"]) & flows \
            or obl["plan_id"] in self.scope["plans"]
        if not relevant:
            continue
        in_scope = bool(set(obl["flow_ids"]) & self.scope["flows"]) or obl["plan_id"] in self.scope["plans"]
        reasons = []
        if obl["category"]:
            tier = obl["category"]
            reasons.append(f"stage5_{obl['category']}")
            if tier == "out_of_scope_future" and in_scope:
                tier = "current_new"
                reasons.append("future_obligation_entered_current_delivery_boundary")
        elif in_scope:
            tier = "current_new"
            reasons.append("current_delivery_boundary")
        elif set(obl["flow_ids"]) & self.index.baseline_active_flows:
            tier = "existing_required"
            reasons.append("binding_obligation_on_active_baseline_flow")
        else:
            tier = "out_of_scope_future"
            reasons.append("impacted_outside_current_delivery_without_baseline_regression")
        paths = obl["verification_paths"]
        missing = []
        if not paths:
            evidence, kind = "unimplemented", "pending_implementation"
            missing.append(f"verification_ref:{key}")
        elif not obl["verification_refs_valid"] or not all(self.ctx.nonempty(p) for p in paths):
            evidence, kind = "broken", "other_verification"
            missing.extend(f"verification_file:{p}" for p in paths if not self.ctx.nonempty(p))
            if not obl["verification_refs_valid"]:
                missing.append(f"valid_verification_ref:{key}")
        else:
            kind = "other_verification"
            evidence = "ready" if any(p.endswith(_owner.SCRIPT_SUFFIXES) for p in paths) else "manual"
        tasks = set()
        for fid in obl["flow_ids"]:
            tasks |= self.flow_tasks(fid)
        level = {"ready": "other-verification", "manual": "manual"}.get(evidence, "unimplemented")
        digest = _owner.codec.canonical_digest({"obligation": obl["doc"],
                                         "files": {p: self.ctx.file_digest(p) for p in paths},
                                         "flows": [[f, _owner._flow_evidence(self.ctx, self.index, f)]
                                                   for f in sorted(obl["flow_ids"])]})
        scripts = [p for p in paths if p.endswith(_owner.SCRIPT_SUFFIXES)] if evidence == "ready" else []
        self.add(_owner._make_obligation(
            oid=f"binding_obligation:{key}", tier=tier, evidence=evidence, kind=kind, level=level,
            flow_ids=obl["flow_ids"], requirement_ids=obl["requirement_ids"], task_ids=tasks, test_ids=[],
            ov_refs=paths, owner={"owner_plan_id": obl["plan_id"], "kind": "obligation", "id": obl["id"]},
            authority=_owner._authority(self.ctx, obl["plan_id"], None), reasons=reasons, missing=missing,
            evidence_digest=digest,
            extra={"scripts": scripts, "paths": paths, "rationale": obl["doc"].get("responsibility")
                   if type(obl["doc"].get("responsibility")) is str else None, "links": []}))


def _build_impl_objects(_owner, self):
    for impl in self.index.impl_objects:
        key = f"{impl['plan_id']}:{impl['id']}"
        flows = set()
        reqs: set[str] = set()
        for tid in impl["responsible"]:
            flows |= {f for f in self.index.mapping_flows_by_task.get(tid, set())
                      if impl["plan_id"] in self.index.flow_plans.get(f, set())}
            reqs |= self.index.mapping_reqs_by_task.get(tid, set())
        for fid in flows:
            reqs |= self.flow_requirements(fid)
        scoped = impl["plan_id"] in self.scope["plans"] or bool(set(impl["responsible"]) & self.scope["tasks"]) \
            or bool(flows & self.scope["flows"])
        impacted = key in self.impacted["impacted_implementation_objects"]
        if impl["existing"]:
            broken = not impl["target_valid"] or not impl["target_paths"] or \
                not all(self.ctx.exists(p) for p in impl["target_paths"])
            if not (broken and (impacted or scoped)):
                continue
            tier, evidence = "existing_required", "broken"
            reasons = ["existing_implementation_object_with_broken_target"]
            missing = [f"implementation_target:{key}"]
        else:
            if not (impacted or scoped):
                continue
            tier = "current_new" if scoped else "out_of_scope_future"
            evidence = "unimplemented"
            reasons = ["current_delivery_boundary" if scoped
                       else "impacted_outside_current_delivery_without_baseline_regression",
                       "planned_implementation_object"]
            missing = [f"implementation_object:{key}"]
        digest = _owner.codec.canonical_digest({"implementation_object": impl["doc"],
                                         "files": {p: self.ctx.file_digest(p) for p in impl["target_paths"]}})
        self.add(_owner._make_obligation(
            oid=f"implementation_object:{key}", tier=tier, evidence=evidence, kind="pending_implementation",
            level="unimplemented", flow_ids=flows, requirement_ids=reqs, task_ids=impl["responsible"], test_ids=[],
            ov_refs=[], owner={"owner_plan_id": impl["plan_id"], "kind": "implementation_object", "id": impl["id"]},
            authority=_owner._authority(self.ctx, impl["plan_id"], None), reasons=reasons, missing=missing,
            evidence_digest=digest))
