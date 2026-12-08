"""Clean clone compaction."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _compact_clone_authority_artifacts(_owner, plan_fp, dst_root):
    plan_doc = _owner.codec.strict_json_loads(plan_fp.read_bytes())
    block_ids: set[str] = set()
    _owner._collect_plan_block_ids(plan_doc, block_ids)
    src_rev = plan_doc["source_identity"]["source_revision"]
    src_dg = plan_doc["source_identity"]["source_manifest_digest"]
    gdd_rel = "docs/gdd/GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md"
    seeds = {
        _owner.SNAPSHOT_REL: {
            "schema_version": "newrouge.b-route-protection-snapshot.v1",
            "tasks": [],
            "frozen_a": {"candidates": []},
        },
        "logs/ci/2026-11-26/b-route-sources/reward-52-src-r5/prepare-01/prepare/source-manifest.json": {
            "schema_version": "chapter3.source-manifest.v1",
            "source_revision": src_rev,
            "manifest_sha256": src_dg,
            "sources": [{"path": gdd_rel, "source_type": "markdown"}],
        },
        "logs/ci/2026-11-26/b-route-sources/reward-52-src-r5/prepare-01/prepare/source-blocks.json": {
            "schema_version": "newrouge.source-blocks.v1",
            "source_revision": src_rev,
            "source_manifest_sha256": src_dg,
            "blocks": [{"block_id": bid, "source_path": gdd_rel} for bid in sorted(block_ids)],
        },
        "logs/ci/mvg-planning/reward-52-mvg-r9/accepted-chain/admission-review.json": {
            "schema_version": "newrouge.b-route-admission-chain.v1",
            "verdict": "approved",
            "final_machine_status": "admitted",
            "findings": [],
        },
        "logs/ci/mvg-planning/reward-52-mvg-r9/handoff.json": {
            "schema_version": "synthetic.handoff.v1",
            "proposal": {"content": {"source_identity": plan_doc["source_identity"], "requirements": plan_doc["requirements"]}},
        },
    }
    for rel, doc in seeds.items():
        p = dst_root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(_owner.projection.serialized(doc))

    _owner._refresh_log_owned_refs(plan_doc, dst_root)
    p1_raw = _owner.projection.serialized(plan_doc)
    plan_fp.write_bytes(p1_raw)
    p1_ref = _owner.projection.reference(_owner.PLAN_1_REL, p1_raw)
    raw_map: dict[str, str] = {rel: _owner.codec.raw_digest((dst_root / rel).read_bytes()) for rel in seeds}
    raw_map[_owner.PLAN_1_REL] = _owner.codec.raw_digest(p1_raw)
    return p1_ref, raw_map


def _compact_clone_plan_and_origin_refs(_owner, dst_root, p1_ref, raw_map):
    b_refs: dict[str, dict[str, _owner.Any]] = {}
    bind_dir = dst_root / f"docs/planning/b-route/bindings/{_owner.dual_path.DEFAULT_PLAN_ID}"
    if bind_dir.is_dir():
        for bf in sorted(bind_dir.glob("*.json")):
            brel = f"docs/planning/b-route/bindings/{_owner.dual_path.DEFAULT_PLAN_ID}/{bf.name}"
            bdoc = _owner.codec.strict_json_loads(bf.read_bytes())
            bdoc["plan_ref"] = _owner.deepcopy(p1_ref)
            _owner._refresh_log_owned_refs(bdoc, dst_root)
            braw = _owner.projection.serialized(bdoc)
            bf.write_bytes(braw)
            b_refs[brel] = _owner.projection.reference(brel, braw)
            raw_map[brel] = _owner.codec.raw_digest(braw)

    pol_doc = _owner.codec.strict_json_loads((dst_root / _owner.POLICY_PATH).read_bytes())
    _owner._refresh_log_owned_refs(pol_doc, dst_root)
    pol_raw = _owner.projection.serialized(pol_doc)
    (dst_root / _owner.POLICY_PATH).write_bytes(pol_raw)
    pol_ref = _owner.projection.reference(_owner.POLICY_PATH, pol_raw)
    raw_map[_owner.POLICY_PATH] = _owner.codec.raw_digest(pol_raw)

    orig_doc = _owner.codec.strict_json_loads((dst_root / _owner.ORIGINS_PATH).read_bytes())
    _owner._refresh_log_owned_refs(orig_doc, dst_root)
    for trow in orig_doc.get("tasks") or []:
        trow["plan_refs"] = [_owner.deepcopy(p1_ref)]
        if _owner.BINDING_5_REL in b_refs:
            trow["binding_refs"] = [_owner.deepcopy(b_refs[_owner.BINDING_5_REL])]
    orig_raw = _owner.projection.serialized(orig_doc)
    (dst_root / _owner.ORIGINS_PATH).write_bytes(orig_raw)
    orig_ref = _owner.projection.reference(_owner.ORIGINS_PATH, orig_raw)
    raw_map[_owner.ORIGINS_PATH] = _owner.codec.raw_digest(orig_raw)
    return b_refs, pol_ref, orig_ref


def _compact_clone_receipt_targets(_owner, dst_root, p1_ref, raw_map, b_refs):
    commits_dir = dst_root / "docs/planning/b-route/commits"
    commit_docs: dict[str, dict[str, _owner.Any]] = {}
    for cp in sorted(commits_dir.glob("*.json")):
        crel = f"docs/planning/b-route/commits/{cp.name}"
        cdoc = _owner.codec.strict_json_loads(cp.read_bytes())
        if isinstance(cdoc, dict) and cdoc.get("schema_version") == "newrouge.b-route-commit.v1":
            commit_docs[crel] = cdoc
            raw_map[crel] = _owner.codec.raw_digest(cp.read_bytes())

    for _ in range(len(commit_docs) + 1):
        for crel, cdoc in commit_docs.items():
            cdoc["plan_refs"] = [_owner.deepcopy(p1_ref) if r.get("path") == _owner.PLAN_1_REL else r for r in cdoc.get("plan_refs", [])]
            cdoc["binding_refs"] = [_owner.deepcopy(b_refs[r["path"]]) if r.get("path") in b_refs else r for r in cdoc.get("binding_refs", [])]
            for rd in cdoc.get("resolved_definitions") or []:
                if isinstance(rd.get("plan_ref"), dict) and rd["plan_ref"].get("path") == _owner.PLAN_1_REL:
                    rd["plan_ref"] = _owner.deepcopy(p1_ref)
            for tgt in cdoc.get("targets") or []:
                tp = tgt.get("path")
                if tp in raw_map and tgt.get("verification_mode") == "immutable_bytes":
                    tgt["after_digest"] = raw_map[tp]
                    tgt["projection_digest"] = raw_map[tp]
            kept_auth = []
            for pin in cdoc.get("authority") or []:
                pnorm = pin["path"].replace("\\", "/").strip("/")
                if pnorm.startswith("logs/") and not (dst_root / pnorm).is_file():
                    continue
                pc = dict(pin)
                if pnorm in raw_map:
                    if pc.get("before_digest") is not None:
                        pc["before_digest"] = raw_map[pnorm]
                    if pc.get("after_digest") is not None:
                        pc["after_digest"] = raw_map[pnorm]
                kept_auth.append(pc)
            cdoc["authority"] = kept_auth
            raw_map[crel] = _owner.codec.raw_digest(_owner.projection.serialized(cdoc))

    for crel, cdoc in commit_docs.items():
        (dst_root / crel).write_bytes(_owner.projection.serialized(cdoc))


def _rewrite_clone_catalog_references(_owner, dst_root, p1_ref, raw_map, b_refs, pol_ref, orig_ref):
    cat_path = dst_root / _owner.CATALOG_PATH
    cat_doc = _owner.codec.strict_json_loads(cat_path.read_bytes())
    cat_doc["policy_ref"] = _owner.deepcopy(pol_ref)
    cat_doc["origins_ref"] = _owner.deepcopy(orig_ref)
    for sh in cat_doc.get("scope_heads") or []:
        sh["plan_refs"] = [_owner.deepcopy(p1_ref) if r.get("path") == _owner.PLAN_1_REL else r for r in sh.get("plan_refs", [])]
        sh["binding_refs"] = [_owner.deepcopy(b_refs[r["path"]]) if r.get("path") in b_refs else r for r in sh.get("binding_refs", [])]
        rref = sh.get("receipt_ref")
        if isinstance(rref, dict) and rref.get("path") in raw_map:
            rref["digest"] = raw_map[rref["path"]]
    for do in cat_doc.get("definition_owners") or []:
        if isinstance(do.get("plan_ref"), dict) and do["plan_ref"].get("path") == _owner.PLAN_1_REL:
            do["plan_ref"] = _owner.deepcopy(p1_ref)
    for ti in cat_doc.get("task_index") or []:
        ti["plan_refs"] = [_owner.deepcopy(p1_ref) if r.get("path") == _owner.PLAN_1_REL else r for r in ti.get("plan_refs", [])]
        ti["binding_refs"] = [_owner.deepcopy(b_refs[r["path"]]) if r.get("path") in b_refs else r for r in ti.get("binding_refs", [])]
    cat_path.write_bytes(_owner.projection.serialized(cat_doc))


def _compact_clean_clone_commits_in_isolated_ws(_owner, dst_root: Path) -> None:
    """Seed minimal synthetic logs/ and reseal isolated dst_root bundle when src_root has no logs/."""
    plan_fp = dst_root / _owner.PLAN_1_REL
    if not plan_fp.is_file():
        return
    p1_ref, raw_map = _compact_clone_authority_artifacts(_owner, plan_fp, dst_root)

    b_refs, pol_ref, orig_ref = _compact_clone_plan_and_origin_refs(_owner, dst_root, p1_ref, raw_map)

    _compact_clone_receipt_targets(_owner, dst_root, p1_ref, raw_map, b_refs)

    _rewrite_clone_catalog_references(_owner, dst_root, p1_ref, raw_map, b_refs, pol_ref, orig_ref)
