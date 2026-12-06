#!/usr/bin/env python3
"""Prepare stage, readiness summary, and incumbent baseline projection helpers."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any


def _readiness_summary(
    cap: Any,
    root: Path,
    task_ids: list[str],
    *,
    allow_unready: bool,
    scope: dict[str, Any],
) -> dict[str, Any]:
    from chapter5_semantic_reconciliation import load_task_readiness, readiness_path_for_task

    rows = []
    all_ready = not scope["errors"]
    witness = [scope["global_chapter5_witness"]] if scope.get("global_chapter5_witness") else []
    for task_id in sorted(set(task_ids + witness)):
        ok, payload, reason = load_task_readiness(root, task_id)
        readiness_path = readiness_path_for_task(root, task_id)
        rows.append({
            "task_id": str(task_id),
            "ready": bool(ok),
            "reason": reason,
            "readiness": payload.get("readiness") if isinstance(payload, dict) else None,
            "readiness_path": cap.relative(root, readiness_path) if readiness_path.is_file() else None,
            "readiness_sha256": cap.file_sha(readiness_path) if readiness_path.is_file() else None,
            "input_fingerprint_sha256": (
                (payload.get("input_fingerprint") or {}).get("sha256")
                if isinstance(payload, dict) else None
            ),
        })
        all_ready = all_ready and ok
    if not all_ready and not allow_unready:
        reasons = ", ".join(scope["errors"] + [str(row["reason"]) for row in rows if not row["ready"]])
        raise ValueError(f"Chapter 5 scope is not ready: {reasons}")
    return {
        "schema_version": "newrouge.capability-planning-readiness-summary.v1",
        "formal_ready": all_ready,
        "allow_unready_draft": bool(allow_unready),
        "tasks": rows,
        "round_scope": scope,
    }


def _incumbent_source_accounting(
    capabilities: list[dict[str, Any]], ledger: dict[str, Any],
) -> tuple[list[dict[str, Any]], str]:
    known_blocks = {
        str(row.get("block_id")) for row in ledger.get("blocks", [])
        if isinstance(row, dict) and str(row.get("block_id") or "").strip()
    }
    by_block: dict[str, list[str]] = {}
    for capability in capabilities:
        for block_id in capability["source_block_ids"]:
            by_block.setdefault(block_id, []).append(capability["capability_id"])
    source_accounting = []
    for block_id in sorted(known_blocks):
        owners = sorted(set(by_block.get(block_id, [])))
        source_accounting.append({
            "block_id": block_id,
            "disposition": "grouped" if owners else "unmapped_in_published_baseline",
            "capability_ids": owners,
            "rationale": (
                "Preserved source ownership from the current published Capability baseline."
                if owners else
                "The current published baseline does not assign this source block to a Capability."
            ),
        })
    mapping_status = (
        "complete" if known_blocks and known_blocks.issubset(by_block)
        else "partial" if by_block else "missing"
    )
    return source_accounting, mapping_status


def _incumbent_requirement_status(
    capabilities: list[dict[str, Any]], semantics: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    requirement_rows = {
        str(row.get("requirement_id")): row
        for row in semantics.get("requirements", [])
        if isinstance(row, dict) and str(row.get("requirement_id") or "").strip()
    }
    active_delivery = {
        rid for rid, row in requirement_rows.items()
        if str(row.get("status") or "active").casefold() == "active"
        and row.get("delivery_relevant") is True
    }
    grouped = {rid for capability in capabilities for rid in capability["requirement_ids"]}
    ungrouped = [
        {"requirement_id": rid, "reason": "Not assigned by the current published Capability baseline."}
        for rid in sorted(active_delivery - grouped)
    ]
    membership: dict[str, set[str]] = {}
    for capability in capabilities:
        for requirement_id in capability["requirement_ids"]:
            membership.setdefault(requirement_id, set()).add(capability["capability_id"])
    rationales = {
        requirement_id: "Preserved multi-membership from the current published Capability baseline."
        for requirement_id, owners in membership.items() if len(owners) > 1
    }
    return ungrouped, rationales


def _build_incumbent_candidate(
    cap: Any,
    formal: dict[str, Any],
    ledger: dict[str, Any],
    semantics: dict[str, Any],
    analysis_identity_sha256: str,
) -> dict[str, Any]:
    """Project the published Capability baseline into the review candidate schema.

    The projection is deliberately isolated from candidate generation. It gives the
    reviewer a complete, hash-bound comparison option without teaching new candidate
    sessions to copy the current grouping.
    """
    capabilities: list[dict[str, Any]] = []
    stable_ids: dict[str, str] = {}
    for index, row in enumerate(formal.get("capabilities", []), 1):
        if not isinstance(row, dict):
            continue
        stable = str(row.get("capability_id") or "").strip()
        if not stable:
            continue
        temporary = f"TMP-CAP-CURRENT-{cap.slug(stable)}-{index}"
        stable_ids[temporary] = stable
        capabilities.append({
            "capability_id": temporary,
            "title": str(row.get("title") or stable),
            "description": str(row.get("description") or "Published Capability baseline."),
            "boundary_rationale": str(
                row.get("boundary_rationale") or "Preserved from the current published Capability baseline."
            ),
            "requirement_ids": sorted({str(value) for value in row.get("requirement_ids", [])}),
            "source_block_ids": sorted({str(value) for value in row.get("source_block_ids", [])}),
        })
    source_accounting, mapping_status = _incumbent_source_accounting(capabilities, ledger)
    ungrouped, rationales = _incumbent_requirement_status(capabilities, semantics)
    return {
        "schema_version": cap.CANDIDATE_SCHEMA,
        "analysis_identity_sha256": analysis_identity_sha256,
        "candidate_kind": "incumbent",
        "incumbent_source_mapping": mapping_status,
        "incumbent_stable_ids": stable_ids,
        "capabilities": capabilities,
        "ungrouped_requirements": ungrouped,
        "multi_membership_rationales": rationales,
        "source_accounting": source_accounting,
        "questions": [],
        "generation_notes": [
            "This candidate is the frozen current published Capability baseline, projected for comparison only.",
            "New candidate generation did not receive this projection as input.",
        ],
    }


def _prepare_incumbent(
    cap: Any, root: Path, run_dir: Path, analysis_dir: Path, analysis_sha: str,
) -> dict[str, Any]:
    """Capture a valid formal Capability file without making it a generation input."""
    formal_path = root / cap.FORMAL_CAPABILITIES
    try:
        formal = cap.load_json(formal_path, {}) if formal_path.is_file() else {}
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {"incumbent_present": False, "incumbent_rejected": ["incumbent_unreadable"]}
    if (
        formal.get("schema_version") != "newrouge.capabilities.v1"
        or not isinstance(formal.get("capabilities"), list)
        or not formal["capabilities"]
    ):
        return {"incumbent_present": False}
    # A legacy/partial derived file with no source ownership is not a safe
    # comparison baseline. Treat it as absent so old three-candidate runs keep
    # their original review identity and evidence contract.
    if not any(isinstance(row, dict) and row.get("source_block_ids") for row in formal["capabilities"]):
        return {"incumbent_present": False, "incumbent_rejected": ["incumbent_source_mapping_missing"]}
    ledger = cap.load_json(analysis_dir / "source-blocks.v1.json", {})
    semantics = cap.load_json(analysis_dir / "semantic-requirements.v1.json", {})
    try:
        candidate = cap._build_incumbent_candidate(formal, ledger, semantics, analysis_sha)
    except (KeyError, TypeError, ValueError):
        return {"incumbent_present": False, "incumbent_rejected": ["incumbent_projection_failed"]}
    errors = cap.validate_candidate(candidate, ledger, semantics, analysis_sha)
    if errors:
        return {"incumbent_present": False, "incumbent_rejected": errors}
    snapshot = run_dir / "incumbent/current-capabilities.v1.json"
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(formal_path, snapshot)
    candidate_path = run_dir / "candidates/__incumbent__.json"
    candidate_path.parent.mkdir(parents=True, exist_ok=True)
    cap.atomic_json(candidate_path, candidate)
    return {
        "incumbent_present": True,
        "incumbent_path": cap.relative(root, snapshot),
        "incumbent_sha256": cap.file_sha(snapshot),
        "incumbent_candidate_path": cap.relative(root, candidate_path),
        "incumbent_candidate_sha256": cap.file_sha(candidate_path),
    }


def _initial_budget_state(
    *, candidate_retry_limit: int, review_retry_limit: int, candidate_budget_sec: int,
    synthesis_budget_sec: int, total_budget_sec: int, request_limit: int,
) -> dict[str, Any]:
    return {
        "candidate_retry_limit": int(candidate_retry_limit),
        "candidate_batch_retry_limit": 2,
        "review_retry_limit": int(review_retry_limit),
        "alignment_retry_limit": 1,
        "candidate_budget_sec": int(candidate_budget_sec),
        "synthesis_budget_sec": int(synthesis_budget_sec),
        "total_budget_sec": int(total_budget_sec),
        "request_limit": int(request_limit),
        "activity_sec": 0.0,
        "runner_invocations": 0,
        "model_requests_observed": 0,
        "request_count_complete": True,
        "candidate_activity_sec": {},
        "review_activity_sec": 0.0,
    }


def prepare_impl(
    cap: Any, root: Path, *, run_id: str, task_ids: list[str], allow_unready: bool,
    source_manifest: Path, ledger: Path, semantics: Path, model_batch_char_budget: int,
    candidate_retry_limit: int, review_retry_limit: int, candidate_budget_sec: int,
    synthesis_budget_sec: int = 1200, total_budget_sec: int, request_limit: int,
) -> dict[str, Any]:
    run_dir = cap._run_dir(root, run_id)
    run_dir.mkdir(parents=True, exist_ok=True)
    if (run_dir / "run.json").is_file():
        raise ValueError("Capability run already exists; resume its incomplete stage or use a new run ID")
    from _planning_scope import round_scope
    scope = round_scope(root, task_ids, ledger, semantics)
    readiness = cap._readiness_summary(root, task_ids, allow_unready=allow_unready, scope=scope)
    analysis_dir = run_dir / "analysis-input"
    index = cap.build_blinded_analysis_bundle(
        root, analysis_dir, source_manifest_path=source_manifest, ledger_path=ledger,
        semantics_path=semantics, task_view_paths=[root / value for value in cap.TASK_VIEWS],
        readiness_summary=readiness, model_batch_char_budget=model_batch_char_budget,
        repository_identity=cap._repository_identity(root),
    )
    # Persist the number of auxiliary task-view chunks alongside source batches.
    from _capability_input_integrity import task_view_payload_chunks
    task_view_chunk_count = len(task_view_payload_chunks(run_dir))
    state = {
        "schema_version": cap.RUN_SCHEMA,
        "run_id": run_id,
        "phase": "prepared",
        "created_at_utc": cap.now(),
        "formal_ready": readiness["formal_ready"],
        "analysis_identity_sha256": index["analysis_identity_sha256"],
        "analysis_index_path": cap.relative(root, analysis_dir / "analysis-index.json"),
        "task_scope": [str(value) for value in task_ids],
        "candidate_attempts": {},
        "review_attempts": [],
        "alignment_attempts": [],
        "selected_candidate": None,
        "final_candidate_path": None,
        "budget": _initial_budget_state(
            candidate_retry_limit=candidate_retry_limit, review_retry_limit=review_retry_limit,
            candidate_budget_sec=candidate_budget_sec, synthesis_budget_sec=synthesis_budget_sec,
            total_budget_sec=total_budget_sec, request_limit=request_limit,
        ),
        "model_batch_count": int((index.get("model_batch_index") or {}).get("batch_count") or 0),
        "task_view_chunk_count": task_view_chunk_count,
        "applied": False,
    }
    state.update(cap._prepare_incumbent(root, run_dir, analysis_dir, state["analysis_identity_sha256"]))
    cap.atomic_json(run_dir / "run.json", state)
    return state
