"""Input set binding item projections."""

from __future__ import annotations


def _record_binding_mapping_projection(_owner, pid, bdoc, bref, braw, b_stage, b_return_stage, is_committed, items):
    items[("binding", f"binding:{pid}")] = _owner._make_item(
        category="binding",
        locator=f"binding:{pid}",
        raw_digest=_owner.codec.raw_digest(braw),
        normalization_mode="canonical_json",
        codec_version=_owner.codec.CODEC_VERSION,
        normalized_digest=_owner.codec.canonical_digest(bdoc),
        return_stage=b_return_stage,
        committed=is_committed,
        details={
            "path": bref["path"],
            "plan_id": pid,
            "binding_revision": bdoc["binding_revision"],
            "stage": b_stage,
        },
    )

    # Dedicated 3C task_mappings structural projection (excludes Stage-5 obligation_ids)
    # so 3C mapping edits inside a Stage-4/5 binding still attribute to return_stage="3C".
    b3c_proj = [
        {
            "task_id": m["task_id"],
            "view_refs": sorted(
                m["view_refs"],
                key=lambda v: (v["view"], v["business_id"]),
            ),
            "requirement_ids": sorted(m["requirement_ids"]),
            "flow_ids": sorted(m["flow_ids"]),
            "part_kinds": sorted(m["part_kinds"]),
            "roles": sorted(m["roles"]),
        }
        for m in sorted(bdoc["task_mappings"], key=lambda r: r["task_id"])
    ]
    items[("binding_3c_mappings", f"binding_3c_mappings:{pid}")] = _owner._make_item(
        category="binding_3c_mappings",
        locator=f"binding_3c_mappings:{pid}",
        raw_digest=_owner.codec.raw_digest(_owner._json_raw_bytes(b3c_proj)),
        normalization_mode="binding_3c_mappings_projection",
        codec_version=_owner.codec.CODEC_VERSION,
        normalized_digest=_owner.codec.canonical_digest(b3c_proj),
        return_stage="3C",
        committed=is_committed,
        details={"plan_id": pid, "binding_revision": bdoc["binding_revision"]},
    )


def _record_binding_stage4_projections(_owner, pid, bdoc, b_stage, loaded_plans, items, is_committed):
    if b_stage in ("4", "5"):
        _pref, _praw, pdoc = loaded_plans[pid]
        s4_sem = _owner.ch4_binding.extract_stage4_semantics(pdoc, bdoc)
        s4_norm = {
            k: v
            for k, v in s4_sem.items()
            if k not in ("binding_revision", "stage", "obligations", "task_mappings")
        }
        s4_norm["task_mappings"] = [
            {k: v for k, v in m.items() if k != "obligation_ids"}
            for m in s4_sem.get("task_mappings", [])
        ]
        obl_s4_meta = [
            {"id": o["id"], "stage4_meta": o["stage4_meta"]}
            for o in s4_sem.get("obligations", [])
            if o.get("stage4_meta")
        ]
        items[("stage4_semantics", f"stage4_semantics:{pid}")] = _owner._make_item(
            category="stage4_semantics",
            locator=f"stage4_semantics:{pid}",
            raw_digest=_owner.codec.raw_digest(_owner._json_raw_bytes(s4_sem)),
            normalization_mode="stage4_semantics_projection",
            codec_version=_owner.codec.CODEC_VERSION,
            normalized_digest=_owner.codec.canonical_digest(s4_norm),
            return_stage="4",
            committed=is_committed,
            details={"plan_id": pid, "stage": b_stage, "binding_revision": bdoc["binding_revision"]},
        )
        if obl_s4_meta:
            items[("stage4_obligation_meta", f"stage4_obligation_meta:{pid}")] = _owner._make_item(
                category="stage4_obligation_meta",
                locator=f"stage4_obligation_meta:{pid}",
                raw_digest=_owner.codec.raw_digest(_owner._json_raw_bytes(obl_s4_meta)),
                normalization_mode="stage4_obligation_meta_projection",
                codec_version=_owner.codec.CODEC_VERSION,
                normalized_digest=_owner.codec.canonical_digest(obl_s4_meta),
                return_stage="5" if b_stage == "5" else "4",
                committed=is_committed,
                details={"plan_id": pid, "stage": b_stage, "binding_revision": bdoc["binding_revision"]},
            )
