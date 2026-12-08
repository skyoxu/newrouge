"""Evaluate target-slice UI closure, evidence reuse, and governed handoff."""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import time
from typing import Any

import _b_route_chapter4_binding as ch4_binding
import _b_route_chapter5_readiness as ch5_b
import _b_route_chapter6_gate as ch6_gate
import _b_route_codec as codec
import _b_route_defect_routing as defect_routing
import _b_route_input_set as input_set
import _b_route_inventory as inventory
import _b_route_records as records
import _b_route_stage5_obligations as stage5_obls
import _b_route_task_resolver as task_resolver
import _chapter7_profile as ch7_profile
from functools import partial as _bind_child
import _b_route_chapter7_slice_common as _common
import _b_route_chapter7_slice_comments as _comments
import _b_route_chapter7_slice_reference as _reference
import _b_route_chapter7_slice_godot_type as _godot_type
import _b_route_chapter7_slice_scene_file as _scene_file
import _b_route_chapter7_slice_wiring as _wiring
import _b_route_chapter7_slice_evidence_read as _evidence_read
import _b_route_chapter7_slice_evidence_match as _evidence_match
import _b_route_chapter7_slice_scene_manual as _scene_manual
import _b_route_chapter7_slice_committed as _committed
import _b_route_chapter7_slice_report as _report
import _b_route_chapter7_slice_wiring_adapters as _wiring_adapters
import _b_route_chapter7_slice_evaluate_entry as _slice_entry
import _b_route_chapter7_slice_evaluate_inputs as _slice_inputs
import _b_route_chapter7_slice_evaluate_routes as _slice_routes
import _b_route_chapter7_slice_evaluate_scope as _slice_scope
import _b_route_chapter7_slice_evaluate_obligations as _slice_obligations
import _b_route_chapter7_slice_evaluate_evidence as _slice_evidence
import _b_route_chapter7_slice_evaluate_summary as _slice_summary
import _b_route_chapter7_slice_evaluate_gaps as _slice_gaps
from _plan_mvg_runtime import _LiveModuleProxy

_M = _LiveModuleProxy()
_M.bind(globals())


SCHEMA = "newrouge.b-route-chapter7-slice.v1"
HANDOFF_SCHEMA = "newrouge.b-route-chapter7-handoff.v1"
DELTA_CANDIDATE_SCHEMA = "newrouge.b-route-task-change-intents.v1"

INVARIANT_FLAGS = {
    "runtime_verified": False,
    "default_b_enabled": False,
}

STAGE_RANK = input_set.STAGE_RANK

from _b_route_chapter7_slice_constants import (
    PUBLIC_DOCUMENTATION,
    _STATIC_EVIDENCE_KINDS,
    _METHOD_CALL_EVIDENCE_KINDS,
    _REAL_ENGINE_EVIDENCE_KINDS,
    _UI_KEYWORD_RE,
    _GODOT_TYPE_PARENT,
    _GODOT_BUILTIN_NODE_METHODS,
    _EXT_RES_RE,
    _EXT_RES_ALT_RE,
    _NODE_HEADER_RE,
    _CONN_HEADER_RE,
    _SUB_RES_HEADER_RE,
    _ATTR_RE,
    _SCRIPT_EXT_RE,
    _INSTANCE_EXT_RE,
    _CS_GETNODE_RE,
    _CS_GETNODE_UNTYPED_RE,
    _CS_CLASS_RE,
    _GD_NODE_REF_RE,
    _GD_PREV_IDENT_DOT_RE,
    _GD_NULL_FALLBACK_IF_RE,
    _GD_ASSIGN_LHS_RE,
    _PROJECT_AUTOLOAD_ENTRY_RE,
    _GD_FUNC_RE,
    _CS_METHOD_RE,
    _CS_CONTROL_KEYWORDS,
    _MANUAL_PROP_PREFIXES,
    _MATURE_DONE_STATUSES,
    _DEFAULT_PROFILE_PLACEHOLDERS,
    _TEST_SKIP_PATTERNS,
    _CS_TEST_ATTR_RE,
    _GD_TEST_FUNC_RE,
    _STOPWORDS,
)

__doc__ = PUBLIC_DOCUMENTATION


_norm_rel = _bind_child(_common._norm_rel, _M)


def _diag(
    code: codec.ReasonCode,
    *,
    stage: codec.Stage = codec.Stage.BUNDLE,
    entity_id: str | None = None,
    expected: Any = None,
    actual: Any = None,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return _common._diag(
        _M, code, stage=stage, entity_id=entity_id, expected=expected, actual=actual, resume_ref=resume_ref,
    )


def _earliest_stage(stages: list[str | None], default: str | None = None) -> str | None:
    return _common._earliest_stage(_M, stages, default)


_tokens = _bind_child(_common._tokens, _M)


def _strict_nonneg_int(val: Any, *, default: int | None = None) -> int | None:
    return _common._strict_nonneg_int(_M, val, default=default)


def _strip_comments(text: str, *, is_cs: bool, mask_strings: bool = False) -> str:
    """Strip C# (//, /* */) or GDScript (#) comments, optionally masking string literal bodies."""
    return _comments._strip_comments(_M, text, is_cs=is_cs, mask_strings=mask_strings)


_check_ancestors_no_reparse = _bind_child(_reference._check_ancestors_no_reparse, _M)


_resolve_contained_path = _bind_child(_reference._resolve_contained_path, _M)


_safe_load_json_arg = _bind_child(_reference._safe_load_json_arg, _M)


_file_raw_digest = _bind_child(_reference._file_raw_digest, _M)


def _evidence_ref(root_path: Path, rel_path: str | None, *, fallback_digest: str | None = None) -> dict[str, Any] | None:
    return _reference._evidence_ref(_M, root_path, rel_path, fallback_digest=fallback_digest)


def _declaring_evidence_ref(
    root_path: Path,
    candidates: list[str | None],
    *,
    fallback_digest: str | None = None,
) -> dict[str, Any]:
    """Resolve a guaranteed non-null {path, raw_digest} pointing to the live declaring binding/manifest/plan."""
    return _reference._declaring_evidence_ref(_M, root_path, candidates, fallback_digest=fallback_digest)


def _make_item(
    *,
    item_id: str,
    category: str,
    status: str,
    binding_ref: str | None,
    task_id: int | None,
    flow_id: str | None,
    evidence_ref: dict[str, Any] | None,
    summary: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return _reference._make_item(
        _M, item_id=item_id, category=category, status=status, binding_ref=binding_ref, task_id=task_id, flow_id=flow_id, evidence_ref=evidence_ref, summary=summary, details=details,
    )


def _is_godot_type_compatible(
    actual_type: str,
    expected_type: str,
    *,
    node_script_class: tuple[str, str | None] | None = None,
    script_class_bases: dict[str, str] | None = None,
) -> bool:
    """Check whether actual_type (or attached C# script subclass) is compatible with expected_type in Godot."""
    return _godot_type._is_godot_type_compatible(
        _M, actual_type, expected_type, node_script_class=node_script_class, script_class_bases=script_class_bases,
    )


_res_to_repo_rel = _bind_child(_scene_file._res_to_repo_rel, _M)


_is_manual_sub_resource_type = _bind_child(_scene_file._is_manual_sub_resource_type, _M)


_parse_tscn = _bind_child(_scene_file._parse_tscn, _M)


def _parse_tscn_with_instances(
    root_path: Path,
    srel: str,
    *,
    depth: int = 0,
    visited: frozenset[str] = frozenset(),
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Parse a .tscn file and recursively resolve child scene instances via instance=ExtResource(...)."""
    return _scene_file._parse_tscn_with_instances(_M, root_path, srel, depth=depth, visited=visited)


_parse_project_autoloads = _bind_child(_scene_file._parse_project_autoloads, _M)


_is_declared_autoload_ref = _bind_child(_scene_file._is_declared_autoload_ref, _M)


def _resolve_scene_node(
    parsed_scene: dict[str, Any],
    raw_ref: str,
    *,
    owner_path: str = ".",
) -> dict[str, Any] | None:
    """Resolve a Godot node path relative to owner_path (supports '.', '..', '%UniqueName', and '/root/<RootName>/...')."""
    return _scene_file._resolve_scene_node(_M, parsed_scene, raw_ref, owner_path=owner_path)


_extract_cs_constructor_bodies = _bind_child(_wiring._extract_cs_constructor_bodies, _M)


_extract_cs_ready_bodies = _bind_child(_wiring._extract_cs_ready_bodies, _M)


def inspect_scene_and_adapter_wiring(
    root_path: Path,
    *,
    scene_paths: list[str],
    adapter_paths: list[str],
    binding_objects: list[dict[str, Any]],
) -> dict[str, Any]:
    """Deterministically inspect .tscn scenes (recursively) and C#/GD adapters for honest AC-3 checks."""
    return _wiring.inspect_scene_and_adapter_wiring(
        _M, root_path, scene_paths=scene_paths, adapter_paths=adapter_paths, binding_objects=binding_objects,
    )


_inspect_test_file_integrity = _bind_child(_evidence_read._inspect_test_file_integrity, _M)


_collect_ui_evidence_records = _bind_child(_evidence_read._collect_ui_evidence_records, _M)


def _evaluate_evidence_reuse(
    root_path: Path,
    *,
    raw_records: list[dict[str, Any]],
    task_contexts: dict[int, dict[str, Any]],
    target_flow_ids: set[str],
    target_slice: str | None = None,
    expected_profile: str | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """AC-2: Match Chapter 6 UI evidence to current InputSet & test identity; separate failed runtime blockers."""
    return _evidence_match._evaluate_evidence_reuse(
        _M, root_path, raw_records=raw_records, task_contexts=task_contexts, target_flow_ids=target_flow_ids, target_slice=target_slice, expected_profile=expected_profile,
    )


_check_manual_region_preservation = _bind_child(_scene_manual._check_manual_region_preservation, _M)


_load_existing_tasks = _bind_child(_committed._load_existing_tasks, _M)


_is_synonymous_with_existing = _bind_child(_committed._is_synonymous_with_existing, _M)


_load_committed_b_context = _bind_child(_committed._load_committed_b_context, _M)


_verify_owned_ref_files = _bind_child(_committed._verify_owned_ref_files, _M)


def _plan_non_ui_proof_valid(
    root_path: Path,
    *,
    plan_doc: dict[str, Any],
    binding_doc: dict[str, Any],
    flow_doc: dict[str, Any] | None,
    bucket_cfg: dict[str, Any],
    impl_objects: list[dict[str, Any]],
    target_tids: set[int] | None = None,
) -> tuple[bool, dict[str, Any]]:
    """Determine whether a target slice has legal committed non-UI proof (never auto-skip on missing fields)."""
    return _committed._plan_non_ui_proof_valid(
        _M, root_path, plan_doc=plan_doc, binding_doc=binding_doc, flow_doc=flow_doc, bucket_cfg=bucket_cfg, impl_objects=impl_objects, target_tids=target_tids,
    )


def _eval_single_task_gate_worker(
    args: tuple[str, int, str | None],
) -> tuple[int, dict[str, Any], dict[str, Any]]:
    """Top-level worker for parallel live Story 3.8 gate evaluation across CPU cores."""
    sys.dont_write_bytecode = True
    root_str, tid_arg, op_arg = args
    rpath = Path(root_str)
    g_res = ch6_gate.evaluate_chapter6_gate(
        rpath,
        tid_arg,
        operation=op_arg,
        consumer="b_route_chapter7_slice",
        lock_mode="none",
    )
    i_res: dict[str, Any] = {}
    reason_s = str(g_res.get("reason") or "")
    if not g_res.get("input_set_digest") and not reason_s.startswith(
        ("origin_blocked:", "input_set_blocked:", "frozen_a_input_set_blocked:")
    ):
        i_res = input_set.resolve_input_set(
            rpath,
            tid_arg,
            operation=op_arg,
        )
    return tid_arg, g_res, i_res


def evaluate_chapter7_slice(
    root: Path | str,
    *,
    flow_id: str | None = None,
    slice_name: str | None = None,
    task_ids: list[int | str] | None = None,
    profile_path: Path | str | None = None,
    evidence_dir: Path | str | None = None,
    ui_evidence: dict[str, Any] | list[Any] | str | Path | None = None,
    gap_input: dict[str, Any] | str | Path | None = None,
    operation: str | None = None,
    delivery_profile: str | None = None,
) -> dict[str, Any]:
    """Evaluate target-slice Chapter 7 UI closure in strict zero-write read-only mode."""
    started = time.monotonic()
    root_path = task_resolver._validate_root(Path(root))

    norm_flow_id = str(flow_id or "").strip() or None
    norm_slice = str(slice_name or "").strip() or None
    parsed_tids: list[int] = []
    for raw_tid in list(task_ids or []):
        parsed_tids.append(ch6_gate.parse_strict_task_id(raw_tid))
    parsed_tids = sorted(set(parsed_tids))

    result = _slice_entry._evaluate_selected_slice(
        _M, root_path, (norm_flow_id, norm_slice, parsed_tids), profile_path, evidence_dir, ui_evidence,
        gap_input, operation, delivery_profile,
    )
    return _slice_inputs._finish_slice_payload(_M, started, result)


def validate_report_path(root: Path | str, report_rel: str) -> tuple[Path, str]:
    """Validate that a report target is a new non-reparse logs/ci/.../*.json path without writing."""
    return _report.validate_report_path(_M, root, report_rel)


def write_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> str:
    """Exclusively create a report at a new non-reparse logs/ci/.../*.json path with report_path set before write."""
    return _report.write_report(_M, root, report_rel, payload)
