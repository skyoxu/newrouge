"""Stage-true B-route planning page service shared by CLI, HTTP and direct Python callers.

The service exposes two entrypoints:

* ``inspect_planning_page_state`` is strictly read-only. It consumes the Story 4.6 derived
  projection for identity/provenance/completeness, computes stage-true action gates
  (3A sources, 3B formal Task-free planning, 3C Task compilation, Chapter 6 via the Story 3.12
  unified gate) and summarizes coordinator progress (committed prefix, uncommitted candidates,
  budget, revoked runs and recoverable operations) from bounded one-level inspection.
* ``execute_planning_page_action`` validates a page request, refuses bypass fields, and
  delegates to the real owning entrypoints (``account_b_route_sources.py``,
  ``plan_capabilities.py``/``plan_mvg.py --input-stage 3b``, ``b_route_adoption.py``,
  ``preview_b_route_task_changes.py``, ``compile_b_route_tasks.py`` and
  ``_b_route_entrypoint_parity.handle_page_b_route_trigger``). It never creates a second state
  machine, never resets planner budgets, never writes Knowledge publication pointers and never
  performs an implicit global Knowledge refresh.

Automated page interactions only prove the UI contract; they never certify Godot gameplay or
Reward pilot acceptance (``ui_contract_only_not_godot_gameplay`` is always true and
``runtime_verified`` is always false).
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Callable

import _b_route_codec as codec
import _b_route_inventory as inventory
import _b_route_knowledge_projection as projection
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_planning_page_page_diagnostics as _page_diagnostics
import _b_route_planning_page_observed_page_inputs as _observed_page_inputs
import _b_route_planning_page_source_gates as _source_gates
import _b_route_planning_page_scope_action_gates as _scope_action_gates
import _b_route_planning_page_planner_recovery_facts as _planner_recovery_facts
import _b_route_planning_page_planner_run_progress as _planner_run_progress
import _b_route_planning_page_coordinator_summary as _coordinator_summary
import _b_route_planning_page_request_validation as _request_validation
import _b_route_planning_page_delegate_process_io as _delegate_process_io
import _b_route_planning_page_resume_input_authority as _resume_input_authority
import _b_route_planning_page_delegate_invocation as _delegate_invocation
import _b_route_planning_page_action_result as _action_result
import _b_route_planning_page_page_action_entry as _page_action_entry
import _b_route_planning_page_page_delegate_result as _page_delegate_result

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())

SCHEMA_VERSION = "newrouge.b-route-planning-page.v1"
VALID_MODES = projection.VALID_MODES
ACTIONS = ("inspect", "3a_sources", "3b_capability", "3b_mvg", "3b_adoption",
           "3c_task_preview", "3c_task_compile", "chapter6")
INVOCATION_MODES = ("new", "resume")
SOURCE_STAGES = ("prepare", "account", "audit", "verify")
PLANNER_NEW_STAGES = ("prepare", "generate")
PLANNER_RESUME_STAGES = ("generate", "review", "status", "verify-selection")
ADOPTION_STAGES = ("inspect", "prepare", "reserve", "apply", "verify", "publish", "recover-inspect", "recover")
ADOPTION_READ_ONLY_STAGES = ("inspect", "recover-inspect")
COMPILE_STAGES = ("prepare", "reserve", "inspect", "apply", "verify", "publish", "recover-inspect", "recover")
COMPILE_READ_ONLY_STAGES = ("inspect", "recover-inspect")
CHAPTER6_SUB_ACTIONS = ("gate", "execute", "resume", "route")
RECOVERY_TARGETS = ("state", "chapter6_resume", "chapter6_route", "adoption")
CITATION_GUIDANCE_CHOICES = ("full-block",)

PAGE_FORBIDDEN_FIELDS = (
    "allow_unready", "allow_unready_draft", "draft", "skip_gate", "reset_budget", "switch_task_origin",
    "set_task_route", "delete_b_origin", "summary_override", "forged_resume_command",
)

ID_FIELDS = ("scope_id", "plan_id", "flow_id", "capability_id", "run_id", "operation_id", "attempt_id")
PATH_FIELDS = ("audit_ref", "source_set", "prepared", "candidate", "accounted", "manifest", "request_ref",
               "planning_contract", "prepared_ref", "protection_ref", "change_intents", "runner",
               "completed_extraction_ref")
STRING_FIELDS = ("action", "mode", "invocation_mode", "stage", "sub_action", "planning_profile", "recovery_target",
                 "schema_version", "expected_model", "citation_guidance")
POSITIVE_INT_FIELDS = ("request_budget", "active_budget_seconds", "timeout_seconds")
ALLOWED_FIELDS = frozenset(("recommendation_only", "task_id", *ID_FIELDS, *PATH_FIELDS, *STRING_FIELDS,
                            *POSITIVE_INT_FIELDS))

FAMILY_FOR_ACTION = {"3b_capability": "capability-planning", "3b_mvg": "mvg-planning"}
PLANNER_SCRIPT = {"3b_capability": "plan_capabilities.py", "3b_mvg": "plan_mvg.py"}
SOURCE_SET_PATH = projection.SOURCE_SET_PATH
CATALOG_PATH = projection.CATALOG_PATH
POINTER_PATHS = projection.PROTECTED_POINTERS
SOURCES_DIR_NAME = "b-route-sources"
SOURCE_AUDIT_DIR_NAME = "b-route-source-audit"
PLANNING_INPUT_DIR = "logs/ci/b-route-planning-input"
OPERATIONS_DIR = projection.OPERATIONS_STORE + "/operations"
REOPEN_ROOT = projection.REOPEN_ROOT
BUDGET_BLOCK_REASON = "run_blocked_budget_exhausted"

MAX_LOG_DATES = 60
MAX_RUN_DIRS = 200
MAX_ATTEMPTS = 20
MAX_REPORTS = 500
DELEGATE_TIMEOUT_SECONDS = 900
OUTPUT_TAIL = 200_000

SCRIPTS_DIR = Path(__file__).resolve().parent
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,199}$")
_RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")
_TERMINAL_RUN_PHASES = frozenset({"completed", "complete", "applied", "done", "succeeded", "success", "published"})

HONEST_NOTICE = ("UI contract view: automated actions follow B-route gates; this page does not certify Godot "
                 "gameplay or Reward pilot acceptance.")

INVARIANTS = {
    "ui_contract_only_not_godot_gameplay": True,
    "runtime_verified": False,
    "default_b_enabled_by_page": False,
    "pointers_advanced": False,
    "implicit_global_refresh_performed": False,
    "second_state_machine": False,
    "budget_reset_performed": False,
    "task_origin_switch_allowed": False,
    "b_origin_delete_allowed": False,
    "allow_unready_permitted": False,
    "draft_permitted": False,
    "candidate_counts_as_adopted": False,
    "partial_planning_counts_as_complete": False,
}

CommandRunner = Callable[[list[str], Path, int], tuple[int, str, str]]

# ---------------------------------------------------------------------------
# Diagnostics
# ---------------------------------------------------------------------------


def _diag(
    code: codec.ReasonCode, stage: codec.Stage | None, entity: Any, expected: Any, actual: Any,
    resume_ref: str | None=None,
) -> dict[str, Any]:
    return _page_diagnostics._diag(_OWNER, code, stage, entity, expected, actual, resume_ref)


def _error(
    code: codec.ReasonCode, stage: codec.Stage, entity: Any, expected: Any, actual: Any,
    resume_ref: str | None=None,
) -> codec.CodecError:
    return _page_diagnostics._error(_OWNER, code, stage, entity, expected, actual, resume_ref)


_REASON_VALUES = frozenset(item.value for item in codec.ReasonCode)
_STAGE_VALUES = frozenset(item.value for item in codec.Stage)
_DIAG_KEYS = ("reason_code", "stage", "entity_id", "expected", "actual", "resume_ref")


def normalize_diagnostic(value: Any, *, entity: Any=None, resume_ref: str | None=None) -> dict[str, Any]:
    """Keep a valid six-field Diagnostic verbatim; wrap anything else without reinterpreting it."""
    return _page_diagnostics.normalize_diagnostic(_OWNER, value, entity=entity, resume_ref=resume_ref)


def _normalize_all(values: Any, *, entity: Any=None, resume_ref: str | None=None) -> list[dict[str, Any]]:
    return _page_diagnostics._normalize_all(_OWNER, values, entity=entity, resume_ref=resume_ref)


# ---------------------------------------------------------------------------
# Safe bounded reads (never rglob; one directory level at a time)
# ---------------------------------------------------------------------------

_validate_root = _bind_child(_observed_page_inputs._validate_root, _OWNER)
_safe_path = _bind_child(_observed_page_inputs._safe_path, _OWNER)
_read_json = _bind_child(_observed_page_inputs._read_json, _OWNER)
_children = _bind_child(_observed_page_inputs._children, _OWNER)
_sha_file = _bind_child(_observed_page_inputs._sha_file, _OWNER)
_main_ref = _bind_child(_observed_page_inputs._main_ref, _OWNER)

def snapshot_pointers(root: Path) -> dict[str, str | None]:
    return _observed_page_inputs.snapshot_pointers(_OWNER, root)


# ---------------------------------------------------------------------------
# Stage gates
# ---------------------------------------------------------------------------

def _gate(
    stage: str, allowed: bool, *, cli: str, cli_stages: tuple[str, ...],
    diagnostics: list[dict[str, Any]], evidence: Any=None, **extra: Any,
) -> dict[str, Any]:
    return _source_gates._gate(_OWNER, stage, allowed, cli=cli, cli_stages=cli_stages, diagnostics=diagnostics, evidence=evidence, **extra)
_read_main_snapshot = _bind_child(_source_gates._read_main_snapshot, _OWNER)

def gate_3a_sources(root: Path, *, mode: str='workspace_preview') -> dict[str, Any]:
    return _source_gates.gate_3a_sources(_OWNER, root, mode=mode)
_is_planning_eligible_3a_audit = _bind_child(_source_gates._is_planning_eligible_3a_audit, _OWNER)
_three_a_reports = _bind_child(_source_gates._three_a_reports, _OWNER)

def gate_3b_planning(root: Path, gate_3a: dict[str, Any]) -> dict[str, Any]:
    return _source_gates.gate_3b_planning(_OWNER, root, gate_3a)


def gate_3c_tasks(proj: dict[str, Any]) -> dict[str, Any]:
    return _scope_action_gates.gate_3c_tasks(_OWNER, proj)
_parity_mode = _bind_child(_scope_action_gates._parity_mode, _OWNER)

def _chapter6_trigger(root: Path, sub_request: dict[str, Any]) -> dict[str, Any]:
    from _b_route_entrypoint_parity import handle_page_b_route_trigger
    return handle_page_b_route_trigger(root, sub_request)
_strict_task_id = _bind_child(_scope_action_gates._strict_task_id, _OWNER)

def gate_6_implement(root: Path, proj: dict[str, Any] | None, task_id: Any, mode: str) -> dict[str, Any]:
    return _scope_action_gates.gate_6_implement(_OWNER, root, proj, task_id, mode)


# ---------------------------------------------------------------------------
# Coordinator progress
# ---------------------------------------------------------------------------

_registry = _bind_child(_planner_recovery_facts._registry, _OWNER)
_transaction_ids = _bind_child(_planner_recovery_facts._transaction_ids, _OWNER)
_archived_clear_transactions = _bind_child(_planner_recovery_facts._archived_clear_transactions, _OWNER)

def _load_reopen_markers(root: Path, proj: dict[str, Any] | None=None) -> dict[str, Any]:
    return _planner_recovery_facts._load_reopen_markers(_OWNER, root, proj)
_run_reopen_transactions = _bind_child(_planner_recovery_facts._run_reopen_transactions, _OWNER)
_budget = _bind_child(_planner_run_progress._budget, _OWNER)
_match_reopen_marker = _bind_child(_planner_run_progress._match_reopen_marker, _OWNER)

def _run_record(
    root: Path, family: str, run_id: str, registry_value: dict[str, Any] | None,
    registry_problem: dict[str, Any] | None, *, archived_tids: set[str] | None=None,
    reopen_markers: dict[str, Any] | None=None,
) -> dict[str, Any] | None:
    return _planner_run_progress._run_record(_OWNER, root, family, run_id, registry_value, registry_problem, archived_tids=archived_tids, reopen_markers=reopen_markers)
_adoption_operation = _bind_child(_coordinator_summary._adoption_operation, _OWNER)

def coordinator_progress(root: Path, proj: dict[str, Any], *, run_id: str | None=None, operation_id: str | None=None) -> dict[str, Any]:
    return _coordinator_summary.coordinator_progress(_OWNER, root, proj, run_id=run_id, operation_id=operation_id)


# ---------------------------------------------------------------------------
# Inspect
# ---------------------------------------------------------------------------

def _validate_id(name: str, value: Any, pattern: re.Pattern[str]=_ID_RE) -> str | None:
    return _request_validation._validate_id(_OWNER, name, value, pattern)


def inspect_planning_page_state(root: Path, *, mode: str = "workspace_preview", scope_id: str | None = None,
                                flow_id: str | None = None, capability_id: str | None = None,
                                task_id: str | None = None, run_id: str | None = None,
                                operation_id: str | None = None,
                                _projection: dict[str, Any] | None = None) -> dict[str, Any]:
    """Read-only stage-true page state; raises CodecError only for invalid arguments."""
    mode = projection.validate_mode(mode)
    run_id = _validate_id("run_id", run_id, _RUN_ID_RE)
    operation_id = _validate_id("operation_id", operation_id)
    task_filter = None if task_id is None else str(task_id) if type(task_id) is int and type(task_id) is not bool else task_id
    root_path = _validate_root(root)
    proj = (_projection if _projection is not None else projection.build_b_route_knowledge_projection(
        root_path, mode=mode, scope_id=scope_id, flow_id=flow_id,
        capability_id=capability_id, task_id=task_filter, compute_impact=False,
    ))
    gate3a = gate_3a_sources(root_path, mode=mode)
    gate3b = gate_3b_planning(root_path, gate3a)
    gate3c = gate_3c_tasks(proj)
    gate6 = gate_6_implement(root_path, proj, task_filter, mode)
    progress = coordinator_progress(root_path, proj, run_id=run_id, operation_id=operation_id)
    has_partial_prefix = any(not r.get("revoked") and r.get("status") != "corrupt"
                             and (r.get("selected") or 0) > 0 and not r.get("complete")
                             for r in progress["planner_runs"])
    completeness = ("partial_planning" if has_partial_prefix and proj["planning_completeness"] != "blocked"
                    else proj["planning_completeness"])
    partial = progress["committed_prefix"]["partial_planning"] or completeness == "partial_planning"
    return {
        "schema_version": SCHEMA_VERSION,
        "ok": bool(proj["ok"]),
        "status": proj["status"],
        "action": "inspect",
        "mode": mode,
        "filters": {**proj["filters"], "run_id": run_id, "operation_id": operation_id},
        "recommendation_only": True,
        "provenance": proj["provenance"],
        "planning_completeness": completeness,
        "planning_complete": bool(proj["planning_complete"]) and not partial,
        "partial_planning": bool(partial),
        "planning_progress": proj["planning_progress"],
        "catalog": proj["catalog"],
        "pending_operations": proj["pending_operations"],
        "local_recovery_status": proj["local_recovery_status"],
        "chapter6_reopen": proj["chapter6_reopen"],
        "stage_gates": {"stage_3a_sources": gate3a, "stage_3b_planning": gate3b, "stage_3c_tasks": gate3c,
                        "stage_6_implement": gate6},
        "coordinator_progress": progress,
        "diagnostics": [normalize_diagnostic(d) for d in proj["diagnostics"]],
        "projection_schema_version": projection.SCHEMA_VERSION,
        "projection_summary": proj["summary"],
        "projection_runtime_verified": proj["runtime_verified"],
        "default_b_enabled": proj["default_b_enabled"],
        "runtime_verified": False,
        "ui_contract_only_not_godot_gameplay": True,
        "honest_notice": HONEST_NOTICE,
        "invariants": dict(INVARIANTS),
    }


# ---------------------------------------------------------------------------
# Execute
# ---------------------------------------------------------------------------

_forbidden_keys = _bind_child(_request_validation._forbidden_keys, _OWNER)
_validated_path = _bind_child(_request_validation._validated_path, _OWNER)

def validate_request(root: Path, request: Any) -> dict[str, Any]:
    """Strict page request validation; raises CodecError with a six-field Diagnostic."""
    return _request_validation.validate_request(_OWNER, root, request)
_read_only = _bind_child(_request_validation._read_only, _OWNER)

def is_read_only_request(root: Path, request: Any) -> bool:
    """Lock classification for the HTTP host; invalid requests are rejected without side effects."""
    return _delegate_process_io.is_read_only_request(_OWNER, root, request)
_default_runner = _bind_child(_delegate_process_io._default_runner, _OWNER)
_parse_payload = _bind_child(_delegate_process_io._parse_payload, _OWNER)
_require = _bind_child(_delegate_process_io._require, _OWNER)
_python = _bind_child(_delegate_process_io._python, _OWNER)

def _blocked(clean: dict[str, Any], diagnostics: list[dict[str, Any]], *, status: str='blocked', **extra: Any) -> dict[str, Any]:
    return _delegate_process_io._blocked(_OWNER, clean, diagnostics, status=status, **extra)
_planner_resume_check = _bind_child(_resume_input_authority._planner_resume_check, _OWNER)
_hydrate_resume_bindings = _bind_child(_resume_input_authority._hydrate_resume_bindings, _OWNER)
_build_delegate = _bind_child(_delegate_invocation._build_delegate, _OWNER)
_finish = _bind_child(_action_result._finish, _OWNER)
_validate_events_log_path = _bind_child(_action_result._validate_events_log_path, _OWNER)
_emit_page_stage_event = _bind_child(_action_result._emit_page_stage_event, _OWNER)

def execute_planning_page_action(
    root: Path, request: dict[str, Any], *, command_runner: CommandRunner | None=None,
    timeout: int=DELEGATE_TIMEOUT_SECONDS, events_log: str | None=None,
) -> dict[str, Any]:
    """Validate and delegate one page action to its real owning entrypoint."""
    return _page_action_entry.execute_planning_page_action(_OWNER, root, request, command_runner=command_runner, timeout=timeout, events_log=events_log)
_run_delegate = _bind_child(_page_delegate_result._run_delegate, _OWNER)

def write_page_report(root: Path, report_rel: str, payload: dict[str, Any]) -> Path:
    """Optional CLI report strictly under non-reserved logs/**/*.json."""
    return _page_delegate_result.write_page_report(_OWNER, root, report_rel, payload)
