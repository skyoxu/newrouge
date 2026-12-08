"""Bridge current readiness into reconciliation and closure consumers."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def load_b_route_task_readiness(
    m,
    root: Path,
    task_id: str,
    *,
    readiness_path: Path | str | None,
    reconciliation_path: Path | str | None,
    operation: str | None,
    lock_mode: str,
) -> tuple[bool, dict[str, Any], str]:
    """Bridge for chapter5_semantic_reconciliation.load_task_readiness when B traces exist.

    Returns:
      - None if the task is verified frozen A (or explicit_not_enabled_a) with no B-route artifact,
        signaling the caller to run the legacy A readiness check.
      - (ok, payload, reason) directly for all B-route or blocked tasks (never falling back to legacy).
    """
    root_path = Path(root).resolve()
    tid_str = m._canonical_task_id_str(task_id)
    if m._POS_INT_RE.fullmatch(tid_str) is None:
        return False, {}, "b_route_task_id_invalid:return_stage=5"
    tid = int(tid_str)

    origin = m.task_resolver.resolve_task_origin(root_path, tid, operation=operation)
    rdy_preview = _load_readiness_preview(m, root_path, tid, readiness_path)

    if origin["route"] == "blocked" or not origin["ok"] or not origin["stable"]:
        diags = list(origin.get("diagnostics") or [])
        rstage = m._earliest_stage([m._extract_return_stage_from_diag(d) for d in diags]) or "3C"
        first_code = diags[0]["reason_code"] if diags else "blocked"
        return (
            False,
            {
                "route": "blocked",
                "task_id": tid_str,
                "return_stage": rstage,
                "diagnostics": diags,
                **m.INVARIANT_FLAGS,
            },
            f"b_route_origin_blocked:{first_code}:return_stage={rstage}",
        )

    if origin["route"] in ("A", "explicit_not_enabled_a"):
        if m._artifact_has_b_route_marker(rdy_preview):
            return (
                False,
                rdy_preview,
                f"b_route_readiness_route_mismatch:{origin['route']}",
            )
        # Verified A task with zero B obligations on this task: caller runs legacy A readiness check.
        return None  # type: ignore[return-value]

    # Route is "B": MUST pass full B-route Chapter 5 readiness verification (zero legacy fallback!).
    verified = m.verify_b_route_chapter5_readiness(
        root_path,
        task_id=tid,
        readiness_path=readiness_path,
        reconciliation_path=reconciliation_path,
        operation=operation,
        lock_mode=lock_mode,
    )
    if verified["ok"]:
        return True, verified["readiness_doc"], "ready"

    rstage = verified.get("return_stage") or "5"
    reason = str(verified.get("reason") or "b_route_chapter5_readiness_blocked")
    payload = dict(rdy_preview)
    payload.update(
        {
            "route": "B",
            "task_id": tid_str,
            "return_stage": rstage,
            "reconciliation_path": verified.get("reconciliation_path"),
            "readiness_path": verified.get("readiness_path"),
            "diagnostics": verified.get("diagnostics") or [],
            "invalidated_items": verified.get("invalidated_items") or [],
            **m.INVARIANT_FLAGS,
        }
    )
    return False, payload, f"{reason}:return_stage={rstage}"


def verify_b_route_closure_evidence(m, root: Path, *, reconciliation: dict[str, Any], readiness: dict[str, Any]) -> tuple[dict[str, Any], bool, str]:
    """Bridge for refresh_chapter_knowledge.chapter5_closure_evidence on B-route tasks."""
    root_path = Path(root).resolve()
    tid_str = m._canonical_task_id_str(readiness.get("task_id") or reconciliation.get("task_id"))
    source_revision = str(readiness.get("source_revision") or reconciliation.get("source_revision") or "")
    summary = reconciliation.get("summary") if type(reconciliation.get("summary")) is dict else {}

    errors: list[str] = []
    verified: dict[str, Any] | None = None
    if m._POS_INT_RE.fullmatch(tid_str) is None:
        errors.append("b_route_task_id_invalid")
    else:
        verified = m._verify_loaded_b_route_artifacts(
            root_path,
            task_id=int(tid_str),
            reconciliation=reconciliation,
            readiness=readiness,
            lock_mode="none",
        )
        if not verified["ok"]:
            rstage = verified.get("return_stage") or "5"
            errors.append(f"{verified.get('reason') or 'b_route_chapter5_readiness_blocked'}:return_stage={rstage}")

    report = {
        "schema_version": "chapter5.semantic-reconciliation-closure.v1",
        "stage": "closure",
        "source_revision": source_revision,
        "status": "passed" if not errors else "blocked",
        "blocking_counts": {
            "chapter5_readiness": len(errors),
            "missing": int(summary.get("missing") or 0),
            "partial": int(summary.get("partial") or 0),
            "invented": int(summary.get("invented") or 0),
            "conflicts": int(summary.get("conflicts") or 0),
            "orphan_delivery_semantic": int(summary.get("orphan_delivery_semantic") or 0),
            "orphan_acceptance": int(summary.get("orphan_acceptance") or 0),
        },
        "details": {
            "route": "B",
            "readiness": str(readiness.get("readiness") or ""),
            "closure_allowed": bool(verified["closure_allowed"]) if verified else False,
            "errors": errors,
            "extraction_b_snapshot_id": reconciliation.get("extraction_b_snapshot_id"),
            "input_set_digest": verified.get("input_set_digest") if verified else readiness.get("input_set_digest"),
            "applicable_set_digest": verified.get("applicable_set_digest") if verified else readiness.get("applicable_set_digest"),
            "requires_chapter6_reverification": bool(verified["requires_chapter6_reverification"]) if verified else False,
            "return_stage": verified.get("return_stage") if verified else "5",
            "diagnostics": verified.get("diagnostics") if verified else [],
            **m.INVARIANT_FLAGS,
        },
    }
    return report, not errors, ("verified_b_route_chapter5_readiness" if not errors else ",".join(errors))


def synthesize_b_route_refresh_inputs(m, root: Path, *, reconciliation: dict[str, Any], readiness: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Derive minimal workspace topology inputs for refresh_chapter_knowledge on pure B-route repos."""
    src_rev = str(readiness.get("source_revision") or reconciliation.get("source_revision") or "b-route")
    tid_str = m._canonical_task_id_str(readiness.get("task_id") or reconciliation.get("task_id") or "0")
    input_digest = str(readiness.get("input_set_digest") or "")
    reqs = [
        {
            "requirement_id": rid,
            "statement": f"B-route requirement {rid}",
            "kind": "requirement",
            "delivery_relevant": True,
            "status": "active",
            "priority": "P1",
            "source_block_ids": [],
            "non_task_sinks": [],
        }
        for rid in sorted((reconciliation.get("acceptance_coverage") or {}).keys())
    ]
    return {
        "source_manifest": {
            "schema_version": "chapter3.source-manifest.v1",
            "source_revision": src_rev,
            "manifest_sha256": input_digest,
            "sources": [],
        },
        "ledger": {
            "schema_version": "newrouge.source-blocks.v1",
            "source_revision": src_rev,
            "source_manifest_sha256": input_digest,
            "blocks": [],
        },
        "semantics": {
            "schema_version": "newrouge.semantic-requirements.v1",
            "source_revision": src_rev,
            "source_manifest_sha256": input_digest,
            "requirements": reqs,
        },
        "capabilities": {
            "schema_version": "newrouge.capabilities.v1",
            "source_revision": src_rev,
            "capabilities": [],
        },
        "edges": {
            "schema_version": "newrouge.topology-edges.v1",
            "source_revision": src_rev,
            "edges": list(reconciliation.get("topology_edges") or []),
        },
        "candidates": {
            "schema_version": "newrouge.task-candidates.v1",
            "source_revision": src_rev,
            "candidates": [{"task_id": tid_str}],
        },
    }


def _load_readiness_preview(m, root_path: Path, tid: int, readiness_path: Path | str | None) -> dict[str, Any]:
    rdy_preview: dict[str, Any] = {}
    try:
        if readiness_path is not None:
            rdy_file, _rdy_rel = m._validate_log_path(root_path, readiness_path, require_logs=False)
        else:
            rdy_file = m._readiness_path_for_task(root_path, tid)
        if rdy_file.is_file():
            loaded = m.codec.strict_json_loads(rdy_file.read_bytes())
            if type(loaded) is dict:
                rdy_preview = loaded
    except (m.codec.CodecError, OSError):
        rdy_preview = {}
    return rdy_preview
