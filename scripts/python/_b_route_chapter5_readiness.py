"""B-route Chapter 5 reconciliation and persisted readiness entry points."""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from copy import deepcopy
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import time
from typing import Any
from types import SimpleNamespace

import _b_route_chapter4_binding as ch4_binding
import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_input_set as input_set
import _b_route_inventory as inventory
import _b_route_preflight as preflight
import _b_route_records as records
import _b_route_source_audit as source_audit
import _b_route_sources as b_sources
import _b_route_stage5_obligations as stage5_obls
import _b_route_task_resolver as task_resolver
import _chapter5_contract_bindings as contract_bindings
import _mvg_manifest as mvg_manifest
import _planning_apply_journal as journal
from functools import partial as _bind_child
import _b_route_chapter5_readiness_common as _common
import _b_route_chapter5_readiness_bundle as _bundle
import _b_route_chapter5_readiness_audit as _audit
import _b_route_chapter5_readiness_proofs as _proofs
import _b_route_chapter5_readiness_authority as _authority
import _b_route_chapter5_readiness_debt as _debt
import _b_route_chapter5_readiness_fresh as _fresh
import _b_route_chapter5_readiness_paths as _paths
import _b_route_chapter5_readiness_bridge as _bridge
import _b_route_chapter5_readiness_fresh_evidence as _fresh_evidence
import _b_route_chapter5_readiness_reconcile_findings as _reconcile_findings
import _b_route_chapter5_readiness_reconcile_artifacts as _reconcile_artifacts
import _b_route_chapter5_readiness_reconcile_plans as _reconcile_plans
import _b_route_chapter5_readiness_reconcile_dependencies as _reconcile_dependencies
import _b_route_chapter5_readiness_reconcile_acceptance as _reconcile_acceptance
import _b_route_chapter5_readiness_reconcile_inputs as _reconcile_inputs
import _b_route_chapter5_readiness_reconcile_manifests as _reconcile_manifests
import _b_route_chapter5_readiness_reconcile_authority as _reconcile_authority
from _plan_mvg_runtime import _LiveModuleProxy

_M = _LiveModuleProxy()
_M.bind(globals())


from _b_route_chapter5_readiness_constants import (
    PUBLIC_DOCUMENTATION, B_ROUTE_SCHEMA, RECONCILIATION_SCHEMA, READINESS_SCHEMA,
    DEFAULT_RECONCILIATION_DIR, DEFAULT_READINESS_DIR, TECHNICAL_DEBT_PATH, _DEBT_BEGIN, _DEBT_END,
    P0_P1_SEVERITIES, DEFERRABLE_SEVERITIES, ALL_SEVERITIES, P1_FLOOR_CATEGORIES,
    ALLOWED_AUTHORITY_STATUS, ALLOWED_DEPENDENCY_RELATIONS, ALLOWED_OVERLAP_DECISIONS, STAGE_ORDER,
    STAGE_RANK, INVARIANT_FLAGS, _REFS_RE, _ADR_TOKEN_RE, _NA_ONLY_RE, _GODOT_USING_RE, _DIGEST_RE,
    _POS_INT_RE, _FLOAT_INT_RE, _FORBIDDEN_DOWNGRADE_KEYS,
)

__doc__ = PUBLIC_DOCUMENTATION


_diag = _bind_child(_common._diag, _M)


_fail = _bind_child(_common._fail, _M)


_canonical_sha = _bind_child(_common._canonical_sha, _M)


_sha_text = _bind_child(_common._sha_text, _M)


_is_substantive_text = _bind_child(_common._is_substantive_text, _M)


_earliest_stage = _bind_child(_common._earliest_stage, _M)


_write_json_atomic = _bind_child(_common._write_json_atomic, _M)


_parse_acceptance_refs = _bind_child(_common._parse_acceptance_refs, _M)


def _stable_finding_id(prefix: str, category: str, message: str, entity_id: str = "") -> str:
    return _common._stable_finding_id(_M, prefix, category, message, entity_id)


_canonical_task_id_str = _bind_child(_common._canonical_task_id_str, _M)


_readiness_path_for_task = _bind_child(_common._readiness_path_for_task, _M)


_reconciliation_path_for_task = _bind_child(_common._reconciliation_path_for_task, _M)


def _validate_log_path(
    root: Path,
    raw_path: str | Path,
    *,
    require_logs: bool = True,
) -> tuple[Path, str]:
    """Validate repository-contained path with reparse/symlink protection and Windows 8.3 safety."""
    return _common._validate_log_path(_M, root, raw_path, require_logs=require_logs)


_validate_log_output_path = _bind_child(_common._validate_log_output_path, _M)


_artifact_has_b_route_marker = _bind_child(_common._artifact_has_b_route_marker, _M)


def detect_repo_b_route_presence(
    root: Path | str,
    task_id: int | str | None = None,
    *,
    reconciliation: dict[str, Any] | None = None,
    readiness: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Pure read-only zero-write detector of B-route traces in repo or artifacts."""
    return _common.detect_repo_b_route_presence(
        _M, root, task_id, reconciliation=reconciliation, readiness=readiness,
    )


_load_plan_and_binding_bundle = _bind_child(_bundle._load_plan_and_binding_bundle, _M)


_read_owned_ref_bytes = _bind_child(_bundle._read_owned_ref_bytes, _M)


def _verify_3a_source_audit(
    root: Path,
    rel_ref: str,
    *,
    scope_hint: str | None = None,
    expected_sources_by_path: dict[str, str] | None = None,
    expected_manifest_digests: set[str] | None = None,
    entity_id: str = "",
) -> str:
    """Read-only validate a 3A source_audit event.json/report.json or newrouge.b-route-source-audit.v1 artifact."""
    return _audit._verify_3a_source_audit(
        _M, root, rel_ref, scope_hint=scope_hint, expected_sources_by_path=expected_sources_by_path, expected_manifest_digests=expected_manifest_digests, entity_id=entity_id,
    )


def verify_3a_source_proofs(
    root: Path,
    *,
    loaded_plans: dict[str, tuple[dict[str, Any], bytes, dict[str, Any]]],
    sealed_digests: dict[str, str],
    explicit_audit_refs: list[str] | None = None,
    require_full_audit_proof: bool = False,
    entity_id: str,
) -> dict[str, Any]:
    """Read-only verify 3A source identities and proofs without rerunning 3A or invoking models."""
    return _proofs.verify_3a_source_proofs(
        _M, root, loaded_plans=loaded_plans, sealed_digests=sealed_digests, explicit_audit_refs=explicit_audit_refs, require_full_audit_proof=require_full_audit_proof, entity_id=entity_id,
    )


def _extract_authority_scope_for_b_task(
    root: Path,
    *,
    task_id: int,
    master_row: dict[str, Any],
    view_rows: list[dict[str, Any]],
    loaded_bindings: dict[str, tuple[dict[str, Any], bytes, dict[str, Any], dict[str, Any]]],
    decisions: dict[str, Any],
    planned_ref_paths: set[str],
    other_verif_paths: set[str] | None = None,
    extra_contract_refs: set[str] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build complete ADR/Overlay/Contract authority scope and detect missing/non-BCL issues."""
    return _authority._extract_authority_scope_for_b_task(
        _M, root, task_id=task_id, master_row=master_row, view_rows=view_rows, loaded_bindings=loaded_bindings, decisions=decisions, planned_ref_paths=planned_ref_paths, other_verif_paths=other_verif_paths, extra_contract_refs=extra_contract_refs,
    )


_validate_technical_debt_findings = _bind_child(_debt._validate_technical_debt_findings, _M)


def record_technical_debt_findings(
    root: Path | str,
    task_id: int,
    findings: list[dict[str, Any]],
) -> list[str]:
    """Record eligible P2..P4 findings in docs/technical-debt.md; forbid P0/P1 parking."""
    return _debt.record_technical_debt_findings(_M, root, task_id, findings)


def verify_technical_debt_recorded(
    root: Path | str,
    task_id: int,
    findings: list[dict[str, Any]],
) -> tuple[bool, list[str], list[str]]:
    """Verify every P2..P4 concern finding_id is recorded in this Task's managed section of docs/technical-debt.md."""
    return _debt.verify_technical_debt_recorded(_M, root, task_id, findings)


_load_bound_manifests = _bind_child(_debt._load_bound_manifests, _M)


_compute_live_reverification = _bind_child(_debt._compute_live_reverification, _M)


_build_minimal_input_set_baseline = _bind_child(_debt._build_minimal_input_set_baseline, _M)


_extract_return_stage_from_diag = _bind_child(_debt._extract_return_stage_from_diag, _M)


_blocked_response = _bind_child(_debt._blocked_response, _M)


def reconcile_b_route_chapter5(
    root: Path | str,
    *,
    task_id: Any,
    decisions: dict[str, Any] | str | Path,
    operation: str | None = None,
    audit_refs: list[str] | None = None,
    out_path: Path | str | None = None,
    readiness_path: Path | str | None = None,
    write_artifacts: bool = True,
    write_latest: bool = True,
    record_technical_debt: bool = False,
    require_full_audit_proof: bool = False,
) -> dict[str, Any]:
    """Run B-route Chapter 5 same-source reconciliation under guarded_input_set and form readiness."""
    started = time.monotonic()
    validated_tid: int | None = None
    validated_op: str | None = None
    try:
        root_path = task_resolver._validate_root(Path(root))
        validated_tid = codec.validate_task_id(task_id)
        validated_op = task_resolver._validate_operation(operation)
        entity_id = str(validated_tid)
        decisions_doc, out_file, out_rel, readiness_file, rdy_rel = _reconcile_inputs._prepare_reconciliation_files(
            _M, root_path, validated_tid, entity_id, decisions, out_path, readiness_path,
        )
    except codec.CodecError as err:
        d = err.diagnostic.to_dict()
        if d.get("entity_id") is None and validated_tid is not None:
            d["entity_id"] = str(validated_tid)
        return _blocked_response(
            task_id=validated_tid,
            operation=validated_op,
            diagnostics=[d],
            return_stage=_extract_return_stage_from_diag(d),
            started=started,
        )

    origin = task_resolver.resolve_task_origin(root_path, validated_tid, operation=validated_op)
    origin_block = _reconcile_inputs._initial_reconciliation_origin(
        _M, origin, validated_tid, validated_op, entity_id, started,
    )
    if origin_block is not None:
        return origin_block
    paths = SimpleNamespace(
        out_file=out_file, out_rel=out_rel, out_path=out_path, readiness_file=readiness_file,
        rdy_rel=rdy_rel, readiness_path=readiness_path, write_artifacts=write_artifacts, write_latest=write_latest,
    )
    try:
        with input_set.guarded_input_set(root_path, validated_tid, operation=validated_op) as handle:
            return _reconcile_inputs._reconcile_leased_for_task(
                _M, handle, root_path, validated_tid, validated_op, entity_id, started, decisions_doc,
                audit_refs, require_full_audit_proof, record_technical_debt, paths,
            )
    except codec.CodecError as err:
        d = err.diagnostic.to_dict()
        if d.get("entity_id") is None:
            d["entity_id"] = entity_id
        return _blocked_response(
            task_id=validated_tid,
            operation=validated_op,
            diagnostics=[d],
            return_stage=_extract_return_stage_from_diag(d),
            started=started,
            route="B",
        )


def _verify_loaded_b_route_artifacts(
    root_path: Path,
    *,
    task_id: int,
    reconciliation: dict[str, Any],
    readiness: dict[str, Any],
    operation: str | None = None,
    lock_mode: str = "none",
    _preverified_origin: dict[str, Any] | None = None,
    _preverified_live_iset: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Core B-route readiness & freshness verifier shared by verify CLI, load_task_readiness, and refresh."""
    return _fresh._verify_loaded_b_route_artifacts(
        _M, root_path, task_id=task_id, reconciliation=reconciliation, readiness=readiness, operation=operation, lock_mode=lock_mode, _preverified_origin=_preverified_origin, _preverified_live_iset=_preverified_live_iset,
    )


def verify_b_route_chapter5_readiness(
    root: Path | str,
    *,
    task_id: Any,
    readiness_path: Path | str | None = None,
    reconciliation_path: Path | str | None = None,
    operation: str | None = None,
    lock_mode: str = "none",
    _preverified_origin: dict[str, Any] | None = None,
    _preverified_live_iset: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Read-only verify persisted B-route Chapter 5 readiness & InputSet freshness."""
    return _paths.verify_b_route_chapter5_readiness(
        _M, root, task_id=task_id, readiness_path=readiness_path, reconciliation_path=reconciliation_path, operation=operation, lock_mode=lock_mode, _preverified_origin=_preverified_origin, _preverified_live_iset=_preverified_live_iset,
    )




def validate_b_route_readiness_freshness(
    root: Path,
    *,
    task_id: str,
    reconciliation: dict[str, Any],
    readiness: dict[str, Any],
) -> tuple[bool, str]:
    """Bridge for chapter5_semantic_reconciliation.validate_chapter5_evidence_freshness."""
    return _paths.validate_b_route_readiness_freshness(
        _M, root, task_id=task_id, reconciliation=reconciliation, readiness=readiness,
    )


def load_b_route_task_readiness(
    root: Path,
    task_id: str,
    *,
    readiness_path: Path | str | None = None,
    reconciliation_path: Path | str | None = None,
    operation: str | None = None,
    lock_mode: str = "none",
) -> tuple[bool, dict[str, Any], str]:
    """Bridge for chapter5_semantic_reconciliation.load_task_readiness when B traces exist.

    Returns:
      - None if the task is verified frozen A (or explicit_not_enabled_a) with no B-route artifact,
        signaling the caller to run the legacy A readiness check.
      - (ok, payload, reason) directly for all B-route or blocked tasks (never falling back to legacy).
    """
    return _bridge.load_b_route_task_readiness(
        _M, root, task_id, readiness_path=readiness_path, reconciliation_path=reconciliation_path, operation=operation, lock_mode=lock_mode,
    )


def verify_b_route_closure_evidence(
    root: Path,
    *,
    reconciliation: dict[str, Any],
    readiness: dict[str, Any],
) -> tuple[dict[str, Any], bool, str]:
    """Bridge for refresh_chapter_knowledge.chapter5_closure_evidence on B-route tasks."""
    return _bridge.verify_b_route_closure_evidence(
        _M, root, reconciliation=reconciliation, readiness=readiness,
    )


def synthesize_b_route_refresh_inputs(
    root: Path,
    *,
    reconciliation: dict[str, Any],
    readiness: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Derive minimal workspace topology inputs for refresh_chapter_knowledge on pure B-route repos."""
    return _bridge.synthesize_b_route_refresh_inputs(
        _M, root, reconciliation=reconciliation, readiness=readiness,
    )
