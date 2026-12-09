"""Chapter4 binding stage4 assets."""

from __future__ import annotations

from typing import Any


def _require_planned_target(_owner, root, virtual_files, item, obj_id, target_ref, later_checks, required_checks):
    _owner._require(
        item.get("claimed_passed") is not True,
        "planned implementation object must not claim passed/implemented",
        obj_id,
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=obj_id,
        return_stage="4",
    )
    missing_checks = [c for c in required_checks if c not in later_checks]
    _owner._require(
        bool(later_checks) and not missing_checks,
        list(required_checks),
        {"later_checks": later_checks, "missing": missing_checks},
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=obj_id,
        return_stage="4",
    )
    if target_ref is not None:
        # Planned target_ref, if provided, must not point to a fake or nonexistent artifact.
        for frow in target_ref["files"]:
            rel = frow["path"]
            raw = virtual_files.get(rel) if rel in virtual_files else _owner._read_bytes(root, rel, optional=True)
            _owner._require(
                raw is not None and _owner.codec.raw_digest(raw) == frow["raw_digest"],
                "null target_ref for planned object or real unchanged reference",
                rel,
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                entity_id=obj_id,
                resume_ref=rel,
                return_stage="4",
            )
            if rel.endswith((".tscn", ".tres", ".cs")):
                _owner._require(
                    _owner._FAKE_NODE_RE.search(raw.decode("utf-8", errors="replace")) is None,
                    "no fake node or stub artifact",
                    rel,
                    _owner.codec.ReasonCode.SEMANTIC_ERROR,
                    entity_id=obj_id,
                    resume_ref=rel,
                    return_stage="4",
                )


def _require_existing_target(
    _owner,
    root,
    virtual_files,
    obj_id,
    kind,
    expected_type,
    target_ref,
    later_checks,
    required_checks,
    event_types_map,
):
    _owner._require(
        target_ref is not None,
        "non-null OwnedRef target_ref for existing implementation object",
        obj_id,
        _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
        entity_id=obj_id,
        return_stage="4",
    )
    if not later_checks:
        later_checks = list(required_checks)
    for frow in target_ref["files"]:
        rel = _owner.codec.validate_reference_path(frow["path"])
        raw = virtual_files.get(rel) if rel in virtual_files else _owner._read_bytes(root, rel, optional=True)
        _owner._require(
            raw is not None,
            f"existing file {rel} for existing object {obj_id}",
            None,
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            entity_id=obj_id,
            resume_ref=rel,
            return_stage="4",
        )
        actual_sha = _owner.codec.raw_digest(raw)
        _owner._require(
            actual_sha == frow["raw_digest"],
            frow["raw_digest"],
            actual_sha,
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
            entity_id=obj_id,
            resume_ref=rel,
            return_stage="4",
        )
        _owner._verify_existing_asset_content(
            obj_id=obj_id,
            kind=kind,
            expected_type=expected_type,
            rel_path=rel,
            raw=raw,
            event_types_map=event_types_map,
        )
    return later_checks


def _build_stage4_object(
    _owner,
    *,
    root,
    virtual_files,
    event_types_map,
    conserved_task_ids,
    conserved_task_set,
    obj_id: str,
    kind: str,
    item: dict[str, Any],
    lifecycle_payload: dict[str, Any],
) -> dict[str, Any]:
    resp_tids = list(item["responsible_task_ids"])
    _owner._require(
        bool(resp_tids),
        "nonempty responsible_task_ids",
        obj_id,
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=obj_id,
        return_stage="4",
    )
    unknown_tids = [t for t in resp_tids if t not in conserved_task_set]
    _owner._require(
        not unknown_tids,
        conserved_task_ids,
        unknown_tids,
        _owner.codec.ReasonCode.MAPPING_MISMATCH,
        entity_id=obj_id,
        return_stage="3C",
    )
    availability = item["availability"]
    expected_type = item["expected_type"]
    target_ref = _owner.deepcopy(item.get("target_ref"))
    later_checks = list(item.get("later_checks") or [])
    required_checks = _owner.REQUIRED_LATER_CHECKS[kind]

    if availability == "planned":
        _require_planned_target(_owner, root, virtual_files, item, obj_id, target_ref, later_checks, required_checks)
    else:
        later_checks = _require_existing_target(_owner,
            root, virtual_files, obj_id, kind, expected_type, target_ref, later_checks, required_checks, event_types_map,
        )
    lifecycle_str = _owner.STAGE4_LIFECYCLE_PREFIX + _owner._compact_json(lifecycle_payload)
    return {
        "id": obj_id,
        "kind": kind,
        "availability": availability,
        "responsible_task_ids": sorted(set(resp_tids)),
        "expected_type": expected_type,
        "lifecycle": lifecycle_str,
        "target_ref": target_ref,
        "later_checks": sorted(set(later_checks)),
    }
