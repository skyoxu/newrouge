"""Verification scope test evidence."""

from __future__ import annotations


def _measure_scope_test_evidence(_owner, self, ctx, test_id, flows, tasks, tier, entries, impl_entries, preferred):
    missing: list[str] = []
    level = "unimplemented"
    descriptor = None
    if not entries:
        evidence = "unimplemented"
        missing.append(f"manifest_test_declaration:{test_id}")
    elif not impl_entries:
        evidence = "unimplemented"
        missing.append(f"implemented_test:{test_id}")
    else:
        doc = preferred["doc"]
        kind = doc.get("kind")
        path = _owner.closure._try_path(doc.get("path"))
        declared_level = doc.get("evidence_level")
        if kind not in _owner.EVIDENCE_LEVELS or path is None or (
                declared_level is not None and declared_level not in _owner.EVIDENCE_LEVELS[kind]):
            evidence = "broken"
            missing.append(f"valid_test_descriptor:{test_id}")
        elif not ctx.exists(path):
            evidence = "broken"
            missing.append(f"test_file:{path}")
        else:
            evidence = "ready"
            level = declared_level or _owner.DEFAULT_LEVEL[kind]
            selector = doc.get("selector") if type(doc.get("selector")) is str and doc["selector"].strip() else None
            min_tests = doc.get("min_tests") if type(doc.get("min_tests")) is int and doc["min_tests"] >= 1 else None
            challenge = doc.get("challenge") if type(doc.get("challenge")) is str and doc["challenge"].strip() \
                else None
            descriptor = {"kind": kind, "path": path, "selector": selector, "min_tests": min_tests,
                          "challenge": challenge, "evidence_level": level}
        if tier == "current_new" and evidence == "ready":
            impls = self.linked_planned_impls(flows, tasks)
            if impls:
                evidence = "unimplemented"
                level = "unimplemented"
                missing.extend(impls)
    return evidence, level, descriptor, missing


def _finish_scope_test_obligation(
    _owner, self, ctx, index, test_id, flows, tasks, reqs, categories, stage5_baseline, entries,
    preferred, tier, reasons, evidence, level, descriptor, missing,
):
    if tier == "existing_required":
        # Cropping defense: an active (non-baseline) manifest that declares the Flow but omits the regression,
        # or a Stage-5 bound regression missing from every manifest, keeps the obligation and blocks closure.
        cropped = sorted({e["manifest"] for fid in flows for e in index.flows.get(fid, {"entries": []})["entries"]
                          if test_id not in e["test_ids"]
                          and "active" in ctx.manifests.get(e["manifest"], {}).get("roles", [])})
        if cropped:
            ctx.gap(f"test:{test_id}", "baseline_test_cropped_from_active_manifest")
            missing.extend(f"active_manifest_declaration:{rel}" for rel in cropped)
            reasons.append("cropped_regression_kept_and_blocked")
            if evidence == "ready":
                evidence, level, descriptor = "broken", "unimplemented", None
        if evidence != "ready" and (stage5_baseline or "existing_required" in categories):
            ctx.gap(f"test:{test_id}", "stage5_bound_regression_missing_or_cropped")
    if evidence in ("broken",) and tier == "existing_required":
        reasons.append("baseline_regression_kept_despite_broken_or_missing_test")
    test_files = sorted({_owner.closure._try_path(e["doc"].get("path")) for e in entries} - {None})
    evidence_digest = _owner.codec.canonical_digest({
        "test_entries": sorted(([e["manifest"], e["doc"]] for e in entries), key=_owner.closure._dumps),
        "test_files": {p: ctx.file_digest(p) for p in test_files},
        "flows": [[f, _owner._flow_evidence(ctx, index, f)] for f in sorted(flows)],
    })
    kind = "executable_test" if evidence == "ready" else "pending_implementation"
    owner_pid = self.owner_plan(flows)
    rec = _owner._make_obligation(
        oid=f"test:{test_id}", tier=tier, evidence=evidence, kind=kind, level=level, flow_ids=flows,
        requirement_ids=reqs, task_ids=tasks, test_ids=[test_id], ov_refs=[],
        owner={"owner_plan_id": owner_pid, "kind": "test", "id": test_id},
        authority=_owner._authority(ctx, owner_pid, preferred["manifest"] if preferred else None),
        reasons=reasons, missing=missing, evidence_digest=evidence_digest,
        extra={"descriptor": descriptor})
    return rec
