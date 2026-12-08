"""Knowledge projection runtime backlink observation."""

from __future__ import annotations

from typing import Any


def _collect_runtime_run_backlinks(_owner, ctx, run_dirs, backlinks):
    for run in run_dirs:
        rel = f"{_owner.MVG_ACCEPTANCE_DIR}/{run}/summary.json"
        raw = ctx.logs.read(rel)
        if raw is None:
            continue
        summary = _owner._strict_parse(ctx, raw, rel, blocking=False, status="invalid_evidence",
                                subject={"kind": "runtime_summary", "id": rel})
        if not isinstance(summary, dict):
            backlinks.append({"kind": "mvg_summary", "path": rel, "sha256": _owner._sha256(raw),
                              "status": "unreadable", "runtime_verified": False, "credited": False})
            continue
        receipt_rel = f"{_owner.MVG_ACCEPTANCE_DIR}/{run}/coverage-receipt.json"
        receipt_state, receipt, receipt_raw = _owner._load_receipt(ctx, receipt_rel)
        fixture = bool(summary.get("protocol_fixture_only") is True
                       or ((receipt or {}).get("environment") or {}).get("protocol_fixture_only") is True)
        coverage = summary.get("coverage")
        link = {
            "kind": "mvg_summary", "path": rel, "sha256": _owner._sha256(raw),
            "run_id": summary.get("run_id"), "source_revision": summary.get("source_revision"),
            "snapshot_digest": summary.get("snapshot_digest"),
            "original_executed_at": summary.get("original_executed_at") or summary.get("finished_at"),
            "runtime_verified": summary.get("runtime_verified") is True and not fixture,
            "evidence_levels": _owner._receipt_levels(receipt) if receipt else [],
            "manifest": summary.get("manifest"), "manifest_sha256": summary.get("manifest_sha256"),
            "status": summary.get("status"), "mode": summary.get("mode"),
            "protocol_fixture_only": fixture,
            "coverage_mode": coverage.get("mode") if isinstance(coverage, dict) else summary.get("coverage_mode"),
            "workspace_dirty": bool(summary.get("workspace_dirty")), "credited": False,
            "receipt_state": receipt_state,
        }
        if receipt_state != "absent":
            link["coverage_receipt"] = {
                "kind": "coverage_receipt", "path": receipt_rel,
                "sha256": _owner._sha256(receipt_raw) if receipt_raw is not None else None,
                "status": receipt_state,
            }
        if receipt is not None:
            link["coverage_receipt"].update({
                "run_id": receipt.get("run_id"), "source_revision": receipt.get("source_revision"),
                "snapshot_digest": receipt.get("snapshot_digest"), "receipt_id": receipt.get("receipt_id"),
                "original_executed_at": receipt.get("original_executed_at") or receipt.get("finished_at"),
                "runtime_verified": receipt.get("runtime_verified") is True and not fixture,
                "evidence_levels": _owner._receipt_levels(receipt), "scope_id": receipt.get("scope_id"),
                "scope_kind": _owner._receipt_scope_kind(receipt),
            })
            ctx.values["receipt:" + rel] = receipt
        backlinks.append(link)


def _collect_runtime_index_backlinks(_owner, ctx, backlinks):
    for name, kind in (("latest.json", "runtime_latest"), ("workspace-latest.json", "runtime_workspace_latest")):
        rel = f"{_owner.RUNTIME_DIR}/{name}"
        raw = ctx.logs.read(rel)
        if raw is None:
            continue
        doc = _owner._strict_parse(ctx, raw, rel, blocking=False, status="invalid_evidence",
                            subject={"kind": "runtime_index", "id": rel})
        if not isinstance(doc, dict):
            backlinks.append({"kind": kind, "path": rel, "sha256": _owner._sha256(raw), "status": "unreadable",
                              "runtime_verified": False, "credited": False})
            continue
        rows = []
        for row in _owner._as_list(doc.get("tasks")):
            if not isinstance(row, dict) or _owner._id(row.get("task_id")) is None:
                continue
            rows.append({"task_id": _owner._id(row.get("task_id")), "status": row.get("status"),
                         "source_revision": row.get("source_revision"),
                         "original_executed_at": row.get("finished_at"),
                         "verification_mode": row.get("verification_mode", "main"),
                         "integrity": _owner._runtime_row_integrity(ctx, row),
                         "evidence_level": _owner._runtime_row_level(ctx, row)})
        backlinks.append({
            "kind": kind, "path": rel, "sha256": _owner._sha256(raw), "run_id": doc.get("run_id"),
            "source_revision": doc.get("source_revision"), "snapshot_digest": doc.get("snapshot_digest"),
            "original_executed_at": doc.get("finished_at") or doc.get("original_executed_at"),
            "runtime_verified": False, "evidence_levels": [],
            "verification_mode": doc.get("verification_mode", "main" if kind == "runtime_latest" else "workspace"),
            "tasks": rows, "credited": False,
        })


def _runtime_backlinks(_owner, ctx: _Context) -> list[dict[str, Any]]:
    backlinks: list[dict[str, Any]] = []
    run_dirs = [d for d in ctx.logs.children(_owner.MVG_ACCEPTANCE_DIR, limit=100000)[1]]
    run_dirs = sorted(run_dirs, reverse=True)[:_owner.MAX_RUNTIME_RUNS]
    _collect_runtime_run_backlinks(_owner, ctx, run_dirs, backlinks)
    _collect_runtime_index_backlinks(_owner, ctx, backlinks)
    return backlinks


def _runtime_row_integrity(_owner, ctx: _Context, row: dict[str, Any]) -> bool:
    """Mirror project_health_knowledge.apply_runtime_results row integrity rules."""
    required = {"task_id", "source_revision", "test_refs", "scenes", "status", "started_at", "finished_at",
                "evidence_path"}
    if not required <= set(row) or row.get("verification_mode", "main") != "main":
        return False
    refs = row.get("test_refs")
    if not isinstance(refs, list) or not refs:
        return False
    for ref in refs:
        if type(ref) is not str or not _owner._GODOT_TEST_RE.fullmatch(ref) or ".." in _owner.PurePosixPath(ref).parts:
            return False
    evidence_path = row.get("evidence_path")
    if type(evidence_path) is not str or not evidence_path.startswith(_owner.RUNTIME_DIR + "/"):
        return False
    evidence = _owner._strict_parse(ctx, ctx.logs.read(evidence_path), evidence_path, blocking=False,
                             status="invalid_evidence")
    return isinstance(evidence, dict) and evidence == row


def _runtime_row_level(_owner, ctx: _Context, row: dict[str, Any]) -> str:
    """real_engine_input only when attested by a sealed receipt; else scene_method for verified GdUnit."""
    receipt_rel = row.get("coverage_receipt_path")
    if type(receipt_rel) is str and receipt_rel.startswith("logs/"):
        state, receipt, _raw = _owner._load_receipt(ctx, receipt_rel)
        if state == "valid" and receipt.get("runtime_verified") is True \
                and "real_engine_input" in _owner._receipt_levels(receipt):
            return "real_engine_input"
    refs = row.get("test_refs")
    if isinstance(refs, list) and refs and all(type(r) is str and _owner._GODOT_TEST_RE.fullmatch(r) for r in refs):
        return "scene_method"
    return "unverified"
