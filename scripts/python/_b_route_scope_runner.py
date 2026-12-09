"""Story 4.3 real runner VerificationScope consumer and coverage receipt builder.

Consumes a sealed Story 4.2 VerificationScope (`newrouge.b-route-verification-scope.v1`),
validates live freshness and formal manifest binding against an isolated integration
snapshot, holds scoped Windows msvcrt business leases (short metadata lock only, never
the global writer lock), executes either the declared scoped test set or an explicit
conservative superset, checks six evidence tiers (including static .tscn/adapter wiring
and real engine-input vs fixture/backdoor authenticity), respects durable and intra-run
stop-loss signals, checks mid-run drift, and emits a sealed execution coverage receipt
(`newrouge.b-route-execution-receipt.v1`).
"""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

import _b_route_chapter6_recovery as ch6_recovery
import _b_route_chapter7_slice as ch7_slice
import _b_route_codec as codec
import _b_route_evidence_reuse as evidence_reuse
import _b_route_inventory as inventory
import _b_route_operation_scope as op_scope
import _b_route_verification_scope as verification_scope
from _mvg_execution import execute_test, run_child
from _mvg_manifest import manifest_sha256, read_manifest, recommend, safe_path, validate_manifest
from _project_health_runtime_snapshot import prepare_snapshot
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_scope_runner_path_checks as _path_checks
import _b_route_scope_runner_comment_lexing as _comment_lexing
import _b_route_scope_runner_environment_probe as _environment_probe
import _b_route_scope_runner_authenticity_checks as _authenticity_checks
import _b_route_scope_runner_wiring_targets as _wiring_targets
import _b_route_scope_runner_scene_script_primitives as _scene_script_primitives
import _b_route_scope_runner_scene_adapter_filter as _scene_adapter_filter
import _b_route_scope_runner_static_wiring as _static_wiring
import _b_route_scope_runner_manifest_applicability as _manifest_applicability
import _b_route_scope_runner_lease_scope_keys as _lease_scope_keys
import _b_route_scope_runner_stop_loss as _stop_loss
import _b_route_scope_runner_receipt_seal as _receipt_seal
import _b_route_scope_runner_stage_sealed_snapshots as _stage_sealed_snapshots
import _b_route_scope_runner_other_verification as _other_verification
import _b_route_scope_runner_runner_git as _runner_git
import _b_route_scope_runner_run_entry as _run_entry

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())

from _b_route_scope_runner_execution_constants import (
    RECEIPT_SCHEMA, INVARIANT_FLAGS, SIX_EVIDENCE_TIERS, _VOLATILE_RECEIPT_FIELDS,
    _PROTOCOL_FIXTURE_EXTS, _PROTOCOL_FIXTURE_MARKERS, _ENGINE_INPUT_CONSTRUCT_PATTERNS,
    _ENGINE_INPUT_DISPATCH_PATTERNS, _FIXTURE_SETUP_PATTERNS, _FORBIDDEN_BACKDOOR_MASKED_PATTERNS,
    _FORBIDDEN_BACKDOOR_RAW_PATTERNS, _READONLY_FOR_TEST_PREFIX_RE, _GD_TOP_FUNC_RE,
    _GD_FIXTURE_LIFECYCLE_FUNCS, _GD_PRELOAD_RE, _GD_EXTENDS_RE, _SCRIPT_PRELOAD_RE,
    _CS_GETNODE_ASSIGN_RE, _CS_BUTTON_HELPER_DECL_RE, _CS_VAR_PRESSED_ADD_RE,
    _CS_VAR_PRESSED_LAMBDA_RE, _CS_VAR_CONNECT_PRESSED_RE, _CS_INLINE_PRESSED_ADD_RE,
    _CS_SELF_PRESSED_ADD_RE, _GD_GETNODE_ASSIGN_RE, _GD_VAR_PRESSED_CONNECT_RE,
    _GD_VAR_CONNECT_STR_RE, _GD_INLINE_PRESSED_CONNECT_RE, _GD_SELF_PRESSED_CONNECT_RE,
    _CS_METHOD_DECL_RE, _GD_FUNC_DECL_RE, _CS_HANDLER_PRESSED_RE, _GD_HANDLER_PRESSED_RE,
    _BUTTON_NODE_TYPES, _EXT_RES_PATH_RE, _ID_RE, _DOTNET_VERSION_RE, _GODOT_VERSION_RE,
)


_now = _bind_child(_path_checks._now, _OWNER)
_write_json = _bind_child(_path_checks._write_json, _OWNER)
_check_ancestors_no_reparse = _bind_child(_path_checks._check_ancestors_no_reparse, _OWNER)
_check_no_reparse_chain = _bind_child(_path_checks._check_no_reparse_chain, _OWNER)

def _normalize_repo_rel(root: Path, raw: str, *, allow_logs: bool=False) -> tuple[Path, str]:
    """Validate repo-relative POSIX path via .absolute() + no_reparse + inventory.safe_input BEFORE resolve()."""
    return _path_checks._normalize_repo_rel(_OWNER, root, raw, allow_logs=allow_logs)


def _strip_comments(text: str, *, is_cs: bool, mask_strings: bool=False) -> str:
    """Strip C# (//, /* */) or GDScript (#) comments while respecting/optionally masking string literals."""
    return _comment_lexing._strip_comments(_OWNER, text, is_cs=is_cs, mask_strings=mask_strings)


def normalize_evidence_tier(kind: str, manifest_evidence_level: str | None) -> str:
    """Map runner kind and manifest evidence_level onto the canonical six evidence tiers."""
    return _environment_probe.normalize_evidence_tier(_OWNER, kind, manifest_evidence_level)
_is_protocol_fixture_bin = _bind_child(_environment_probe._is_protocol_fixture_bin, _OWNER)
_resolve_executable = _bind_child(_environment_probe._resolve_executable, _OWNER)
_is_temp_or_fixture_path = _bind_child(_environment_probe._is_temp_or_fixture_path, _OWNER)
_probe_binary_version = _bind_child(_environment_probe._probe_binary_version, _OWNER)

def probe_environment(
    *, dotnet_bin: str, godot_bin: str, explicit_protocol_fixture: bool, needs_dotnet: bool=True,
    needs_godot: bool=True,
) -> dict[str, Any]:
    """Collect honest Windows, Python, dotnet, and Godot version & fixture authenticity metadata."""
    return _environment_probe.probe_environment(_OWNER, dotnet_bin=dotnet_bin, godot_bin=godot_bin, explicit_protocol_fixture=explicit_protocol_fixture, needs_dotnet=needs_dotnet, needs_godot=needs_godot)


def inspect_gdunit_input_authenticity(snapshot_root: Path, test_path: str, evidence_level: str) -> dict[str, Any]:
    """Inspect a GdUnit4 .gd test (and preloaded helpers) for real engine input vs fixture/backdoor."""
    return _authenticity_checks.inspect_gdunit_input_authenticity(_OWNER, snapshot_root, test_path, evidence_level)


def _collect_scoped_wiring_targets(
    snapshot_root: Path, scope_doc: dict[str, Any], manifest_doc: dict[str, Any],
    selected_flow_ids: set[str], *, is_superset: bool=False,
) -> tuple[list[str], list[str], list[dict[str, Any]]]:
    """Collect .tscn scenes, .cs/.gd adapters, and Stage-4 binding objects strictly in scope."""
    return _wiring_targets._collect_scoped_wiring_targets(_OWNER, snapshot_root, scope_doc, manifest_doc, selected_flow_ids, is_superset=is_superset)
_resolve_button_target = _bind_child(_scene_script_primitives._resolve_button_target, _OWNER)
_extract_brace_block = _bind_child(_scene_script_primitives._extract_brace_block, _OWNER)
_find_cs_pressed_helper_methods = _bind_child(_scene_script_primitives._find_cs_pressed_helper_methods, _OWNER)
_collect_preloaded_scripts = _bind_child(_scene_script_primitives._collect_preloaded_scripts, _OWNER)
_filter_adapters_for_scenes = _bind_child(_scene_adapter_filter._filter_adapters_for_scenes, _OWNER)

def inspect_scoped_static_wiring(
    snapshot_root: Path, *, scene_paths: list[str], adapter_paths: list[str],
    binding_objects: list[dict[str, Any]],
) -> dict[str, Any]:
    """Run static .tscn/adapter/signal/node/type wiring inspection in the isolated snapshot."""
    return _static_wiring.inspect_scoped_static_wiring(_OWNER, snapshot_root, scene_paths=scene_paths, adapter_paths=adapter_paths, binding_objects=binding_objects)


def _validate_manifest_for_scope(
    snapshot_root: Path, manifest_doc: dict[str, Any], scope_doc: dict[str, Any],
    manifest_rel: str, *, is_superset: bool=False,
) -> tuple[list[str], str]:
    """Validate target manifest via full _mvg_manifest.validate_manifest + verify scheduled tests exist."""
    return _manifest_applicability._validate_manifest_for_scope(_OWNER, snapshot_root, manifest_doc, scope_doc, manifest_rel, is_superset=is_superset)
_scope_manifest_map = _bind_child(_manifest_applicability._scope_manifest_map, _OWNER)

def _compute_business_scope_keys(
    scope_doc: dict[str, Any], manifest_rel: str, *, manifest_doc: dict[str, Any] | None=None,
    is_superset: bool=False,
) -> tuple[str, ...]:
    """Compute exact business scope lease keys (including obligation tasks & superset resources) without WRITER_SCOPE."""
    return _lease_scope_keys._compute_business_scope_keys(_OWNER, scope_doc, manifest_rel, manifest_doc=manifest_doc, is_superset=is_superset)
_check_durable_stop_loss = _bind_child(_stop_loss._check_durable_stop_loss, _OWNER)
_seal_receipt = _bind_child(_receipt_seal._seal_receipt, _OWNER)
_build_evidence_tiers_summary = _bind_child(_receipt_seal._build_evidence_tiers_summary, _OWNER)
_stage_sealed_b_route_log_refs = _bind_child(_stage_sealed_snapshots._stage_sealed_b_route_log_refs, _OWNER)
_run_other_verification_script = _bind_child(_other_verification._run_other_verification_script, _OWNER)
_git_output = _bind_child(_runner_git._git_output, _OWNER)

def _changed_paths_for_recommendation(root: Path, base: str, revision: str='HEAD', *, workspace: bool=True) -> tuple[list[str], str]:
    return _runner_git._changed_paths_for_recommendation(_OWNER, root, base, revision, workspace=workspace)


def run_scoped_mvg(
    *, root: Path, out: Path, run_id: str, verification_scope_arg: str, manifest_arg: str,
    mode: str, snapshot_mode: str, revision_arg: str, base_arg: str, godot_bin: str,
    dotnet_bin: str, timeout_sec: int, challenge_input: bool, execution_strategy: str='scoped',
    protocol_fixture: bool=False, stop_on_deterministic_failure: bool=True,
    reuse_evidence_from: list[str] | None=None, reuse_build_from: str | None=None,
    events_log: str | None=None,
) -> tuple[int, dict[str, Any], dict[str, Any]]:
    """Consume a VerificationScope, execute tests under business lease & snapshot, emit coverage receipt."""
    return _run_entry.run_scoped_mvg(_OWNER, root=root, out=out, run_id=run_id, verification_scope_arg=verification_scope_arg, manifest_arg=manifest_arg, mode=mode, snapshot_mode=snapshot_mode, revision_arg=revision_arg, base_arg=base_arg, godot_bin=godot_bin, dotnet_bin=dotnet_bin, timeout_sec=timeout_sec, challenge_input=challenge_input, execution_strategy=execution_strategy, protocol_fixture=protocol_fixture, stop_on_deterministic_failure=stop_on_deterministic_failure, reuse_evidence_from=reuse_evidence_from, reuse_build_from=reuse_build_from, events_log=events_log)


def _validate_runner_scope_contract(root: Path, scope_rel: str) -> dict[str, Any]:
    return verification_scope.validate_verification_scope(root, scope_rel)
