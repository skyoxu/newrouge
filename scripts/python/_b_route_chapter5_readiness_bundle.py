"""Load the committed plan, binding, and owned references."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _load_plan_and_binding_bundle(m, root: Path, origin: dict[str, Any]) -> tuple[dict[str, tuple[dict[str, Any], bytes, dict[str, Any]]], dict[str, tuple[dict[str, Any], bytes, dict[str, Any], dict[str, Any]]], dict[str, str], dict[str, Any], dict[int, dict[str, Any]], dict[int, list[dict[str, Any]]], dict[int, list[dict[str, Any]]]]:
    """Load all applicable committed plans, bindings, sealed log digests, and triplet."""
    obs = m.preflight.Observations(root)
    triplet_raw = {name: obs.read(rel) for name, rel in m.task_resolver.TRIPLET.items()}
    triplet_docs = {name: m.codec.strict_json_loads(raw) for name, raw in triplet_raw.items()}
    task_join = m.records.TaskJoinContext(**triplet_docs)
    master_tasks, views = task_join.indexes()
    back_by_tid: dict[int, list[dict[str, Any]]] = {}
    for row in triplet_docs["back"]:
        back_by_tid.setdefault(row["taskmaster_id"], []).append(row)
    gameplay_by_tid: dict[int, list[dict[str, Any]]] = {}
    for row in triplet_docs["gameplay"]:
        gameplay_by_tid.setdefault(row["taskmaster_id"], []).append(row)

    catalog = m.codec.strict_json_loads(obs.read(m.task_resolver.CATALOG_PATH))
    sealed_digests = m.input_set._build_receipt_seal_index(
        obs, catalog, sorted(set(origin.get("applicable_scope_ids") or []))
    )

    loaded_plans: dict[str, tuple[dict[str, Any], bytes, dict[str, Any]]] = {}
    for pref in origin.get("plan_refs") or []:
        pid = pref["entity_id"]
        praw = obs.read(pref["path"])
        pdoc = m.task_resolver._load_formal_json(obs, pref)
        loaded_plans[pid] = (pref, praw, pdoc)

    loaded_bindings: dict[str, tuple[dict[str, Any], bytes, dict[str, Any], dict[str, Any]]] = {}
    tid = int(origin["task_id"])
    for bref in origin.get("binding_refs") or []:
        pid = bref["entity_id"]
        braw = obs.read(bref["path"])
        bdoc = m.task_resolver._load_formal_json(obs, bref)
        mapping = next((row for row in bdoc.get("task_mappings", []) if row["task_id"] == tid), None)
        if mapping is None:
            m._fail(
                m.codec.ReasonCode.MAPPING_MISMATCH,
                stage=m.codec.Stage.BUNDLE,
                entity_id=str(tid),
                expected=f"task_mapping for task {tid} in binding {bref['path']}",
                actual=pid,
                resume_ref=bref["path"],
            )
        loaded_bindings[pid] = (bref, braw, bdoc, mapping)
        if pid not in loaded_plans:
            pref = bdoc["plan_ref"]
            praw = obs.read(pref["path"])
            pdoc = m.task_resolver._load_formal_json(obs, pref)
            loaded_plans[pid] = (pref, praw, pdoc)

    return loaded_plans, loaded_bindings, sealed_digests, views, master_tasks, back_by_tid, gameplay_by_tid


def _read_owned_ref_bytes(
    m,
    root: Path,
    ref: dict[str, Any],
    *,
    sealed_digests: dict[str, str],
    allow_sealed_logs: bool,
    entity_id: str,
    return_stage: str,
) -> dict[str, bytes | None]:
    """Read and verify all files in an OwnedRef; allow sealed logs only on clean clones."""
    obs = m.preflight.Observations(root)
    result: dict[str, bytes | None] = {}
    for frow in ref.get("files") or []:
        rel = m.preflight.path(frow["path"])
        expected_digest = frow["raw_digest"]
        live = obs.read(rel, optional=True)
        if live is not None:
            actual_digest = m.codec.raw_digest(live)
            if actual_digest != expected_digest:
                m._fail(
                    m.codec.ReasonCode.DIGEST_MISMATCH,
                    stage=m.codec.Stage.CONTENT,
                    entity_id=entity_id,
                    expected={"path": rel, "raw_digest": expected_digest, "return_stage": return_stage},
                    actual={"path": rel, "raw_digest": actual_digest, "return_stage": return_stage},
                    resume_ref=rel,
                )
            result[rel] = live
        elif allow_sealed_logs and rel.startswith("logs/"):
            sealed_entry = sealed_digests.get(rel)
            is_sealed = (
                expected_digest in sealed_entry
                if isinstance(sealed_entry, (set, frozenset, list, tuple))
                else sealed_entry == expected_digest
            )
            if is_sealed:
                result[rel] = None
            else:
                m._fail(
                    m.codec.ReasonCode.FILE_NOT_FOUND,
                    stage=m.codec.Stage.PATH,
                    entity_id=entity_id,
                    expected={"path": rel, "raw_digest": expected_digest, "return_stage": return_stage},
                    actual={"path": rel, "exists": False, "return_stage": return_stage},
                    resume_ref=rel,
                )
        else:
            m._fail(
                m.codec.ReasonCode.FILE_NOT_FOUND,
                stage=m.codec.Stage.PATH,
                entity_id=entity_id,
                expected={"path": rel, "raw_digest": expected_digest, "return_stage": return_stage},
                actual={"path": rel, "exists": False, "return_stage": return_stage},
                resume_ref=rel,
            )
    return result
