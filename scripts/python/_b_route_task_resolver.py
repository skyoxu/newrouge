"""Pure read-only zero-write unified Task origin and applicable plan-set resolver.

Classifies a single master Task ID into one of:
- "B": governed B-route ownership proven across committed policy/catalog/origins
  and active bindings, with complete applicable plan set and applicable_set_digest.
- "A": zero B obligations, zero residual B references/labels, and verified live
  against policy.frozen_a_refs (Story 1.5 protection archive / chapter3-task-scope)
  and policy.switch_boundary.allowed_a_operations.
- "explicit_not_enabled_a": zero B traces anywhere and valid Accepted ADR-0040
  proving explicit non-activation.
- "blocked": fail-closed on any pending/in-flight conflict, missing/damaged
  governance, reverse-index mismatch, frozen-A drift/missing archive, missing
  non-Flow definition, or mid-read drift.

Without an explicit --report path, this module creates zero directories, files,
or locks (never calls initialize_lock_namespace or write leases). It never
grants execution_authorized, readiness, runtime_verified, or default_b_enabled.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from copy import deepcopy
import json
import os
from pathlib import Path
import re
import threading
from typing import Any, Callable
import uuid

import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_inventory as inventory
import _b_route_operation_scope as op_scope
import _b_route_preflight as preflight
import _b_route_protection as protection
import _b_route_records as records
import _planning_apply_journal as journal
import chapter3_task_scope
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_task_resolver_frozen_json_parse as _frozen_json_parse
import _b_route_task_resolver_diagnostics as _diagnostics
import _b_route_task_resolver_task_trace_scan as _task_trace_scan
import _b_route_task_resolver_explicit_authority as _explicit_authority
import _b_route_task_resolver_pending_admission as _pending_admission
import _b_route_task_resolver_formal_reference_reads as _formal_reference_reads
import _b_route_task_resolver_applicable_entry as _applicable_entry
import _b_route_task_resolver_frozen_a_snapshot_read as _frozen_a_snapshot_read
import _b_route_task_resolver_frozen_a_entry as _frozen_a_entry
import _b_route_task_resolver_task_origin_entry as _task_origin_entry
import _b_route_task_resolver_task_origin_report as _task_origin_report

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())


def _install_inventory_pass_memo() -> None:
    if getattr(inventory, "_safe_input_memo_installed", False):
        return
    orig_safe_input = inventory.safe_input

    def fast_safe_input(root: Path, value: str, *, allow_logs: bool = False) -> Path:
        pc = commit._PASS_CACHE.get()
        if pc is None:
            return orig_safe_input(root, value, allow_logs=allow_logs)
        inventory.canonical_path(value, allow_logs=allow_logs)
        si_cache = pc.setdefault("safe_input_res", {})
        skey = (root, value, allow_logs)
        if skey in si_cache:
            return si_cache[skey]
        nr_cache = pc.setdefault("inv_no_reparse", set())

        def _nr(p: Path) -> None:
            if p not in nr_cache:
                inventory.no_reparse(p)
                nr_cache.add(p)

        root_anc = pc.setdefault("inv_root_anc", set())
        if root not in root_anc:
            for ancestor in reversed((root, *root.parents)):
                _nr(ancestor)
            root_anc.add(root)

        dir_cache = pc.setdefault("safe_dir", {})
        current = root
        parts = value.split("/")
        for part in parts:
            if current not in dir_cache:
                if current.is_dir():
                    by_cf: dict[str, list[str]] = {}
                    for p in current.iterdir():
                        by_cf.setdefault(p.name.casefold(), []).append(p.name)
                    dir_cache[current] = by_cf
                else:
                    dir_cache[current] = None
            by_cf_cached = dir_cache[current]
            if by_cf_cached is not None:
                aliases = by_cf_cached.get(part.casefold())
                if aliases and (len(aliases) != 1 or aliases[0] != part):
                    raise ValueError(f"Case alias or collision: {value!r}")
            current = current / part
            _nr(current)

        parent_repo_cache = pc.setdefault("inv_parent_repo", {})
        if len(parts) > 1:
            parent_rel = "/".join(parts[:-1])
            pkey = (root, parent_rel)
            if pkey in parent_repo_cache:
                res_path = parent_repo_cache[pkey] / parts[-1]
            else:
                parent_rp = inventory.repo_path(root, parent_rel)
                parent_repo_cache[pkey] = parent_rp
                res_path = parent_rp / parts[-1]
        else:
            rkey = (root, "")
            if rkey not in parent_repo_cache:
                parent_repo_cache[rkey] = root.resolve()
            res_path = parent_repo_cache[rkey] / parts[0]
        si_cache[skey] = res_path
        return res_path

    inventory.safe_input = fast_safe_input
    inventory._safe_input_memo_installed = True


_install_inventory_pass_memo()


SCHEMA = "newrouge.b-route-task-origin-resolution.v1"
TRIPLET = {
    "master": ".taskmaster/tasks/tasks.json",
    "back": ".taskmaster/tasks/tasks_back.json",
    "gameplay": ".taskmaster/tasks/tasks_gameplay.json",
}
POLICY_PATH = records.BASE + "policy.v1.json"
CATALOG_PATH = records.CATALOG_PATH
ORIGINS_PATH = records.BASE + "task-origins.v1.json"
GOVERNANCE = (POLICY_PATH, CATALOG_PATH, ORIGINS_PATH)
ADR_0040 = preflight.ADR
CHAPTER3_TASK_SCOPE = "docs/workflows/chapter3-task-scope.json"
CAP_PENDING = op_scope.CAP_PENDING
OP_STORE = op_scope.STORE
BUSINESS_SCOPE_PREFIXES = ("task:", "plan:", "flow:", "requirement:", "command:", "state:")
A_READ_ONLY_OPERATIONS = frozenset({"inspect", "read", "resume", "resume-task", "route", "chapter6-route"})
A_OPERATION_ALIASES: dict[str, tuple[str, ...]] = {
    "resume": ("resume", "resume-task"), "resume-task": ("resume-task", "resume"),
    "route": ("route", "chapter6-route"), "chapter6-route": ("chapter6-route", "route"),
    "implement": ("implement", "run-single-task-chapter6"), "fork": ("fork", "run-single-task-chapter6"),
    "run-single-task-chapter6": ("run-single-task-chapter6", "implement"),
}

AUTHORIZATION_FLAGS = {
    "execution_authorized": False,
    "readiness": False,
    "runtime_verified": False,
    "default_b_enabled": False,
}

_B_LABEL_RE = re.compile(
    r"^(?:b[-_]route(?:[:/_-].*)?|route[:=]b|b[-_]plan[:=].+|b[-_]binding[:=].+)$",
    re.IGNORECASE,
)
_NA_LABEL_RE = re.compile(
    r"^(?:n/?a|(?:mvg|flow|b[-_]route)[:=_-]n/?a|non[-_]flow|no[-_]flow|skip[-_](?:mvg|flow)|exempt[-_](?:mvg|flow))$",
    re.IGNORECASE,
)
_B_TRACE_KEYS = frozenset({"plan_refs", "binding_refs", "origin_route", "b_route_origin"})

_FROZEN_CACHE_MAX = 16
_VERIFIED_SNAPSHOT_BY_DIGEST: dict[
    tuple[str, str, str, str | None, tuple[tuple[str, str], ...]],
    tuple[dict[str, Any], dict[str, Any]],
] = {}
# Guards _VERIFIED_SNAPSHOT_BY_DIGEST.
_FROZEN_CACHE_LOCK = threading.RLock()
_parse_frozen_json_cached = _bind_child(_frozen_json_parse._parse_frozen_json_cached, _OWNER)

def _diag(
    code: codec.ReasonCode, *, stage: codec.Stage=codec.Stage.BUNDLE, entity_id: str | None=None,
    expected: Any=None, actual: Any=None, resume_ref: str | None=None,
) -> dict[str, Any]:
    return _diagnostics._diag(_OWNER, code, stage=stage, entity_id=entity_id, expected=expected, actual=actual, resume_ref=resume_ref)


def _fail(
    code: codec.ReasonCode, *, stage: codec.Stage=codec.Stage.BUNDLE, entity_id: str | None=None,
    expected: Any=None, actual: Any=None, resume_ref: str | None=None,
) -> None:
    return _diagnostics._fail(_OWNER, code, stage=stage, entity_id=entity_id, expected=expected, actual=actual, resume_ref=resume_ref)
_base_result = _bind_child(_diagnostics._base_result, _OWNER)
_validate_root = _bind_child(_diagnostics._validate_root, _OWNER)
_validate_operation = _bind_child(_diagnostics._validate_operation, _OWNER)
_extract_labels = _bind_child(_task_trace_scan._extract_labels, _OWNER)
_iter_strings = _bind_child(_task_trace_scan._iter_strings, _OWNER)
_scan_row_traces = _bind_child(_task_trace_scan._scan_row_traces, _OWNER)
_scan_triplet_traces = _bind_child(_task_trace_scan._scan_triplet_traces, _OWNER)

def _check_adr_0040_not_enabled(observations: preflight.Observations, *, entity_id: str | None=None) -> tuple[bool, dict[str, Any] | None]:
    return _explicit_authority._check_adr_0040_not_enabled(_OWNER, observations, entity_id=entity_id)
_snapshot_legacy_journal_tree = _bind_child(_pending_admission._snapshot_legacy_journal_tree, _OWNER)
_inspect_pending = _bind_child(_pending_admission._inspect_pending, _OWNER)
_check_unapplied_overlap = _bind_child(_pending_admission._check_unapplied_overlap, _OWNER)
_plan_ref_sort_key = _bind_child(_formal_reference_reads._plan_ref_sort_key, _OWNER)
_owned_ref_sort_key = _bind_child(_formal_reference_reads._owned_ref_sort_key, _OWNER)
_def_owner_sort_key = _bind_child(_formal_reference_reads._def_owner_sort_key, _OWNER)
_disposition_sort_key = _bind_child(_formal_reference_reads._disposition_sort_key, _OWNER)
_load_formal_json = _bind_child(_formal_reference_reads._load_formal_json, _OWNER)
_observe_non_log_owned_ref = _bind_child(_formal_reference_reads._observe_non_log_owned_ref, _OWNER)
_resolve_b_applicable_set = _bind_child(_applicable_entry._resolve_b_applicable_set, _OWNER)
_load_frozen_a_snapshot = _bind_child(_frozen_a_snapshot_read._load_frozen_a_snapshot, _OWNER)
_parse_task_scope = _bind_child(_frozen_a_snapshot_read._parse_task_scope, _OWNER)


def _resolve_frozen_a_candidate(
    *,
    root: Path,
    observations: preflight.Observations,
    policy: dict[str, Any],
    origins: dict[str, Any],
    task_id: int,
    operation: str | None,
    live_task_def_digest: str,
    task_b_traces: list[str],
    task_na_labels: list[str],
    unapplied_ops: list[tuple[dict[str, Any], set[str], set[str]]],
) -> dict[str, Any]:
    return _frozen_a_entry._resolve_frozen_a_candidate(
        _OWNER, root=root, observations=observations, policy=policy, origins=origins,
        task_id=task_id, operation=operation, live_task_def_digest=live_task_def_digest,
        task_b_traces=task_b_traces, task_na_labels=task_na_labels, unapplied_ops=unapplied_ops,
    )


def resolve_task_origin(
    root: Path | str, task_id: Any, *, operation: str | None=None,
    before_reread: Callable[[], None] | None=None,
) -> dict[str, Any]:
    """Pure read-only zero-write Task origin and applicable plan-set resolver."""
    return _task_origin_entry.resolve_task_origin(_OWNER, root, task_id, operation=operation, before_reread=before_reread)


def write_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> str:
    """Explicit opt-in report writer under logs/ci/; never overwrites existing files."""
    return _task_origin_report.write_report(_OWNER, root, report_rel, payload)


def _publish_task_applicable_set_digest(result, resolved):
    result["applicable_set_digest"] = resolved["applicable_set_digest"]
