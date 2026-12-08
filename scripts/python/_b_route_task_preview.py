"""Read-only 3C reuse inventory and real-gap task-change preview.

Consumes committed 3B adoption records (via read_committed), current 3A source
audit proof (via verify_current_proof), current Taskmaster triplet (via
TaskJoinContext), and optional protection/manifest/change-intent inputs.

Never mutates .taskmaster/tasks/*.json, docs/planning/b-route/**, manifests,
or publication pointers. Never allocates permanent positive-integer task IDs
(Story 3.2 owns permanent ID allocation and governed triplet compilation).
"""
from __future__ import annotations

import sys
sys.dont_write_bytecode = True

import copy
import datetime as dt
import hashlib
import os
import re
from pathlib import Path
from typing import Any, Callable

import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_inventory as inventory
import _b_route_operation_scope as op_scope
import _b_route_preflight as preflight
import _b_route_protection as protection
import _b_route_records as records
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_task_preview_diagnostic_tags as _diagnostic_tags
import _b_route_task_preview_intent_identity as _intent_identity
import _b_route_task_preview_published_plan as _published_plan
import _b_route_task_preview_source_audit_proof as _source_audit_proof
import _b_route_task_preview_plan_dispositions as _plan_dispositions
import _b_route_task_preview_preview_protection as _preview_protection
import _b_route_task_preview_preview_manifest as _preview_manifest
import _b_route_task_preview_intent_parse as _intent_parse
import _b_route_task_preview_parts as _parts
import _b_route_task_preview_create_proposal_fields as _create_proposal_fields
import _b_route_task_preview_preview_binding as _preview_binding
import _b_route_task_preview_preview_roles as _preview_roles
import _b_route_task_preview_preview_mvg_baseline as _preview_mvg_baseline
import _b_route_task_preview_preview_inventory as _preview_inventory
import _b_route_task_preview_preview_entry as _preview_entry
import _b_route_task_preview_run_evidence as _run_evidence

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _b_route_source_audit as source_audit
import _b_route_sources as sources
import normalize_task_intents as normalizer
from update_mvg_baseline import _weakens_baseline

SCHEMA = "newrouge.b-route-task-preview.v1"
CHANGE_INTENTS_SCHEMA = "newrouge.b-route-task-change-intents.v1"
AUTHORIZATION = {
    "formal_adoption": False,
    "task_triplet_written": False,
    "readiness": False,
    "runtime_verified": False,
    "default_b_enabled": False,
}
ALLOWED_ACTIONS = frozenset({"reuse", "update", "create", "split", "merge", "retire"})
MUTATING_ACTIONS = frozenset({"update", "split", "merge", "retire"})
PART_KINDS = ("domain_rules", "csharp_adapter", "binding", "scene")
ALLOWED_ROLES = frozenset({"producer", "consumer", "integration_only_owner"})
STORY_ID_RE = re.compile(
    r"^(?:story[-_\s]?\d+(?:\.\d+)*|\d+\.\d+(?:\.\d+)*|s\d+\.\d+)$",
    re.IGNORECASE,
)
_WINDOWS_RESERVED_RUN_IDS = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)


def _diag(
    code: codec.ReasonCode,
    *,
    owning_stage: str,
    stage: codec.Stage = codec.Stage.BUNDLE,
    entity_id: str | None = None,
    expected: Any = None,
    actual: Any = None,
    resume_ref: str | None = None,
    path: str | None = None,
) -> dict[str, Any]:
    return codec.Diagnostic(
        code,
        stage,
        str(entity_id) if entity_id is not None else None,
        {"owning_stage": owning_stage, "path": path, "value": expected},
        {"owning_stage": owning_stage, "path": path, "value": actual},
        resume_ref or path,
    ).to_dict()


def _tag_diagnostic(
    diagnostic: codec.Diagnostic | dict[str, Any], *, owning_stage: str,
    entity_id: str | None=None, resume_ref: str | None=None, path: str | None=None,
) -> dict[str, Any]:
    return _diagnostic_tags._tag_diagnostic(_OWNER, diagnostic, owning_stage=owning_stage, entity_id=entity_id, resume_ref=resume_ref, path=path)


def _fail(
    code: codec.ReasonCode,
    *,
    owning_stage: str,
    stage: codec.Stage = codec.Stage.BUNDLE,
    entity_id: str | None = None,
    expected: Any = None,
    actual: Any = None,
    resume_ref: str | None = None,
    path: str | None = None,
) -> None:
    d = _diag(
        code,
        owning_stage=owning_stage,
        stage=stage,
        entity_id=entity_id,
        expected=expected,
        actual=actual,
        resume_ref=resume_ref,
        path=path,
    )
    raise codec.CodecError(
        codec.Diagnostic(
            code,
            stage,
            d["entity_id"],
            d["expected"],
            d["actual"],
            d["resume_ref"],
        )
    )
_is_story_like_id = _bind_child(_intent_identity._is_story_like_id, _OWNER)

def _validate_nonempty_str(value: Any, label: str, *, owning_stage: str='3C', path: str | None=None) -> str:
    return _intent_identity._validate_nonempty_str(_OWNER, value, label, owning_stage=owning_stage, path=path)


def _candidate_key(plan_id: str, view: str, action: str, flow_ids: list[str], requirement_ids: list[str], split_index: int=0) -> str:
    return _intent_identity._candidate_key(_OWNER, plan_id, view, action, flow_ids, requirement_ids, split_index)
_candidate_business_id = _bind_child(_intent_identity._candidate_business_id, _OWNER)
_dedupe_owned_refs = _bind_child(_intent_identity._dedupe_owned_refs, _OWNER)

def _mirror_audit_observations(obs: preflight.Observations, audit_obs: sources.Observations, *, ignore_errors: bool=False) -> None:
    return _intent_identity._mirror_audit_observations(_OWNER, obs, audit_obs, ignore_errors=ignore_errors)
_resolve_plan_flows = _bind_child(_published_plan._resolve_plan_flows, _OWNER)
_resolve_catalog_scope_id = _bind_child(_published_plan._resolve_catalog_scope_id, _OWNER)
_load_committed_plan = _bind_child(_published_plan._load_committed_plan, _OWNER)
_verify_3a_and_source_identity = _bind_child(_source_audit_proof._verify_3a_and_source_identity, _OWNER)
_verify_plan_dispositions = _bind_child(_plan_dispositions._verify_plan_dispositions, _OWNER)
_load_triplet = _bind_child(_plan_dispositions._load_triplet, _OWNER)
_verify_optional_protection = _bind_child(_preview_protection._verify_optional_protection, _OWNER)
_load_optional_manifest = _bind_child(_preview_manifest._load_optional_manifest, _OWNER)
_validate_change_intents = _bind_child(_intent_parse._validate_change_intents, _OWNER)

def _aggregate_parts(plan: dict[str, Any], flows_by_id: dict[str, dict[str, Any]] | None=None) -> list[dict[str, Any]]:
    return _parts._aggregate_parts(_OWNER, plan, flows_by_id)
_choose_view_for_flow = _bind_child(_parts._choose_view_for_flow, _OWNER)

def _normalize_create_proposal(
    *, plan_id: str, plan_ref: dict[str, Any], view: str, action: str, candidate_key: str,
    requirement_ids: list[str], flow_ids: list[str], part_kinds: list[str], roles: list[str],
    obligation_ids: list[str], req_by_id: dict[str, dict[str, Any]],
    ledger_blocks: dict[str, Any], proposed_business_id: str | None=None,
    title_override: str | None=None, split_index: int=0, lineage: dict[str, Any] | None=None,
    scope: Any=None, source_diff_evidence: list[Any] | None=None, rationale: str | None=None,
    proposed_fields: dict[str, Any] | None=None,
) -> dict[str, Any]:
    return _create_proposal_fields._normalize_create_proposal(_OWNER, plan_id=plan_id, plan_ref=plan_ref, view=view, action=action, candidate_key=candidate_key, requirement_ids=requirement_ids, flow_ids=flow_ids, part_kinds=part_kinds, roles=roles, obligation_ids=obligation_ids, req_by_id=req_by_id, ledger_blocks=ledger_blocks, proposed_business_id=proposed_business_id, title_override=title_override, split_index=split_index, lineage=lineage, scope=scope, source_diff_evidence=source_diff_evidence, rationale=rationale, proposed_fields=proposed_fields)
_build_binding_and_origins_preview = _bind_child(_preview_binding._build_binding_and_origins_preview, _OWNER)
_infer_roles = _bind_child(_preview_roles._infer_roles, _OWNER)
_check_mvg_baseline_non_weakening = _bind_child(_preview_mvg_baseline._check_mvg_baseline_non_weakening, _OWNER)
_inventory_and_plan_deltas = _bind_child(_preview_inventory._inventory_and_plan_deltas, _OWNER)

def preview_task_changes(
    root: Path | str, *, plan_id: str, scope_id: str, audit_ref: str,
    protection_ref: str | None=None, manifest_ref: str | None=None,
    change_intents_ref: str | None=None, before_reread: Callable[[], None] | None=None,
) -> dict[str, Any]:
    """Run read-only 3C reuse inventory and task-change preview."""
    return _preview_entry.preview_task_changes(_OWNER, root, plan_id=plan_id, scope_id=scope_id, audit_ref=audit_ref, protection_ref=protection_ref, manifest_ref=manifest_ref, change_intents_ref=change_intents_ref, before_reread=before_reread)


def create_run_directory(root: Path | str, run_id: str) -> Path:
    """Exclusively create logs/ci/<YYYY-MM-DD>/b-route-task-preview/<run-id>."""
    return _run_evidence.create_run_directory(_OWNER, root, run_id)
