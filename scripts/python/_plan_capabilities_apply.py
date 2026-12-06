#!/usr/bin/env python3
"""Formal Capability apply stage, journal recovery, and manifest update helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from _plan_capabilities_projection import _build_topology_edges


def _resume_pending_apply_journal(
    cap: Any,
    root: Path,
    run_path: Path,
    run_dir: Path,
    state: dict[str, Any],
    *,
    run_id: str,
    journal_path: Path,
    pending_path: Path,
) -> dict[str, Any] | None:
    from _planning_apply_journal import resume_journal
    if pending_path.is_file() and cap.load_json(pending_path, {}).get("run_id") != run_id:
        raise ValueError("another Capability apply is pending; recover its recorded run first")
    if journal_path.is_file():
        journal = cap.load_json(journal_path, {})
        if journal.get("status") != "complete":
            cap.atomic_json(pending_path, {"run_id": run_id, "journal_path": cap.relative(root, journal_path)})
        result = resume_journal(root, journal_path, cap.atomic_json)
        state.update(
            phase="applied",
            applied=True,
            changed_task_ids=result["changed_task_ids"],
            readiness_rebind=result["readiness_rebind"],
            applied_capabilities_sha256=result["capabilities_sha256"],
        )
        cap.atomic_json(run_path, state)
        cap.atomic_json(run_dir / "apply-summary.json", result)
        pending_path.unlink(missing_ok=True)
        return result
    if pending_path.is_file():
        raise ValueError("another Capability apply is pending; recover its recorded run first")
    return None


def _validate_apply_preconditions(
    cap: Any, root: Path, run_dir: Path, state: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    if state.get("review_status") != "selected":
        raise ValueError("Capability apply requires a selected independent review winner")
    if state.get("formal_ready") is not True:
        raise ValueError("Capability draft run cannot be formally applied")
    review, reviewed_selected = cap._read_valid_review(run_dir, state)
    if reviewed_selected != state.get("selected_candidate"):
        raise ValueError("Capability selected candidate differs from the bound review")
    expected_final = "review/corrected-candidate.json" if review.get("corrections") else None
    if (state.get("final_candidate_path") or None) != expected_final:
        raise ValueError("Capability final candidate path differs from the bound review")
    freshness = cap._validate_snapshot_freshness(root, run_dir)
    candidate = cap._selected_candidate(run_dir, state)
    ledger = cap.load_json(run_dir / "analysis-input/source-blocks.v1.json", {})
    semantics = cap.load_json(run_dir / "analysis-input/semantic-requirements.v1.json", {})
    errors = cap.validate_candidate(candidate, ledger, semantics, str(state["analysis_identity_sha256"]))
    if errors:
        raise ValueError("selected candidate is invalid: " + "; ".join(errors))
    return review, freshness, candidate, semantics


def _resolve_apply_alignment(
    cap: Any,
    run_dir: Path,
    candidate: dict[str, Any],
    existing: dict[str, Any],
    alignment_override: Path | None,
) -> dict[str, Any]:
    alignment = cap.build_alignment(candidate, existing)
    if alignment_override is not None:
        override = cap.load_json(alignment_override, {})
        normalized_base, normalized_override, normalization = cap.normalize_alignment_override(
            alignment, override, existing,
        )
        if normalization.get("ignored_unknown_historical_ids"):
            raise ValueError(
                "Capability alignment override contains unknown historical IDs: "
                + ",".join(normalization["ignored_unknown_historical_ids"])
            )
        alignment = cap._apply_alignment_override(normalized_base, normalized_override)
    if not alignment.get("resolved"):
        cap.atomic_json(run_dir / "alignment-preview.json", alignment)
        raise ValueError("Capability identity alignment is unresolved; review alignment-preview.json")
    cap.validate_alignment(candidate, existing, alignment)
    return alignment


def _build_apply_manifest(
    cap: Any, root: Path, run_dir: Path, targets: dict[Path, Any],
) -> tuple[Path, dict[str, Any]]:
    manifest_path = root / cap.FORMAL_MANIFEST
    manifest = cap.load_json(manifest_path, {})
    # Bind the topology manifest to the logical Chapter 3 source-manifest
    # identity, not to the bytes of the source-manifest JSON file itself.
    # `source_manifest_sha256` is the stable producer identity consumed by
    # MVG topology validation; using file_sha here makes the field point at a
    # different hash domain and blocks every Capability-local candidate.
    source_manifest = cap.load_json(run_dir / "analysis-input/source-manifest.v1.json", {})
    source_manifest_sha = source_manifest.get("manifest_sha256")
    if not isinstance(source_manifest_sha, str) or not source_manifest_sha:
        raise ValueError("Capability apply source-manifest identity is missing")
    manifest["source_manifest_sha256"] = source_manifest_sha
    artifacts = dict(manifest.get("artifacts") or {})
    for rel_path in (
        "docs/planning/semantic-topology/source-blocks.v1.json",
        "docs/planning/semantic-topology/semantic-requirements.v1.json",
        cap.FORMAL_CAPABILITIES.as_posix(),
        cap.FORMAL_EDGES.as_posix(),
    ):
        path = root / rel_path
        if path in targets:
            artifacts[rel_path] = cap.text_sha(json.dumps(targets[path], ensure_ascii=False, indent=2) + "\n")
        elif path.is_file():
            artifacts[rel_path] = cap._manifest_artifact_sha(path)
        else:
            raise ValueError(f"missing topology artifact while updating manifest: {rel_path}")
    manifest["artifacts"] = artifacts
    manifest["generator_revision"] = "post-chapter5-capability-planning-v1"
    return manifest_path, manifest


def _collect_apply_authority_hashes(
    cap: Any, root: Path, run_dir: Path, changed_tasks: list[str],
) -> dict[str, str]:
    from chapter5_semantic_reconciliation import DEFAULT_EXTRACTION_SNAPSHOT, reconciliation_path_for_task
    authority = dict(cap.load_json(run_dir / "analysis-input/analysis-index.json", {})["authority_inputs"])
    extraction = root / DEFAULT_EXTRACTION_SNAPSHOT
    authority[cap.relative(root, extraction)] = cap.normalized_file_sha(extraction)
    for task_id in changed_tasks:
        reconciliation = cap.load_json(reconciliation_path_for_task(root, task_id), {})
        for kind in ("contracts", "adrs"):
            for row in (reconciliation.get("authority_scope") or {}).get(kind, []):
                path = cap.repo_path(root, row["path"])
                authority[cap.relative(root, path)] = cap.normalized_file_sha(path)
    return authority


def _project_and_rebind_tasks(
    cap: Any,
    root: Path,
    run_id: str,
    formal: dict[str, Any],
    targets: dict[Path, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str], list[dict[str, Any]]]:
    from chapter5_semantic_reconciliation import _load_task_rows, load_task_readiness
    cap_by_req: dict[str, set[str]] = {}
    for item in formal["capabilities"]:
        for rid in item["requirement_ids"]:
            cap_by_req.setdefault(rid, set()).add(item["capability_id"])
    back_path = root / cap.TASK_VIEWS[0]
    gameplay_path = root / cap.TASK_VIEWS[1]
    back, changed_back = cap._task_capability_refs(cap.load_json(back_path, []), cap_by_req)
    gameplay, changed_game = cap._task_capability_refs(cap.load_json(gameplay_path, []), cap_by_req)
    changed_tasks = sorted(changed_back | changed_game, key=lambda value: int(value) if value.isdigit() else value)
    for task_id in changed_tasks:
        ready, _, reason = load_task_readiness(root, task_id)
        if not ready:
            raise ValueError(f"Capability apply readiness preflight blocked:{task_id}:{reason}")
    targets[back_path] = back
    targets[gameplay_path] = gameplay
    projected_rows = _load_task_rows(root)
    by_view = {"tasks_back": back, "tasks_gameplay": gameplay}
    for item in projected_rows:
        rows = by_view[item["view"]]
        item["row"] = next(row for row in rows if str(row.get("taskmaster_id")) == item["task_id"])
    rebind = [
        cap._rebind_readiness(root, task_id, run_id, task_rows=projected_rows, pending_targets=targets)
        for task_id in changed_tasks
    ]
    if any(row.get("status") != "rebound" for row in rebind):
        raise ValueError("Capability readiness rebind preflight blocked: " + str(rebind))
    return back, gameplay, changed_tasks, rebind


def apply_impl(
    cap: Any, root: Path, *, run_id: str, alignment_override: Path | None,
) -> dict[str, Any]:
    from _planning_apply_journal import create_journal
    run_path, state = cap._load_run(root, run_id)
    run_dir = run_path.parent
    journal_path = run_dir / "apply-journal.json"
    pending_path = root / "docs/planning/semantic-topology/capability-apply.pending.json"
    resumed = _resume_pending_apply_journal(
        cap, root, run_path, run_dir, state, run_id=run_id,
        journal_path=journal_path, pending_path=pending_path,
    )
    if resumed is not None:
        return resumed
    review, freshness, candidate, semantics = _validate_apply_preconditions(cap, root, run_dir, state)
    existing = cap.load_json(root / cap.FORMAL_CAPABILITIES, {"capabilities": []})
    alignment = _resolve_apply_alignment(cap, run_dir, candidate, existing, alignment_override)
    formal, _mapping = cap._formal_payload(candidate, alignment, str(semantics.get("source_revision") or ""))
    targets: dict[Path, Any] = {root / cap.FORMAL_CAPABILITIES: formal}
    back, gameplay, changed_tasks, rebind = _project_and_rebind_tasks(cap, root, run_id, formal, targets)
    edges_path, edges_doc = _build_topology_edges(cap, root, formal, back, gameplay)
    projection = cap.validate_formal_projection(root, formal, edges_doc, back, gameplay)
    cap.atomic_json(run_dir / "formal-projection-validation.json", projection)
    selection = {
        "schema_version": "newrouge.capability-selection.v1",
        "run_id": run_id,
        "analysis_identity_sha256": state["analysis_identity_sha256"],
        "selected_candidate": state["selected_candidate"],
        "selected_candidate_sha256": cap.canonical_sha(candidate),
        "review_sha256": cap.canonical_sha(review),
        "final_candidate_sha256": cap.canonical_sha(candidate),
        "corrections_applied": bool(review.get("corrections")),
        "alignment": alignment,
        "input_freshness": freshness,
        "generation_readiness_sha256": cap.file_sha(run_dir / "analysis-input/readiness-summary.json"),
        "applied_at_utc": cap.now(),
    }
    targets[root / cap.FORMAL_SELECTION] = selection
    targets[edges_path] = edges_doc
    log_capabilities = root / "logs/ci/task-generation/capabilities.v1.json"
    if log_capabilities.parent.exists():
        targets[log_capabilities] = formal
    manifest_path, manifest = _build_apply_manifest(cap, root, run_dir, targets)
    targets[manifest_path] = manifest
    result = {
        "run_id": run_id, "status": "applied", "changed_task_ids": changed_tasks,
        "readiness_rebind": rebind,
        "capabilities_sha256": cap.text_sha(json.dumps(formal, ensure_ascii=False, indent=2) + "\n"),
        "generation_readiness_sha256": cap.file_sha(run_dir / "analysis-input/readiness-summary.json"),
        "mvg_formal_planning_allowed": True,
    }
    authority = _collect_apply_authority_hashes(cap, root, run_dir, changed_tasks)
    create_journal(root, journal_path, targets, authority, result)
    cap.atomic_json(pending_path, {"run_id": run_id, "journal_path": cap.relative(root, journal_path)})
    return cap._apply_impl(root, run_id=run_id, alignment_override=alignment_override)
