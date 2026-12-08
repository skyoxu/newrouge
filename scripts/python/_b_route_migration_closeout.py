"""Read-only Story 5.11 compensation counterexamples, selective invalidation, and honest migration closeout service.

Exercises governed compensation counterexamples in isolated temporary workspaces without
ever mutating live repository authority files, Taskmaster triplets, policy/catalog/origins,
or Knowledge publish pointers:
- AC-1: Policy-switch rollback (`default_route: "B"` -> `"A"`) and plan/binding compensation
  preserve legitimate post-edits, live Task status advances, operation history, and B-origin
  identities; strictly reject stale historical `before` overwrites and prevent downgrading
  bound B tasks back to legacy A (blocking when B governance is insufficient).
- AC-2: Compensation enforces identical journal/receipt/catalog/authority guards as forward
  commits: identical replay is `noop=True`; lock contention (`msvcrt`), mid-commit
  interruption, corrupt receipt/operation bytes, or same `operation_id` with different
  content halt fail-closed while retaining 100% of prior audit logs, candidate budgets,
  epochs, and reopen counters.
- AC-3: Binding/plan compensation triggers selective contract-scoped invalidation on
  Task InputSet, Chapter 5 readiness, Flow/milestone VerificationScope & CompletionVerdict,
  and Knowledge/Planning-page projections while preserving unaffected valid Flows/evidence
  on the same snapshot and rejecting cross-snapshot splicing or single-Flow full-MVG claims.
- AC-4 & AC-5: Honest live migration closeout across Stories 4.9, 4.10, and 5.1-5.10,
  generating deterministic `docs/planning/b-route/migration-closeout.v1.json` while keeping
  `story_5_10_status="blocked"`, `a_write_revoked=False`, `legacy_write_code_cleaned=False`,
  `reward_flow_completed=False`, `cumulative_full_mvg_completed=False`, and
  `epic_5_overall_completed=False` (`epic_5_sprint_status_required="in-progress"`).
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from copy import deepcopy
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from typing import Any
from unittest.mock import patch

import _b_route_a_exit_gate as a_exit_gate
import _b_route_a_revocation as a_revocation
import _b_route_adoption as adoption
import _b_route_adoption_projection as adoption_projection
import _b_route_adoption_review as adoption_review
import _b_route_chapter4_binding as ch4_binding
import _b_route_chapter5_readiness as ch5_readiness
import _b_route_chapter6_gate as ch6_gate
import _b_route_chapter6_recovery as ch6_recovery
import _b_route_codec as codec
import _b_route_migration_closeout_binding_compensation as _binding_compensation
import _b_route_migration_closeout_clean_clone_compaction as _clean_clone_compaction
import _b_route_migration_closeout_clean_clone_links as _clean_clone_links
import _b_route_migration_closeout_closeout_isolated_workspace as _closeout_isolated_workspace
import _b_route_migration_closeout_closeout_live_state as _closeout_live_state
import _b_route_migration_closeout_closeout_reconciliation as _closeout_reconciliation
import _b_route_migration_closeout_closeout_status_inputs as _closeout_status_inputs
import _b_route_migration_closeout_closeout_summary_construction as _closeout_summary_construction
import _b_route_migration_closeout_closeout_summary_publication as _closeout_summary_publication
import _b_route_migration_closeout_closeout_verification as _closeout_verification
import _b_route_migration_closeout_compensation_faults as _compensation_faults
import _b_route_migration_closeout_compensation_fixture_paths as _compensation_fixture_paths
import _b_route_migration_closeout_compensation_native_probe as _compensation_native_probe
import _b_route_migration_closeout_compensation_native_replay as _compensation_native_replay
import _b_route_migration_closeout_compensation_preservation as _compensation_preservation
import _b_route_migration_closeout_diagnostic_and_path_readers as _diagnostic_and_path_readers
import _b_route_migration_closeout_native_review_fixture as _native_review_fixture
import _b_route_migration_closeout_prior_compensation_evidence as _prior_compensation_evidence
import _b_route_migration_closeout_report_validation_and_write as _report_validation_and_write
import _b_route_migration_closeout_scope_invalidation as _scope_invalidation
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _b_route_commit as commit
import _b_route_commit_projection as projection
import _b_route_compensation as compensation
import _b_route_completion_verdict as completion_verdict
import _b_route_consumer_alignment as alignment
import _b_route_default_switch as default_switch
import _b_route_e2e_fault_matrix as e2e_matrix
import _b_route_input_set as input_set
import _b_route_inventory as inventory
import _b_route_knowledge_projection as knowledge_projection
import _b_route_observability as observability
import _b_route_operation_scope as op_scope
import _b_route_planning_page as planning_page
import _b_route_records as records
import _b_route_reward_dual_path_evidence as dual_path
import _b_route_stage5_obligations as s5_obligations
import _b_route_task_resolver as task_resolver
import _b_route_verification_scope as verification_scope
import _codex_app_server as codex_transport
import _planning_apply_journal as journal


SCHEMA_VERSION = "newrouge.b-route-migration-closeout.v1"
SUMMARY_SCHEMA_VERSION = "newrouge.b-route-migration-closeout-summary.v1"
STORY_KEY = "5-11-以补偿回退反例收口迁移与完成声明"
STORY_5_10_KEY = "5-10-在条件成熟后实际撤权并清理a写入兼容"

CLOSEOUT_SUMMARY_PATH = "docs/planning/b-route/migration-closeout.v1.json"
DEFAULT_CLOSEOUT_REPORT_PATH = "logs/ci/2026-12-01/story-5-11/migration-closeout-report.json"
OWNING_DOC_PATH = "docs/workflows/b-route-migration-closeout.md"

POLICY_PATH = default_switch.POLICY_PATH
ORIGINS_PATH = default_switch.ORIGINS_PATH
CATALOG_PATH = default_switch.CATALOG_PATH
SWITCH_RECORD_PATH = default_switch.SWITCH_RECORD_PATH
SWITCH_COMMIT_PATH = default_switch.SWITCH_COMMIT_PATH
REWARD_EVIDENCE_PATH = dual_path.EXPECTED_EVIDENCE_PATH
REWARD_BASELINE_PATH = "docs/planning/b-route/reward-scope-baseline.v1.json"
ADR_0040_PATH = a_exit_gate.ADR_0040_PATH
SPRINT_STATUS_PATH = a_revocation.SPRINT_STATUS_PATH
SNAPSHOT_REL = "logs/ci/2026-11-26/b-route-protection/reward-52-prot/snapshot.json"
PLAN_1_REL = f"docs/planning/b-route/plans/{dual_path.DEFAULT_PLAN_ID}/1.json"
BINDING_5_REL = f"docs/planning/b-route/bindings/{dual_path.DEFAULT_PLAN_ID}/5.json"
BINDING_6_REL = f"docs/planning/b-route/bindings/{dual_path.DEFAULT_PLAN_ID}/6.json"
M1_CRITICAL_REL = "docs/testing/mvg/m1-critical.json"
M1_FULL_REL = "docs/testing/mvg/m1-full.json"

EXPECTED_B_TASK_IDS: tuple[int, ...] = (134, 135)
PROTECTED_KNOWLEDGE_POINTERS: tuple[str, ...] = a_exit_gate.PROTECTED_KNOWLEDGE_POINTERS

COPYTREE_IGNORE = shutil.ignore_patterns(
    ".godot",
    ".mono",
    "TestResults",
    ".vs",
    "logs",
    ".git",
    "bin",
    "obj",
    "__pycache__",
)

CLOSEOUT_RESERVED_PREFIXES: tuple[str, ...] = (
    "logs/b-route/",
    "logs/ci/b-route-protection/",
    "logs/ci/capability-planning/",
)

STATIC_INVARIANTS: dict[str, bool] = {
    "read_only_live_verification": True,
    "live_authority_mutated": False,
    "publish_pointer_mutated": False,
    "workflow_md_mutated": False,
    "formal_schemas_untouched": True,
    "a_write_compatibility_retired": False,
    "speedup_or_cost_gate_enforced": False,
    "second_state_machine_created": False,
    "whole_game_accepted": False,
    "epic_5_overall_completed": False,
}

FLAGS: dict[str, bool] = {
    "readiness": False,
    "runtime_verified": False,
    "default_b_enabled": False,
}


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage = codec.Stage.BUNDLE,
    entity_id: str | None = None,
    expected: Any = None,
    actual: Any = None,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return _diagnostic_and_path_readers._diag(_OWNER, code, stage, entity_id, expected, actual, resume_ref)


def _fail(
    code: codec.ReasonCode,
    expected: Any,
    actual: Any,
    *,
    entity_id: str | None = None,
    resume_ref: str | None = None,
    stage: codec.Stage = codec.Stage.BUNDLE,
) -> None:
    return _diagnostic_and_path_readers._fail(
        _OWNER, code, expected, actual, entity_id=entity_id, resume_ref=resume_ref, stage=stage,
    )


def _read_bytes(root: Path, relative: str, *, optional: bool = False) -> bytes | None:
    return _diagnostic_and_path_readers._read_bytes(_OWNER, root, relative, optional=optional)


def _read_json(root: Path, relative: str, *, optional: bool = False) -> tuple[bytes | None, Any]:
    return _diagnostic_and_path_readers._read_json(_OWNER, root, relative, optional=optional)
_protected_live_snapshot = _bind_child(_diagnostic_and_path_readers._protected_live_snapshot, _OWNER)
_is_closeout_reserved_report_path = _bind_child(_diagnostic_and_path_readers._is_closeout_reserved_report_path, _OWNER)


def validate_closeout_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate optional --report path strictly under non-reserved logs/**/*.json without overwrite."""
    return _report_validation_and_write.validate_closeout_report_path(_OWNER, root, report_rel)


def write_closeout_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Write optional --report strictly under non-reserved logs/**/*.json with exclusive xb + no_reparse."""
    return _report_validation_and_write.write_closeout_report(_OWNER, root, report_rel, payload)
_copy_entry = _bind_child(_closeout_isolated_workspace._copy_entry, _OWNER)
_materialize_isolated_closeout_workspace = _bind_child(_closeout_isolated_workspace._materialize_isolated_closeout_workspace, _OWNER)
_collect_plan_block_ids = _bind_child(_clean_clone_links._collect_plan_block_ids, _OWNER)
_refresh_log_owned_refs = _bind_child(_clean_clone_links._refresh_log_owned_refs, _OWNER)
_compact_clean_clone_commits_in_isolated_ws = _bind_child(_clean_clone_compaction._compact_clean_clone_commits_in_isolated_ws, _OWNER)
_restore_mutable_dirs = _bind_child(_compensation_fixture_paths._restore_mutable_dirs, _OWNER)
_switch_compensates_relation = _bind_child(_compensation_fixture_paths._switch_compensates_relation, _OWNER)


def _publish_binding_compensation_rev6(
    iso: Path,
    *,
    operation_id: str,
    rationale_note: str,
    target_stage: str = "5",
) -> dict[str, Any]:
    """Publish a governed Stage-5 or Stage-4 binding revision (5.json -> 6.json) via journal + commit.execute."""
    return _binding_compensation._publish_binding_compensation_rev6(
        _OWNER, iso, operation_id=operation_id, rationale_note=rationale_note, target_stage=target_stage,
    )
_complete_synthetic_review_protocol = _bind_child(_native_review_fixture._complete_synthetic_review_protocol, _OWNER)
_verify_real_compensation_producer = _bind_child(_compensation_native_probe._verify_real_compensation_producer, _OWNER)
_finish_real_compensation_probe = _bind_child(_compensation_native_replay._finish_real_compensation_probe, _OWNER)


def verify_compensation_preservation_counterexamples(
    root: Path | str,
    *,
    _template_root: Path | None = None,
    _work_root: Path | None = None,
) -> dict[str, Any]:
    """AC-1: Verify policy-switch and plan/binding compensation preserve post-edits, Task status & B origins."""
    return _compensation_preservation.verify_compensation_preservation_counterexamples(
        _OWNER, root, _template_root=_template_root, _work_root=_work_root,
    )


ADOPT_COMMIT_REL = "docs/planning/b-route/commits/OP-reward-52-adopt-20261126.json"
ADMISSION_REVIEW_REL = "logs/ci/mvg-planning/reward-52-mvg-r9/accepted-chain/admission-review.json"
MVG_RUN_REL = "logs/ci/mvg-planning/reward-52-mvg-r9/run.json"
SOURCE_EPOCH_REL = "logs/ci/2026-11-26/b-route-sources/reward-52-src-r5/prepare-01/prepare/prepared.json"
REOPEN_RECORD_REL = "logs/ci/b-route-reopen/task-134-reopen.json"
_seed_prior_audit_and_budget_evidence = _bind_child(_prior_compensation_evidence._seed_prior_audit_and_budget_evidence, _OWNER)
_verify_prior_audit_and_budget_evidence = _bind_child(_prior_compensation_evidence._verify_prior_audit_and_budget_evidence, _OWNER)
_build_comp_request = _bind_child(_prior_compensation_evidence._build_comp_request, _OWNER)


def verify_compensation_fault_and_conflict_guards(
    root: Path | str,
    *,
    _template_root: Path | None = None,
    _work_root: Path | None = None,
) -> dict[str, Any]:
    """AC-2: Verify noop replay, msvcrt lock contention, mid-commit interruption, corrupt bytes, and same-ID conflict."""
    return _compensation_faults.verify_compensation_fault_and_conflict_guards(
        _OWNER, root, _template_root=_template_root, _work_root=_work_root,
    )


def verify_selective_invalidation_and_reuse(
    root: Path | str,
    *,
    _template_root: Path | None = None,
    _work_root: Path | None = None,
) -> dict[str, Any]:
    """AC-3: Verify contract-scoped invalidation, unaffected reuse, page identity alignment, and anti-splicing."""
    return _scope_invalidation.verify_selective_invalidation_and_reuse(
        _OWNER, root, _template_root=_template_root, _work_root=_work_root,
    )
_parse_sprint_status = _bind_child(_closeout_status_inputs._parse_sprint_status, _OWNER)
_check_godot_dotnet_sdk_target = _bind_child(_closeout_status_inputs._check_godot_dotnet_sdk_target, _OWNER)
_extract_ac_br_locators = _bind_child(_closeout_status_inputs._extract_ac_br_locators, _OWNER)
_story_evidence_refs = _bind_child(_closeout_status_inputs._story_evidence_refs, _OWNER)


_SW_VERIFY_CACHE: dict[str, dict[str, Any]] = {}
_collect_live_closeout_state = _bind_child(_closeout_live_state._collect_live_closeout_state, _OWNER)
_build_summary_from_state = _bind_child(_closeout_summary_construction._build_summary_from_state, _OWNER)


def build_migration_closeout_summary(root: Path | str) -> dict[str, Any]:
    """Build deterministic Story 5.11 migration closeout summary for docs/planning/b-route/migration-closeout.v1.json."""
    return _closeout_summary_construction.build_migration_closeout_summary(_OWNER, root)


def write_migration_closeout_summary(root: Path | str) -> tuple[Path, dict[str, Any]]:
    """Explicitly write deterministic docs/planning/b-route/migration-closeout.v1.json (only under --write-summary)."""
    return _closeout_summary_publication.write_migration_closeout_summary(_OWNER, root)
_strip_snapshot_only_fields = _bind_child(_closeout_summary_publication._strip_snapshot_only_fields, _OWNER)
_verify_live_reconciliation = _bind_child(_closeout_reconciliation._verify_live_reconciliation, _OWNER)


def verify_migration_closeout(
    root: Path | str,
    *,
    run_isolated_probes: bool = True,
    verify_committed_summary: bool = True,
) -> dict[str, Any]:
    """Full Story 5.11 read-only verification: AC-1..AC-3 isolated probes + AC-4/AC-5 live closeout reconciliation."""
    return _closeout_verification.verify_migration_closeout(
        _OWNER, root, run_isolated_probes=run_isolated_probes,
        verify_committed_summary=verify_committed_summary,
    )
