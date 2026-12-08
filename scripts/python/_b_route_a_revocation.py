"""Governed Story 5.10 conditional A-write revocation, bounded block, and completion truth service.

Enforces real-time Story 5.9 unified A-exit eligibility gate re-verification under shared
business scope leases at the actual apply boundary before revoking `a_write_allowed` via
the shared B-route journal, commit intent, minimal formal receipt, and catalog-last
publication pipeline.

Key invariants:
- Exclusively uses `_b_route_codec.strict_json_loads` (zero private `json.loads`).
- Never mutates live `policy.v1.json`, `catalog.v1.json`, `task-origins.v1.json`,
  `.taskmaster/tasks/*.json`, or Knowledge publish pointers when Story 5.9 returns
  `blocked`, `unknown`, `stale`, or contended leases (`lock_contended=True`).
- The policy journal NEVER deletes `.py`/`.cs`/`.gd` source files (`journal_deletes_source_code=False`).
- Policy compensation NEVER claims automatic source-code restoration
  (`automatic_source_code_restoration=False`).
- Story 5.10 completion (`story_5_10_completed` / `a_write_compatibility_retired`) requires
  ALL THREE live requirements to be genuinely satisfied:
  (1) `policy_revocation_committed`,
  (2) `legacy_write_code_cleanup_verified`,
  (3) `historical_read_access_verified`.
  Story 5.9 gate pass NEVER substitutes for Story 5.10 completion.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import ast
import base64
from contextlib import contextmanager, nullcontext
from copy import deepcopy
from dataclasses import replace
from functools import wraps
import json
import os
from pathlib import Path
from typing import Any

import _b_route_a_exit_gate as a_exit_gate
import _b_route_adoption as adoption
import _b_route_adoption_review as review
import _b_route_chapter6_gate as ch6_gate
import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_commit_projection as projection
import _b_route_entrypoint_parity as entrypoint_parity
import _b_route_knowledge_projection as knowledge_projection
import _b_route_observability as observability
import _b_route_operation_scope as op_scope
import _b_route_planning_page as planning_page
import _b_route_records as records
import _b_route_task_resolver as task_resolver
import _planning_apply_journal as journal


PRODUCER = "a_revocation"
OPERATION_SCHEMA = journal.A_REVOCATION_SCHEMA
REQUEST_SCHEMA = journal.A_REVOCATION_REQUEST
REPORT_SCHEMA = "newrouge.b-route-a-revocation.v1"
COMPLETION_SCHEMA = "newrouge.b-route-story-5-10-completion.v1"

DEFAULT_OPERATION_ID = "OP-b-route-a-revocation-510"
TARGET_SCOPE = "policy:default"
CONTRACT_VERSION = "newrouge.b-route-policy.v1"

POLICY_PATH = "docs/planning/b-route/policy.v1.json"
ORIGINS_PATH = "docs/planning/b-route/task-origins.v1.json"
CATALOG_PATH = "docs/planning/b-route/catalog.v1.json"
ADR_0040_PATH = a_exit_gate.ADR_0040_PATH
REWARD_DUAL_PATH_EVIDENCE_PATH = a_exit_gate.REWARD_DUAL_PATH_EVIDENCE_PATH
SPRINT_STATUS_PATH = "_bmad-output/implementation-artifacts/b-route/sprint-status.yaml"
OWNING_DOC_PATH = "docs/workflows/b-route-a-revocation.md"

REVOKED_ALLOWED_A_OPERATIONS: tuple[str, ...] = (
    "resume-task",
    "chapter6-route",
)
ACTIVE_A_OPERATIONS: tuple[str, ...] = (
    "resume-task",
    "chapter6-route",
    "run-single-task-chapter6",
)
EXPECTED_B_TASK_IDS: tuple[int, ...] = (134, 135)

PROTECTED_KNOWLEDGE_POINTERS: tuple[str, ...] = a_exit_gate.PROTECTED_KNOWLEDGE_POINTERS

SOURCE_CODE_SUFFIXES: tuple[str, ...] = (
    ".py",
    ".cs",
    ".gd",
    ".tscn",
    ".tres",
    ".csproj",
    ".sln",
    ".ps1",
    ".sh",
    ".yml",
    ".yaml",
    ".md",
)

# Live legacy-A write compatibility locations audited read-only by the 3-requirement
# Story 5.10 completion truth gate (never auto-deleted by journal).
LEGACY_A_WRITE_COMPAT_AUDIT_TARGETS: tuple[dict[str, str], ...] = (
    {
        "id": "default_switch_active_a_write_op",
        "path": "scripts/python/_b_route_default_switch.py",
        "token": '"run-single-task-chapter6"',
        "description": "Legacy A write operation allowlist in _b_route_default_switch.py",
    },
    {
        "id": "chapter6_gate_frozen_a_ready_path",
        "path": "scripts/python/_b_route_chapter6_gate.py",
        "token": '"frozen_a_ready"',
        "description": "Legacy frozen-A execution authorization branch in _b_route_chapter6_gate.py",
    },
    {
        "id": "task_resolver_frozen_a_candidate_path",
        "path": "scripts/python/_b_route_task_resolver.py",
        "token": "def _resolve_frozen_a_candidate",
        "description": "Frozen-A candidate write resolution branch in _b_route_task_resolver.py",
    },
)

FLAGS: dict[str, bool] = {
    "readiness": False,
    "runtime_verified": False,
    "default_b_enabled": False,
}

STATIC_SAFETY_INVARIANTS: dict[str, bool] = {
    "journal_deletes_source_code": False,
    "automatic_source_code_restoration": False,
    "gate_5_9_pass_substitutes_for_5_10": False,
    "publish_pointer_mutated": False,
    "workflow_md_mutated": False,
    "formal_schemas_untouched": True,
    "runtime_verified": False,
    "whole_game_accepted": False,
}


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage = codec.Stage.BUNDLE,
    entity_id: str | None = None,
    expected: Any = None,
    actual: Any = None,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return codec.Diagnostic(
        code,
        stage,
        entity_id,
        expected,
        actual,
        resume_ref,
    ).to_dict()


def _fail(
    code: codec.ReasonCode,
    expected: Any,
    actual: Any,
    *,
    entity_id: str | None = None,
    resume_ref: str | None = None,
    stage: codec.Stage = codec.Stage.BUNDLE,
) -> None:
    raise codec.CodecError(codec.Diagnostic(
        code,
        stage,
        entity_id,
        expected,
        actual,
        resume_ref,
    ))


def _require(
    condition: bool,
    expected: Any,
    actual: Any,
    code: codec.ReasonCode = codec.ReasonCode.CONFLICT,
    *,
    entity_id: str | None = None,
    resume_ref: str | None = None,
    stage: codec.Stage = codec.Stage.BUNDLE,
) -> None:
    if not condition:
        _fail(code, expected, actual, entity_id=entity_id, resume_ref=resume_ref, stage=stage)


def _read_bytes(root: Path, relative: str, *, optional: bool = False) -> bytes | None:
    path = journal._operation_path(root, relative)
    if optional and not path.exists():
        return None
    return codec.read_reference_bytes(root, relative)


def _read_json(root: Path, relative: str, *, optional: bool = False) -> tuple[bytes | None, Any]:
    raw = _read_bytes(root, relative, optional=optional)
    if raw is None:
        return None, None
    return raw, codec.strict_json_loads(raw)


def _policy_scope_ids() -> list[str]:
    return sorted({TARGET_SCOPE, *op_scope.resource_scopes(target_paths=[POLICY_PATH])})


def _revocation_scope_ids(root: Path) -> list[str]:
    return sorted({*_policy_scope_ids(), *a_exit_gate._lease_scopes(root)})


EMPTY_ACTIVE_OP_STATE_DIGEST: str = codec.canonical_digest({
    "pending_index_raw_digest": None,
    "pending_state_unknown": False,
    "active_pending_ops": [],
    "unresolved_legacy_journals": [],
})


def _pointer_snapshot(root: Path) -> dict[str, str | None]:
    snap: dict[str, str | None] = {}
    for rel in PROTECTED_KNOWLEDGE_POINTERS:
        raw = _read_bytes(root, rel, optional=True)
        snap[rel] = codec.raw_digest(raw) if raw is not None else None
    return snap


def _protected_state_snapshot(root: Path) -> dict[str, str | None]:
    snap: dict[str, str | None] = {}
    for rel in (
        POLICY_PATH,
        ORIGINS_PATH,
        CATALOG_PATH,
        *a_exit_gate.TRIPLET.values(),
        *PROTECTED_KNOWLEDGE_POINTERS,
    ):
        raw = _read_bytes(root, rel, optional=True)
        snap[rel] = codec.raw_digest(raw) if raw is not None else None
    return snap


def _reject_source_or_non_policy_targets(targets: Any, *, operation_id: str | None = None) -> None:
    """Strictly forbid using the policy revocation journal to delete or touch source code."""
    if targets is None:
        return
    if not isinstance(targets, (list, tuple)):
        _fail(
            codec.ReasonCode.INVALID_TYPE,
            "list of governed policy targets",
            type(targets).__name__,
            entity_id=operation_id,
            stage=codec.Stage.TARGET,
        )
    for item in targets:
        path_val = item.get("path") if isinstance(item, dict) else item
        if type(path_val) is not str or not path_val.strip():
            _fail(
                codec.ReasonCode.UNSAFE_PATH,
                POLICY_PATH,
                path_val,
                entity_id=operation_id,
                stage=codec.Stage.TARGET,
            )
        norm = path_val.replace("\\", "/").strip()
        lower = norm.lower()
        if lower.endswith(SOURCE_CODE_SUFFIXES) or norm != POLICY_PATH:
            _fail(
                codec.ReasonCode.UNSAFE_PATH,
                "governed policy target only (docs/planning/b-route/policy.v1.json); journal never deletes source code",
                norm,
                entity_id=operation_id,
                resume_ref=norm,
                stage=codec.Stage.TARGET,
            )


def _relation_for(operation: dict[str, Any]) -> dict[str, Any]:
    return {
        "operation_id": operation["operation_id"],
        "frozen_digest": operation["frozen_digest"],
        "request_raw_digest": operation["request_raw_digest"],
        "effects_digest": codec.canonical_digest(operation["frozen"]["targets"]),
    }


def _extract_compensates_relation(root: Path, prior_operation_id: str) -> dict[str, Any]:
    codec.validate_business_id(prior_operation_id)
    pol_raw, pol_doc = _read_json(root, POLICY_PATH)
    cat_raw, cat_doc = _read_json(root, CATALOG_PATH)
    assert pol_raw is not None and isinstance(pol_doc, dict)
    assert cat_raw is not None and isinstance(cat_doc, dict)
    pol_dg = codec.raw_digest(pol_raw)
    sb = pol_doc.get("switch_boundary") or {}
    _require(
        sb.get("a_write_allowed") is False
        and list(sb.get("allowed_a_operations") or []) == list(REVOKED_ALLOWED_A_OPERATIONS),
        {"a_write_allowed": False, "allowed_a_operations": list(REVOKED_ALLOWED_A_OPERATIONS)},
        {"a_write_allowed": sb.get("a_write_allowed"), "allowed_a_operations": sb.get("allowed_a_operations")},
        codec.ReasonCode.CONFLICT,
        entity_id=prior_operation_id,
        resume_ref=POLICY_PATH,
    )
    prior_commit_rel = f"docs/planning/b-route/commits/{prior_operation_id}.json"
    prior_commit_raw, prior_commit_doc = _read_json(root, prior_commit_rel)
    assert prior_commit_raw is not None and isinstance(prior_commit_doc, dict)
    checked = records.validate_record(prior_commit_raw, path=prior_commit_rel)
    if not checked.ok:
        raise codec.CodecError(checked.diagnostic)
    rcpt_dg = codec.raw_digest(prior_commit_raw)
    rcpt_targets = prior_commit_doc.get("targets") or []
    _require(
        len(rcpt_targets) == 1
        and rcpt_targets[0].get("path") == POLICY_PATH
        and rcpt_targets[0].get("after_digest") == pol_dg,
        {"path": POLICY_PATH, "after_digest": pol_dg},
        rcpt_targets,
        codec.ReasonCode.CONFLICT,
        entity_id=prior_operation_id,
        resume_ref=prior_commit_rel,
    )
    head_rref = next(
        (
            sh.get("receipt_ref")
            for sh in (cat_doc.get("scope_heads") or [])
            if isinstance(sh, dict) and sh.get("scope_id") == TARGET_SCOPE
        ),
        None,
    )
    _require(
        isinstance(head_rref, dict)
        and head_rref.get("path") == prior_commit_rel
        and head_rref.get("digest") == rcpt_dg
        and (cat_doc.get("policy_ref") or {}).get("digest") == pol_dg,
        {"policy_head_receipt": prior_commit_rel, "policy_digest": pol_dg},
        head_rref,
        codec.ReasonCode.CONFLICT,
        entity_id=prior_operation_id,
        resume_ref=CATALOG_PATH,
    )
    inv = journal.operation_inventory(root)
    prior_op = next((row for row in inv if row["operation_id"] == prior_operation_id), None)
    prior_op_rel = journal._operation_ref(prior_operation_id)
    _require(
        prior_op is not None
        and prior_op.get("schema_version") == OPERATION_SCHEMA
        and prior_op.get("frozen", {}).get("producer") == PRODUCER
        and prior_op.get("frozen", {}).get("request", {}).get("action") == "revoke_a_write_compatibility"
        and commit.terminal_valid(root, prior_op)
        and prior_op["frozen"]["targets"][0]["after_raw_digest"] == pol_dg,
        "terminally committed Story 5.10 revoke_a_write_compatibility operation matching current policy head",
        None if prior_op is None else {
            "schema_version": prior_op.get("schema_version"),
            "action": prior_op.get("frozen", {}).get("request", {}).get("action"),
        },
        codec.ReasonCode.CONFLICT,
        entity_id=prior_operation_id,
        resume_ref=prior_op_rel,
    )
    assert prior_op is not None
    return _relation_for(prior_op)


def build_revocation_candidate_policy(
    root: Path | str,
    *,
    current_policy_doc: dict[str, Any] | None = None,
    action: str = "revoke_a_write_compatibility",
) -> dict[str, Any]:
    """Construct canonical candidate policy.v1.json advancing policy_revision by +1."""
    root_path = observability._validate_root(root)
    if current_policy_doc is None:
        _, current_policy_doc = _read_json(root_path, POLICY_PATH)
    _require(
        isinstance(current_policy_doc, dict) and current_policy_doc.get("schema_version") == CONTRACT_VERSION,
        CONTRACT_VERSION,
        None if not isinstance(current_policy_doc, dict) else current_policy_doc.get("schema_version"),
        codec.ReasonCode.SCHEMA_MISMATCH,
        resume_ref=POLICY_PATH,
    )
    assert isinstance(current_policy_doc, dict)
    cur_rev = current_policy_doc.get("policy_revision")
    _require(
        type(cur_rev) is int and cur_rev >= 2,
        "policy_revision >= 2 after Story 5.8 default-B switch",
        cur_rev,
        codec.ReasonCode.CONFLICT,
        resume_ref=POLICY_PATH,
    )
    _require(
        action in ("revoke_a_write_compatibility", "compensate_a_revocation"),
        ("revoke_a_write_compatibility", "compensate_a_revocation"),
        action,
        codec.ReasonCode.INVALID_ENUM,
    )
    cur_sb = current_policy_doc.get("switch_boundary") or {}
    _require(
        isinstance(cur_sb, dict) and cur_sb.get("default_route") == "B",
        "default_route == 'B'",
        None if not isinstance(cur_sb, dict) else cur_sb.get("default_route"),
        codec.ReasonCode.CONFLICT,
        resume_ref=POLICY_PATH,
    )
    if action == "revoke_a_write_compatibility":
        target_a_write = False
        target_ops = list(REVOKED_ALLOWED_A_OPERATIONS)
    else:
        target_a_write = True
        target_ops = list(ACTIVE_A_OPERATIONS)

    # Preserve all live verified authority_refs (including ADR-0040, reward evidence, closure proofs).
    authority_refs = deepcopy(cur_sb.get("authority_refs") or [])
    candidate = {
        "schema_version": CONTRACT_VERSION,
        "policy_id": current_policy_doc["policy_id"],
        "policy_revision": cur_rev + 1,
        "switch_boundary": {
            "default_route": "B",
            "a_write_allowed": target_a_write,
            "allowed_a_operations": target_ops,
            "authority_refs": authority_refs,
        },
        "frozen_a_refs": deepcopy(current_policy_doc["frozen_a_refs"]),
    }
    checked = records.validate_record(candidate, path=POLICY_PATH)
    if not checked.ok:
        raise codec.CodecError(checked.diagnostic)
    return candidate


def build_revocation_request(
    root: Path | str,
    *,
    operation_id: str = DEFAULT_OPERATION_ID,
    action: str = "revoke_a_write_compatibility",
    gate_report: dict[str, Any] | None = None,
    prior_eligibility_ref: str | None = None,
    compensates: dict[str, Any] | None = None,
    candidate_policy: dict[str, Any] | None = None,
    extra_targets: list[Any] | None = None,
) -> dict[str, Any]:
    """Build a schema-valid reviewed Story 5.10 policy revocation or compensation request."""
    root_path = observability._validate_root(root)
    codec.validate_business_id(operation_id)
    _reject_source_or_non_policy_targets(extra_targets, operation_id=operation_id)

    policy_raw, policy_doc = _read_json(root_path, POLICY_PATH)
    origins_raw, _ = _read_json(root_path, ORIGINS_PATH)
    catalog_raw, _ = _read_json(root_path, CATALOG_PATH)
    assert policy_raw is not None and origins_raw is not None and catalog_raw is not None

    if candidate_policy is None:
        candidate_policy = build_revocation_candidate_policy(
            root_path, current_policy_doc=policy_doc, action=action,
        )

    prior_digest: str | None = None
    if prior_eligibility_ref is not None:
        prior_raw = _read_bytes(root_path, prior_eligibility_ref)
        assert prior_raw is not None
        prior_digest = codec.raw_digest(prior_raw)

    if action == "revoke_a_write_compatibility":
        _require(
            isinstance(gate_report, dict)
            and gate_report.get("eligibility_status") == "allowed"
            and gate_report.get("allowed") is True
            and type(gate_report.get("authority_digest")) is str,
            "live Story 5.9 eligibility_status=='allowed' with authority_digest",
            None if not isinstance(gate_report, dict) else gate_report.get("eligibility_status"),
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        gate_binding = {
            "eligibility_status": "allowed",
            "authority_digest": gate_report["authority_digest"],
            "prior_eligibility_ref": prior_eligibility_ref,
            "prior_eligibility_digest": prior_digest,
        }
    else:
        authority_dg = (
            gate_report["authority_digest"]
            if isinstance(gate_report, dict) and type(gate_report.get("authority_digest")) is str
            else codec.canonical_digest({
                "policy_raw_digest": codec.raw_digest(policy_raw),
                "origins_raw_digest": codec.raw_digest(origins_raw),
                "catalog_raw_digest": codec.raw_digest(catalog_raw),
            })
        )
        gate_binding = {
            "eligibility_status": "compensation_reviewed",
            "authority_digest": authority_dg,
            "prior_eligibility_ref": prior_eligibility_ref,
            "prior_eligibility_digest": prior_digest,
        }

    request = {
        "schema_version": REQUEST_SCHEMA,
        "producer": PRODUCER,
        "operation_id": operation_id,
        "action": action,
        "target_scope": TARGET_SCOPE,
        "contract_version": CONTRACT_VERSION,
        "candidate_policy": candidate_policy,
        "candidate_policy_digest": codec.canonical_digest(candidate_policy),
        "expected_before": {
            "policy_raw_digest": codec.raw_digest(policy_raw),
            "origins_raw_digest": codec.raw_digest(origins_raw),
            "catalog_raw_digest": codec.raw_digest(catalog_raw),
        },
        "gate_binding": gate_binding,
        "compensates": compensates,
    }
    journal.validate_operation_request(request)
    return request


def _authority_map_without_pending(digest_map: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in digest_map.items() if k != "active_operation_state_digest"}


def _verify_live_gate_for_revocation(
    root: Path,
    *,
    operation_id: str,
    request: dict[str, Any],
    read_operation_id: str | None = None,
    gate_report: dict[str, Any] | None = None,
    require_scope_leases: bool = True,
    _leases_already_held: bool = False,
    _inflight_before_candidates: dict[str, bytes] | None = None,
) -> dict[str, Any]:
    """Re-verify Story 5.9 A-exit eligibility gate in real time under shared scope leases."""
    gate_binding = request["gate_binding"]
    prior_ref = gate_binding.get("prior_eligibility_ref")
    if gate_report is None:
        gate_report = a_exit_gate.evaluate_a_exit_eligibility(
            root,
            prior_eligibility=(prior_ref if read_operation_id is None else None),
            require_scope_leases=require_scope_leases,
            _leases_already_held=_leases_already_held,
            _inflight_before_candidates=_inflight_before_candidates,
        )

    if gate_report.get("lock_contended"):
        _fail(
            codec.ReasonCode.CONFLICT,
            "uncontended shared business scope leases at Story 5.10 apply boundary",
            "busy scope",
            entity_id=operation_id,
            resume_ref=op_scope.STORE,
        )
    if require_scope_leases and not gate_report.get("scope_leases_acquired"):
        _fail(
            codec.ReasonCode.CONFLICT,
            "acquired shared business scope leases at Story 5.10 apply boundary",
            gate_report.get("reason_code"),
            entity_id=operation_id,
            resume_ref=op_scope.STORE,
        )

    if read_operation_id is None:
        status = gate_report.get("eligibility_status")
        if status == "stale":
            _fail(
                codec.ReasonCode.INPUT_STALE,
                "fresh live Story 5.9 eligibility_status=='allowed'",
                {"eligibility_status": status, "drifted_fields": (gate_report.get("reconsume") or {}).get("drifted_fields")},
                entity_id=operation_id,
                resume_ref=prior_ref or POLICY_PATH,
            )
        _require(
            status == "allowed" and gate_report.get("allowed") is True,
            "live Story 5.9 eligibility_status=='allowed'",
            {
                "eligibility_status": status,
                "reason_code": gate_report.get("reason_code"),
                "unmet_conditions": gate_report.get("unmet_conditions"),
            },
            codec.ReasonCode.CONFLICT if status == "blocked" else codec.ReasonCode.IDENTITY_UNPROVABLE,
            entity_id=operation_id,
            resume_ref=POLICY_PATH,
        )
        _require(
            gate_report.get("authority_digest") == gate_binding["authority_digest"],
            gate_binding["authority_digest"],
            gate_report.get("authority_digest"),
            codec.ReasonCode.INPUT_STALE,
            entity_id=operation_id,
            resume_ref=POLICY_PATH,
        )
        return gate_report

    # During reserve / commit_context, our own in-flight operation_id is in pending.json.
    # Every other 5.9 prerequisite MUST still be strictly satisfied with zero unrelated pending ops.
    pending_info = gate_report.get("pending_operations") or {}
    active_ops = list(pending_info.get("active_b_route_operations") or [])
    unrelated_ops = [op for op in active_ops if op.get("operation_id") != read_operation_id]
    legacy_journals = list(pending_info.get("unresolved_legacy_journals") or [])
    counts = gate_report.get("counts") or {}
    rec_ok = bool((gate_report.get("recovery_and_migration_proofs") or {}).get("ok"))
    align_ok = bool((gate_report.get("consumer_alignment") or {}).get("ok"))
    if (
        pending_info.get("pending_state_unknown")
        or unrelated_ops
        or legacy_journals
        or counts.get("active_a_count", 1) != 0
        or counts.get("unknown_count", 1) != 0
        or not gate_report.get("default_b_enabled")
        or not rec_ok
        or not align_ok
    ):
        _fail(
            codec.ReasonCode.INPUT_STALE,
            "live Story 5.9 prerequisites still satisfied except own in-flight revocation op",
            {
                "eligibility_status": gate_report.get("eligibility_status"),
                "active_a_count": counts.get("active_a_count"),
                "unknown_count": counts.get("unknown_count"),
                "unrelated_pending_ops": [op.get("operation_id") for op in unrelated_ops],
                "unresolved_legacy_journals": len(legacy_journals),
                "default_b_enabled": gate_report.get("default_b_enabled"),
                "recovery_ok": rec_ok,
                "consumer_alignment_ok": align_ok,
            },
            entity_id=operation_id,
            resume_ref=POLICY_PATH,
        )
    live_map = gate_report.get("authority_digest_map")
    if not isinstance(live_map, dict):
        _fail(
            codec.ReasonCode.IDENTITY_UNPROVABLE,
            "complete authority_digest_map during in-flight revocation verification",
            live_map,
            entity_id=operation_id,
            resume_ref=POLICY_PATH,
        )
    prior_ops = [op for op in journal.operation_inventory(root) if op["operation_id"] != read_operation_id]
    if not prior_ops:
        prior_pending_raw_digest: str | None = None
    else:
        prior_pending_doc = {
            "schema_version": journal.PENDING_SCHEMA,
            "operations": [journal._operation_index_row(v) for v in prior_ops],
        }
        prior_pending_raw_digest = codec.raw_digest(projection.serialized(prior_pending_doc))
    prior_active_op_state_digest = codec.canonical_digest({
        "pending_index_raw_digest": prior_pending_raw_digest,
        "pending_state_unknown": False,
        "active_pending_ops": [],
        "unresolved_legacy_journals": [],
    })
    reconstructed_dg = codec.canonical_digest({
        **_authority_map_without_pending(live_map),
        "active_operation_state_digest": prior_active_op_state_digest,
    })
    _require(
        reconstructed_dg == gate_binding["authority_digest"],
        gate_binding["authority_digest"],
        reconstructed_dg,
        codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
        resume_ref=POLICY_PATH,
    )
    return gate_report


def build(
    root: Path | str,
    request: dict[str, Any],
    *,
    read_operation_id: str | None = None,
    gate_report: dict[str, Any] | None = None,
    require_scope_leases: bool = True,
    _leases_already_held: bool = False,
) -> tuple[adoption.Snapshot, dict[str, Any]]:
    """Validate reviewed revocation/compensation request and freeze immutable targets."""
    root_path = observability._validate_root(root)
    journal.validate_operation_request(request)
    operation_id = request["operation_id"]
    _require(
        request.get("schema_version") == REQUEST_SCHEMA and request.get("producer") == PRODUCER,
        REQUEST_SCHEMA,
        request.get("schema_version"),
        codec.ReasonCode.SCHEMA_MISMATCH,
        entity_id=operation_id,
    )
    action = request["action"]
    candidate_policy = request["candidate_policy"]
    _require(
        codec.canonical_digest(candidate_policy) == request["candidate_policy_digest"],
        request["candidate_policy_digest"],
        codec.canonical_digest(candidate_policy),
        codec.ReasonCode.DIGEST_MISMATCH,
        entity_id=operation_id,
    )
    checked_pol = records.validate_record(candidate_policy, path=POLICY_PATH)
    if not checked_pol.ok:
        raise codec.CodecError(checked_pol.diagnostic)

    live_gate: dict[str, Any] | None = None
    if action == "revoke_a_write_compatibility":
        live_gate = _verify_live_gate_for_revocation(
            root_path,
            operation_id=operation_id,
            request=request,
            read_operation_id=read_operation_id,
            gate_report=gate_report,
            require_scope_leases=require_scope_leases,
            _leases_already_held=_leases_already_held,
        )

    snapshot = adoption.Snapshot(root_path)
    task_join = adoption._task_context(snapshot)
    policy_raw = snapshot.read(POLICY_PATH)
    origins_raw = snapshot.read(ORIGINS_PATH)
    catalog_raw = snapshot.read(CATALOG_PATH)

    expected_before = request["expected_before"]
    _require(
        codec.raw_digest(policy_raw) == expected_before["policy_raw_digest"],
        expected_before["policy_raw_digest"],
        codec.raw_digest(policy_raw),
        codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
        resume_ref=POLICY_PATH,
    )
    _require(
        codec.raw_digest(origins_raw) == expected_before["origins_raw_digest"],
        expected_before["origins_raw_digest"],
        codec.raw_digest(origins_raw),
        codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
        resume_ref=ORIGINS_PATH,
    )
    _require(
        codec.raw_digest(catalog_raw) == expected_before["catalog_raw_digest"],
        expected_before["catalog_raw_digest"],
        codec.raw_digest(catalog_raw),
        codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
        resume_ref=CATALOG_PATH,
    )

    current_policy = codec.strict_json_loads(policy_raw)
    current_origins = codec.strict_json_loads(origins_raw)
    sb = candidate_policy["switch_boundary"]
    _require(
        candidate_policy["policy_id"] == current_policy["policy_id"]
        and candidate_policy["policy_revision"] == current_policy["policy_revision"] + 1
        and sb["default_route"] == "B"
        and candidate_policy["frozen_a_refs"] == current_policy["frozen_a_refs"],
        {
            "policy_id": current_policy["policy_id"],
            "policy_revision": current_policy["policy_revision"] + 1,
            "default_route": "B",
        },
        {
            "policy_id": candidate_policy["policy_id"],
            "policy_revision": candidate_policy["policy_revision"],
            "default_route": sb["default_route"],
        },
        codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=POLICY_PATH,
    )

    if action == "revoke_a_write_compatibility":
        _require(
            sb["a_write_allowed"] is False
            and list(sb["allowed_a_operations"]) == list(REVOKED_ALLOWED_A_OPERATIONS)
            and request.get("compensates") is None,
            {
                "a_write_allowed": False,
                "allowed_a_operations": list(REVOKED_ALLOWED_A_OPERATIONS),
                "compensates": None,
            },
            {
                "a_write_allowed": sb["a_write_allowed"],
                "allowed_a_operations": list(sb["allowed_a_operations"]),
                "compensates": request.get("compensates"),
            },
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
            resume_ref=POLICY_PATH,
        )
    else:
        _require(
            sb["a_write_allowed"] is True
            and list(sb["allowed_a_operations"]) == list(ACTIVE_A_OPERATIONS),
            {"a_write_allowed": True, "allowed_a_operations": list(ACTIVE_A_OPERATIONS)},
            {"a_write_allowed": sb["a_write_allowed"], "allowed_a_operations": list(sb["allowed_a_operations"])},
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
            resume_ref=POLICY_PATH,
        )
        comp = request.get("compensates")
        _require(
            isinstance(comp, dict)
            and type(comp.get("operation_id")) is str
            and bool(comp.get("operation_id"))
            and comp.get("operation_id") != operation_id,
            "valid compensates relation referencing prior revocation operation",
            comp,
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        expected_rel = _extract_compensates_relation(root_path, comp["operation_id"])
        _require(
            comp == expected_rel,
            expected_rel,
            comp,
            codec.ReasonCode.DIGEST_MISMATCH,
            entity_id=operation_id,
            resume_ref=f"docs/planning/b-route/commits/{comp['operation_id']}.json",
        )

    # Pin all B-origin task IDs from task-origins.v1.json (never lose B origins or mature IDs).
    preserved_b_task_ids = sorted(
        row["task_id"]
        for row in current_origins.get("tasks", [])
        if isinstance(row, dict) and type(row.get("task_id")) is int
    )
    _require(
        all(tid in preserved_b_task_ids for tid in EXPECTED_B_TASK_IDS),
        list(EXPECTED_B_TASK_IDS),
        preserved_b_task_ids,
        codec.ReasonCode.MAPPING_MISMATCH,
        entity_id=operation_id,
        resume_ref=ORIGINS_PATH,
    )

    after_policy_raw = projection.serialized(candidate_policy)
    target = {
        "path": POLICY_PATH,
        "schema_version": CONTRACT_VERSION,
        "before_raw_digest": codec.raw_digest(policy_raw),
        "after_payload": deepcopy(candidate_policy),
        "after_raw_digest": codec.raw_digest(after_policy_raw),
        "verification_mode": "immutable_bytes",
    }
    _reject_source_or_non_policy_targets([target], operation_id=operation_id)

    authority_refs_map: dict[str, tuple[str, str]] = {
        CATALOG_PATH: ("newrouge.b-route-catalog.v1", codec.raw_digest(catalog_raw)),
        ORIGINS_PATH: ("newrouge.b-route-origins.v1", codec.raw_digest(origins_raw)),
    }
    allow_opt_logs = action != "revoke_a_write_compatibility"
    for auth_ref in sb.get("authority_refs", []):
        for fentry in auth_ref.get("files", []):
            fpath = fentry["path"]
            fraw = snapshot.read(fpath, optional=(allow_opt_logs and fpath.startswith("logs/")))
            if fraw is not None:
                _require(
                    codec.raw_digest(fraw) == fentry["raw_digest"],
                    fentry["raw_digest"],
                    codec.raw_digest(fraw),
                    codec.ReasonCode.INPUT_STALE,
                    entity_id=operation_id,
                    resume_ref=fpath,
                )
                sv = (
                    "newrouge.adr-markdown.v1"
                    if fpath.endswith(".md")
                    else (
                        "newrouge.b-route-reward-dual-path-evidence.v1"
                        if fpath == REWARD_DUAL_PATH_EVIDENCE_PATH
                        else a_exit_gate.CLOSURE_PROOF_SCHEMA
                    )
                )
                authority_refs_map[fpath] = (sv, fentry["raw_digest"])
    for fref in candidate_policy.get("frozen_a_refs", []):
        for fentry in fref.get("files", []):
            fpath = fentry["path"]
            fraw = snapshot.read(fpath, optional=(allow_opt_logs and fpath.startswith("logs/")))
            if fraw is not None:
                _require(
                    codec.raw_digest(fraw) == fentry["raw_digest"],
                    fentry["raw_digest"],
                    codec.raw_digest(fraw),
                    codec.ReasonCode.INPUT_STALE,
                    entity_id=operation_id,
                    resume_ref=fpath,
                )
                authority_refs_map[fpath] = ("newrouge.b-route-frozen-a-snapshot.v1", fentry["raw_digest"])

    prior_ref = request["gate_binding"].get("prior_eligibility_ref")
    prior_dg = request["gate_binding"].get("prior_eligibility_digest")
    if prior_ref is not None:
        prior_raw = snapshot.read(prior_ref)
        _require(
            prior_dg is not None and codec.raw_digest(prior_raw) == prior_dg,
            prior_dg,
            codec.raw_digest(prior_raw),
            codec.ReasonCode.INPUT_STALE,
            entity_id=operation_id,
            resume_ref=prior_ref,
        )
        authority_refs_map[prior_ref] = (a_exit_gate.SCHEMA_VERSION, prior_dg)

    applicable_lease_scopes = sorted(a_exit_gate._lease_scopes(root_path))
    policy_scopes = set(_policy_scope_ids())
    current_cat_doc = codec.strict_json_loads(catalog_raw)
    existing_non_policy_heads = {
        head["scope_id"]
        for head in current_cat_doc.get("scope_heads", [])
        if isinstance(head, dict)
        and type(head.get("scope_id")) is str
        and head["scope_id"] not in policy_scopes
    }
    scope_ids = sorted((policy_scopes | set(applicable_lease_scopes)) - existing_non_policy_heads)
    for head in current_cat_doc.get("scope_heads", []):
        if isinstance(head, dict) and head.get("scope_id") in scope_ids:
            rref = head.get("receipt_ref") or {}
            rpath = rref.get("path")
            if type(rpath) is str and rpath not in authority_refs_map:
                rraw = snapshot.read(rpath)
                authority_refs_map[rpath] = ("newrouge.b-route-commit.v1", codec.raw_digest(rraw))

    authority_refs = [
        {"path": p, "schema_version": sv, "raw_digest": d}
        for p, (sv, d) in sorted(authority_refs_map.items())
    ]
    allocations = {
        "policy_id": candidate_policy["policy_id"],
        "policy_revision": candidate_policy["policy_revision"],
        "target_scope": TARGET_SCOPE,
        "contract_version": CONTRACT_VERSION,
        "preserved_b_task_ids": preserved_b_task_ids,
        "task_definitions": {str(tid): snapshot.tasks[tid] for tid in preserved_b_task_ids if tid in snapshot.tasks},
    }
    revocation_meta = {
        "action": action,
        "target_scope": TARGET_SCOPE,
        "contract_version": CONTRACT_VERSION,
        "candidate_policy_digest": request["candidate_policy_digest"],
        "policy_before_digest": codec.raw_digest(policy_raw),
        "policy_after_digest": codec.raw_digest(after_policy_raw),
        "origins_digest": codec.raw_digest(origins_raw),
        "catalog_before_digest": codec.raw_digest(catalog_raw),
        "gate_authority_digest": request["gate_binding"]["authority_digest"],
        "applicable_lease_scopes": applicable_lease_scopes,
        "preserved_b_task_ids": preserved_b_task_ids,
        "journal_deletes_source_code": False,
        "automatic_source_code_restoration": False,
    }
    frozen = {
        "producer": PRODUCER,
        "request": deepcopy(request),
        "allocations": allocations,
        "scope_ids": scope_ids,
        "authority_refs": authority_refs,
        "targets": [target],
        "revocation_meta": revocation_meta,
    }
    journal._operation_schema(frozen, "Frozen", schema_id=OPERATION_SCHEMA)

    # Dry-run validate future minimal receipt + catalog bundle before any disk write.
    candidates: dict[str, bytes] = {
        POLICY_PATH: after_policy_raw,
        CATALOG_PATH: catalog_raw,
    }
    full_receipt = commit._draft(
        root_path,
        {"schema_version": OPERATION_SCHEMA, "operation_id": operation_id, "frozen": frozen},
        catalog_raw,
    )
    projection.catalog_for_receipt(
        current_catalog=catalog_raw,
        receipt=full_receipt,
        candidates=candidates,
        task_join=task_join,
        root=root_path,
        frozen=frozen,
    )
    snapshot.verify()
    return snapshot, frozen


def _op_result(envelope: dict[str, Any]) -> dict[str, Any]:
    meta = envelope["frozen"]["revocation_meta"]
    return {
        "producer": PRODUCER,
        "operation_id": envelope["operation_id"],
        "state": envelope["state"],
        "action": meta["action"],
        "target_scope": meta["target_scope"],
        "contract_version": meta["contract_version"],
        "scope_ids": envelope["frozen"]["scope_ids"],
        "applicable_lease_scopes": meta["applicable_lease_scopes"],
        "request_digest": envelope["request_digest"],
        "frozen_digest": envelope["frozen_digest"],
        "policy_revision": envelope["frozen"]["allocations"]["policy_revision"],
        "gate_authority_digest": meta["gate_authority_digest"],
        "resume_ref": journal._operation_ref(envelope["operation_id"]),
        "formal_adoption": False,
        "journal_deletes_source_code": False,
        "automatic_source_code_restoration": False,
        "diagnostics": [],
        **FLAGS,
    }


def _public(function):
    @wraps(function)
    def checked(root, *, operation_id, **kwargs):
        try:
            return function(root, operation_id=operation_id, **kwargs)
        except codec.CodecError as error:
            diagnostic = error.diagnostic
            if diagnostic.entity_id is None and type(operation_id) is str:
                diagnostic = replace(diagnostic, entity_id=operation_id)
            raise codec.CodecError(diagnostic) from error
        except (OSError, KeyError, TypeError, ValueError, RuntimeError) as error:
            _fail(
                codec.ReasonCode.IDENTITY_UNPROVABLE,
                "complete governed a_revocation evidence",
                f"{type(error).__name__}: {error}",
                entity_id=operation_id if type(operation_id) is str else None,
            )

    return checked


def _check_existing_receipt_collision_or_clean_noop(
    root: Path,
    operation_id: str,
    action: str,
    *,
    allow_clean_clone_noop: bool,
) -> bool:
    """Inspect docs/planning/b-route/commits/<operation_id>.json before any pending write."""
    commit_rel = f"docs/planning/b-route/commits/{operation_id}.json"
    commit_path = journal._operation_path(root, commit_rel)
    if not os.path.lexists(commit_path):
        return False
    if not allow_clean_clone_noop or operation_id == "OP-b-route-default-switch-58":
        _fail(
            codec.ReasonCode.CONFLICT,
            "unused governed Story 5.10 operation_id without existing receipt collision",
            commit_rel,
            entity_id=operation_id,
            resume_ref=commit_rel,
        )
    rcpt_raw, rcpt_doc = _read_json(root, commit_rel)
    pol_raw, pol_doc = _read_json(root, POLICY_PATH)
    cat_raw, cat_doc = _read_json(root, CATALOG_PATH)
    assert rcpt_raw is not None and pol_raw is not None and cat_raw is not None
    if not (
        records.validate_record(rcpt_raw, path=commit_rel).ok
        and records.validate_record(pol_raw, path=POLICY_PATH).ok
        and records.validate_record(cat_raw, path=CATALOG_PATH).ok
        and isinstance(rcpt_doc, dict)
        and isinstance(pol_doc, dict)
        and isinstance(cat_doc, dict)
    ):
        _fail(
            codec.ReasonCode.CONFLICT,
            "valid Story 5.10 receipt matching live policy and catalog",
            commit_rel,
            entity_id=operation_id,
            resume_ref=commit_rel,
        )
    pol_dg = codec.raw_digest(pol_raw)
    rcpt_dg = codec.raw_digest(rcpt_raw)
    targets = rcpt_doc.get("targets") or []
    sb = pol_doc.get("switch_boundary") or {}
    head_rref = next(
        (
            sh.get("receipt_ref")
            for sh in (cat_doc.get("scope_heads") or [])
            if isinstance(sh, dict) and sh.get("scope_id") == TARGET_SCOPE
        ),
        None,
    )
    expected_action_state = (
        (
            int(pol_doc.get("policy_revision") or 0) >= 3
            and sb.get("a_write_allowed") is False
            and list(sb.get("allowed_a_operations") or []) == list(REVOKED_ALLOWED_A_OPERATIONS)
        )
        if action == "revoke_a_write_compatibility"
        else (
            int(pol_doc.get("policy_revision") or 0) >= 4
            and sb.get("a_write_allowed") is True
            and list(sb.get("allowed_a_operations") or []) == list(ACTIVE_A_OPERATIONS)
        )
    )
    valid_noop = (
        len(targets) == 1
        and targets[0].get("path") == POLICY_PATH
        and targets[0].get("after_digest") == pol_dg
        and (cat_doc.get("policy_ref") or {}).get("digest") == pol_dg
        and isinstance(head_rref, dict)
        and head_rref.get("path") == commit_rel
        and head_rref.get("digest") == rcpt_dg
        and expected_action_state
    )
    if not valid_noop:
        _fail(
            codec.ReasonCode.CONFLICT,
            "matching Story 5.10 revocation receipt sealing current live policy.v1.json",
            commit_rel,
            entity_id=operation_id,
            resume_ref=commit_rel,
        )
    return True


def _run_prepare_or_reserve(
    root: Path,
    operation_id: str,
    request_raw: bytes,
    *,
    reserve_only: bool = False,
    gate_report: dict[str, Any] | None = None,
    _leases_held: bool = False,
) -> dict[str, Any]:
    root = observability._validate_root(root)
    codec.validate_business_id(operation_id)
    request = journal.validate_operation_request(request_raw)
    _require(
        request.get("schema_version") == REQUEST_SCHEMA and request.get("producer") == PRODUCER,
        REQUEST_SCHEMA,
        request.get("schema_version"),
        codec.ReasonCode.SCHEMA_MISMATCH,
        entity_id=operation_id,
    )
    _require(
        request["operation_id"] == operation_id,
        operation_id,
        request["operation_id"],
        codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )
    inv = journal.operation_inventory(root)
    existing = next((row for row in inv if row["operation_id"] == operation_id), None)
    _require(
        not reserve_only or existing is not None,
        "existing prepared a_revocation operation",
        operation_id,
        codec.ReasonCode.FILE_NOT_FOUND,
        entity_id=operation_id,
    )
    if existing is None:
        _check_existing_receipt_collision_or_clean_noop(
            root, operation_id, request["action"], allow_clean_clone_noop=False,
        )
    else:
        _require(
            existing["schema_version"] == OPERATION_SCHEMA,
            OPERATION_SCHEMA,
            existing["schema_version"],
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        _require(
            existing["request_digest"] == codec.canonical_digest(request),
            "same ID and complete request for a_revocation",
            operation_id,
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        if commit.validate_local(root, existing) is not None:
            return _op_result(existing)
        request = existing["frozen"]["request"]
        request_raw = base64.b64decode(existing["request_raw_base64"], validate=True)

    op_scope.initialize_lock_namespace(root)
    outer_scopes = _revocation_scope_ids(root)
    guard = (
        nullcontext()
        if _leases_held
        else op_scope.business_guard(root, outer_scopes, review_only=True)
    )
    with guard:
        read_op = operation_id if existing is not None else None
        snapshot, frozen = build(
            root,
            request,
            read_operation_id=read_op,
            gate_report=gate_report,
            require_scope_leases=True,
            _leases_already_held=True,
        )
        _require(
            set(frozen["scope_ids"]) <= set(outer_scopes),
            outer_scopes,
            frozen["scope_ids"],
            codec.ReasonCode.INPUT_STALE,
            entity_id=operation_id,
        )
        if existing is not None:
            _require(
                frozen["allocations"] == existing["frozen"]["allocations"]
                and frozen["scope_ids"] == existing["frozen"]["scope_ids"]
                and frozen["targets"] == existing["frozen"]["targets"]
                and frozen["revocation_meta"] == existing["frozen"]["revocation_meta"],
                "unchanged frozen a_revocation operation between prepare and reserve",
                operation_id,
                codec.ReasonCode.INPUT_STALE,
                entity_id=operation_id,
            )
            frozen = existing["frozen"]

        snapshot.verify()
        op_scope._new_pending(root, tuple(frozen["scope_ids"]), operation_id, None)
        for other_active in journal.active_operation_inventory(root):
            other_id = other_active.get("operation_id")
            if other_id != operation_id and (set(other_active["frozen"]["scope_ids"]) & set(outer_scopes)):
                _fail(
                    codec.ReasonCode.PENDING,
                    "nonoverlapping active B-route operation across applicable lease scopes",
                    other_id,
                    entity_id=operation_id,
                    resume_ref=journal._operation_ref(str(other_id)),
                )
        current = journal.operation_inventory(root)
        live_existing = next((row for row in current if row["operation_id"] == operation_id), None)
        _require(
            not reserve_only or live_existing is not None,
            "existing prepared a_revocation operation under lease",
            operation_id,
            codec.ReasonCode.FILE_NOT_FOUND,
            entity_id=operation_id,
        )
        if live_existing is not None:
            _require(
                live_existing["request_digest"] == codec.canonical_digest(request)
                and live_existing["frozen"] == frozen,
                "unchanged persisted a_revocation operation under lease",
                operation_id,
                codec.ReasonCode.CONFLICT,
                entity_id=operation_id,
            )
            new_state = "reserved" if (reserve_only or live_existing["state"] == "reserved") else live_existing["state"]
            value = {**live_existing, "state": new_state}
        else:
            op_scope._new_pending(root, tuple(frozen["scope_ids"]), operation_id, None)
            value = journal.draft_operation(root, request_raw=request_raw, frozen=frozen)

        captured = {
            journal._operation_ref(row["operation_id"]): codec.read_reference_bytes(
                root, journal._operation_ref(row["operation_id"])
            )
            for row in current
        }
        index_rel = journal.OPERATION_STORE + "/pending.json"
        index_path = journal._operation_path(root, index_rel)
        index_raw = index_path.read_bytes() if index_path.exists() else None

        def unchanged():
            snapshot.verify()
            _require(
                all(codec.read_reference_bytes(root, name) == raw for name, raw in captured.items())
                and (index_path.read_bytes() if index_path.exists() else None) == index_raw,
                "same operation/index at short writer boundary",
                operation_id,
                codec.ReasonCode.INPUT_STALE,
                entity_id=operation_id,
            )

        with op_scope.writer_boundary(root, recheck=unchanged):
            if live_existing != value:
                journal._operation_write(root, value, current, verify=False)
        persisted = journal.read_operation(root, operation_id=operation_id)
        _require(
            persisted == value,
            "complete persisted a_revocation operation",
            operation_id,
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        return _op_result(persisted)


@_public
def prepare(
    root: Path | str,
    *,
    operation_id: str,
    request: dict[str, Any] | bytes,
    gate_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    raw = request if type(request) is bytes else projection.serialized(request)
    return _run_prepare_or_reserve(
        Path(root).resolve(), operation_id, raw, reserve_only=False, gate_report=gate_report,
    )


@_public
def reserve(
    root: Path | str,
    *,
    operation_id: str,
    gate_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    root_path = Path(root).resolve()
    envelope = journal.read_operation(root_path, operation_id=operation_id)
    _require(
        envelope["schema_version"] == OPERATION_SCHEMA,
        OPERATION_SCHEMA,
        envelope["schema_version"],
        codec.ReasonCode.SCHEMA_MISMATCH,
        entity_id=operation_id,
    )
    return _run_prepare_or_reserve(
        root_path,
        operation_id,
        base64.b64decode(envelope["request_raw_base64"], validate=True),
        reserve_only=True,
        gate_report=gate_report,
    )


@contextmanager
def commit_context(root: Path, *, operation_id: str):
    """Initial apply admission context for shared _b_route_commit.execute.

    Always re-verifies Story 5.9 A-exit eligibility in real time under shared
    business scope leases at the actual apply boundary (never trusting cached allow).
    """
    root = observability._validate_root(root)
    envelope = journal.read_operation(root, operation_id=operation_id)
    _require(
        envelope["schema_version"] == OPERATION_SCHEMA
        and envelope.get("frozen", {}).get("producer") == PRODUCER
        and envelope["state"] == "reserved",
        "reserved a_revocation operation",
        operation_id,
        codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )
    _reject_source_or_non_policy_targets(envelope["frozen"]["targets"], operation_id=operation_id)
    snapshot, checked_frozen = build(
        root,
        envelope["frozen"]["request"],
        read_operation_id=operation_id,
        gate_report=None,
        require_scope_leases=True,
    )
    _require(
        checked_frozen["allocations"] == envelope["frozen"]["allocations"]
        and checked_frozen["scope_ids"] == envelope["frozen"]["scope_ids"]
        and checked_frozen["targets"] == envelope["frozen"]["targets"]
        and checked_frozen["revocation_meta"] == envelope["frozen"]["revocation_meta"],
        "unchanged reserved a_revocation semantics before apply freeze",
        operation_id,
        codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
    )
    snapshot.verify()
    yield snapshot, envelope


def verify_saved(root: Path, envelope: dict[str, Any]) -> None:
    """Re-verify saved a_revocation operation envelope during unfinished commit/recover."""
    root = observability._validate_root(root)
    journal._operation_validate(root, envelope)
    op_scope._legacy_pending(root, None)
    op_id = envelope.get("operation_id")
    _require(
        envelope["schema_version"] == OPERATION_SCHEMA
        and envelope["frozen"]["producer"] == PRODUCER,
        OPERATION_SCHEMA,
        envelope["schema_version"],
        codec.ReasonCode.SCHEMA_MISMATCH,
        entity_id=op_id,
    )
    _reject_source_or_non_policy_targets(
        envelope["frozen"]["targets"], operation_id=op_id,
    )
    target = envelope["frozen"]["targets"][0]
    live_pol_raw = _read_bytes(root, POLICY_PATH)
    assert live_pol_raw is not None
    live_pol_dg = codec.raw_digest(live_pol_raw)
    _require(
        live_pol_dg in (target["before_raw_digest"], target["after_raw_digest"]),
        [target["before_raw_digest"], target["after_raw_digest"]],
        live_pol_dg,
        codec.ReasonCode.INPUT_STALE,
        entity_id=op_id,
        resume_ref=POLICY_PATH,
    )
    for ref in envelope["frozen"]["authority_refs"]:
        if ref["path"] in (CATALOG_PATH, POLICY_PATH):
            continue
        raw_auth = _read_bytes(root, ref["path"], optional=False)
        assert raw_auth is not None
        _require(
            codec.raw_digest(raw_auth) == ref["raw_digest"],
            ref["raw_digest"],
            codec.raw_digest(raw_auth),
            codec.ReasonCode.INPUT_STALE,
            entity_id=op_id,
            resume_ref=ref["path"],
        )
    if envelope["frozen"]["request"]["action"] == "revoke_a_write_compatibility":
        local_intent = commit.validate_local(root, envelope)
        inflight_before: dict[str, bytes] | None = None
        if local_intent is not None:
            inflight_before = {
                POLICY_PATH: base64.b64decode(local_intent["before_files"][POLICY_PATH], validate=True),
                CATALOG_PATH: base64.b64decode(local_intent["before_files"][CATALOG_PATH], validate=True),
            }
        _verify_live_gate_for_revocation(
            root,
            operation_id=str(op_id),
            request=envelope["frozen"]["request"],
            read_operation_id=str(op_id),
            require_scope_leases=False,
            _inflight_before_candidates=inflight_before,
        )


def verify_observations(
    root: Path,
    envelope: dict[str, Any],
    intent: dict[str, Any],
    *,
    facts,
    published: bool = False,
) -> None:
    """Verify frozen commit.json observations and sealed policy target bytes."""
    from _b_route_commit import _catalog_frame, _classify_target, _decode, _digest, _read, _sealed_targets

    root = Path(root).absolute()
    _require(
        intent["policy_identity"] == review.policy_identity(),
        "same reviewed a_revocation rules",
        "policy changed",
        codec.ReasonCode.INPUT_STALE,
    )
    sealed = _sealed_targets(intent)
    permitted = {
        str(root / path): (
            {row["after_digest"]} if published else {row["before_digest"], row["after_digest"]}
        )
        for path, row in sealed.items()
    }
    permitted[str(root / records.CATALOG_PATH)] = {_digest(_decode(intent["catalog_before"]))}
    if intent["catalog_after"] is not None:
        permitted[str(root / records.CATALOG_PATH)].add(_digest(_decode(intent["catalog_after"])))

    for name, expected in intent["files"].items():
        if name == str(root / records.CATALOG_PATH):
            continue
        obs_path = Path(name)
        journal._operation_no_reparse(obs_path)
        rel = obs_path.resolve().relative_to(root.resolve()).as_posix()
        actual = _digest(_read(root, rel, optional=True))
        _require(
            actual in permitted.get(name, {expected}),
            "unchanged a_revocation input or exact sealed policy target image",
            rel,
            codec.ReasonCode.INPUT_STALE,
        )
        facts.file(name, actual)

    for ref in envelope["frozen"]["authority_refs"]:
        if ref["path"] == records.CATALOG_PATH:
            continue
        actual = _digest(_read(root, ref["path"], optional=False))
        key = str(root / ref["path"])
        _require(
            actual in permitted.get(key, {ref["raw_digest"]}),
            ref["raw_digest"],
            ref["path"],
            codec.ReasonCode.INPUT_STALE,
        )
        facts.file(key, actual)

    for target in envelope["frozen"]["targets"]:
        checked = _classify_target(root, target, sealed=sealed)
        if published:
            _require(
                checked["state"] == "after",
                "policy target in after state once published",
                target["path"],
                codec.ReasonCode.CONFLICT,
            )
        facts.file(str(root / target["path"]), checked["actual_raw_digest"])

    actual_catalog = _read(root, records.CATALOG_PATH)
    expected_catalog = _decode(intent["catalog_after"]) if published else _decode(intent["catalog_before"])
    if actual_catalog != expected_catalog and (published or actual_catalog != _decode(intent["catalog_after"])):
        _require(
            _catalog_frame(root, envelope, actual_catalog, intent["before_files"])
            == _catalog_frame(root, envelope, expected_catalog, intent["before_files"]),
            "unchanged affected policy catalog scope after unrelated publication",
            records.CATALOG_PATH,
            codec.ReasonCode.INPUT_STALE,
        )
    _require(
        _catalog_frame(
            root,
            envelope,
            _decode(intent["catalog_before"]),
            intent["before_files"],
            origins_raw=_decode(intent["origins_before"]),
        )
        == intent["catalog_frame"],
        "exact original catalog before frame",
        envelope["operation_id"],
        codec.ReasonCode.CONFLICT,
    )
    facts.file(str(root / records.CATALOG_PATH), _digest(actual_catalog))


def _pick_sample_legacy_a_task_id(root: Path) -> int | None:
    """Find a historical legacy-A task ID (present in Taskmaster master, absent from B origins)."""
    try:
        _, m_doc = _read_json(root, a_exit_gate.TRIPLET["master"], optional=True)
        _, o_doc = _read_json(root, ORIGINS_PATH, optional=True)
        if not isinstance(m_doc, dict) or not isinstance(o_doc, dict):
            return None
        b_ids = {
            r["task_id"]
            for r in (o_doc.get("tasks") or [])
            if isinstance(r, dict) and type(r.get("task_id")) is int
        }
        master_ids = sorted(
            r["id"]
            for r in ((m_doc.get("master") or {}).get("tasks") or [])
            if isinstance(r, dict) and type(r.get("id")) is int
        )
        # Prefer Task 128 if it is still a legacy-A task (proven frozen-A baseline).
        if 128 in master_ids and 128 not in b_ids:
            return 128
        for tid in master_ids:
            if tid not in b_ids:
                return tid
    except (codec.CodecError, OSError, ValueError):
        return None
    return None


def _expected_historical_task_ids_from_governance(
    root_path: Path,
    pol_doc: dict[str, Any],
    orig_doc: dict[str, Any],
) -> tuple[bool, set[int], bool]:
    """Verify frozen_a_refs & frozen_legacy_refs and collect expected historical task IDs + archive presence."""
    frozen_a_refs = pol_doc.get("frozen_a_refs")
    frozen_legacy_refs = orig_doc.get("frozen_legacy_refs")
    if not isinstance(frozen_a_refs, list) or not frozen_a_refs or not isinstance(frozen_legacy_refs, list) or not frozen_legacy_refs:
        return False, set(), False
    expected_ids: set[int] = set()
    snapshot_files_seen = 0
    snapshot_archives_complete = True
    for ref_group in (frozen_a_refs, frozen_legacy_refs):
        for fref in ref_group:
            if not isinstance(fref, dict) or not isinstance(fref.get("files"), list) or not fref["files"]:
                return False, set(), False
            owner = fref.get("owner")
            for fentry in fref["files"]:
                fpath = fentry.get("path") if isinstance(fentry, dict) else None
                fdg = fentry.get("raw_digest") if isinstance(fentry, dict) else None
                if type(fpath) is not str or type(fdg) is not str:
                    return False, set(), False
                is_log = fpath.startswith("logs/")
                fraw = _read_bytes(root_path, fpath, optional=is_log)
                if fraw is None:
                    if not is_log:
                        return False, set(), False
                    if owner == "frozen_a_inventory":
                        snapshot_archives_complete = False
                    continue
                if codec.raw_digest(fraw) != fdg:
                    return False, set(), False
                if fpath.endswith(".json"):
                    fdoc = codec.strict_json_loads(fraw)
                    if not isinstance(fdoc, dict):
                        return False, set(), False
                    for key in ("task_ids", "included_task_ids"):
                        vals = fdoc.get(key)
                        if isinstance(vals, list):
                            for v in vals:
                                if type(v) is int and v >= 1:
                                    expected_ids.add(v)
                    if owner == "frozen_a_inventory":
                        snapshot_files_seen += 1
                        for trow in fdoc.get("tasks") or []:
                            if isinstance(trow, dict) and type(trow.get("task_id")) is int:
                                expected_ids.add(trow["task_id"])
                        for crow in ((fdoc.get("frozen_a") or {}).get("candidates") or []):
                            if isinstance(crow, dict) and type(crow.get("task_id")) is int:
                                expected_ids.add(crow["task_id"])
                        snap_dir = (root_path / fpath).parent
                        if not (snap_dir / "inventory.json").is_file() or not (snap_dir / "raw").is_dir():
                            snapshot_archives_complete = False
    return True, expected_ids, (snapshot_files_seen > 0 and snapshot_archives_complete)


def _verify_historical_origin_readonly(
    root_path: Path,
    sample_tid: int,
    *,
    post_code_cleanup: bool = False,
    expect_revoked_policy: bool = False,
) -> dict[str, Any]:
    """Read-only verification of historical origin/triplet/authority records (with or without raw/*.bin archive)."""
    pol_raw, pol_doc = _read_json(root_path, POLICY_PATH)
    orig_raw, orig_doc = _read_json(root_path, ORIGINS_PATH)
    cat_raw, _ = _read_json(root_path, CATALOG_PATH)
    _, m_doc = _read_json(root_path, a_exit_gate.TRIPLET["master"])
    _, b_doc = _read_json(root_path, a_exit_gate.TRIPLET["back"])
    _, g_doc = _read_json(root_path, a_exit_gate.TRIPLET["gameplay"])
    if (
        pol_raw is None
        or orig_raw is None
        or cat_raw is None
        or not isinstance(m_doc, dict)
        or not isinstance(b_doc, list)
        or not isinstance(g_doc, list)
    ):
        return {"ok": False, "route": "blocked", "a_write_allowed": None, "allowed_a_operations": None}
    if not (
        records.validate_record(pol_raw, path=POLICY_PATH).ok
        and records.validate_record(orig_raw, path=ORIGINS_PATH).ok
        and records.validate_record(cat_raw, path=CATALOG_PATH).ok
        and isinstance(pol_doc, dict)
        and isinstance(orig_doc, dict)
    ):
        return {"ok": False, "route": "blocked", "a_write_allowed": None, "allowed_a_operations": None}
    try:
        master_by_id, _ = records.TaskJoinContext(master=m_doc, back=b_doc, gameplay=g_doc).indexes()
    except codec.CodecError:
        return {"ok": False, "route": "blocked", "a_write_allowed": None, "allowed_a_operations": None}
    mapped_view_tids = {
        row["taskmaster_id"]
        for row in (*b_doc, *g_doc)
        if isinstance(row, dict) and type(row.get("taskmaster_id")) is int
    }
    if sample_tid not in master_by_id or sample_tid not in mapped_view_tids:
        return {"ok": False, "route": "blocked", "a_write_allowed": None, "allowed_a_operations": None}
    refs_ok, expected_hist_ids, has_full_prot_archive = _expected_historical_task_ids_from_governance(
        root_path, pol_doc, orig_doc,
    )
    if not refs_ok:
        return {"ok": False, "route": "blocked", "a_write_allowed": None, "allowed_a_operations": None}
    if any(tid not in master_by_id or tid not in mapped_view_tids for tid in expected_hist_ids):
        return {"ok": False, "route": "blocked", "a_write_allowed": None, "allowed_a_operations": None}

    sb = pol_doc.get("switch_boundary") or {}
    a_write_allowed = sb.get("a_write_allowed")
    allowed_ops = list(sb.get("allowed_a_operations") or [])
    if expect_revoked_policy and not (
        a_write_allowed is False and allowed_ops == list(REVOKED_ALLOWED_A_OPERATIONS)
    ):
        return {
            "ok": False,
            "route": "blocked",
            "a_write_allowed": a_write_allowed,
            "allowed_a_operations": allowed_ops,
        }
    for auth_ref in sb.get("authority_refs") or []:
        if not isinstance(auth_ref, dict):
            return {"ok": False, "route": "blocked", "a_write_allowed": a_write_allowed, "allowed_a_operations": allowed_ops}
        for fentry in auth_ref.get("files") or []:
            fpath = fentry.get("path") if isinstance(fentry, dict) else None
            fdg = fentry.get("raw_digest") if isinstance(fentry, dict) else None
            if type(fpath) is not str or type(fdg) is not str:
                return {"ok": False, "route": "blocked", "a_write_allowed": a_write_allowed, "allowed_a_operations": allowed_ops}
            fraw = _read_bytes(root_path, fpath, optional=fpath.startswith("logs/"))
            if fraw is not None and codec.raw_digest(fraw) != fdg:
                return {"ok": False, "route": "blocked", "a_write_allowed": a_write_allowed, "allowed_a_operations": allowed_ops}
            if fraw is None and not fpath.startswith("logs/"):
                return {"ok": False, "route": "blocked", "a_write_allowed": a_write_allowed, "allowed_a_operations": allowed_ops}

    if not post_code_cleanup and has_full_prot_archive:
        orig_ro = task_resolver.resolve_task_origin(root_path, sample_tid, operation="resume-task")
        fab = orig_ro.get("frozen_a_boundary") or {}
        ro_ok = bool(
            orig_ro.get("ok")
            and orig_ro.get("route") in ("A", "B")
            and (not expect_revoked_policy or orig_ro.get("route") == "B" or fab.get("a_write_allowed") is False)
        )
        return {
            "ok": ro_ok,
            "route": orig_ro.get("route"),
            "a_write_allowed": fab.get("a_write_allowed") if orig_ro.get("route") == "A" else a_write_allowed,
            "allowed_a_operations": fab.get("allowed_a_operations") if orig_ro.get("route") == "A" else allowed_ops,
        }
    b_ids = {
        r["task_id"]
        for r in (orig_doc.get("tasks") or [])
        if isinstance(r, dict) and type(r.get("task_id")) is int
    }
    return {
        "ok": True,
        "route": "B" if sample_tid in b_ids else "A",
        "a_write_allowed": a_write_allowed,
        "allowed_a_operations": allowed_ops,
    }


def verify_post_revocation_enforcement(
    root: Path | str,
    *,
    legacy_a_task_id: int | None = None,
    b_task_id: int = 134,
) -> dict[str, Any]:
    """Read-only verification that all real write entrypoints reject A writes while keeping B & historical reads intact."""
    root_path = observability._validate_root(root)
    before_snap = _protected_state_snapshot(root_path)
    sample_a = legacy_a_task_id if legacy_a_task_id is not None else _pick_sample_legacy_a_task_id(root_path)
    checks: dict[str, Any] = {}
    diagnostics: list[dict[str, Any]] = []

    if sample_a is None:
        diagnostics.append(_diag(
            codec.ReasonCode.UNKNOWN_ENTITY,
            codec.Stage.BUNDLE,
            "legacy_a_sample_task",
            "existing legacy-A historical task ID",
            None,
            ORIGINS_PATH,
        ))
        return {
            "ok": False,
            "legacy_a_task_id": None,
            "b_task_id": b_task_id,
            "checks": checks,
            "diagnostics": diagnostics,
            "protected_files_unchanged": _protected_state_snapshot(root_path) == before_snap,
        }

    # 1. Task origin resolver rejects write ops with explicit a_write_allowed=False while read-only aliases stay readable.
    orig_write = task_resolver.resolve_task_origin(root_path, sample_a, operation="run-single-task-chapter6")
    orig_impl = task_resolver.resolve_task_origin(root_path, sample_a, operation="implement")
    orig_resume_alias = task_resolver.resolve_task_origin(root_path, sample_a, operation="resume")
    orig_route_alias = task_resolver.resolve_task_origin(root_path, sample_a, operation="route")
    impl_diags = list(orig_impl.get("diagnostics") or [])
    explicit_revoked = any(
        isinstance(d, dict)
        and isinstance(d.get("actual"), dict)
        and d["actual"].get("a_write_allowed") is False
        for d in impl_diags
    )
    def _ro_alias_not_revocation_blocked(res_obj: dict[str, Any]) -> bool:
        if res_obj.get("ok") and res_obj.get("route") == "A":
            return True
        diags = list(res_obj.get("diagnostics") or [])
        return bool(diags) and all(d.get("reason_code") != codec.ReasonCode.CONFLICT.value for d in diags if isinstance(d, dict))

    checks["task_resolver_rejects_a_write"] = {
        "ok": (
            (not orig_write.get("ok"))
            and orig_write.get("route") == "blocked"
            and orig_write.get("route_required") == "B"
            and _ro_alias_not_revocation_blocked(orig_resume_alias)
            and _ro_alias_not_revocation_blocked(orig_route_alias)
        ),
        "route": orig_write.get("route"),
        "route_required": orig_write.get("route_required"),
    }
    checks["task_resolver_explicit_a_write_allowed_false"] = {
        "ok": (not orig_impl.get("ok")) and orig_impl.get("route") == "blocked" and explicit_revoked,
        "route": orig_impl.get("route"),
        "explicit_a_write_allowed_false": explicit_revoked,
    }

    # 2. Chapter 6 unified gate & status write guard reject A write execution (including operation=None).
    gate_write = ch6_gate.evaluate_chapter6_gate(root_path, sample_a, operation="run-single-task-chapter6")
    gate_none = ch6_gate.evaluate_chapter6_gate(root_path, sample_a, operation=None)
    status_guard_blocked = False
    try:
        ch6_gate.validate_taskmaster_status_write_guard(root_path, sample_a, "done")
    except codec.CodecError as sg_err:
        status_guard_blocked = sg_err.diagnostic.reason_code == codec.ReasonCode.CONFLICT
    checks["chapter6_gate_rejects_a_write"] = {
        "ok": (
            (not gate_write.get("execution_allowed"))
            and gate_write.get("route") == "blocked"
            and (not gate_none.get("execution_allowed"))
            and gate_none.get("route") == "blocked"
            and status_guard_blocked
        ),
        "route": gate_write.get("route"),
        "reason": gate_write.get("reason"),
        "status_write_guard_blocked": status_guard_blocked,
    }

    # 3. Entrypoint parity (page trigger) rejects A write execution.
    parity_write = entrypoint_parity.handle_page_b_route_trigger(
        root_path,
        {"action": "execute", "task_id": sample_a, "operation": "run-single-task-chapter6"},
    )
    checks["entrypoint_parity_rejects_a_write"] = {
        "ok": (not parity_write.get("execution_allowed")) and parity_write.get("route") == "blocked",
        "route": parity_write.get("route"),
        "reason": parity_write.get("reason"),
    }

    # 4. Planning page execute rejects A write execution.
    page_write = planning_page.execute_planning_page_action(
        root_path,
        {"action": "chapter6", "sub_action": "execute", "task_id": sample_a},
    )
    page_delegate = page_write.get("result") if isinstance(page_write.get("result"), dict) else {}
    page_blocked = (not page_write.get("ok")) or (not page_delegate.get("execution_allowed", False))
    checks["planning_page_rejects_a_write"] = {
        "ok": page_blocked,
        "page_ok": page_write.get("ok"),
        "delegate_route": page_delegate.get("route"),
    }

    # 5. Historical read-only inspection stays intact for legacy A task and Knowledge projection.
    checks["historical_readonly_origin_preserved"] = _verify_historical_origin_readonly(
        root_path, sample_a, post_code_cleanup=False, expect_revoked_policy=True,
    )
    proj = knowledge_projection.build_b_route_knowledge_projection(
        root_path, mode="workspace_preview", compute_impact=False,
    )
    checks["historical_knowledge_projection_preserved"] = {
        "ok": bool(proj.get("ok")),
        "schema_version": proj.get("schema_version"),
    }

    # 6. B-origin task remains unaffected and routed to B.
    orig_b = task_resolver.resolve_task_origin(root_path, b_task_id, operation="run-single-task-chapter6")
    checks["b_origin_preserved"] = {
        "ok": bool(orig_b.get("ok") and orig_b.get("route") == "B"),
        "task_id": b_task_id,
        "route": orig_b.get("route"),
    }

    unchanged = _protected_state_snapshot(root_path) == before_snap
    for name, item in checks.items():
        if not item.get("ok"):
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.BUNDLE,
                name,
                "post-revocation enforcement check passed",
                item,
                POLICY_PATH,
            ))

    return {
        "ok": all(bool(item.get("ok")) for item in checks.values()) and unchanged,
        "legacy_a_task_id": sample_a,
        "b_task_id": b_task_id,
        "checks": checks,
        "protected_files_unchanged": unchanged,
        "diagnostics": diagnostics,
    }


def _audit_legacy_write_code_cleanup(root: Path) -> dict[str, Any]:
    """Read-only check whether normal reviewed code cleanup removed active legacy-A write shims."""
    remaining_shims: list[dict[str, str]] = []
    invalid_targets: list[dict[str, str]] = []
    checked_targets = 0
    for item in LEGACY_A_WRITE_COMPAT_AUDIT_TARGETS:
        rel = item["path"]
        try:
            raw = _read_bytes(root, rel, optional=False)
            assert raw is not None
        except (codec.CodecError, OSError, AssertionError):
            invalid_targets.append({"id": item["id"], "path": rel, "error": "missing_or_unreadable"})
            continue
        try:
            text = raw.decode("utf-8")
            ast.parse(text, filename=rel)
        except (UnicodeDecodeError, SyntaxError) as exc:
            invalid_targets.append({
                "id": item["id"],
                "path": rel,
                "error": f"invalid_python_syntax:{type(exc).__name__}",
            })
            continue
        checked_targets += 1
        if item["token"] in text:
            remaining_shims.append({
                "id": item["id"],
                "path": rel,
                "token": item["token"],
                "description": item["description"],
            })
    return {
        "verified": (
            len(remaining_shims) == 0
            and len(invalid_targets) == 0
            and checked_targets == len(LEGACY_A_WRITE_COMPAT_AUDIT_TARGETS)
        ),
        "checked_target_count": checked_targets,
        "remaining_legacy_write_shims": remaining_shims,
        "invalid_or_missing_targets": invalid_targets,
    }


def evaluate_story_5_10_completion(
    root: Path | str,
    *,
    sample_legacy_a_task_id: int | None = None,
) -> dict[str, Any]:
    """AC-6 3-requirement completion truth gate for Story 5.10.

    Requires ALL THREE live requirements to be genuinely true:
      1. policy_revocation_committed (`a_write_allowed == False` published in catalog.v1.json)
      2. legacy_write_code_cleanup_verified (zero remaining legacy-A write compatibility shims)
      3. historical_read_access_verified (read-only historical records/evidence intact)
    Story 5.9 gate pass NEVER substitutes for Story 5.10 completion.
    """
    root_path = observability._validate_root(root)
    diagnostics: list[dict[str, Any]] = []

    # Requirement 1: Governed policy revocation committed & published in catalog.v1.json.
    req1_ok = False
    policy_detail: dict[str, Any] = {
        "policy_revision": None,
        "default_route": None,
        "a_write_allowed": None,
        "allowed_a_operations": [],
        "catalog_policy_ref_matches": False,
        "policy_head_receipt_seals_policy": False,
    }
    try:
        pol_raw, pol_doc = _read_json(root_path, POLICY_PATH)
        cat_raw, cat_doc = _read_json(root_path, CATALOG_PATH)
        assert pol_raw is not None and cat_raw is not None
        pol_vr = records.validate_record(pol_raw, path=POLICY_PATH)
        cat_vr = records.validate_record(cat_raw, path=CATALOG_PATH)
        if pol_vr.ok and cat_vr.ok and isinstance(pol_doc, dict) and isinstance(cat_doc, dict):
            sb = pol_doc.get("switch_boundary") or {}
            pol_dg = codec.raw_digest(pol_raw)
            pref = cat_doc.get("policy_ref") or {}
            pref_matches = isinstance(pref, dict) and pref.get("digest") == pol_dg
            head_receipt_ok = False
            for head in cat_doc.get("scope_heads") or []:
                if isinstance(head, dict) and head.get("scope_id") == TARGET_SCOPE:
                    rref = head.get("receipt_ref") or {}
                    rpath = rref.get("path")
                    if type(rpath) is str:
                        rraw, rdoc = _read_json(root_path, rpath, optional=True)
                        if (
                            rraw is not None
                            and codec.raw_digest(rraw) == rref.get("digest")
                            and isinstance(rdoc, dict)
                            and any(
                                isinstance(t, dict)
                                and t.get("path") == POLICY_PATH
                                and t.get("after_digest") == pol_dg
                                for t in (rdoc.get("targets") or [])
                            )
                        ):
                            head_receipt_ok = True
            policy_detail = {
                "policy_revision": pol_doc.get("policy_revision"),
                "default_route": sb.get("default_route"),
                "a_write_allowed": sb.get("a_write_allowed"),
                "allowed_a_operations": list(sb.get("allowed_a_operations") or []),
                "catalog_policy_ref_matches": pref_matches,
                "policy_head_receipt_seals_policy": head_receipt_ok,
            }
            req1_ok = bool(
                sb.get("default_route") == "B"
                and sb.get("a_write_allowed") is False
                and list(sb.get("allowed_a_operations") or []) == list(REVOKED_ALLOWED_A_OPERATIONS)
                and pref_matches
                and head_receipt_ok
            )
    except (codec.CodecError, OSError, ValueError) as exc:
        diagnostics.append(_diag(
            codec.ReasonCode.IDENTITY_UNPROVABLE,
            codec.Stage.BUNDLE,
            "policy_revocation_committed",
            "valid committed policy.v1.json and catalog.v1.json",
            str(exc)[:200],
            POLICY_PATH,
        ))

    # Requirement 2: Reviewed legacy-A write compatibility code cleanup verified.
    code_cleanup = _audit_legacy_write_code_cleanup(root_path)
    req2_ok = bool(code_cleanup["verified"])

    # Requirement 3: Historical read-only access verified intact.
    req3_ok = False
    hist_detail: dict[str, Any] = {
        "knowledge_projection_ok": False,
        "origins_readable": False,
        "historical_origin_readable": False,
        "sample_task_id": None,
    }
    try:
        _, p_doc = _read_json(root_path, POLICY_PATH)
        _, o_doc = _read_json(root_path, ORIGINS_PATH)
        hist_detail["origins_readable"] = isinstance(o_doc, dict)
        proj = knowledge_projection.build_b_route_knowledge_projection(
            root_path, mode="workspace_preview", compute_impact=False,
        )
        hist_detail["knowledge_projection_ok"] = bool(proj.get("ok"))
        sample_tid = sample_legacy_a_task_id if sample_legacy_a_task_id is not None else _pick_sample_legacy_a_task_id(root_path)
        if sample_tid is None and isinstance(p_doc, dict) and isinstance(o_doc, dict):
            refs_ok, expected_hist_ids, _ = _expected_historical_task_ids_from_governance(root_path, p_doc, o_doc)
            b_ids = {
                r["task_id"]
                for r in (o_doc.get("tasks") or [])
                if isinstance(r, dict) and type(r.get("task_id")) is int
            }
            if refs_ok and expected_hist_ids and expected_hist_ids <= b_ids:
                sample_tid = sorted(expected_hist_ids)[0]
        hist_detail["sample_task_id"] = sample_tid
        if sample_tid is not None:
            ro_check = _verify_historical_origin_readonly(
                root_path, sample_tid, post_code_cleanup=req2_ok, expect_revoked_policy=False,
            )
            hist_detail["historical_origin_readable"] = bool(ro_check.get("ok"))
        else:
            hist_detail["historical_origin_readable"] = False
        req3_ok = bool(
            hist_detail["origins_readable"]
            and hist_detail["knowledge_projection_ok"]
            and hist_detail["historical_origin_readable"]
        )
    except (codec.CodecError, OSError, ValueError) as exc:
        diagnostics.append(_diag(
            codec.ReasonCode.READ_ERROR,
            codec.Stage.BUNDLE,
            "historical_read_access_verified",
            "intact read-only historical record and evidence access",
            str(exc)[:200],
            CATALOG_PATH,
        ))

    incomplete: list[str] = []
    if not req1_ok:
        incomplete.append("policy_revocation_committed")
    if not req2_ok:
        incomplete.append("legacy_write_code_cleanup_verified")
    if not req3_ok:
        incomplete.append("historical_read_access_verified")

    completed = bool(req1_ok and req2_ok and req3_ok)
    return {
        "schema_version": COMPLETION_SCHEMA,
        "ok": True,
        "story_5_10_completed": completed,
        "a_write_compatibility_retired": completed,
        "epic_5_can_close": completed,
        "story_5_10_status": "done" if completed else "blocked",
        "gate_5_9_pass_substitutes_for_5_10": False,
        "requirements": {
            "policy_revocation_committed": {
                "satisfied": req1_ok,
                "detail": policy_detail,
            },
            "legacy_write_code_cleanup_verified": {
                "satisfied": req2_ok,
                "detail": code_cleanup,
            },
            "historical_read_access_verified": {
                "satisfied": req3_ok,
                "detail": hist_detail,
            },
        },
        "incomplete_requirements": incomplete,
        "diagnostics": diagnostics,
    }


def _check_sprint_status_bounded(root: Path) -> dict[str, Any]:
    raw = _read_bytes(root, SPRINT_STATUS_PATH, optional=True)
    if raw is None:
        return {"present": False, "story_5_10_blocked": True, "epic_5_in_progress": True}
    text = raw.decode("utf-8", errors="replace")
    s510_blocked = False
    epic5_in_progress = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("5-10-在条件成熟后实际撤权并清理a写入兼容:"):
            s510_blocked = stripped.split(":", 1)[1].strip() == "blocked"
        elif stripped.startswith("epic-5:"):
            epic5_in_progress = stripped.split(":", 1)[1].strip() == "in-progress"
    return {
        "present": True,
        "story_5_10_blocked": s510_blocked,
        "epic_5_in_progress": epic5_in_progress,
    }


def inspect_a_revocation(
    root: Path | str,
    *,
    prior_eligibility: dict[str, Any] | str | Path | None = None,
    require_scope_leases: bool = False,
) -> dict[str, Any]:
    """Strictly read-only inspection of Story 5.9 gate, live policy, and Story 5.10 completion truth."""
    root_path = observability._validate_root(root)
    before_snap = _protected_state_snapshot(root_path)
    gate = a_exit_gate.evaluate_a_exit_eligibility(
        root_path,
        prior_eligibility=prior_eligibility,
        require_scope_leases=require_scope_leases,
    )
    completion = evaluate_story_5_10_completion(root_path)
    sprint_check = _check_sprint_status_bounded(root_path)
    after_snap = _protected_state_snapshot(root_path)

    elig_status = gate.get("eligibility_status")
    pol_detail = completion["requirements"]["policy_revocation_committed"]["detail"]
    if completion["story_5_10_completed"]:
        rev_status = "retired_complete"
    elif completion["requirements"]["policy_revocation_committed"]["satisfied"]:
        rev_status = "policy_revoked_code_cleanup_pending"
    elif gate.get("lock_contended"):
        rev_status = "locked"
    elif elig_status == "stale":
        rev_status = "stale"
    elif elig_status == "allowed":
        rev_status = "eligible_for_governed_revocation"
    else:
        rev_status = "blocked_prerequisites_unmet"

    invariants = {
        **STATIC_SAFETY_INVARIANTS,
        "read_only": True,
        "default_b_enabled": bool(gate.get("default_b_enabled")),
        "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
        "protected_files_unchanged": before_snap == after_snap,
    }
    return {
        "schema_version": REPORT_SCHEMA,
        "mode": "inspect",
        "ok": before_snap == after_snap,
        "revocation_status": rev_status,
        "applied": False,
        "published": False,
        "noop": False,
        "reason_code": gate.get("reason_code"),
        "eligibility_status": elig_status,
        "gate_allowed": bool(gate.get("allowed")),
        "lock_contended": bool(gate.get("lock_contended")),
        "default_b_enabled": bool(gate.get("default_b_enabled")),
        "bounded_live_a_preserved": bool(pol_detail.get("a_write_allowed") is True and pol_detail.get("default_route") == "B"),
        "code_deleted": False,
        "story_5_10_completed": bool(completion["story_5_10_completed"]),
        "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
        "story_5_10_status": completion["story_5_10_status"],
        "gate_authority_digest": gate.get("authority_digest"),
        "unmet_conditions": list(gate.get("unmet_conditions") or []),
        "story_5_10_handoff": deepcopy(gate.get("story_5_10_handoff")),
        "completion_truth": completion,
        "sprint_status_check": sprint_check,
        "diagnostics": list(gate.get("diagnostics") or []) + list(completion.get("diagnostics") or []),
        "invariants": invariants,
    }


def verify_bounded_block(
    root: Path | str,
    *,
    require_scope_leases: bool = True,
    inspected: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Strictly read-only verifier proving live repo bounded block (zero revocation, zero code deletion, default B intact)."""
    root_path = observability._validate_root(root)
    if inspected is None:
        inspected = inspect_a_revocation(root_path, require_scope_leases=require_scope_leases)
    completion = inspected["completion_truth"]
    pol_detail = completion["requirements"]["policy_revocation_committed"]["detail"]
    sprint_check = inspected["sprint_status_check"]

    checks = {
        "gate_5_9_not_allowed": (not inspected["gate_allowed"]) and inspected["eligibility_status"] in ("blocked", "unknown"),
        "default_route_b_intact": pol_detail.get("default_route") == "B" and inspected["default_b_enabled"] is True,
        "live_a_write_not_revoked": pol_detail.get("a_write_allowed") is True,
        "completion_truth_blocked": (
            completion["story_5_10_completed"] is False
            and completion["a_write_compatibility_retired"] is False
            and completion["story_5_10_status"] == "blocked"
        ),
        "sprint_status_5_10_blocked": (not sprint_check["present"]) or (
            sprint_check["story_5_10_blocked"] and sprint_check["epic_5_in_progress"]
        ),
        "protected_files_unchanged": inspected["invariants"]["protected_files_unchanged"],
        "unmet_conditions_listed": len(inspected["unmet_conditions"]) > 0,
    }
    diags = list(inspected["diagnostics"])
    for key, passed in checks.items():
        if not passed:
            diags.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.BUNDLE,
                key,
                True,
                False,
                POLICY_PATH,
            ))
    all_ok = all(checks.values())
    return {
        **inspected,
        "mode": "verify_bounded_block",
        "ok": all_ok,
        "bounded_block_verified": all_ok,
        "checks": checks,
        "diagnostics": diags,
    }


def apply_a_revocation(
    root: Path | str,
    *,
    operation_id: str = DEFAULT_OPERATION_ID,
    action: str = "revoke_a_write_compatibility",
    prior_eligibility: dict[str, Any] | str | Path | None = None,
    compensates: dict[str, Any] | None = None,
    compensates_operation_id: str | None = None,
    extra_targets: list[Any] | None = None,
) -> dict[str, Any]:
    """Apply governed policy revocation or policy-only compensation under real-time 5.9 gate + shared leases."""
    root_path = observability._validate_root(root)
    codec.validate_business_id(operation_id)
    _reject_source_or_non_policy_targets(extra_targets, operation_id=operation_id)
    before_pointers = _pointer_snapshot(root_path)

    # 1. Cross-type collision & idempotent/interrupted operation handling BEFORE any pending write.
    inv = journal.operation_inventory(root_path)
    existing = next((row for row in inv if row["operation_id"] == operation_id), None)
    if existing is not None:
        _require(
            existing.get("schema_version") == OPERATION_SCHEMA
            and existing.get("frozen", {}).get("producer") == PRODUCER
            and existing.get("frozen", {}).get("request", {}).get("action") == action,
            {"schema_version": OPERATION_SCHEMA, "producer": PRODUCER, "action": action},
            {
                "schema_version": existing.get("schema_version"),
                "producer": existing.get("frozen", {}).get("producer"),
                "action": existing.get("frozen", {}).get("request", {}).get("action"),
            },
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        local_intent = commit.validate_local(root_path, existing)
        if local_intent is not None and commit.terminal_valid(root_path, existing, local_intent):
            live_pol_raw = _read_bytes(root_path, POLICY_PATH)
            expected_after_dg = existing["frozen"]["targets"][0]["after_raw_digest"]
            _require(
                live_pol_raw is not None and codec.raw_digest(live_pol_raw) == expected_after_dg,
                expected_after_dg,
                codec.raw_digest(live_pol_raw) if live_pol_raw is not None else None,
                codec.ReasonCode.CONFLICT,
                entity_id=operation_id,
                resume_ref=POLICY_PATH,
            )
            rec = commit.recover(root_path, operation_id=operation_id)
            completion = evaluate_story_5_10_completion(root_path)
            return {
                "schema_version": REPORT_SCHEMA,
                "mode": "apply",
                "ok": True,
                "action": action,
                "operation_id": operation_id,
                "revocation_status": "committed_noop",
                "applied": True,
                "published": bool(rec.get("published")),
                "noop": True,
                "reason_code": codec.ReasonCode.OK.value,
                "story_5_10_completed": bool(completion["story_5_10_completed"]),
                "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
                "story_5_10_status": completion["story_5_10_status"],
                "completion_truth": completion,
                "commit_result": rec,
                "diagnostics": [],
                "invariants": {
                    **STATIC_SAFETY_INVARIANTS,
                    "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
                    "publish_pointer_mutated": _pointer_snapshot(root_path) != before_pointers,
                },
            }
        if existing["state"] == "prepared":
            reserve(root_path, operation_id=operation_id)
        rec = commit.recover(root_path, operation_id=operation_id)
        completion = evaluate_story_5_10_completion(root_path)
        return {
            "schema_version": REPORT_SCHEMA,
            "mode": "apply",
            "ok": True,
            "action": action,
            "operation_id": operation_id,
            "revocation_status": (
                "policy_revoked_committed" if action == "revoke_a_write_compatibility" else "policy_compensation_committed"
            ),
            "applied": True,
            "published": bool(rec.get("published")),
            "noop": bool(rec.get("noop")),
            "reason_code": codec.ReasonCode.OK.value,
            "receipt_path": f"docs/planning/b-route/commits/{operation_id}.json",
            "commit_result": rec,
            "story_5_10_completed": bool(completion["story_5_10_completed"]),
            "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
            "story_5_10_status": completion["story_5_10_status"],
            "completion_truth": completion,
            "diagnostics": [],
            "invariants": {
                **STATIC_SAFETY_INVARIANTS,
                "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
                "publish_pointer_mutated": _pointer_snapshot(root_path) != before_pointers,
            },
        }

    if _check_existing_receipt_collision_or_clean_noop(
        root_path, operation_id, action, allow_clean_clone_noop=True,
    ):
        completion = evaluate_story_5_10_completion(root_path)
        return {
            "schema_version": REPORT_SCHEMA,
            "mode": "apply",
            "ok": True,
            "action": action,
            "operation_id": operation_id,
            "revocation_status": "committed_noop",
            "applied": True,
            "published": True,
            "noop": True,
            "reason_code": codec.ReasonCode.OK.value,
            "receipt_path": f"docs/planning/b-route/commits/{operation_id}.json",
            "story_5_10_completed": bool(completion["story_5_10_completed"]),
            "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
            "story_5_10_status": completion["story_5_10_status"],
            "completion_truth": completion,
            "diagnostics": [],
            "invariants": {
                **STATIC_SAFETY_INVARIANTS,
                "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
                "publish_pointer_mutated": _pointer_snapshot(root_path) != before_pointers,
            },
        }

    # 2. Real-time Story 5.9 gate re-verification + prepare + reserve under ONE continuous shared scope lease.
    prior_ref_str = str(prior_eligibility) if isinstance(prior_eligibility, (str, Path)) else None
    gate: dict[str, Any] | None = None
    prep: dict[str, Any]
    res: dict[str, Any]
    if action == "revoke_a_write_compatibility":
        before_snap = _protected_state_snapshot(root_path)
        op_scope.initialize_lock_namespace(root_path)
        lease_scopes = _revocation_scope_ids(root_path)
        lease_failed_gate: dict[str, Any] | None = None
        try:
            with op_scope.business_guard(root_path, lease_scopes, review_only=True):
                gate = a_exit_gate.evaluate_a_exit_eligibility(
                    root_path,
                    prior_eligibility=prior_eligibility,
                    require_scope_leases=True,
                    _leases_already_held=True,
                )
                if gate.get("allowed") and gate.get("eligibility_status") == "allowed" and not gate.get("lock_contended"):
                    _require(
                        _revocation_scope_ids(root_path) == lease_scopes,
                        lease_scopes,
                        _revocation_scope_ids(root_path),
                        codec.ReasonCode.INPUT_STALE,
                        entity_id=operation_id,
                    )
                    request = build_revocation_request(
                        root_path,
                        operation_id=operation_id,
                        action=action,
                        gate_report=gate,
                        prior_eligibility_ref=prior_ref_str,
                        compensates=compensates,
                        extra_targets=extra_targets,
                    )
                    req_raw = projection.serialized(request)
                    prep = _run_prepare_or_reserve(
                        root_path, operation_id, req_raw, reserve_only=False, gate_report=gate, _leases_held=True,
                    )
                    res = _run_prepare_or_reserve(
                        root_path, operation_id, req_raw, reserve_only=True, gate_report=gate, _leases_held=True,
                    )
        except (codec.CodecError, OSError, ValueError) as exc:
            is_busy = (
                (isinstance(exc, codec.CodecError) and exc.diagnostic.reason_code == codec.ReasonCode.CONFLICT and str(exc.diagnostic.actual) in ("busy scope", "busy writer"))
                or (isinstance(exc, ValueError) and ("busy" in str(exc).lower() or str(exc) == "capability_coordinator_busy"))
                or (isinstance(exc, OSError) and getattr(exc, "winerror", None) in (32, 33))
            )
            if not is_busy:
                raise
            lease_failed_gate = {
                "allowed": False,
                "eligibility_status": "blocked",
                "lock_contended": True,
                "reason_code": codec.ReasonCode.CONFLICT.value,
                "default_b_enabled": True,
                "authority_digest": None,
                "unmet_conditions": [],
                "story_5_10_handoff": None,
                "diagnostics": [_diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.BUNDLE,
                    TARGET_SCOPE,
                    "available business lease",
                    "busy scope",
                    op_scope.STORE,
                )],
            }
        if lease_failed_gate is not None:
            gate = lease_failed_gate
        assert gate is not None
        if not gate.get("allowed") or gate.get("eligibility_status") != "allowed" or gate.get("lock_contended"):
            completion = evaluate_story_5_10_completion(root_path)
            after_snap = _protected_state_snapshot(root_path)
            elig_st = gate.get("eligibility_status")
            rev_st = (
                "locked"
                if gate.get("lock_contended")
                else ("stale" if elig_st == "stale" else "blocked_prerequisites_unmet")
            )
            return {
                "schema_version": REPORT_SCHEMA,
                "mode": "apply",
                "ok": False,
                "action": action,
                "operation_id": operation_id,
                "revocation_status": rev_st,
                "applied": False,
                "published": False,
                "noop": False,
                "reason_code": gate.get("reason_code") or codec.ReasonCode.CONFLICT.value,
                "eligibility_status": elig_st,
                "gate_allowed": False,
                "lock_contended": bool(gate.get("lock_contended")),
                "default_b_enabled": bool(gate.get("default_b_enabled")),
                "bounded_live_a_preserved": True,
                "code_deleted": False,
                "story_5_10_completed": bool(completion["story_5_10_completed"]),
                "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
                "story_5_10_status": completion["story_5_10_status"],
                "gate_authority_digest": gate.get("authority_digest"),
                "unmet_conditions": list(gate.get("unmet_conditions") or []),
                "story_5_10_handoff": deepcopy(gate.get("story_5_10_handoff")),
                "completion_truth": completion,
                "diagnostics": list(gate.get("diagnostics") or []),
                "invariants": {
                    **STATIC_SAFETY_INVARIANTS,
                    "default_b_enabled": bool(gate.get("default_b_enabled")),
                    "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
                    "protected_files_unchanged": before_snap == after_snap,
                    "publish_pointer_mutated": _pointer_snapshot(root_path) != before_pointers,
                },
            }
    else:
        if compensates is None:
            _require(
                type(compensates_operation_id) is str and bool(compensates_operation_id.strip()),
                "explicit compensates relation or compensates_operation_id for compensate_a_revocation",
                compensates_operation_id,
                codec.ReasonCode.MISSING_REQUIRED_FIELD,
                entity_id=operation_id,
            )
            assert compensates_operation_id is not None
            compensates = _extract_compensates_relation(root_path, compensates_operation_id)
        op_scope.initialize_lock_namespace(root_path)
        lease_scopes = _revocation_scope_ids(root_path)
        with op_scope.business_guard(root_path, lease_scopes, review_only=True):
            request = build_revocation_request(
                root_path,
                operation_id=operation_id,
                action=action,
                gate_report=gate,
                prior_eligibility_ref=prior_ref_str,
                compensates=compensates,
                extra_targets=extra_targets,
            )
            req_raw = projection.serialized(request)
            prep = _run_prepare_or_reserve(
                root_path, operation_id, req_raw, reserve_only=False, gate_report=gate, _leases_held=True,
            )
            res = _run_prepare_or_reserve(
                root_path, operation_id, req_raw, reserve_only=True, gate_report=gate, _leases_held=True,
            )

    commit.execute(root_path, operation_id=operation_id, stage="apply")
    commit.execute(root_path, operation_id=operation_id, stage="verify")
    committed = commit.execute(root_path, operation_id=operation_id, stage="publish")
    completion = evaluate_story_5_10_completion(root_path)
    return {
        "schema_version": REPORT_SCHEMA,
        "mode": "apply",
        "ok": True,
        "action": action,
        "operation_id": operation_id,
        "revocation_status": (
            "policy_revoked_committed" if action == "revoke_a_write_compatibility" else "policy_compensation_committed"
        ),
        "applied": True,
        "published": bool(committed.get("published")),
        "noop": bool(committed.get("noop")),
        "reason_code": codec.ReasonCode.OK.value,
        "policy_revision": prep["policy_revision"],
        "gate_authority_digest": prep["gate_authority_digest"],
        "gate_report": gate,
        "applicable_lease_scopes": prep["applicable_lease_scopes"],
        "receipt_path": f"docs/planning/b-route/commits/{operation_id}.json",
        "prepare_result": prep,
        "reserve_result": res,
        "commit_result": committed,
        "story_5_10_completed": bool(completion["story_5_10_completed"]),
        "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
        "story_5_10_status": completion["story_5_10_status"],
        "completion_truth": completion,
        "diagnostics": [],
        "invariants": {
            **STATIC_SAFETY_INVARIANTS,
            "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
            "publish_pointer_mutated": _pointer_snapshot(root_path) != before_pointers,
        },
    }


def recover_a_revocation(
    root: Path | str,
    *,
    operation_id: str = DEFAULT_OPERATION_ID,
    inspect_only: bool = False,
) -> dict[str, Any]:
    """Inspect or recover an interrupted Story 5.10 revocation operation without overwriting post-edits."""
    root_path = observability._validate_root(root)
    codec.validate_business_id(operation_id)
    before_pointers = _pointer_snapshot(root_path)
    envelope = journal.read_operation(root_path, operation_id=operation_id)
    _require(
        envelope.get("schema_version") == OPERATION_SCHEMA
        and envelope.get("frozen", {}).get("producer") == PRODUCER,
        OPERATION_SCHEMA,
        envelope.get("schema_version"),
        codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=journal._operation_ref(operation_id),
    )
    if inspect_only:
        inspected = commit.inspect_recovery(root_path, operation_id=operation_id)
        completion = evaluate_story_5_10_completion(root_path)
        return {
            "schema_version": REPORT_SCHEMA,
            "mode": "recover_inspect",
            "ok": True,
            "operation_id": operation_id,
            "recovery": inspected,
            "stale_before_overwritten": False,
            "automatic_source_code_restoration": False,
            "story_5_10_completed": bool(completion["story_5_10_completed"]),
            "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
            "story_5_10_status": completion["story_5_10_status"],
            "completion_truth": completion,
            "diagnostics": [],
            "invariants": {
                **STATIC_SAFETY_INVARIANTS,
                "read_only": True,
                "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
                "publish_pointer_mutated": _pointer_snapshot(root_path) != before_pointers,
            },
        }
    if envelope.get("state") == "prepared":
        reserve(root_path, operation_id=operation_id)
    recovered = commit.recover(root_path, operation_id=operation_id)
    completion = evaluate_story_5_10_completion(root_path)
    return {
        "schema_version": REPORT_SCHEMA,
        "mode": "recover",
        "ok": True,
        "operation_id": operation_id,
        "published": bool(recovered.get("published")),
        "noop": bool(recovered.get("noop")),
        "recovery": recovered,
        "stale_before_overwritten": False,
        "automatic_source_code_restoration": False,
        "story_5_10_completed": bool(completion["story_5_10_completed"]),
        "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
        "story_5_10_status": completion["story_5_10_status"],
        "completion_truth": completion,
        "diagnostics": [],
        "invariants": {
            **STATIC_SAFETY_INVARIANTS,
            "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
            "publish_pointer_mutated": _pointer_snapshot(root_path) != before_pointers,
        },
    }


def validate_revocation_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate optional --report path under non-reserved logs/**/*.json without overwrite."""
    return a_exit_gate.validate_gate_report_path(root, report_rel)


def write_revocation_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Write optional --report strictly under non-reserved logs/**/*.json with exclusive xb + no_reparse."""
    return a_exit_gate.write_gate_report(root, report_rel, payload)
