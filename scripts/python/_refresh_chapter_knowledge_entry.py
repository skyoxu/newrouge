"""Coordinate registered chapter evidence and artifact refresh."""

from __future__ import annotations

import _refresh_chapter_knowledge_refresh_evidence as _refresh_evidence
import _refresh_chapter_knowledge_refresh_artifacts as _refresh_artifacts
from pathlib import Path
from typing import Any
from types import SimpleNamespace


def _select_b_evidence(m, run, b_ch5):
    b_route_pure_ch5 = False
    if run.source == "chapter5" and b_ch5 is not None and run.reconciliation_path.is_file() and run.readiness_path.is_file():
        rec_preview = m.load_json(run.reconciliation_path, {})
        rdy_preview = m.load_json(run.readiness_path, {})
        pres = b_ch5.detect_repo_b_route_presence(
            run.root,
            str(rdy_preview.get("task_id") or rec_preview.get("task_id") or "") if isinstance(rdy_preview, dict) and isinstance(rec_preview, dict) else None,
            reconciliation=rec_preview if isinstance(rec_preview, dict) else None,
            readiness=rdy_preview if isinstance(rdy_preview, dict) else None,
        )
        if pres["artifact_is_b_route"] or (
            isinstance(rdy_preview, dict) and isinstance(rdy_preview.get("input_fingerprint"), str)
        ):
            b_route_pure_ch5 = True
    return b_route_pure_ch5



def _missing_inputs(run, b_route_pure_ch5):
    if b_route_pure_ch5:
        required = [run.reconciliation_path, run.readiness_path]
    else:
        required = [
            run.source_manifest_path, run.ledger_path, run.semantics_path, run.capabilities_path,
            run.edges_path, run.candidates_path,
        ]
        if run.source == "chapter3":
            required.append(run.report_path)
            required.append(run.coverage_path)
            if run.triplet_status == "passed":
                required.append(run.triplet_attestation_path)
        else:
            required.extend([run.reconciliation_path, run.readiness_path])
    missing = [str(path) for path in required if not path.is_file()]
    return missing



def _partial_inputs(m, run, missing):
    reason = "partial Chapter closure: required refresh inputs are missing"
    if run.refresh_local:
        attempt = m.partial_attempt(run.source, run.trigger_run_id, reason, missing)
        try:
            m.write_json(run.root / m.ATTEMPT_PATH, attempt)
            m.write_json(run.root / m.LEGACY_ATTEMPT_PATH, attempt)
        except OSError as exc:
            return m._refresh_failure_summary(
                run.root,
                source=run.source,
                trigger_run_id=run.trigger_run_id,
                topology_revision=attempt.get("identity", {}).get("revision"),
                semantic_triplet_closure_passed=False,
                family="attempt_refresh_failed",
                reason=str(exc),
                attempt_written=False,
            )
    return {
        "schema_version": "chapter-knowledge-refresh-summary.v1",
        "source": run.source,
        "trigger_run_id": run.trigger_run_id,
        "topology_revision": None,
        "closure_passed": False,
        "local_refresh_status": "attempt_refreshed_partial" if run.refresh_local else "skipped",
        "planning_artifact_status": "blocked_by_closure",
        "publication_status": "deferred",
        "publication_reason": "missing_refresh_inputs",
        "current_generation_id": m.current_generation(run.root),
        "attempt_path": m.ATTEMPT_PATH.as_posix() if run.refresh_local else None,
        "stable_path": None,
        "missing_inputs": missing,
    }


def run(
    m,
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
    coverage_path: Path | None,
    triplet_attestation_path: Path | None,
    reconciliation_path: Path | None,
    readiness_path: Path | None,
) -> dict[str, Any]:
    if source not in m.REGISTERED_SOURCES:
        raise ValueError(f"unregistered closure producer: {source}")
    coverage_path = coverage_path or (root / m.DEFAULT_COVERAGE_PATH)
    triplet_attestation_path = (
        triplet_attestation_path or (root / m.DEFAULT_TRIPLET_ATTESTATION_PATH)
    )
    reconciliation_path = reconciliation_path or (root / m.DEFAULT_CH5_RECONCILIATION_PATH)
    readiness_path = readiness_path or (root / m.DEFAULT_CH5_READINESS_PATH)
    b_ch5 = m._maybe_b_route_readiness_module()

    run = SimpleNamespace(
        root=root,
        source=source,
        trigger_run_id=trigger_run_id,
        refresh_local=refresh_local,
        write_planning=write_planning,
        publish_if_eligible=publish_if_eligible,
        triplet_status=triplet_status,
        source_manifest_path=source_manifest_path,
        ledger_path=ledger_path,
        semantics_path=semantics_path,
        capabilities_path=capabilities_path,
        edges_path=edges_path,
        candidates_path=candidates_path,
        report_path=report_path,
        coverage_path=coverage_path,
        triplet_attestation_path=triplet_attestation_path,
        reconciliation_path=reconciliation_path,
        readiness_path=readiness_path,
    )
    b_route_pure_ch5 = _select_b_evidence(m, run, b_ch5)
    missing = _missing_inputs(run, b_route_pure_ch5)
    if missing:
        return _partial_inputs(m, run, missing)
    data = _refresh_evidence._load_refresh_inputs(m, run, b_ch5, b_route_pure_ch5)
    review = _refresh_evidence._review_refresh_inputs(m, run, data)
    attempt = _refresh_evidence._build_attempt(m, run, data, review)
    stable_input_hash = _refresh_evidence._bind_stable_input_hash(m, run, data, attempt)
    _refresh_evidence._verify_live_b_refresh(run, data, review, attempt, b_ch5, b_route_pure_ch5)
    return _refresh_artifacts._finish_refresh(m, run, data, review, attempt, stable_input_hash, b_route_pure_ch5)
