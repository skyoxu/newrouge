"""Bounded semantic review workspace and evidence projection builders."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def _review_reference_paths(proposal: dict[str, Any]) -> set[str]:
    """Collect repository-relative evidence paths explicitly claimed by a proposal."""
    refs: set[str] = set()
    from _mvg_requirement_accounting import evidence_rows
    refs.update(row['source_ref'].split('#', 1)[0] for row in evidence_rows(proposal)
                if isinstance(row, dict) and isinstance(row.get('source_ref'), str))
    manifest = proposal.get("manifest_candidate") or {}
    if not isinstance(manifest, dict):
        return refs
    for flow in manifest.get("flows", []):
        if not isinstance(flow, dict):
            continue
        source_paths = flow.get("source_paths")
        if isinstance(source_paths, list):
            refs.update(str(value).replace("\\", "/") for value in source_paths if str(value).strip())
        for handoff in flow.get("handoffs", []):
            if isinstance(handoff, dict) and handoff.get("contract_ref"):
                refs.add(str(handoff["contract_ref"]).split("#", 1)[0].replace("\\", "/"))
            if isinstance(handoff, dict):
                contract_refs = handoff.get("contract_refs")
                if isinstance(contract_refs, list):
                    refs.update(str(value).split("#", 1)[0].replace("\\", "/")
                                for value in contract_refs if str(value).strip())
    tests = manifest.get("tests")
    if isinstance(tests, list):
        for row in tests:
            if isinstance(row, dict) and row.get("path"):
                refs.add(str(row["path"]).split("#", 1)[0].replace("\\", "/"))
    for row in proposal.get("entrypoints", []):
        if isinstance(row, dict) and row.get("status") == "existing_verified" and row.get("path"):
            refs.add(str(row["path"]).split("#", 1)[0].replace("\\", "/"))
    return {value for value in refs if value}


def _review_task_ids(proposal: dict[str, Any]) -> set[int]:
    """Return only Taskmaster IDs actually claimed by the fixed proposal."""
    result: set[int] = set()
    manifest = proposal.get("manifest_candidate") or {}
    if isinstance(manifest, dict):
        for flow in manifest.get("flows", []):
            if not isinstance(flow, dict):
                continue
            values = list(flow.get("task_ids") or [])
            for handoff in flow.get("handoffs", []) if isinstance(flow.get("handoffs"), list) else []:
                if isinstance(handoff, dict):
                    values.extend(handoff.get(key) for key in ("producer_task", "consumer_task", "owner_task"))
            for value in values:
                if type(value) is int:
                    result.add(value)
    for row in proposal.get("coverage_table", []) if isinstance(proposal.get("coverage_table"), list) else []:
        if isinstance(row, dict) and type(row.get("task_id")) is int:
            result.add(row["task_id"])
    for row in proposal.get("entrypoints", []) if isinstance(proposal.get("entrypoints"), list) else []:
        if isinstance(row, dict) and type(row.get("owner_task")) is int:
            result.add(row["owner_task"])
    return result


def _review_excerpt(path: Path, limit: int = pm.MVG_REVIEW_EVIDENCE_EXCERPT_CHARS) -> tuple[str, bool]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return "", True
    if len(text) <= limit:
        return text, False
    head = limit // 2
    tail = limit - head
    return text[:head] + "\n... [excerpt truncated; full file hash is retained] ...\n" + text[-tail:], True


def _write_review_projection(path: Path, payload: Any) -> None:
    """Write ephemeral model context without touching the durable run journal."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def _write_review_evidence_projection(target: Path, evidence: list[dict[str, Any]], excerpt_limit: int) -> None:
    """Write evidence excerpts at the requested bounded size."""
    projected: list[dict[str, Any]] = []
    for item in evidence:
        # Missing references have no excerpt to shrink and must remain visible.
        if "path" not in item or "source_path" not in item:
            projected.append(dict(item))
            continue
        source_path = Path(str(item["source_path"]))
        excerpt, truncated = pm._review_excerpt(source_path, excerpt_limit)
        projected.append({
            "path": item["path"],
            "sha256": item["sha256"],
            "excerpt": excerpt,
            "excerpt_truncated": truncated,
        })
    pm._write_review_projection(target / "review-evidence.json", {
        "schema_version": "newrouge.mvg-review-evidence.v1",
        "note": "Bounded excerpts are for semantic review context; deterministic validation uses the complete immutable bundle.",
        "files": projected,
    })


def _prepare_review_workspace(run_dir: Path, workspace: Path, proposal: dict[str, Any]) -> None:
    """Create a bounded, hash-bound model projection without changing review inputs."""
    source = run_dir / "analysis-input"
    target = workspace / "analysis-input"
    target.mkdir(parents=True, exist_ok=True)
    excluded_files = {"task-master.json", "analysis-index.json"}
    excluded_dirs = {"references", "task-views"}
    for item in source.iterdir():
        if item.name in excluded_files or item.name in excluded_dirs:
            continue
        destination = target / item.name
        if item.is_dir():
            shutil.copytree(item, destination)
        elif item.is_file():
            shutil.copy2(item, destination)

    compact_fields = (
        "taskmaster_id", "id", "status", "priority", "semantic_refs",
        "requirement_ids", "capability_refs",
    )
    proposal_task_ids = pm._review_task_ids(proposal)
    proposal_task_labels = {str(value) for value in proposal_task_ids}
    for name in ("tasks_back.json", "tasks_gameplay.json"):
        payload = pm.load_json(source / "task-views" / name, [])
        compact = [{key: row.get(key) for key in compact_fields if key in row}
                   for row in payload if isinstance(row, dict)
                   and (not proposal_task_ids or str(row.get("taskmaster_id")) in proposal_task_labels)]
        pm._write_review_projection(target / "task-views" / name, compact)

    master = pm.load_json(source / "task-master.json", {})
    tasks = (master.get("master") or {}).get("tasks", []) if isinstance(master, dict) else []
    pm._write_review_projection(target / "task-master.json", {"master": {"tasks": [
        {key: row.get(key) for key in ("id", "status", "priority") if key in row}
        for row in tasks if isinstance(row, dict)
        and (not proposal_task_ids or str(row.get("id")) in proposal_task_labels)
    ]}})

    index = pm.load_json(source / "analysis-index.json", {})
    pm._write_review_projection(target / "analysis-index.json", {
        "schema_version": index.get("schema_version"),
        "analysis_identity_sha256": index.get("analysis_identity_sha256"),
        "source_revision": index.get("source_revision"),
        "source_manifest_sha256": index.get("source_manifest_sha256"),
        "authority_input_count": len(index.get("authority_inputs") or {}),
        "prepared_file_count": len(index.get("files") or {}),
    })

    evidence: list[dict[str, Any]] = []
    references = source / "references"
    for rel in sorted(pm._review_reference_paths(proposal)):
        candidate = references / rel
        if not candidate.is_file():
            candidate = source / "sources" / rel
        if not candidate.is_file():
            evidence.append({"path": rel, "status": "not_in_prepared_bundle"})
            continue
        evidence.append({"path": rel, "source_path": str(candidate),
                         "sha256": pm.file_sha(candidate)})

    # Keep the complete immutable prepared bundle untouched, while shrinking only
    # semantic-review excerpts until the projection fits the transport budget.
    # This makes a large-but-reviewable proposal recoverable without spending a
    # fresh independent-review attempt for each deterministic size failure.
    excerpt_limits = (pm.MVG_REVIEW_EVIDENCE_EXCERPT_CHARS, 1200, 600, 240, 80, 0)
    last_size = 0
    for excerpt_limit in excerpt_limits:
        pm._write_review_evidence_projection(target, evidence, excerpt_limit)
        last_size = sum(path.stat().st_size for path in workspace.rglob("*") if path.is_file())
        if last_size < pm.MVG_REVIEW_WORKSPACE_LIMIT:
            return
    raise ValueError(
        f"bounded MVG review workspace exceeds {pm.MVG_REVIEW_WORKSPACE_LIMIT} bytes: {last_size}"
    )

EXPORTS = ('_review_reference_paths', '_review_task_ids', '_review_excerpt', '_write_review_projection', '_write_review_evidence_projection', '_prepare_review_workspace',)
