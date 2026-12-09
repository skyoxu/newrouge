"""Chapter4 binding stage4 parts."""

from __future__ import annotations

from typing import Any


def _tag_stage4_parts(_owner, parts_map, ui_meta):
    stage4_prefixes = (_owner.STAGE4_LIFECYCLE_PREFIX, _owner.STAGE4_PART_PREFIX, _owner.STAGE4_UI_PREFIX, _owner.STAGE4_OBL_PREFIX)
    for part in parts_map.values():
        rat = part["rationale"]
        for pfx in stage4_prefixes:
            rat = rat.split(" | " + pfx, 1)[0].strip()
        part["rationale"] = rat
        cleaned_resps: list[str] = []
        for resp in part.get("responsibilities", []):
            if any(resp.startswith(pfx) for pfx in stage4_prefixes):
                continue
            stripped_resp = resp
            for pfx in stage4_prefixes:
                stripped_resp = stripped_resp.split(" | " + pfx, 1)[0].strip()
            if stripped_resp and stripped_resp not in cleaned_resps:
                cleaned_resps.append(stripped_resp)
        part["responsibilities"] = cleaned_resps

    ui_tag = _owner.STAGE4_UI_PREFIX + _owner._compact_json(ui_meta)
    scene_part = parts_map["scene"]
    if scene_part["applicability"] == "applicable":
        if ui_tag not in scene_part["responsibilities"]:
            scene_part["responsibilities"].append(ui_tag)
    else:
        base_rat = scene_part["rationale"].split(" | " + _owner.STAGE4_UI_PREFIX, 1)[0]
        scene_part["rationale"] = f"{base_rat} | {ui_tag}"

    ordered_parts = [parts_map[kind] for kind in _owner.PART_KINDS]
    applicable_part_kinds = {p["kind"] for p in ordered_parts if p["applicability"] == "applicable"}
    return ordered_parts, applicable_part_kinds


def _assign_stage4_task_parts(
    _owner,
    request,
    mapping_by_tid,
    conserved_task_ids,
    applicable_part_kinds,
    impl_objects,
    plan_id,
):
    task_part_overrides = request.get("task_part_kinds") or {}
    for tid_str, pkinds in task_part_overrides.items():
        tid = int(tid_str)
        _owner._require(
            tid in mapping_by_tid,
            conserved_task_ids,
            tid,
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            entity_id=str(tid),
            return_stage="3C",
        )
        invalid_pk = [k for k in pkinds if k not in applicable_part_kinds]
        _owner._require(
            not invalid_pk,
            sorted(applicable_part_kinds),
            invalid_pk,
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            entity_id=str(tid),
            return_stage="4",
        )
        mapping_by_tid[tid]["part_kinds"] = sorted(set(pkinds))

    # Also keep existing mapping part_kinds valid against applicable_part_kinds.
    covered_part_kinds: set[str] = set()
    for tid in conserved_task_ids:
        row = mapping_by_tid[tid]
        row["part_kinds"] = sorted(k for k in row["part_kinds"] if k in applicable_part_kinds)
        covered_part_kinds.update(row["part_kinds"])
    # Also count parts explicitly covered by refined implementation_objects.
    kind_to_part = {
        "command": "domain_rules",
        "read_only_state": "domain_rules",
        "adapter": "csharp_adapter",
        "binding": "binding",
        "scene": "scene",
        "resource": "binding",
    }
    for obj in impl_objects:
        mapped_part = kind_to_part[obj["kind"]]
        if mapped_part in applicable_part_kinds:
            covered_part_kinds.add(mapped_part)
            for tid in obj["responsible_task_ids"]:
                if mapped_part not in mapping_by_tid[tid]["part_kinds"]:
                    mapping_by_tid[tid]["part_kinds"] = sorted(set(mapping_by_tid[tid]["part_kinds"]) | {mapped_part})

    orphan_parts = sorted(applicable_part_kinds - covered_part_kinds)
    _owner._require(
        not orphan_parts,
        "zero orphan applicable four-part responsibilities",
        {"orphan_parts": orphan_parts},
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=plan_id,
        return_stage="4",
    )


def _merge_stage4_obligations(
    _owner,
    prior_binding,
    request,
    req_ids_in_plan,
    plan_ref,
    flow_owners,
    conserved_task_set,
    conserved_task_ids,
    mapping_by_tid,
):
    obligations_by_id: dict[str, dict[str, Any]] = {
        row["id"]: _owner.deepcopy(row) for row in prior_binding.get("obligations", [])
    }
    for obl in request.get("obligations") or []:
        oid = obl["id"]
        for rid in obl["requirement_ids"]:
            _owner._require(
                rid in req_ids_in_plan,
                "requirement declared in committed 3B plan",
                rid,
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                entity_id=rid,
                resume_ref=plan_ref["path"],
                return_stage="3A",
            )
        for fid in obl["flow_ids"]:
            _owner._require(
                fid in flow_owners,
                "flow declared in catalog definition_owners",
                fid,
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                entity_id=fid,
                resume_ref=_owner.records.CATALOG_PATH,
                return_stage="3B",
            )
        obl_tids = list(obl.get("task_ids") or [])
        for tid in obl_tids:
            _owner._require(
                tid in conserved_task_set,
                conserved_task_ids,
                tid,
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                entity_id=oid,
                return_stage="3C",
            )
            if oid not in mapping_by_tid[tid]["obligation_ids"]:
                mapping_by_tid[tid]["obligation_ids"] = sorted(set(mapping_by_tid[tid]["obligation_ids"]) | {oid})
        obl_meta = {"stage": "4", "task_ids": sorted(set(obl_tids)), "test_ids": sorted(set(obl["test_ids"]))}
        resp_text = obl["responsibility"].split(" | " + _owner.STAGE4_OBL_PREFIX, 1)[0]
        obligations_by_id[oid] = {
            "id": oid,
            "requirement_ids": sorted(set(obl["requirement_ids"])),
            "flow_ids": sorted(set(obl["flow_ids"])),
            "test_ids": sorted(set(obl["test_ids"])),
            "responsibility": f"{resp_text} | {_owner.STAGE4_OBL_PREFIX}{_owner._compact_json(obl_meta)}",
            "verification_refs": _owner.deepcopy(obl.get("verification_refs") or []),
        }
    return obligations_by_id
