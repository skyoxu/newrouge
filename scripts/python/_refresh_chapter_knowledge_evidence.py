"""Verify Chapter 3, Chapter 5 and triplet evidence."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _chapter5_report(summary, reconciliation, readiness, readiness_status, source_revision, errors):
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
            "readiness": readiness_status,
            "closure_allowed": bool(readiness.get("closure_allowed")),
            "errors": errors,
            "extraction_b_snapshot_id": reconciliation.get("extraction_b_snapshot_id"),
        },
    }
    return report, not errors, "verified_chapter5_readiness" if not errors else ",".join(errors)



def _closure_artifact_errors(source_manifest, ledger, coverage, persisted_report,
                             recomputed, recomputed_coverage, persisted_coverage):
    errors: list[str] = []
    if persisted_coverage.get("status") != "ok":
        errors.append("persisted_task_semantic_coverage_not_passed")
    if str(source_manifest.get("source_revision") or "") != str(ledger.get("source_revision") or ""):
        errors.append("source_manifest_revision_mismatch")
    if str(source_manifest.get("manifest_sha256") or "") != str(ledger.get("source_manifest_sha256") or ""):
        errors.append("source_manifest_hash_mismatch")
    if coverage.get("schema") != "task-generation.coverage-report.v2":
        errors.append("invalid_coverage_schema")
    if coverage.get("coverage_model") != "semantic-sink":
        errors.append("semantic_sink_coverage_required")
    if coverage.get("status") != recomputed_coverage.get("status"):
        errors.append("coverage_status_mismatch")
    if recomputed_coverage.get("status") != "ok":
        errors.append("task_coverage_not_passed")
    if coverage.get("missing_blocking_count") != recomputed_coverage.get("missing_blocking_count"):
        errors.append("coverage_blocking_count_mismatch")
    if coverage.get("invalid_task_semantic_refs", []) != recomputed_coverage.get("invalid_task_semantic_refs", []):
        errors.append("coverage_invalid_refs_mismatch")
    if coverage.get("stale_existing_task_mappings", []) != recomputed_coverage.get("stale_existing_task_mappings", []):
        errors.append("coverage_stale_mapping_mismatch")
    if coverage.get("legacy_p0_p1_packaging", {}) != recomputed_coverage.get("legacy_p0_p1_packaging", {}):
        errors.append("coverage_legacy_packaging_mismatch")
    if str(coverage.get("source_revision") or "") != str(ledger.get("source_revision") or ""):
        errors.append("coverage_source_revision_mismatch")
    if str(coverage.get("source_manifest_sha256") or "") != str(ledger.get("source_manifest_sha256") or ""):
        errors.append("coverage_source_manifest_mismatch")
    if persisted_report.get("schema_version") != "chapter3.semantic-conservation-report.v1":
        errors.append("invalid_report_schema")
    if persisted_report.get("stage") != "closure":
        errors.append("closure_stage_required")
    if str(persisted_report.get("source_revision") or "") != str(ledger.get("source_revision") or ""):
        errors.append("report_source_revision_mismatch")
    if str(persisted_report.get("source_manifest_sha256") or "") != str(ledger.get("source_manifest_sha256") or ""):
        errors.append("report_source_manifest_mismatch")
    if persisted_report.get("status") != recomputed.get("status"):
        errors.append("report_status_mismatch")
    if persisted_report.get("blocking_counts", {}) != recomputed.get("blocking_counts", {}):
        errors.append("report_blocking_counts_mismatch")
    return errors


def chapter5_closure_evidence(
    m,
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
    b_result = m._chapter5_b_route_evidence(root, reconciliation, readiness)
    if b_result is not None:
        return b_result
    errors: list[str] = []
    if reconciliation.get("schema_version") != m.CH5_RECONCILIATION_SCHEMA:
        errors.append("invalid_chapter5_reconciliation_schema")
    if readiness.get("schema_version") != m.CH5_READINESS_SCHEMA:
        errors.append("invalid_chapter5_readiness_schema")
    source_revision = str(ledger.get("source_revision") or source_manifest.get("source_revision") or "")
    if str(reconciliation.get("source_revision") or "") != source_revision:
        errors.append("chapter5_reconciliation_source_revision_mismatch")
    if str(readiness.get("source_revision") or "") != source_revision:
        errors.append("chapter5_readiness_source_revision_mismatch")
    if readiness.get("extraction_b_snapshot_id") != reconciliation.get("extraction_b_snapshot_id"):
        errors.append("chapter5_snapshot_identity_mismatch")
    if readiness.get("cache_key") != reconciliation.get("cache_key"):
        errors.append("chapter5_cache_key_mismatch")
    expected_reconciliation_sha = "sha256:" + m._canonical_payload_sha(reconciliation)
    if str(readiness.get("reconciliation_sha256") or "") != expected_reconciliation_sha:
        errors.append("chapter5_readiness_reconciliation_hash_mismatch")
    readiness_status = str(readiness.get("readiness") or "")
    if readiness_status not in {"READY", "CONCERNS"}:
        errors.append("chapter5_readiness_not_closable")
    if readiness_status == "CONCERNS" and readiness.get("allow_concerns") is not True:
        errors.append("chapter5_concerns_not_policy_allowed")
    if readiness.get("closure_allowed") is not True:
        errors.append("chapter5_closure_not_allowed")
    if reconciliation.get("global_audit_completed") is not True:
        errors.append("chapter5_global_audit_incomplete")
    summary = reconciliation.get("summary") if isinstance(reconciliation.get("summary"), dict) else {}
    if int(summary.get("blocking_count") or 0) != 0:
        errors.append("chapter5_reconciliation_blocking_findings")
    task_id = str(readiness.get("task_id") or reconciliation.get("task_id") or "")
    freshness_ok, freshness_reason = m.validate_chapter5_evidence_freshness(
        root,
        task_id=task_id,
        reconciliation=reconciliation,
        readiness=readiness,
        manifest_path=source_manifest_path,
        ledger_path=ledger_path,
        semantics_path=semantics_path,
    )
    if not freshness_ok:
        errors.append(freshness_reason)

    return _chapter5_report(summary, reconciliation, readiness, readiness_status, source_revision, errors)


def closure_evidence(
    m,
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
    if source != "chapter3":
        raise ValueError("Chapter 5 closure must use reconciliation/readiness evidence")

    recomputed, _edges = m.validate_semantic_conservation(
        root, ledger, semantics, "closure", candidates
    )
    existing_tasks: list[dict[str, Any]] = []
    for value in m.DEFAULT_TASK_VIEWS:
        payload = m.load_json(root / value, [])
        if isinstance(payload, list):
            existing_tasks.extend(row for row in payload if isinstance(row, dict))
    legacy_requirements = m.load_json(
        root / m.DEFAULT_LEGACY_REQUIREMENTS_PATH, {"anchors": []}
    )
    recomputed_coverage = m.audit_task_coverage(
        semantics, candidates, legacy_requirements, existing_tasks
    )
    persisted_coverage = m.audit_persisted_semantic_coverage(
        semantics, existing_tasks, candidates
    )
    errors = _closure_artifact_errors(source_manifest, ledger, coverage, persisted_report,
                                      recomputed, recomputed_coverage, persisted_coverage)
    passed = not errors and recomputed.get("status") == "passed"
    if passed:
        return recomputed, True, "verified_closure"

    effective = dict(recomputed)
    blocking = dict(effective.get("blocking_counts", {}))
    blocking["closure_evidence_invalid"] = 1
    effective["blocking_counts"] = blocking
    effective["status"] = "blocked"
    details = dict(effective.get("details", {}))
    details["closure_evidence_errors"] = errors or ["recomputed_closure_blocked"]
    effective["details"] = details
    return effective, False, ",".join(errors or ["recomputed_closure_blocked"])


def verify_triplet_attestation(m, root: Path, payload: dict[str, Any]) -> tuple[bool, str]:
    errors: list[str] = []
    if payload.get("schema_version") != "chapter3.triplet-baseline-attestation.v1":
        errors.append("invalid_triplet_attestation_schema")
    if payload.get("status") != "passed":
        errors.append("triplet_attestation_not_passed")

    task_files = payload.get("task_files")
    if not isinstance(task_files, dict):
        task_files = {}
        errors.append("invalid_triplet_task_file_manifest")
    for value in m.TRIPLET_TASK_FILES:
        path = root / value
        row = task_files.get(value)
        if not path.is_file():
            errors.append(f"triplet_file_missing:{value}")
            continue
        if not isinstance(row, dict):
            errors.append(f"triplet_file_not_attested:{value}")
            continue
        actual = "sha256:" + m.sha256_bytes(path.read_bytes())
        if str(row.get("sha256") or "") != actual:
            errors.append(f"triplet_file_hash_mismatch:{value}")

    checks = payload.get("checks")
    by_name = {
        str(row.get("name")): row
        for row in checks
        if isinstance(row, dict) and row.get("name")
    } if isinstance(checks, list) else {}
    if not isinstance(checks, list):
        errors.append("invalid_triplet_checks")
    missing_checks = sorted(m.TRIPLET_REQUIRED_CHECKS - set(by_name))
    if missing_checks:
        errors.append("missing_triplet_checks:" + ",".join(missing_checks))
    for name in sorted(m.TRIPLET_REQUIRED_CHECKS & set(by_name)):
        row = by_name[name]
        try:
            returncode = int(row.get("returncode", 1))
        except (TypeError, ValueError):
            returncode = 1
            errors.append(f"invalid_triplet_check_returncode:{name}")
        if row.get("status") != "passed" or returncode != 0:
            errors.append(f"triplet_check_failed:{name}")

    return not errors, ",".join(errors) if errors else "verified_triplet_baseline"
