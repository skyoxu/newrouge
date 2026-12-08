"""Read-only B-route consumer alignment & pre-switch governance audit (Story 4.9).

Reconciles all ten consumer groups and every (path, symbol) entry from
``_b_route_inventory.GROUPS`` plus Epic 2-4 producers/consumers via real AST and file
verification (never text/summary claims), runs live five-state version contract and
anti-downgrade probes, validates AGENTS.md / entrypoint indexes / B-route owning docs /
governed Skills / ADR governance (including Proposed vs Accepted separation and dual
full-filename ADR-0038-*.md), verifies minimal versioned Git layout vs logs/** via
clean-clone simulation, checks Knowledge search exclusions via
``_knowledge_catalog_builder._excluded`` and zero duplicate codec/formal schema parsers,
and emits a reconstructable pre-switch coverage report.

Invariants:
- Strictly read-only (zero authority writes, zero workflow.md edits, zero implicit
  Knowledge refresh, zero second state machine).
- ``default_b_enabled`` is always ``False``; ``a_write_compatibility_retired`` is
  always ``False``; ``runtime_verified`` is always ``False``.
- ``--skip-live-probes`` fails closed (``ok=False``, ``epic4_alignment_ready=False``).
- Epic 5 pilot, Windows Godot dual-path Reward evidence, default-B switch, and A exit
  remain explicitly open in ``epic5_remaining_gates``.
"""
from __future__ import annotations

import ast
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any

import _b_route_chapter6_gate as ch6_gate
import _b_route_codec as codec
import _b_route_consumer_alignment_alignment_readers as _alignment_readers
import _b_route_consumer_alignment_claim_validation as _claim_validation
import _b_route_consumer_alignment_clean_clone_audit as _clean_clone_audit
import _b_route_consumer_alignment_clone_fixture as _clone_fixture
import _b_route_consumer_alignment_clone_fixture_primitives as _clone_fixture_primitives
import _b_route_consumer_alignment_consumer_matrix as _consumer_matrix
import _b_route_consumer_alignment_governance_audit as _governance_audit
import _b_route_consumer_alignment_governance_text_tools as _governance_text_tools
import _b_route_consumer_alignment_migration_audit as _migration_audit
import _b_route_consumer_alignment_public_alignment as _public_alignment
import _b_route_consumer_alignment_report_paths as _report_paths
import _b_route_consumer_alignment_report_write as _report_write
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _b_route_inventory as inventory
import _b_route_knowledge_projection as projection
import _b_route_observability as observability
import _b_route_records as records
import _b_route_schema_resources as schema_resources
import _b_route_task_resolver as task_resolver
import _b_route_verification_scope as verification_scope
import _knowledge_catalog_builder as knowledge_catalog_builder
import chapter3_task_scope


from _b_route_consumer_alignment_governance_constants import (
    SCHEMA_VERSION, EPIC5_REMAINING_GATES, INVARIANTS, BODY_PROPOSED_ADRS, PROPOSED_ADRS,
    DUAL_ADR_0038_FILES, GOVERNED_SKILLS, PER_SKILL_REQUIRED_TOKENS, REQUIRED_WORKFLOW_PROTECTIONS,
    MIGRATION_DOC_PATH, REQUIRED_WORKFLOW_DOCS, MIGRATION_REQUIRED_SECTIONS,
)

# Expanded producer/operational directories forbidden for --report output.
from _b_route_consumer_alignment_alignment_contract_constants import (
    ALIGNMENT_RESERVED_REPORT_PREFIXES, _ALIGNMENT_DATED_RESERVED_NAMES, _DATE_DIR_RE,
    LEGACY_JSON_LOADS_ALLOWLIST, PUBLIC_CONTRACT_MODULES,
)

# Narrowed to true multi-plan / shared-Task resolution & aggregation tokens only.
_SHARED_TASK_TOKENS: frozenset[str] = frozenset({
    "resolve_task_origin",
    "applicable_plans",
    "applicable_set_digest",
    "applicable_plan_ids",
    "resolve_input_set",
    "compute_input_set_digest",
    "guarded_input_set",
    "evaluate_chapter6_gate",
    "guarded_chapter6_execution",
    "enforce_internal_script_gate",
    "compute_impact_closure",
    "build_verification_scope",
    "validate_verification_scope",
    "run_scoped_mvg",
    "evaluate_test_evidence_reuse",
    "evaluate_completion_verdict",
    "build_b_route_knowledge_projection",
    "execute_planning_page_action",
    "build_b_route_observability_report",
    "handle_page_b_route_trigger",
    "task_mappings",
    "shared_task",
    "multi_plan",
})

# Concrete item-by-item consumer registry covering EVERY (path, symbol) entry across all
# 10 groups in _b_route_inventory.GROUPS plus all Epic 2-4 producers, direct scripts,
# query CLIs, HTTP/UI handlers, and governance docs (>= 60 concrete entries).
from _b_route_consumer_alignment_registry_part_1 import REGISTRY_PART_1
from _b_route_consumer_alignment_registry_part_2 import REGISTRY_PART_2
from _b_route_consumer_alignment_registry_part_3 import REGISTRY_PART_3
from _b_route_consumer_alignment_registry_part_4 import REGISTRY_PART_4
from _b_route_consumer_alignment_registry_part_5 import REGISTRY_PART_5
from _b_route_consumer_alignment_registry_part_6 import REGISTRY_PART_6

CONSUMER_REGISTRY: tuple[dict[str, Any], ...] = (
    *REGISTRY_PART_1,
    *REGISTRY_PART_2,
    *REGISTRY_PART_3,
    *REGISTRY_PART_4,
    *REGISTRY_PART_5,
    *REGISTRY_PART_6,
)


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage,
    entity_id: str | None,
    expected: Any,
    actual: Any,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return _alignment_readers._diag(_OWNER, code, stage, entity_id, expected, actual, resume_ref)
_sha256_bytes = _bind_child(_alignment_readers._sha256_bytes, _OWNER)


def _safe_read_bytes(root: Path, rel: str, *, allow_logs: bool = False) -> bytes:
    """Safely read a repository-relative file via safe_input + ancestor no_reparse + lexists."""
    return _alignment_readers._safe_read_bytes(_OWNER, root, rel, allow_logs=allow_logs)


def _safe_existing_file(root: Path, rel: str, *, allow_logs: bool = False) -> tuple[bool, codec.ReasonCode | None, str | None]:
    """Check whether rel is an existing non-reparse regular file under root."""
    return _alignment_readers._safe_existing_file(_OWNER, root, rel, allow_logs=allow_logs)
_classify_read_exc = _bind_child(_alignment_readers._classify_read_exc, _OWNER)
_safe_dir_ready = _bind_child(_alignment_readers._safe_dir_ready, _OWNER)


_PY_AST_INFO_CACHE: dict[str, tuple[frozenset[str], frozenset[str], frozenset[str], frozenset[str], int]] = {}
_PY_TEST_FNS_CACHE: dict[str, frozenset[str]] = {}
_PY_CODEC_AUDIT_CACHE: dict[tuple[str, str], tuple[list[dict[str, Any]], list[dict[str, Any]]]] = {}
# Guards every module-level cache in this module (thread-safe under executors).
_ALIGN_CACHE_LOCK = threading.RLock()
_extract_python_ast_info = _bind_child(_alignment_readers._extract_python_ast_info, _OWNER)
_verify_test_evidence_ref = _bind_child(_claim_validation._verify_test_evidence_ref, _OWNER)


def validate_consumer_claim(claim: dict[str, Any]) -> tuple[bool, list[dict[str, Any]]]:
    """Explicitly reject summary-only, workflow.md-only, or dispatcher-only coverage claims."""
    return _claim_validation.validate_consumer_claim(_OWNER, claim)
_audit_consumer_matrix = _bind_child(_consumer_matrix._audit_consumer_matrix, _OWNER)
_encoded_json = _bind_child(_clone_fixture_primitives._encoded_json, _OWNER)
_put_file = _bind_child(_clone_fixture_primitives._put_file, _OWNER)
_typed_ref = _bind_child(_clone_fixture_primitives._typed_ref, _OWNER)
_owned_ref = _bind_child(_clone_fixture_primitives._owned_ref, _OWNER)
_probe_four_parts = _bind_child(_clone_fixture_primitives._probe_four_parts, _OWNER)
_probe_flow = _bind_child(_clone_fixture_primitives._probe_flow, _OWNER)


def _build_minimal_committed_b_repo(
    tmp_root: Path,
    source_root: Path,
    *,
    include_task_bindings: bool = True,
    multi_plan_shared_task: bool = True,
    include_non_flow_req: bool = True,
    frozen_a_scope_ids: list[int] | None = None,
) -> dict[str, Any]:
    """Materialize a minimal schema-valid committed B-route repo (zero logs/** needed)."""
    return _clone_fixture._build_minimal_committed_b_repo(
        _OWNER, tmp_root, source_root, include_task_bindings=include_task_bindings,
        multi_plan_shared_task=multi_plan_shared_task, include_non_flow_req=include_non_flow_req,
        frozen_a_scope_ids=frozen_a_scope_ids,
    )
_validate_probe_bundle = _bind_child(_clone_fixture._validate_probe_bundle, _OWNER)


_FIVE_STATE_PROBE_CACHE: dict[str, tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]] = {}
_five_state_probe_cache_key = _bind_child(_migration_audit._five_state_probe_cache_key, _OWNER)
_audit_five_state_and_migration = _bind_child(_migration_audit._audit_five_state_and_migration, _OWNER)
_collect_dev_cli_subparsers = _bind_child(_governance_text_tools._collect_dev_cli_subparsers, _OWNER)


# CJK-safe ASCII lookaround for bare ADR-0038 without full filename suffix.
_BARE_ADR_0038_RE = re.compile(
    r"(?<![A-Za-z0-9_-])ADR-0038(?!-(?:mvg-candidate-admission|semantic-delivery-topology)\.md)"
)
_MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)#\s]+)(?:#[^)]*)?\)")
# Match ALL dev_cli.py <subcommand> invocations across docs and Skills.
_DEV_CLI_CMD_RE = re.compile(r"dev_cli\.py\s+([a-z][a-z0-9-]*)([^\n`\"']*)")
_FLAG_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_-])(--[a-z][a-z0-9-]*)")
_FORBIDDEN_FLAG_LINE_RE = re.compile(
    r"(?:禁止标志|拒绝|forbid|forbidden|must reject|never accept|rejects?\s+`?--)",
    re.IGNORECASE,
)
_FENCE_LINE_RE = re.compile(r"^\s*```")
_LITERAL_ESCAPED_NEWLINE_RE = re.compile(r"(?:```\\n|\\n\s*$)")
_extract_adr_body_status = _bind_child(_governance_text_tools._extract_adr_body_status, _OWNER)
_check_workflow_md_immutability = _bind_child(_governance_text_tools._check_workflow_md_immutability, _OWNER)
_parse_adr_index_sections = _bind_child(_governance_text_tools._parse_adr_index_sections, _OWNER)
_audit_docs_skills_and_adrs = _bind_child(_governance_audit._audit_docs_skills_and_adrs, _OWNER)
_iter_assignment_targets = _bind_child(_clean_clone_audit._iter_assignment_targets, _OWNER)
_is_functional_enum_call = _bind_child(_clean_clone_audit._is_functional_enum_call, _OWNER)
_audit_git_layout_clean_clone_and_codec = _bind_child(_clean_clone_audit._audit_git_layout_clean_clone_and_codec, _OWNER)
_is_alignment_reserved_report_path = _bind_child(_report_paths._is_alignment_reserved_report_path, _OWNER)


def validate_alignment_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Pre-validate --report path: non-reserved logs/**/*.json, no reparse, and no overwrite."""
    return _report_paths.validate_alignment_report_path(_OWNER, root, report_rel)


def audit_b_route_consumer_alignment(
    root: Path | str,
    *,
    probe_temp_contracts: bool = True,
) -> dict[str, Any]:
    """Run the full Story 4.9 read-only consumer alignment and pre-switch audit."""
    return _public_alignment.audit_b_route_consumer_alignment(
        _OWNER, root, probe_temp_contracts=probe_temp_contracts,
    )


def _audit_b_route_consumer_alignment_inner(
    root: Path | str,
    *,
    probe_temp_contracts: bool = True,
) -> dict[str, Any]:
    return _public_alignment._audit_b_route_consumer_alignment_inner(
        _OWNER, root, probe_temp_contracts=probe_temp_contracts,
    )


def write_alignment_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Write an optional alignment audit report strictly under non-reserved logs/**/*.json without overwrite."""
    return _report_write.write_alignment_report(_OWNER, root, report_rel, payload)
