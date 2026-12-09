"""Story 4.5 read-only completion verdict service.

Separately verifies Task-local completion, target-Flow completion, cumulative
full-MVG milestone completion, and legal non-Flow completion from authoritative
Taskmaster/plan/binding/manifest/VerificationScope/coverage-receipt/raw-report
evidence without mutating tasks.json, catalog.v1.json, or publish pointers.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True

import _b_route_chapter6_gate as ch6_gate
import _b_route_chapter7_slice as ch7_slice
import _b_route_codec as codec
import _b_route_evidence_reuse as evidence_reuse
import _b_route_impact_closure as closure
import _b_route_input_set as input_set_mod
import _b_route_inventory as inventory
import _b_route_scope_runner as scope_runner
import _b_route_task_resolver as task_resolver
import _b_route_verification_scope as vs
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_completion_verdict_types_and_clock as _types_and_clock
import _b_route_completion_verdict_safe_evidence_paths as _safe_evidence_paths
import _b_route_completion_verdict_load_report as _load_report
import _b_route_completion_verdict_tier_validation as _tier_validation
import _b_route_completion_verdict_scope_inputs as _scope_inputs
import _b_route_completion_verdict_integration_owners as _integration_owners
import _b_route_completion_verdict_revision as _revision
import _b_route_completion_verdict_manifest_evidence as _manifest_evidence
import _b_route_completion_verdict_receipt_admission as _receipt_admission
import _b_route_completion_verdict_manual_signoff as _manual_signoff
import _b_route_completion_verdict_chapter7_report as _chapter7_report
import _b_route_completion_verdict_chapter7_verification as _chapter7_verification
import _b_route_completion_verdict_obligation_tiers as _obligation_tiers
import _b_route_completion_verdict_verdict_payload as _verdict_payload
import _b_route_completion_verdict_verdict_entry as _verdict_entry
import _b_route_completion_verdict_task_verdict_entry as _task_verdict_entry
import _b_route_completion_verdict_flow_verdict_entry as _flow_verdict_entry
import _b_route_completion_verdict_milestone_verdict_entry as _milestone_verdict_entry
import _b_route_completion_verdict_nonflow_verdict_entry as _nonflow_verdict_entry

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import milestone_incremental_handoff as handoff_mod
from _mvg_manifest import (
    manifest_sha256,
    validate_manifest,
)

SCHEMA = "newrouge.b-route-completion-verdict.v1"
MANUAL_SIGNOFF_SCHEMA = "newrouge.b-route-manual-signoff.v1"
VALID_LEVELS = frozenset({"task", "flow", "milestone", "non_flow"})
INVALID_ARGUMENT_CODES = vs.INVALID_ARGUMENT_CODES
INVARIANT_FLAGS = {
    "task_status_mutated": False,
    "catalog_mutated": False,
    "publish_pointer_mutated": False,
    "default_b_enabled": False,
}

_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$", re.ASCII)
_SNAPSHOT_DIGEST_RE = re.compile(r"^(?:sha256:)?[0-9a-f]{64}$", re.ASCII)
_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
_FORBIDDEN_MANUAL_NOTE_TOKENS = frozenset({
    "skip", "skipped", "todo", "tbd", "na", "n/a", "waive", "waived",
    "bypass", "auto", "placeholder", "fake", "stub", "ignore", "ignored",
})
_MIN_MANUAL_NOTE_CHARS = 12
_raw_hex = _bind_child(_types_and_clock._raw_hex, _OWNER)

def _strict_int(val: Any, *, field: str, entity_id: str | None, resume_ref: str | None, default: int | None=None) -> int:
    return _types_and_clock._strict_int(_OWNER, val, field=field, entity_id=entity_id, resume_ref=resume_ref, default=default)
_now = _bind_child(_types_and_clock._now, _OWNER)
_elapsed = _bind_child(_types_and_clock._elapsed, _OWNER)


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage,
    entity_id: str | None,
    expected: Any,
    actual: Any,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return codec.Diagnostic(code, stage, entity_id, expected, actual, resume_ref).to_dict()


def _err(
    code: codec.ReasonCode,
    stage: codec.Stage,
    entity_id: str | None,
    expected: Any,
    actual: Any,
    resume_ref: str | None = None,
) -> codec.CodecError:
    return codec.CodecError(codec.Diagnostic(code, stage, entity_id, expected, actual, resume_ref))
_check_no_reparse_chain = _bind_child(_safe_evidence_paths._check_no_reparse_chain, _OWNER)

def _normalize_repo_path(root: Path, raw: Any, *, label: str, allow_logs: bool=True) -> tuple[Path, str]:
    return _safe_evidence_paths._normalize_repo_path(_OWNER, root, raw, label=label, allow_logs=allow_logs)
_resolve_contained_run_file = _bind_child(_safe_evidence_paths._resolve_contained_run_file, _OWNER)

def _load_strict_json(root: Path, raw_path: Any, *, label: str, allow_logs: bool=True) -> tuple[dict[str, Any], Path, str]:
    return _load_report._load_strict_json(_OWNER, root, raw_path, label=label, allow_logs=allow_logs)
_validate_report_output = _bind_child(_load_report._validate_report_output, _OWNER)
_validate_events_output = _bind_child(_load_report._validate_events_output, _OWNER)
_write_exclusive_report = _bind_child(_load_report._write_exclusive_report, _OWNER)
_normalize_required_tier = _bind_child(_tier_validation._normalize_required_tier, _OWNER)
_tier_matches_strict = _bind_child(_tier_validation._tier_matches_strict, _OWNER)
_load_master_tasks = _bind_child(_scope_inputs._load_master_tasks, _OWNER)
_load_task_test_refs = _bind_child(_scope_inputs._load_task_test_refs, _OWNER)
_load_committed_plans_and_bindings = _bind_child(_scope_inputs._load_committed_plans_and_bindings, _OWNER)

def _compute_dedicated_integration_owners(manifest_doc: dict[str, Any] | None, bindings: dict[str, dict[str, Any]], flow_id: str | None=None) -> set[int]:
    """Cross-source dedicated integration-only owner calculation.

    Collects integration-only owner declarations AND producer/consumer participant
    roles across BOTH manifest handoffs and Stage-5 bindings using separate checks
    before subtracting all participants from all owners.
    """
    return _integration_owners._compute_dedicated_integration_owners(_OWNER, manifest_doc, bindings, flow_id)
_git_head_and_dirty = _bind_child(_revision._git_head_and_dirty, _OWNER)

def _load_and_verify_scope(root: Path, scope_path: str) -> tuple[dict[str, Any], str]:
    doc, _, rel = _load_strict_json(root, scope_path, label="verification_scope", allow_logs=True)
    if evidence_reuse.is_planning_adoption_payload(doc):
        raise _err(
            codec.ReasonCode.SCHEMA_MISMATCH,
            codec.Stage.SCHEMA,
            rel,
            vs.SCHEMA,
            doc.get("schema_version"),
            rel,
        )
    if doc.get("schema_version") != vs.SCHEMA:
        raise _err(
            codec.ReasonCode.UNKNOWN_SCHEMA,
            codec.Stage.SCHEMA,
            rel,
            vs.SCHEMA,
            doc.get("schema_version"),
            rel,
        )
    val = vs.validate_verification_scope(root, rel)
    if not val.get("ok"):
        diags = val.get("diagnostics") or []
        if diags:
            d = diags[0]
            raise codec.CodecError(codec.Diagnostic(
                codec.ReasonCode(d.get("reason_code") or "schema_validation_failed"),
                codec.Stage(d["stage"]) if d.get("stage") in {s.value for s in codec.Stage} else codec.Stage.SCHEMA,
                d.get("entity_id") or rel,
                d.get("expected"),
                d.get("actual"),
                d.get("resume_ref") or rel,
            ))
        raise _err(
            codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            codec.Stage.SCHEMA,
            rel,
            "valid VerificationScope",
            val.get("reason_code"),
            rel,
        )
    reval = vs.revalidate_verification_scope(root, rel)
    if not reval.get("ok") or not reval.get("valid"):
        raise _err(
            codec.ReasonCode.INPUT_STALE,
            codec.Stage.CONTENT,
            rel,
            {"scope_id": doc.get("scope_id"), "valid": True},
            {
                "status": reval.get("status"),
                "replacement_scope_id": reval.get("replacement_scope_id"),
                "invalidated_obligations": reval.get("invalidated_obligations"),
                "invalidated_flows": reval.get("invalidated_flows"),
            },
            rel,
        )
    return doc, rel
_load_and_verify_manifest = _bind_child(_manifest_evidence._load_and_verify_manifest, _OWNER)
_resolve_receipt_entry_spec = _bind_child(_manifest_evidence._resolve_receipt_entry_spec, _OWNER)
_load_and_verify_receipt = _bind_child(_receipt_admission._load_and_verify_receipt, _OWNER)
_check_cross_snapshot_consistency = _bind_child(_receipt_admission._check_cross_snapshot_consistency, _OWNER)
_is_substantive_manual_notes = _bind_child(_manual_signoff._is_substantive_manual_notes, _OWNER)
_is_substantive_governance_rationale = _bind_child(_manual_signoff._is_substantive_governance_rationale, _OWNER)
_load_and_verify_manual_signoff = _bind_child(_manual_signoff._load_and_verify_manual_signoff, _OWNER)
_extract_ch7_manual_ids = _bind_child(_chapter7_report._extract_ch7_manual_ids, _OWNER)

def _load_and_verify_chapter7_report(
    root: Path, report_path: str, *, expected_flow_id: str | None,
    allowed_flow_ids: set[str] | None=None, expected_input_set_digest: str | None,
) -> tuple[dict[str, Any], str]:
    return _chapter7_report._load_and_verify_chapter7_report(_OWNER, root, report_path, expected_flow_id=expected_flow_id, allowed_flow_ids=allowed_flow_ids, expected_input_set_digest=expected_input_set_digest)


def _is_ch7_doc_satisfied(c7_doc: dict[str, Any], *, passed_tests: dict[str, dict[str, Any]] | None=None) -> bool:
    return _chapter7_report._is_ch7_doc_satisfied(_OWNER, c7_doc, passed_tests=passed_tests)
_flow_requires_chapter7 = _bind_child(_chapter7_verification._flow_requires_chapter7, _OWNER)

def _verify_chapter7_for_flow(
    root: Path, *, flow_id: str, scope_doc: dict[str, Any] | None,
    chapter7_slice_report: str | None, plans: dict[str, dict[str, Any]],
    bindings: dict[str, dict[str, Any]], manifest_doc: dict[str, Any] | None,
    strict_report_flow_match: bool=True, passed_tests: dict[str, dict[str, Any]] | None=None,
) -> tuple[bool, dict[str, Any] | None, list[str], list[str]]:
    """Verify Chapter 7 UI closure for a Flow (report with live InputSet check, or live slice evaluation)."""
    return _chapter7_verification._verify_chapter7_for_flow(_OWNER, root, flow_id=flow_id, scope_doc=scope_doc, chapter7_slice_report=chapter7_slice_report, plans=plans, bindings=bindings, manifest_doc=manifest_doc, strict_report_flow_match=strict_report_flow_match, passed_tests=passed_tests)
_is_flow_out_of_scope_future = _bind_child(_chapter7_verification._is_flow_out_of_scope_future, _OWNER)

def _collect_manual_obligations_for_scope(scope: dict[str, Any] | None, loaded_receipts: list[dict[str, Any]], *, flow_id: str | None=None) -> list[dict[str, Any]]:
    return _obligation_tiers._collect_manual_obligations_for_scope(_OWNER, scope, loaded_receipts, flow_id=flow_id)
_merge_receipt_tests = _bind_child(_obligation_tiers._merge_receipt_tests, _OWNER)
_evaluate_obligation_satisfaction = _bind_child(_obligation_tiers._evaluate_obligation_satisfaction, _OWNER)
_base_verdict_payload = _bind_child(_verdict_payload._base_verdict_payload, _OWNER)
_finalize_verdict = _bind_child(_verdict_payload._finalize_verdict, _OWNER)

def evaluate_completion_verdict(
    root: Path | str, *, level: str, task_id: int | str | None=None, flow_id: str | None=None,
    manifest_path: str | Path | None=None, verification_scope_path: str | Path | None=None,
    receipt_paths: list[str | Path] | str | Path | None=None,
    chapter7_slice_report: str | Path | None=None, manual_signoff_path: str | Path | None=None,
    milestone_handoff_path: str | Path | None=None, inline_handoff: dict[str, Any] | None=None,
    operation: str='completion_verdict', report_path: str | None=None,
    events_log_path: str | None=None,
) -> dict[str, Any]:
    """Evaluate completion verdict strictly at the requested level without mutating authority files."""
    return _verdict_entry.evaluate_completion_verdict(_OWNER, root, level=level, task_id=task_id, flow_id=flow_id, manifest_path=manifest_path, verification_scope_path=verification_scope_path, receipt_paths=receipt_paths, chapter7_slice_report=chapter7_slice_report, manual_signoff_path=manual_signoff_path, milestone_handoff_path=milestone_handoff_path, inline_handoff=inline_handoff, operation=operation, report_path=report_path, events_log_path=events_log_path)
_eval_task_level = _bind_child(_task_verdict_entry._eval_task_level, _OWNER)
_eval_flow_level = _bind_child(_flow_verdict_entry._eval_flow_level, _OWNER)
_eval_milestone_level = _bind_child(_milestone_verdict_entry._eval_milestone_level, _OWNER)
_eval_non_flow_level = _bind_child(_nonflow_verdict_entry._eval_non_flow_level, _OWNER)
