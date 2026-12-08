"""Verification scope manual obligations."""

from __future__ import annotations

from typing import Any


def _build_manual(_owner, self, flows):
    manual: list[dict[str, Any]] = []
    for fid in sorted(flows):
        owner = self.index.plan_flow_owner.get(fid)
        block = owner[1].get("human_verification") if owner else None
        if type(block) is not dict or block.get("applicability") != "applicable":
            continue
        checks = [c for c in (block.get("checks") or block.get("responsibilities") or [])
                  if type(c) is str and c.strip()]
        if not checks and type(block.get("responsibility")) is str and block["responsibility"].strip():
            checks = [block["responsibility"]]
        checks = checks or [f"human_verification:{fid}"]
        tier = self.flow_tier(fid)
        digest = _owner.codec.canonical_digest({"block": block, "flow": _owner._flow_evidence(self.ctx, self.index, fid)})
        manual.append(_owner._make_obligation(
            oid=f"manual:flow:{fid}", tier=tier, evidence="manual", kind="manual_check", level="manual",
            flow_ids=[fid], requirement_ids=self.flow_requirements(fid), task_ids=self.flow_tasks(fid),
            test_ids=[], ov_refs=[], owner={"owner_plan_id": owner[0], "kind": "flow", "id": fid},
            authority=_owner._authority(self.ctx, owner[0], None), reasons=["applicable_human_verification"],
            missing=[], evidence_digest=digest,
            extra={"source": "human_verification", "responsibilities": checks}))
    for obl in self.index.binding_obligations:
        if not obl["manual_checks"]:
            continue
        key = f"{obl['plan_id']}:{obl['id']}"
        relevant = key in self.impacted["impacted_obligations"] or set(obl["flow_ids"]) & flows \
            or obl["plan_id"] in self.scope["plans"]
        if not relevant:
            continue
        if obl["flow_ids"]:
            tier = min((self.flow_tier(f) for f in obl["flow_ids"]), key=lambda t: _owner.TIER_RANK[t])
        elif obl["plan_id"] in self.scope["plans"]:
            tier = "current_new"
        else:
            tier = obl["category"] or "out_of_scope_future"
        tasks: set[int] = set()
        for fid in obl["flow_ids"]:
            tasks |= self.flow_tasks(fid)
        manual.append(_owner._make_obligation(
            oid=f"manual:binding:{key}", tier=tier, evidence="manual", kind="manual_check", level="manual",
            flow_ids=obl["flow_ids"], requirement_ids=obl["requirement_ids"], task_ids=tasks, test_ids=[],
            ov_refs=[], owner={"owner_plan_id": obl["plan_id"], "kind": "obligation", "id": obl["id"]},
            authority=_owner._authority(self.ctx, obl["plan_id"], None), reasons=["stage5_binding_human_verification"],
            missing=[], evidence_digest=_owner.codec.canonical_digest({"obligation": obl["doc"]}),
            extra={"source": "human_verification", "responsibilities": list(obl["manual_checks"])}))
    for rel in sorted(self.ctx.manifests):
        manifest = self.ctx.manifests[rel]
        doc = manifest["doc"]
        declared = sorted({f["id"] for f in doc.get("flows") or [] if type(f) is dict
                           and type(f.get("id")) is str} & flows)
        coverage = doc.get("coverage") if type(doc.get("coverage")) is dict else {}
        claims = [c for c in coverage.get("excluded_claims") or [] if type(c) is str and c.strip()]
        if not declared or not claims:
            continue
        tier = min((self.flow_tier(f) for f in declared), key=lambda t: _owner.TIER_RANK[t])
        for position, claim in enumerate(claims, start=1):
            digest = _owner.codec.canonical_digest({"manifest": rel, "sha": manifest["sha256"], "claim": claim})
            reqs: set[str] = set()
            for fid in declared:
                reqs |= self.flow_requirements(fid)
            manual.append(_owner._make_obligation(
                oid=f"manual:manifest:{manifest['mvg_id']}:{position}", tier=tier, evidence="manual",
                kind="manual_check", level="manual", flow_ids=declared, requirement_ids=reqs, task_ids=[],
                test_ids=[], ov_refs=[], owner={"owner_plan_id": None, "kind": "manifest",
                                                "id": manifest["mvg_id"]},
                authority=_owner._authority(self.ctx, None, rel), reasons=["manifest_excluded_claim"], missing=[],
                evidence_digest=digest, extra={"source": "manifest_excluded_claim", "responsibilities": [claim]}))
    for rec in manual:
        self.add(rec)
