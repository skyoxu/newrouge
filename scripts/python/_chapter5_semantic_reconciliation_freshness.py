"""Validate freshness of recorded evidence."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _validate_current_authority(m, root, task_id, reconciliation, readiness, manifest_path, ledger_path,
                                snapshot, semantics_path):
    task_rows = m._load_task_rows(root)
    task = m._task_bundle(task_rows, m._canonical_task_id(task_id))
    authority_scope, authority_errors = m.build_task_authority_scope(root, task)
    stored_scope = reconciliation.get("authority_scope", {})
    stored_refs = []
    if isinstance(stored_scope, dict):
        for kind in ("contracts", "adrs"):
            for item in stored_scope.get(kind, []):
                if isinstance(item, dict) and str(item.get("ref") or "").strip():
                    stored_refs.append(str(item.get("ref") or "").strip())
    if stored_refs:
        authority_scope = m.augment_authority_scope_from_acceptance_links(
            root,
            authority_scope,
            {"acceptance_links": [{"authority_refs": sorted(set(stored_refs))}]},
        )
    if authority_errors:
        return False, "chapter5_current_authority_scope_invalid"
    authority_reconciliation = reconciliation.get("authority_reconciliation", [])
    current_fingerprint = m.build_chapter5_input_fingerprint(
        root,
        manifest_path=manifest_path,
        ledger_path=ledger_path,
        snapshot=snapshot,
        semantics_path=semantics_path,
        task=task,
        authority_scope=authority_scope,
        authority_reconciliation=authority_reconciliation if isinstance(authority_reconciliation, list) else [],
    )
    if reconciliation.get("input_fingerprint") != current_fingerprint:
        return False, "chapter5_reconciliation_input_fingerprint_stale"
    if readiness.get("input_fingerprint") != current_fingerprint:
        return False, "chapter5_readiness_input_fingerprint_stale"
    return True, "ready"


def validate_chapter5_evidence_freshness(
    m,
    root: Path,
    *,
    task_id: str,
    reconciliation: dict[str, Any],
    readiness: dict[str, Any],
    manifest_path: Path | None,
    ledger_path: Path | None,
    snapshot_path: Path | None,
    semantics_path: Path | None,
) -> tuple[bool, str]:
    b_result = m._validate_current_b_evidence(root, task_id, reconciliation, readiness)
    if b_result is not None:
        return b_result
    manifest_path = manifest_path or (root / m.DEFAULT_SOURCE_MANIFEST)
    ledger_path = ledger_path or (root / m.DEFAULT_SOURCE_LEDGER)
    snapshot_path = snapshot_path or (root / m.DEFAULT_EXTRACTION_SNAPSHOT)
    semantics_path = semantics_path or (root / m.DEFAULT_CH3_SEMANTICS)
    if not manifest_path.is_file() or not ledger_path.is_file() or not snapshot_path.is_file() or not semantics_path.is_file():
        return False, "chapter5_current_source_evidence_missing"
    manifest = m._load_json(manifest_path, {})
    ledger = m._load_json(ledger_path, {})
    snapshot = m._load_json(snapshot_path, {})
    _scope, _texts, source_errors = m.source_scope(root, manifest, ledger)
    if source_errors:
        return False, "chapter5_current_source_scope_invalid"
    current_cache_key = m.build_cache_key(
        manifest_path,
        ledger_path,
        manifest,
        parser_revision=m.PARSER_REVISION,
        extractor_revision=m.EXTRACTOR_REVISION,
    )
    current_snapshot_id = "EXB-" + m._canonical_sha(current_cache_key)[:20].upper()
    if snapshot.get("schema_version") != m.SNAPSHOT_SCHEMA or snapshot.get("status") != "complete":
        return False, "chapter5_current_extraction_b_invalid"
    if snapshot.get("cache_key") != current_cache_key or snapshot.get("extraction_b_snapshot_id") != current_snapshot_id:
        return False, "chapter5_current_extraction_b_stale"
    if readiness.get("cache_key") != current_cache_key or reconciliation.get("cache_key") != current_cache_key:
        return False, "chapter5_readiness_source_identity_stale"
    if str(reconciliation.get("source_revision") or "") != str(ledger.get("source_revision") or ""):
        return False, "chapter5_readiness_source_revision_stale"


    return _validate_current_authority(m, root, task_id, reconciliation, readiness,
                                       manifest_path, ledger_path, snapshot, semantics_path)


def load_task_readiness(m, root: Path, task_id: str) -> tuple[bool, dict[str, Any], str]:
    if (root / "docs/planning/semantic-topology/capability-apply.pending.json").is_file():
        return False, {}, "capability_apply_pending_recovery"
    path = m.readiness_path_for_task(root, task_id)
    payload_preview = m._load_json(path, {}) if path.is_file() else {}
    b_ch5 = m._maybe_b_route_readiness_module()
    if b_ch5 is not None:
        presence = b_ch5.detect_repo_b_route_presence(
            root,
            task_id,
            readiness=payload_preview if isinstance(payload_preview, dict) else None,
        )
        if presence["has_b_traces"]:
            bridged = b_ch5.load_b_route_task_readiness(root, task_id)
            if bridged is not None:
                return bridged
    payload = m._load_json(path, {})
    if not path.is_file():
        return False, {}, "chapter5_readiness_missing"
    if payload.get("schema_version") != m.READINESS_SCHEMA:
        return False, payload, "chapter5_readiness_schema_invalid"
    if str(payload.get("task_id") or "") != m._canonical_task_id(task_id):
        return False, payload, "chapter5_readiness_task_mismatch"
    if payload.get("readiness") == "BLOCKED":
        return False, payload, "chapter5_readiness_blocked"
    if payload.get("readiness") not in {"READY", "CONCERNS"}:
        return False, payload, "chapter5_readiness_invalid"
    if payload.get("closure_allowed") is not True:
        return False, payload, "chapter5_concerns_not_allowed"

    reconciliation_path = m.reconciliation_path_for_task(root, task_id)
    reconciliation = m._load_json(reconciliation_path, {})
    if reconciliation.get("schema_version") != m.RECONCILIATION_SCHEMA:
        return False, payload, "chapter5_reconciliation_missing_or_invalid"
    expected = "sha256:" + m._canonical_sha(reconciliation)
    if str(payload.get("reconciliation_sha256") or "") != expected:
        return False, payload, "chapter5_readiness_reconciliation_stale"
    if payload.get("extraction_b_snapshot_id") != reconciliation.get("extraction_b_snapshot_id"):
        return False, payload, "chapter5_readiness_snapshot_mismatch"

    freshness_ok, freshness_reason = m.validate_chapter5_evidence_freshness(
        root,
        task_id=m._canonical_task_id(task_id),
        reconciliation=reconciliation,
        readiness=payload,
    )
    if not freshness_ok:
        return False, payload, freshness_reason
    return True, payload, "ready"
