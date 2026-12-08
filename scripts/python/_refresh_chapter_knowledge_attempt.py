"""Record closure attempts, failure evidence, and recovery states."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def partial_attempt(m, source: str, trigger_run_id: str, reason: str, missing: list[str]) -> dict[str, Any]:
    raw = source + chr(0) + trigger_run_id + chr(0) + reason
    revision = "workspace:" + m.hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
    payload = m.unavailable_topology("workspace", revision, reason)
    payload["identity"].update({
        "trigger_run_id": trigger_run_id,
        "chapter_source": source,
        "source_revision": "unknown",
    })
    payload["workspace_view"] = "last_attempt"
    payload["status"] = "concern"
    payload["problems"] = [{"kind": "missing_refresh_input", "path": path} for path in missing]
    payload["chapter_run"] = {
        "source": source,
        "trigger_run_id": trigger_run_id,
        "conservation_status": "unavailable",
        "triplet_status": "unknown",
        "closure_passed": False,
    }
    return payload


def record_run_failure_attempt(m, root: Path, *, source: str, trigger_run_id: str, reason: str) -> dict[str, Any]:
    """Record a failed producer run without evaluating or promoting stale closure artifacts."""
    if source not in m.REGISTERED_SOURCES:
        raise ValueError(f"unregistered closure producer: {source}")
    attempt = m.partial_attempt(source, trigger_run_id, reason, [])
    attempt.setdefault("chapter_run", {})["lifecycle_status"] = "failed"
    attempt["chapter_run"]["knowledge_refresh_status"] = "attempt_failed"
    try:
        m.write_json(root / m.ATTEMPT_PATH, attempt)
        m.write_json(root / m.LEGACY_ATTEMPT_PATH, attempt)
    except OSError as exc:
        return m._refresh_failure_summary(
            root,
            source=source,
            trigger_run_id=trigger_run_id,
            topology_revision=attempt.get("identity", {}).get("revision"),
            semantic_triplet_closure_passed=False,
            family="attempt_refresh_failed",
            reason=str(exc),
            attempt_written=False,
        )
    return {
        "schema_version": "chapter-knowledge-refresh-summary.v1",
        "source": source,
        "trigger_run_id": trigger_run_id,
        "topology_revision": attempt.get("identity", {}).get("revision"),
        "closure_passed": False,
        "chapter_closure_status": "concern",
        "local_refresh_status": "attempt_refreshed",
        "local_refresh_failure_family": None,
        "publication_status": "deferred",
        "publication_reason": "producer_run_failed",
        "attempt_path": m.ATTEMPT_PATH.as_posix(),
        "stable_path": None,
    }


def begin_run_attempt(m, root: Path, *, source: str, trigger_run_id: str) -> dict[str, Any]:
    """Record a run-start attempt so an interrupted Chapter run still leaves evidence."""
    if source not in m.REGISTERED_SOURCES:
        raise ValueError(f"unregistered closure producer: {source}")
    attempt = m.partial_attempt(
        source,
        trigger_run_id,
        "chapter run started; closure evidence not available yet",
        [],
    )
    attempt.setdefault("chapter_run", {})["lifecycle_status"] = "started"
    attempt["chapter_run"]["knowledge_refresh_status"] = "attempt_started"
    attempt_written = False
    try:
        m.write_json(root / m.ATTEMPT_PATH, attempt)
        attempt_written = True
        m.write_json(root / m.LEGACY_ATTEMPT_PATH, attempt)
    except OSError as exc:
        return m._refresh_failure_summary(
            root,
            source=source,
            trigger_run_id=trigger_run_id,
            topology_revision=attempt.get("identity", {}).get("revision"),
            semantic_triplet_closure_passed=False,
            family="attempt_refresh_failed",
            reason=str(exc),
            attempt_written=attempt_written,
        )
    return {
        "schema_version": "chapter-knowledge-refresh-summary.v1",
        "source": source,
        "trigger_run_id": trigger_run_id,
        "topology_revision": attempt.get("identity", {}).get("revision"),
        "semantic_triplet_closure_passed": False,
        "closure_passed": False,
        "chapter_closure_status": "concern",
        "local_refresh_status": "attempt_refreshed_started",
        "local_refresh_failure_family": None,
        "planning_artifact_status": "not_requested",
        "publication_status": "deferred",
        "publication_reason": "chapter_run_in_progress",
        "current_generation_id": m.current_generation(root),
        "attempt_path": m.ATTEMPT_PATH.as_posix(),
        "stable_path": None,
    }


def _mark_attempt_refresh_failure(m, root: Path, attempt: dict[str, Any], family: str, reason: str) -> bool:
    """Best-effort: make Project Health Last Attempt show the refresh failure."""
    attempt["status"] = "concern"
    attempt["fresh"] = False
    problems = attempt.setdefault("problems", [])
    if isinstance(problems, list):
        problems.append({
            "kind": "knowledge_refresh_failed",
            "failure_family": family,
            "reason": reason,
        })
    chapter_run = attempt.setdefault("chapter_run", {})
    if isinstance(chapter_run, dict):
        chapter_run["closure_passed"] = False
        chapter_run["knowledge_refresh_status"] = "failed"
        chapter_run["knowledge_refresh_failure_family"] = family
    try:
        m.write_json(root / m.ATTEMPT_PATH, attempt)
        m.write_json(root / m.LEGACY_ATTEMPT_PATH, attempt)
    except OSError:
        return False
    return True


def _refresh_failure_summary(
    m,
    root: Path,
    *,
    source: str,
    trigger_run_id: str,
    topology_revision: str | None,
    semantic_triplet_closure_passed: bool,
    family: str,
    reason: str,
    attempt_written: bool,
) -> dict[str, Any]:
    return {
        "schema_version": "chapter-knowledge-refresh-summary.v1",
        "source": source,
        "trigger_run_id": trigger_run_id,
        "topology_revision": topology_revision,
        "semantic_triplet_closure_passed": semantic_triplet_closure_passed,
        "closure_passed": False,
        "chapter_closure_status": "knowledge_refresh_failed",
        "local_refresh_status": "failed",
        "local_refresh_failure_family": family,
        "local_refresh_reason": reason,
        "planning_artifact_status": "blocked_by_knowledge_refresh",
        "publication_status": "deferred",
        "publication_reason": "knowledge_refresh_failed",
        "current_generation_id": m.current_generation(root),
        "attempt_path": m.ATTEMPT_PATH.as_posix() if attempt_written else None,
        "stable_path": None,
    }
