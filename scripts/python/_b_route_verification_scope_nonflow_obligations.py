"""Verification scope nonflow obligations."""

from __future__ import annotations

from typing import Any


def _collect_scope_nonflow_entries(_owner, doc):
    entries: dict[str, dict[str, Any]] = {}
    for item in doc.get("applicability") or []:
        if type(item) is not dict or item.get("disposition") != "other_verification" \
                or type(item.get("requirement_id")) is not str:
            continue
        slot = entries.setdefault(item["requirement_id"], {"paths": set(), "refs": set(), "valid": True,
                                                           "rationale": None, "raw": []})
        slot["raw"].append(item)
        slot["rationale"] = item.get("rationale") if type(item.get("rationale")) is str else slot["rationale"]
        refs = item.get("other_verification_refs") or []
        if not refs:
            slot["valid"] = False
        for ref in refs:
            paths, valid = _owner.closure._owned_paths(ref)
            slot["paths"].update(paths)
            slot["valid"] = slot["valid"] and valid
            if type(ref) is dict and type(ref.get("ref")) is str:
                slot["refs"].add(ref["ref"])
    for item in doc.get("requirement_verification") or []:
        if type(item) is not dict or item.get("disposition") != "other_verification" \
                or type(item.get("requirement_id")) is not str:
            continue
        slot = entries.setdefault(item["requirement_id"], {"paths": set(), "refs": set(), "valid": True,
                                                           "rationale": None, "raw": []})
        slot["raw"].append(item)
        slot["rationale"] = item.get("rationale") if type(item.get("rationale")) is str else slot["rationale"]
        ident = item.get("verification_ref") or item.get("sink_id")
        if type(ident) is not str or not ident.strip():
            slot["valid"] = False
            continue
        slot["refs"].add(ident)
        path = _owner.closure._try_path(ident) if "/" in ident else None
        if path:
            slot["paths"].add(path)
        elif "/" in ident:
            slot["valid"] = False
    return entries


def _add_scope_nonflow_obligations(_owner, self, pid, entries, impacted_reqs, sinks):
    for rid in sorted(entries):
        slot = entries[rid]
        in_scope = pid in self.scope["plans"] or rid in self.scope["requirements"]
        if not (in_scope or rid in impacted_reqs or slot["refs"] & sinks):
            continue
        paths = sorted(slot["paths"])
        rationale = slot["rationale"]
        missing = []
        substantive = type(rationale) is str and rationale.strip().lower() not in _owner.TRIVIAL_RATIONALES \
            and len(rationale.strip()) >= _owner.MIN_RATIONALE_LENGTH
        if not substantive:
            missing.append(f"substantive_rationale:{rid}")
        if not paths or not slot["valid"]:
            missing.append(f"other_verification_ref:{rid}")
        missing.extend(f"verification_file:{p}" for p in paths if not self.ctx.nonempty(p))
        live = not missing
        if live:
            evidence = "ready" if any(p.endswith(_owner.SCRIPT_SUFFIXES) for p in paths) else "manual"
        else:
            evidence = "broken"
        if in_scope:
            tier, reasons = "current_new", ["current_delivery_boundary", "legal_non_flow_requirement"]
        elif live:
            tier, reasons = "existing_required", ["impacted_live_non_flow_verification",
                                                  "legal_non_flow_requirement"]
        else:
            tier, reasons = "out_of_scope_future", [
                "impacted_outside_current_delivery_without_baseline_regression", "legal_non_flow_requirement"]
        links = sorted(fid for fid in self.index.flows if rid in self.flow_requirements(fid))
        level = {"ready": "other-verification", "manual": "manual"}.get(evidence, "unimplemented")
        digest = _owner.codec.canonical_digest({"entries": sorted(slot["raw"], key=_owner.closure._dumps),
                                         "files": {p: self.ctx.file_digest(p) for p in paths}})
        scripts = [p for p in paths if p.endswith(_owner.SCRIPT_SUFFIXES)] if evidence == "ready" else []
        self.add(_owner._make_obligation(
            oid=f"other_verification:{pid}:{rid}", tier=tier, evidence=evidence, kind="other_verification",
            level=level, flow_ids=[], requirement_ids=[rid], task_ids=[], test_ids=[],
            ov_refs=sorted(slot["refs"] | set(paths)),
            owner={"owner_plan_id": pid, "kind": "requirement", "id": rid},
            authority=_owner._authority(self.ctx, pid, None), reasons=reasons, missing=missing,
            evidence_digest=digest,
            extra={"scripts": scripts, "rationale": rationale if type(rationale) is str and rationale.strip()
                   else None, "links": links, "paths": paths}))


def _build_other_verification(_owner, self):
    impacted_reqs = self.impacted["impacted_requirements"]
    sinks = self.impacted["other_verification_sinks"]
    for pid in sorted(self.ctx.plans):
        doc = self.ctx.plans[pid]["doc"]
        entries = _collect_scope_nonflow_entries(_owner, doc)
        _add_scope_nonflow_obligations(_owner, self, pid, entries, impacted_reqs, sinks)
