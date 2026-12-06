"""Clean-clone fixture protection snapshot and log-ref helpers for Story 5.9/5.10 tests."""
from __future__ import annotations

from pathlib import Path
import shutil
from typing import Any

import _b_route_a_exit_gate as a_exit_gate
import _b_route_codec as codec
import _b_route_commit_projection as projection
import _b_route_protection as protection
import _b_route_records as records


def _write_json(dst: Path, doc: dict[str, Any]) -> bytes:
    raw = projection.serialized(doc)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(raw)
    return raw


def _has_missing_evidence_ref(root: Path, rows: list[dict[str, Any]]) -> bool:
    for row in rows:
        for entry in row.get("evidence_refs") or []:
            raw = entry if type(entry) is str else (entry.get("path") or entry.get("ref") if isinstance(entry, dict) else "")
            rel = str(raw).partition("#")[0].strip()
            if rel and not (root / rel).is_file():
                return True
    return False


def build_synthetic_protection_snapshot(dst_root: Path, snapshot_rel: str) -> bytes:
    """Build a schema-valid Story 1.5 protection snapshot for clean-clone test workspaces."""
    read = lambda rel: codec.strict_json_loads((dst_root / rel).read_bytes())
    tasks_doc, back_doc, gameplay_doc = read(a_exit_gate.TRIPLET["master"]), read(a_exit_gate.TRIPLET["back"]), read(a_exit_gate.TRIPLET["gameplay"])
    b_ids = {r["task_id"] for r in read(a_exit_gate.ORIGINS_PATH).get("tasks", []) if isinstance(r, dict) and type(r.get("task_id")) is int}
    group = lambda rows: {tid: [r for r in rows if r["taskmaster_id"] == tid] for tid in {r["taskmaster_id"] for r in rows}}
    back_by_id, gameplay_by_id = group(back_doc), group(gameplay_doc)
    task_entries, candidates = [], []
    for m_row in sorted(tasks_doc["master"]["tasks"], key=lambda r: r["id"]):
        tid = m_row["id"]
        if tid in b_ids:
            continue
        b_rows, g_rows = back_by_id.get(tid, []), gameplay_by_id.get(tid, [])
        def_dg = codec.canonical_digest({"master": protection.task_definition_projection(m_row), "back": [protection.task_definition_projection(r) for r in b_rows], "gameplay": [protection.task_definition_projection(r) for r in g_rows]})
        blockers = ["committed_reverse_governance_not_proven", *(["historical_evidence_not_proven"] if _has_missing_evidence_ref(dst_root, [m_row, *b_rows, *g_rows]) else [])]
        task_entries.append({"task_id": tid, "definition_digest": def_dg})
        candidates.append({"task_id": tid, "definition_digest": def_dg, "blocking_reasons": blockers})
    return _write_json(dst_root / snapshot_rel, {"schema_version": protection.SCHEMA, "capture_complete": True, "tasks": task_entries, "frozen_a": {"candidates": candidates}})


def ensure_fixture_protection_snapshot(src_root: Path, dst_root: Path, snapshot_rel: str) -> bool:
    """Copy real snapshot.json when present; synthesize a clean-clone fixture snapshot otherwise."""
    src, dst = src_root / snapshot_rel, dst_root / snapshot_rel
    if src.is_file():
        if src.resolve() != dst.resolve():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        return False
    build_synthetic_protection_snapshot(dst_root, snapshot_rel)
    return True


def _walk_log_files(*docs: dict[str, Any]):
    for doc_item in docs:
        for child in records._walk(doc_item):
            if set(child) == {"owner", "ref", "files"}:
                for frow in child["files"]:
                    fpath = str(frow.get("path", ""))
                    if fpath.startswith("logs/"):
                        yield str(child.get("ref", "")), fpath, frow


def rewrite_log_digests(doc: dict[str, Any], replacements: dict[str, str]) -> None:
    for _, fpath, frow in _walk_log_files(doc):
        if fpath in replacements:
            frow["raw_digest"] = replacements[fpath]


def _synth_log_payload(plan_doc: dict[str, Any], ref_str: str, fpath: str) -> dict[str, Any]:
    src = plan_doc.get("source_identity") or {}
    if fpath.endswith("source-manifest.json"):
        return {"source_revision": src.get("source_revision"), "manifest_sha256": src.get("source_manifest_digest")}
    if fpath.endswith("source-blocks.json"):
        block_ids = {b for node in records._walk(plan_doc) for b in (node.get("source_block_ids") or []) if type(b) is str}
        return {"source_revision": src.get("source_revision"), "source_manifest_sha256": src.get("source_manifest_digest"), "blocks": [{"block_id": b} for b in sorted(block_ids)]}
    return {"proposal": {"content": {}}} if "#/proposal/content" in ref_str else {"clean_clone_fixture": True}


def seal_fixture_plan_and_log_refs(iso: Path, plan_rel: str, snapshot_rel: str, snap_dg: str, bind_doc: dict[str, Any], orig_doc: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, str]]:
    """Synthesize absent gitignored logs/** OwnedRef targets and sync digests into plan/binding."""
    plan_path = iso / plan_rel
    plan_raw = plan_path.read_bytes()
    plan_doc, synthesized = codec.strict_json_loads(plan_raw), {}
    for ref_str, fpath, _ in _walk_log_files(plan_doc, orig_doc):
        if fpath != snapshot_rel and not (iso / fpath).is_file():
            synthesized[fpath] = codec.raw_digest(_write_json(iso / fpath, _synth_log_payload(plan_doc, ref_str, fpath)))
    if synthesized:
        rewrite_log_digests(plan_doc, synthesized)
        plan_raw = _write_json(plan_path, plan_doc)
    plan_ref = projection.reference(plan_rel, plan_raw)
    if synthesized:
        bind_doc["plan_ref"] = plan_ref
    return plan_doc, plan_ref, {snapshot_rel: snap_dg, **synthesized}


def sync_catalog_and_collect_pins(cat_doc: dict[str, Any], plan_ref: dict[str, Any], closure_rel: str, closure_dg: str, *docs: dict[str, Any]) -> dict[str, str]:
    for owner in cat_doc.get("definition_owners") or []:
        if isinstance(owner, dict) and (owner.get("plan_ref") or {}).get("entity_id") == plan_ref["entity_id"]:
            owner["plan_ref"] = plan_ref
    return {closure_rel: closure_dg, **{fpath: frow["raw_digest"] for _, fpath, frow in _walk_log_files(*docs)}}


def assert_live_root_snapshot_counts(tc: Any, payload: dict[str, Any], payload_req: dict[str, Any], *, has_snapshot: bool, snapshot_rel: str) -> None:
    counts, (status, active_a, unknown, hist) = payload["counts"], (("blocked", 46, 87, 87) if has_snapshot else ("unknown", 0, 133, 0))
    if not has_snapshot:
        tc.assertTrue(any(d.get("reason_code") == "file_not_found" for d in payload["diagnostics"]))
        tc.assertTrue(any(r.get("path") == snapshot_rel and r.get("live_raw_digest") is None for r in payload["authority_digest_map"]["frozen_a_refs_digests"]))
    tc.assertEqual((status, active_a, unknown, hist, status), (payload["eligibility_status"], counts["active_a_count"], counts["unknown_count"], counts["historical_evidence_not_proven_count"], payload_req["eligibility_status"]))
