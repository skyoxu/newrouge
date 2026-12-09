"""Read-only B-route defect classification, anti-disguise guard, repair delta governance, and handoff reporting.

Responsibilities (Story 3.10):
- Classify Chapter 6 repair defects cleanly into pure implementation defects vs definition,
  contract, state-ownership, handoff/binding, or verification-obligation changes, always
  producing auditable six-field Diagnostics and rationale.
- Admit pure implementation repairs ONLY when live Story 3.8/3.9 gate, Task mapping,
  Chapter 5 readiness, and Stage-5 obligations are valid; cite committed 3B plan_refs,
  binding_refs, applicable_flow_closure, input_set_digest, readiness_path, required local
  self-checks, and applicable regressions; NEVER blindly rerun 3A/3B and NEVER skip
  Chapter 5 readiness or applicable regressions.
- Block disguised definition changes immediately (weakened/deleted Acceptance or Refs:,
  free-text N/A or mvg_applicable=false/flow_applicable=false labels, illegal status=done
  flips while failing/blocked, deleted bound tests, [Fact(Skip=...)]/[Theory(Skip=...)]
  or test skip attributes, and unreviewed MVG manifest weakening via _weakens_baseline)
  and return a structured governed handoff to exact owning_stage (3A..5).
- Validate business-view repair task deltas without writing .taskmaster/tasks/*.json or
  allocating permanent IDs: integrate cleanly with Story 3.1/3.2 governance, preserve
  mature IDs/done/history/cumulative MVG manifests and accurate M:N Task<->Flow mappings,
  block synonymous duplicate repair tasks, block old done covering new obligations, and
  compute invalidated bindings and readiness tasks.
- Consume Story 3.9 durable cross-date signals to pinpoint defect recurrence, preserve
  cumulative retry budgets and failure history, reuse valid upstream artifacts across
  unrelated HEAD/scope/status changes, block candidate-regeneration or global Knowledge
  refresh masking, and ensure local repairs never claim Flow or milestone completion.
- Report an honest verification breakdown separating local PASS, runtime verification
  (runtime_verified=False), manual obligations, and incomplete obligations (kept
  pending/blocked); enforce Needs Fix and the P1 must-fix floor; record measured
  telemetry (active_elapsed_seconds, model_invocation_count, reused_upstream_artifacts,
  rework_count) with runtime_verified=False and default_b_enabled=False unconditionally.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import time
from typing import Any

import _b_route_chapter5_readiness as ch5_b
import _b_route_chapter6_gate as ch6_gate
import _b_route_chapter6_recovery as ch6_recovery
import _b_route_codec as codec
import _b_route_input_set as input_set
import _b_route_inventory as inventory
import _b_route_preflight as preflight
import _b_route_protection as protection
import _b_route_records as records
import _b_route_task_preview as task_preview
import _b_route_task_resolver as task_resolver
import update_mvg_baseline as mvg_update
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_defect_routing_diagnostics as _diagnostics
import _b_route_defect_routing_contained_inputs as _contained_inputs
import _b_route_defect_routing_path_classification as _path_classification
import _b_route_defect_routing_triplet_refs as _triplet_refs
import _b_route_defect_routing_bound_governance as _bound_governance
import _b_route_defect_routing_bound_test_checks as _bound_test_checks
import _b_route_defect_routing_disguise_checks as _disguise_checks
import _b_route_defect_routing_manifest_delta_rules as _manifest_delta_rules
import _b_route_defect_routing_semantic_repair_tokens as _semantic_repair_tokens
import _b_route_defect_routing_repair_delta_entry as _repair_delta_entry
import _b_route_defect_routing_durable_defect_history as _durable_defect_history
import _b_route_defect_routing_review_findings as _review_findings
import _b_route_defect_routing_governed_handoff as _governed_handoff
import _b_route_defect_routing_defect_entry as _defect_entry
import _b_route_defect_routing_handoff_report as _handoff_report

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())

from _b_route_defect_routing_routing_constants import (
    SCHEMA, DEFECT_REPORT_SCHEMA, DEFECT_INPUT_SCHEMA, DELTA_INTENTS_SCHEMA, INVARIANT_FLAGS,
    STAGE_RANK, VALID_FIX_THROUGH, SEVERITY_RANK, _NA_LABEL_RE, _REFS_TOKEN_RE, _TEST_SKIP_PATTERNS,
    _CS_TEST_ATTR_RE, _CS_TEST_FRAMEWORK_RE, _CS_TEST_METHOD_RE, _GD_TEST_FUNC_RE,
    _REPAIR_STOPWORDS, _REPAIR_HINT_WORDS, _GAP_CATEGORY_STAGE, _PURE_IMPL_PREFIXES,
    _OWNING_STAGE_COMMANDS,
)


def _diag(
    code: codec.ReasonCode, *, stage: codec.Stage=codec.Stage.BUNDLE, entity_id: str | None=None,
    expected: Any=None, actual: Any=None, resume_ref: str | None=None,
) -> dict[str, Any]:
    return _diagnostics._diag(_OWNER, code, stage=stage, entity_id=entity_id, expected=expected, actual=actual, resume_ref=resume_ref)


def _earliest_stage(stages: list[str | None], default: str | None=None) -> str | None:
    return _diagnostics._earliest_stage(_OWNER, stages, default)
_norm_rel = _bind_child(_diagnostics._norm_rel, _OWNER)
_resolve_contained_path = _bind_child(_contained_inputs._resolve_contained_path, _OWNER)
_safe_load_json_arg = _bind_child(_contained_inputs._safe_load_json_arg, _OWNER)
_validate_fix_through = _bind_child(_contained_inputs._validate_fix_through, _OWNER)

def _classify_path(rel_path: str, *, root_path: Path | None=None) -> tuple[str, str]:
    """Return (classification, owning_stage_or_impl) for a single normalized repo-relative path."""
    return _path_classification._classify_path(_OWNER, rel_path, root_path=root_path)
_extract_refs_from_acceptance = _bind_child(_triplet_refs._extract_refs_from_acceptance, _OWNER)
_load_triplet_for_task = _bind_child(_triplet_refs._load_triplet_for_task, _OWNER)
_extract_owned_ref_paths = _bind_child(_triplet_refs._extract_owned_ref_paths, _OWNER)
_collect_bound_obligations = _bind_child(_bound_governance._collect_bound_obligations, _OWNER)
_scan_text_for_skip = _bind_child(_bound_test_checks._scan_text_for_skip, _OWNER)
_strip_code_comments = _bind_child(_bound_test_checks._strip_code_comments, _OWNER)

def _detect_gutted_test_file(tpath: str, content: str, *, previous_content: str | None=None) -> str | None:
    """Detect empty, comment-only, or gutted bound .cs/.gd test files."""
    return _bound_test_checks._detect_gutted_test_file(_OWNER, tpath, content, previous_content=previous_content)
_detect_disguise_violations = _bind_child(_disguise_checks._detect_disguise_violations, _OWNER)
_check_manifest_weakening = _bind_child(_manifest_delta_rules._check_manifest_weakening, _OWNER)
_meaningful_tokens = _bind_child(_semantic_repair_tokens._meaningful_tokens, _OWNER)
_has_repair_hint = _bind_child(_semantic_repair_tokens._has_repair_hint, _OWNER)

def validate_repair_task_delta(
    root: Path | str, task_id: Any, delta_intents: dict[str, Any], *,
    gate_res: dict[str, Any] | None=None, obligations: dict[str, Any] | None=None,
) -> dict[str, Any]:
    """Validate a business-view repair task delta under Story 3.1/3.2 governance without writing tasks.json."""
    return _repair_delta_entry.validate_repair_task_delta(_OWNER, root, task_id, delta_intents, gate_res=gate_res, obligations=obligations)
_collect_durable_history_and_recurrence = _bind_child(_durable_defect_history._collect_durable_history_and_recurrence, _OWNER)
_evaluate_needs_fix_findings = _bind_child(_review_findings._evaluate_needs_fix_findings, _OWNER)
_build_handoff = _bind_child(_governed_handoff._build_handoff, _OWNER)

def evaluate_defect_routing(
    root: Path | str, task_id: Any, *, run_dir: Path | str | None=None,
    defect_input: dict[str, Any] | str | Path | None=None,
    delta_intents: dict[str, Any] | str | Path | None=None, fix_through: str='P1',
    changed_paths: list[str] | None=None, recovery_result: dict[str, Any] | None=None,
) -> dict[str, Any]:
    """Read-only zero-write defect classifier, anti-disguise guard, delta validator, and handoff reporter."""
    return _defect_entry.evaluate_defect_routing(_OWNER, root, task_id, run_dir=run_dir, defect_input=defect_input, delta_intents=delta_intents, fix_through=fix_through, changed_paths=changed_paths, recovery_result=recovery_result)


def build_chapter6_handoff_summary(
    root: Path | str, task_id: Any, *, run_dir: Path | str | None=None,
    recovery_result: dict[str, Any] | None=None, changed_paths: list[str] | None=None,
    fix_through: str='P1',
) -> dict[str, Any]:
    """Build compact auditable defect-routing summary for Chapter 6 resume/route/lane consumers (zero writes)."""
    return _handoff_report.build_chapter6_handoff_summary(_OWNER, root, task_id, run_dir=run_dir, recovery_result=recovery_result, changed_paths=changed_paths, fix_through=fix_through)


def write_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> str:
    """Write a report ONLY to a new non-reparse logs/ci/.../*.json path with non-null report_path on disk."""
    return _handoff_report.write_report(_OWNER, root, report_rel, payload)


def _defect_applicable_set_digest(recovery):
    return recovery.get("applicable_set_digest")
