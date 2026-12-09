"""Exit task origin inventory."""

from __future__ import annotations

from typing import Any


def _index_exit_frozen_tasks_and_origins(
    _owner, diagnostics, authority_missing_or_corrupt, pol_doc, root_path, orig_doc,
):
    if pol_doc is not None:
        frozen_inv = _owner._load_frozen_a_inventory(root_path, pol_doc, orig_doc, diagnostics)
    else:
        frozen_inv = {
            "valid": False,
            "snapshot_count": 0,
            "ref_digests": [],
            "expected_tasks": {},
            "expected_candidates": {},
        }
    expected_legacy_tasks: dict[int, dict[str, _owner.Any]] = frozen_inv["expected_tasks"]
    expected_legacy_cands: dict[int, dict[str, _owner.Any]] = frozen_inv["expected_candidates"]
    expected_legacy_ids: set[int] = set(expected_legacy_tasks) | set(expected_legacy_cands)

    # 6. Enforce unique task_id rows & 3-way reverse consistency (origins <-> catalog.task_index <-> active bindings).
    origins_by_id: dict[int, dict[str, _owner.Any]] = {}
    duplicate_origin_ids: set[int] = set()
    if orig_doc is not None and isinstance(orig_doc.get("tasks"), list):
        for row in orig_doc["tasks"]:
            if isinstance(row, dict) and type(row.get("task_id")) is int:
                tid = row["task_id"]
                if tid in origins_by_id:
                    authority_missing_or_corrupt = True
                    duplicate_origin_ids.add(tid)
                    diagnostics.append(_owner._diag(
                        _owner.codec.ReasonCode.MAPPING_MISMATCH,
                        _owner.codec.Stage.SCHEMA,
                        f"task:{tid}",
                        "unique task_id in task-origins.v1.json",
                        "duplicate_origin_task_id",
                        _owner.ORIGINS_PATH,
                    ))
                origins_by_id[tid] = row
    return authority_missing_or_corrupt, frozen_inv, expected_legacy_tasks, expected_legacy_cands, expected_legacy_ids, origins_by_id, duplicate_origin_ids


def _index_exit_catalog_tasks_and_bindings(
    _owner, diagnostics, authority_missing_or_corrupt, cat_doc, pub_bindings,
):
    catalog_task_index_by_id: dict[int, dict[str, _owner.Any]] = {}
    duplicate_catalog_task_ids: set[int] = set()
    if cat_doc is not None:
        if not isinstance(cat_doc.get("task_index"), list):
            authority_missing_or_corrupt = True
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.INVALID_TYPE,
                _owner.codec.Stage.SCHEMA,
                "catalog.task_index",
                "list of catalog task_index entries",
                type(cat_doc.get("task_index")).__name__,
                _owner.CATALOG_PATH,
            ))
        else:
            for row in cat_doc["task_index"]:
                if isinstance(row, dict) and type(row.get("task_id")) is int:
                    tid = row["task_id"]
                    if tid in catalog_task_index_by_id:
                        authority_missing_or_corrupt = True
                        duplicate_catalog_task_ids.add(tid)
                        diagnostics.append(_owner._diag(
                            _owner.codec.ReasonCode.MAPPING_MISMATCH,
                            _owner.codec.Stage.SCHEMA,
                            f"task:{tid}",
                            "unique task_id in catalog.task_index",
                            "duplicate_catalog_task_index_id",
                            _owner.CATALOG_PATH,
                        ))
                    catalog_task_index_by_id[tid] = row

    expected_from_bindings: dict[int, dict[str, _owner.Any]] = {}
    for (bpath, bdg), binfo in sorted(pub_bindings.items()):
        bdoc = binfo.get("doc")
        if not isinstance(bdoc, dict):
            continue
        pref = bdoc.get("plan_ref")
        plan_pair = (
            (pref["path"], pref["digest"])
            if isinstance(pref, dict) and type(pref.get("path")) is str and type(pref.get("digest")) is str
            else None
        )
        for mapping in bdoc.get("task_mappings") or []:
            if isinstance(mapping, dict) and type(mapping.get("task_id")) is int:
                tid = mapping["task_id"]
                slot = expected_from_bindings.setdefault(
                    tid,
                    {"plan_pairs": set(), "binding_pairs": set(), "mappings": []},
                )
                if plan_pair is not None:
                    slot["plan_pairs"].add(plan_pair)
                slot["binding_pairs"].add((bpath, bdg))
                slot["mappings"].append((bpath, mapping))
    return authority_missing_or_corrupt, catalog_task_index_by_id, duplicate_catalog_task_ids, expected_from_bindings
