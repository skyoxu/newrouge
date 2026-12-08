#!/usr/bin/env python3
"""Refresh registered Chapter closure topology without weakening KCP authority."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from functools import partial as _bind_refresh
import _refresh_chapter_knowledge_storage as _refresh_storage
import _refresh_chapter_knowledge_evidence as _refresh_evidence
import _refresh_chapter_knowledge_view as _refresh_view
import _refresh_chapter_knowledge_planning as _refresh_planning
import _refresh_chapter_knowledge_attempt as _refresh_attempt
import _refresh_chapter_knowledge_entry as _refresh_entry
import _refresh_chapter_knowledge_cli as _refresh_cli
from _plan_mvg_runtime import _LiveModuleProxy

from _semantic_topology import TOPOLOGY_ARTIFACTS, build_topology_view, unavailable_topology
from audit_task_candidate_coverage import (
    DEFAULT_TASK_VIEWS,
    audit as audit_task_coverage,
    audit_persisted_semantic_coverage,
)
from validate_semantic_conservation import validate as validate_semantic_conservation
from chapter5_semantic_reconciliation import (
    DEFAULT_READINESS_DIR as CH5_READINESS_DIR,
    DEFAULT_RECONCILIATION_DIR as CH5_RECONCILIATION_DIR,
    READINESS_SCHEMA as CH5_READINESS_SCHEMA,
    RECONCILIATION_SCHEMA as CH5_RECONCILIATION_SCHEMA,
    validate_chapter5_evidence_freshness,
)

_M = _LiveModuleProxy()
_M.bind(globals())

TOPOLOGY_RUNTIME_DIR = Path("logs/ci/project-health-knowledge/topology")
ATTEMPT_PATH = TOPOLOGY_RUNTIME_DIR / "workspace-last-attempt.json"
LEGACY_ATTEMPT_PATH = TOPOLOGY_RUNTIME_DIR / "workspace-latest.json"
STABLE_PATH = TOPOLOGY_RUNTIME_DIR / "workspace-latest-successful.json"
CHAPTER5_STABLE_PATH = TOPOLOGY_RUNTIME_DIR / "workspace-latest-stabilized.json"
REGISTERED_SOURCES = {"chapter3", "chapter5"}
DEFAULT_COVERAGE_PATH = Path("logs/ci/task-generation/coverage-report.json")
DEFAULT_LEGACY_REQUIREMENTS_PATH = Path("logs/ci/task-generation/requirements.index.json")
DEFAULT_TRIPLET_ATTESTATION_PATH = Path(
    "logs/ci/task-generation/triplet-baseline-attestation.json"
)
DEFAULT_CH5_RECONCILIATION_PATH = CH5_RECONCILIATION_DIR / "latest.json"
DEFAULT_CH5_READINESS_PATH = CH5_READINESS_DIR / "latest.json"
TRIPLET_TASK_FILES = [
    ".taskmaster/tasks/tasks.json",
    ".taskmaster/tasks/tasks_back.json",
    ".taskmaster/tasks/tasks_gameplay.json",
]
TRIPLET_REQUIRED_CHECKS = {
    "task_links_validate",
    "check_tasks_all_refs",
    "validate_task_master_triplet",
    "validate_semantic_review_tier",
}


def load_json(path: Path, default: Any = None) -> Any:
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    """Atomically replace JSON so a failed refresh cannot corrupt prior stable state."""
    return _refresh_storage.write_json(_M, path, payload)


def sha256_bytes(data: bytes) -> str:
    return _refresh_storage.sha256_bytes(_M, data)


def canonical_artifact_bytes(data: bytes) -> bytes:
    """Match Git text-blob bytes so CRLF checkouts cannot poison manifest hashes."""
    return _refresh_storage.canonical_artifact_bytes(_M, data)
_snapshot_file = _bind_refresh(_refresh_storage._snapshot_file, _M)
_restore_file = _bind_refresh(_refresh_storage._restore_file, _M)
_canonical_payload_sha = _bind_refresh(_refresh_storage._canonical_payload_sha, _M)


def _maybe_b_route_readiness_module():
    try:
        import _b_route_chapter5_readiness as b_ch5
        return b_ch5
    except ImportError:
        return None


def _chapter5_b_route_evidence(root, reconciliation, readiness):
    b_ch5 = _maybe_b_route_readiness_module()
    if b_ch5 is not None:
        task_id_raw = str(readiness.get("task_id") or reconciliation.get("task_id") or "")
        presence = b_ch5.detect_repo_b_route_presence(
            root,
            task_id_raw,
            reconciliation=reconciliation,
            readiness=readiness,
        )
        if presence["has_b_traces"]:
            use_b_route = bool(presence["artifact_is_b_route"])
            if not use_b_route:
                if re.fullmatch(r"[1-9][0-9]*", task_id_raw) is None:
                    return b_ch5.verify_b_route_closure_evidence(
                        root,
                        reconciliation=reconciliation,
                        readiness=readiness,
                    )
                import _b_route_task_resolver as task_resolver
                origin = task_resolver.resolve_task_origin(root, int(task_id_raw))
                use_b_route = origin.get("route") in ("B", "blocked") or not origin.get("ok") or not origin.get("stable")
            if use_b_route:
                return b_ch5.verify_b_route_closure_evidence(
                    root,
                    reconciliation=reconciliation,
                    readiness=readiness,
                )
    return None



def chapter5_closure_evidence(
    root: Path,
    source_manifest: dict[str, Any],
    ledger: dict[str, Any],
    reconciliation: dict[str, Any],
    readiness: dict[str, Any],
    *,
    source_manifest_path: Path,
    ledger_path: Path,
    semantics_path: Path,
) -> tuple[dict[str, Any], bool, str]:
    return _refresh_evidence.chapter5_closure_evidence(
        _M, root, source_manifest, ledger, reconciliation, readiness, source_manifest_path=source_manifest_path, ledger_path=ledger_path, semantics_path=semantics_path,
    )


def closure_evidence(
    root: Path,
    source: str,
    source_manifest: dict[str, Any],
    ledger: dict[str, Any],
    semantics: dict[str, Any],
    candidates: dict[str, Any],
    coverage: dict[str, Any],
    persisted_report: dict[str, Any],
) -> tuple[dict[str, Any], bool, str]:
    """Re-validate Chapter 3 closure and bind refresh to the exact current artifacts."""
    return _refresh_evidence.closure_evidence(
        _M, root, source, source_manifest, ledger, semantics, candidates, coverage, persisted_report,
    )


def verify_triplet_attestation(
    root: Path,
    payload: dict[str, Any],
) -> tuple[bool, str]:
    return _refresh_evidence.verify_triplet_attestation(_M, root, payload)


def workspace_revision(
    source: str,
    trigger_run_id: str,
    source_revision: str,
    conservation_report: dict[str, Any],
) -> str:
    return _refresh_view.workspace_revision(_M, source, trigger_run_id, source_revision, conservation_report)


def task_details_from_candidates(candidates: dict[str, Any]) -> list[dict[str, Any]]:
    return _refresh_view.task_details_from_candidates(_M, candidates)


def task_details_from_task_views(root: Path, candidates: dict[str, Any]) -> list[dict[str, Any]]:
    return _refresh_view.task_details_from_task_views(_M, root, candidates)


def view_problems(report: dict[str, Any], triplet_status: str, source: str) -> list[dict[str, Any]]:
    return _refresh_view.view_problems(_M, report, triplet_status, source)


def build_workspace_view(
    source: str,
    trigger_run_id: str,
    source_manifest: dict[str, Any],
    ledger: dict[str, Any],
    semantics: dict[str, Any],
    capabilities: dict[str, Any],
    edges: dict[str, Any],
    candidates: dict[str, Any],
    report: dict[str, Any],
    triplet_status: str,
    view_kind: str,
    closure_passed_override: bool | None = None,
    task_details_override: list[dict[str, Any]] | None = None,
    reconciliation: dict[str, Any] | None = None,
    readiness: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return _refresh_view.build_workspace_view(
        _M, source, trigger_run_id, source_manifest, ledger, semantics, capabilities, edges, candidates, report, triplet_status, view_kind, closure_passed_override, task_details_override, reconciliation, readiness,
    )


def copy_planning_artifacts(
    root: Path,
    source_manifest: dict[str, Any],
    ledger_path: Path,
    semantics_path: Path,
    capabilities_path: Path,
    edges_path: Path,
) -> dict[str, Any]:
    return _refresh_planning.copy_planning_artifacts(
        _M, root, source_manifest, ledger_path, semantics_path, capabilities_path, edges_path,
    )


def git_result(root: Path, args: list[str]) -> str:
    return _refresh_planning.git_result(_M, root, args)


def publication_eligibility(root: Path) -> tuple[bool, str]:
    return _refresh_planning.publication_eligibility(_M, root)


def current_generation(root: Path) -> str | None:
    return _refresh_planning.current_generation(_M, root)


def maybe_publish(root: Path, requested: bool) -> tuple[str, str]:
    return _refresh_planning.maybe_publish(_M, root, requested)


def partial_attempt(
    source: str,
    trigger_run_id: str,
    reason: str,
    missing: list[str],
) -> dict[str, Any]:
    return _refresh_attempt.partial_attempt(_M, source, trigger_run_id, reason, missing)


def record_run_failure_attempt(
    root: Path,
    *,
    source: str,
    trigger_run_id: str,
    reason: str,
) -> dict[str, Any]:
    """Record a failed producer run without evaluating or promoting stale closure artifacts."""
    return _refresh_attempt.record_run_failure_attempt(
        _M, root, source=source, trigger_run_id=trigger_run_id, reason=reason,
    )


def begin_run_attempt(
    root: Path,
    *,
    source: str,
    trigger_run_id: str,
) -> dict[str, Any]:
    """Record a run-start attempt so an interrupted Chapter run still leaves evidence."""
    return _refresh_attempt.begin_run_attempt(_M, root, source=source, trigger_run_id=trigger_run_id)
_mark_attempt_refresh_failure = _bind_refresh(_refresh_attempt._mark_attempt_refresh_failure, _M)
_refresh_failure_summary = _bind_refresh(_refresh_attempt._refresh_failure_summary, _M)


def run(
    root: Path,
    *,
    source: str,
    trigger_run_id: str,
    refresh_local: bool,
    write_planning: bool,
    publish_if_eligible: bool,
    triplet_status: str,
    source_manifest_path: Path,
    ledger_path: Path,
    semantics_path: Path,
    capabilities_path: Path,
    edges_path: Path,
    candidates_path: Path,
    report_path: Path,
    coverage_path: Path | None = None,
    triplet_attestation_path: Path | None = None,
    reconciliation_path: Path | None = None,
    readiness_path: Path | None = None,
) -> dict[str, Any]:
    return _refresh_entry.run(
        _M, root, source=source, trigger_run_id=trigger_run_id, refresh_local=refresh_local, write_planning=write_planning, publish_if_eligible=publish_if_eligible, triplet_status=triplet_status, source_manifest_path=source_manifest_path, ledger_path=ledger_path, semantics_path=semantics_path, capabilities_path=capabilities_path, edges_path=edges_path, candidates_path=candidates_path, report_path=report_path, coverage_path=coverage_path, triplet_attestation_path=triplet_attestation_path, reconciliation_path=reconciliation_path, readiness_path=readiness_path,
    )


def main(argv: list[str] | None = None) -> int:
    return _refresh_cli.main(_M, argv, __doc__)


if __name__ == "__main__":
    raise SystemExit(main())
