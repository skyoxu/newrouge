"""Governed Story 5.8 default-B switch, isolated rehearsal, compensation, and verification service.

Transitions new-work default_route from "A" to "B" via the shared B-route
journal, commit intent, formal receipt, and catalog-last publication pipeline
(`OP-b-route-default-switch-58`), while keeping frozen legacy A boundedly
operable (`a_write_allowed=True`, `a_write_compatibility_retired=False`) and
preserving all B-origin tasks, live Task statuses, and post-edits.

Invariants:
- Exclusively uses `_b_route_codec.strict_json_loads` (zero private `json.loads`).
- Rehearsal executes strictly inside an isolated temporary workspace and never
  mutates live `catalog.v1.json`, `policy.v1.json`, or Knowledge publish pointers.
- `verify_default_switch` is strictly read-only on `--root` and clean-clone safe.
- `a_write_compatibility_retired`, `runtime_verified`, `whole_game_accepted`, and
  `publish_pointer_mutated` remain `False`.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import base64
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
from functools import wraps
import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any

import _b_route_adoption as adoption
import _b_route_adoption_review as review
import _b_route_chapter6_gate as ch6_gate
import _b_route_chapter6_recovery as ch6_recovery
import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_commit_projection as projection
import _b_route_consumer_alignment as alignment
import _b_route_inventory as inventory
import _b_route_knowledge_projection as knowledge_projection
import _b_route_observability as observability
import _b_route_operation_scope as op_scope
import _b_route_planning_page as planning_page
import _b_route_records as records
import _b_route_reward_dual_path_evidence as dual_path
import _b_route_task_resolver as task_resolver
import _planning_apply_journal as journal


PRODUCER = "policy_switch"
OPERATION_SCHEMA = journal.POLICY_SWITCH_SCHEMA
REQUEST_SCHEMA = journal.POLICY_SWITCH_REQUEST
REHEARSAL_RECEIPT_SCHEMA = "newrouge.b-route-default-switch-rehearsal.v1"
SWITCH_RECORD_SCHEMA = "newrouge.b-route-default-switch-record.v1"
VERIFY_REPORT_SCHEMA = "newrouge.b-route-default-switch-verify.v1"

DEFAULT_OPERATION_ID = "OP-b-route-default-switch-58"
TARGET_SCOPE = "policy:default"
CONTRACT_VERSION = "newrouge.b-route-policy.v1"

POLICY_PATH = "docs/planning/b-route/policy.v1.json"
ORIGINS_PATH = "docs/planning/b-route/task-origins.v1.json"
CATALOG_PATH = "docs/planning/b-route/catalog.v1.json"
SWITCH_COMMIT_PATH = "docs/planning/b-route/commits/OP-b-route-default-switch-58.json"
SWITCH_RECORD_PATH = "docs/planning/b-route/default-switch-record.v1.json"
REWARD_DUAL_PATH_EVIDENCE_PATH = dual_path.EXPECTED_EVIDENCE_PATH
ADR_0040_PATH = task_resolver.ADR_0040
CHAPTER3_TASK_SCOPE_PATH = task_resolver.CHAPTER3_TASK_SCOPE
DEFAULT_REHEARSAL_LOG_PATH = "logs/ci/2026-12-01/story-5-8/rehearsal-receipt.json"
OWNING_DOC_PATH = "docs/workflows/b-route-default-switch.md"

ALLOWED_A_OPERATIONS: tuple[str, ...] = (
    "resume-task",
    "chapter6-route",
    "run-single-task-chapter6",
)
EXPECTED_B_TASK_IDS: tuple[int, ...] = (134, 135)
PRESERVED_LEGACY_REF_TASK_IDS: tuple[int, ...] = (61, 83, 84, 85, 114, 115, 128)
EXPECTED_PLAN_ID = dual_path.DEFAULT_PLAN_ID

PROTECTED_KNOWLEDGE_POINTERS: tuple[str, ...] = (
    "knowledge/indexes/current.json",
    "knowledge/indexes/last-known-good.json",
)

E2E_PREREQ_FILES: tuple[str, ...] = (
    "scripts/python/_b_route_e2e_fault_matrix.py",
    "scripts/python/verify_b_route_e2e_fault_matrix.py",
    "scripts/python/tests/test_b_route_e2e_fault_matrix.py",
    "docs/workflows/b-route-e2e-fault-matrix.md",
)

STATIC_INVARIANTS: dict[str, bool] = {
    "a_write_compatibility_retired": False,
    "runtime_verified": False,
    "whole_game_accepted": False,
    "publish_pointer_mutated": False,
    "second_state_machine_created": False,
    "workflow_md_mutated": False,
    "formal_schemas_untouched": True,
}

FLAGS: dict[str, bool] = {
    "readiness": False,
    "runtime_verified": False,
    "default_b_enabled": False,
}


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage = codec.Stage.CONTENT,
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


def _pointer_snapshot(root: Path) -> dict[str, str | None]:
    snap: dict[str, str | None] = {}
    for rel in PROTECTED_KNOWLEDGE_POINTERS:
        raw = _read_bytes(root, rel, optional=True)
        snap[rel] = codec.raw_digest(raw) if raw is not None else None
    return snap


def _governance_snapshot(root: Path) -> dict[str, str | None]:
    snap: dict[str, str | None] = {}
    for rel in (POLICY_PATH, ORIGINS_PATH, CATALOG_PATH, SWITCH_COMMIT_PATH, SWITCH_RECORD_PATH):
        raw = _read_bytes(root, rel, optional=True)
        snap[rel] = codec.raw_digest(raw) if raw is not None else None
    snap.update(_pointer_snapshot(root))
    return snap


def compute_rehearsal_binding_digest(
    candidate_policy: dict[str, Any],
    *,
    target_scope: str = TARGET_SCOPE,
    contract_version: str = CONTRACT_VERSION,
) -> str:
    """Bind rehearsal eligibility to canonical candidate policy, target scope, and contract version."""
    return codec.canonical_digest({
        "candidate_policy": candidate_policy,
        "target_scope": target_scope,
        "contract_version": contract_version,
    })


def build_candidate_policy(
    root: Path | str,
    *,
    current_policy_doc: dict[str, Any] | None = None,
    target_default_route: str = "B",
    a_write_allowed: bool = True,
    allowed_a_operations: list[str] | tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Construct canonical candidate policy.v1.json advancing policy_revision by +1."""
    root_path = Path(root).resolve()
    if current_policy_doc is None:
        _, current_policy_doc = _read_json(root_path, POLICY_PATH)
    _require(
        isinstance(current_policy_doc, dict)
        and current_policy_doc.get("schema_version") == CONTRACT_VERSION,
        CONTRACT_VERSION,
        None if not isinstance(current_policy_doc, dict) else current_policy_doc.get("schema_version"),
        codec.ReasonCode.SCHEMA_MISMATCH,
        resume_ref=POLICY_PATH,
    )
    assert isinstance(current_policy_doc, dict)
    cur_rev = current_policy_doc.get("policy_revision")
    _require(
        type(cur_rev) is int and cur_rev >= 1,
        "positive integer policy_revision",
        cur_rev,
        codec.ReasonCode.SCHEMA_MISMATCH,
        resume_ref=POLICY_PATH,
    )
    _require(
        target_default_route in ("A", "B"),
        "default_route in ('A', 'B')",
        target_default_route,
        codec.ReasonCode.INVALID_ENUM,
    )
    cur_sb = current_policy_doc.get("switch_boundary") or {}
    ops = list(allowed_a_operations if allowed_a_operations is not None else cur_sb.get("allowed_a_operations") or ALLOWED_A_OPERATIONS)

    adr_raw = _read_bytes(root_path, ADR_0040_PATH)
    assert adr_raw is not None
    ev_raw = _read_bytes(root_path, REWARD_DUAL_PATH_EVIDENCE_PATH)
    assert ev_raw is not None

    authority_refs: list[dict[str, Any]] = [
        {
            "owner": "adr",
            "ref": ADR_0040_PATH,
            "files": [
                {
                    "path": ADR_0040_PATH,
                    "raw_digest": codec.raw_digest(adr_raw),
                }
            ],
        },
        {
            "owner": "authority",
            "ref": REWARD_DUAL_PATH_EVIDENCE_PATH,
            "files": [
                {
                    "path": REWARD_DUAL_PATH_EVIDENCE_PATH,
                    "raw_digest": codec.raw_digest(ev_raw),
                }
            ],
        },
    ]
    candidate = {
        "schema_version": CONTRACT_VERSION,
        "policy_id": current_policy_doc["policy_id"],
        "policy_revision": cur_rev + 1,
        "switch_boundary": {
            "default_route": target_default_route,
            "a_write_allowed": bool(a_write_allowed),
            "allowed_a_operations": ops,
            "authority_refs": authority_refs,
        },
        "frozen_a_refs": deepcopy(current_policy_doc["frozen_a_refs"]),
    }
    checked = records.validate_record(candidate, path=POLICY_PATH)
    if not checked.ok:
        raise codec.CodecError(checked.diagnostic)
    return candidate


def _policy_scope_ids() -> list[str]:
    return sorted({TARGET_SCOPE, *op_scope.resource_scopes(target_paths=[POLICY_PATH])})


_ACTIVE_REHEARSAL_ROOTS: set[Path] = set()


@contextmanager
def _active_rehearsal_workspace(root: Path):
    resolved = Path(root).resolve()
    _ACTIVE_REHEARSAL_ROOTS.add(resolved)
    try:
        yield resolved
    finally:
        _ACTIVE_REHEARSAL_ROOTS.discard(resolved)


def _relation_for(operation: dict[str, Any]) -> dict[str, Any]:
    return {
        "operation_id": operation["operation_id"],
        "frozen_digest": operation["frozen_digest"],
        "request_raw_digest": operation["request_raw_digest"],
        "effects_digest": codec.canonical_digest(operation["frozen"]["targets"]),
    }


def _relation_for_committed(root: Path, operation_id: str) -> dict[str, Any]:
    """Build exact compensation relation from local operation.json or clean-clone commits/{op_id}.json."""
    root_path = Path(root).resolve()
    op_rel = journal._operation_ref(operation_id)
    if (root_path / op_rel).is_file():
        return _relation_for(journal.read_operation(root_path, operation_id=operation_id))
    commit_rel = f"docs/planning/b-route/commits/{operation_id}.json"
    commit_raw, commit_doc = _read_json(root_path, commit_rel)
    assert commit_raw is not None and isinstance(commit_doc, dict)
    return {
        "operation_id": operation_id,
        "frozen_digest": commit_doc["operation_digest"],
        "request_raw_digest": codec.raw_digest(commit_raw),
        "effects_digest": codec.canonical_digest(commit_doc["targets"]),
    }


def _check_real_windows_godot_evidence(ev_doc: dict[str, Any], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    env = ev_doc.get("environment_and_snapshot") if isinstance(ev_doc, dict) else None
    if not isinstance(env, dict):
        diagnostics.append(_diag(
            codec.ReasonCode.SCHEMA_MISMATCH,
            codec.Stage.CONTENT,
            REWARD_DUAL_PATH_EVIDENCE_PATH,
            "environment_and_snapshot object with real Windows + Godot 4.5.1 + .NET runtime evidence",
            type(env).__name__,
            REWARD_DUAL_PATH_EVIDENCE_PATH,
        ))
        return {"ok": False}

    os_platform = str(env.get("os_platform") or "")
    godot_version = str(env.get("godot_version") or "")
    godot_bin_kind = str(env.get("godot_bin_kind") or "")
    real_runtime = (
        env.get("protocol_fixture_only") is False
        and env.get("evidence_authenticity") == "real_runtime"
        and os_platform.startswith("Windows")
        and env.get("godot_genuine") is True
        and env.get("dotnet_genuine") is True
        and "4.5.1" in godot_version
        and godot_bin_kind == "real_godot"
        and env.get("run1_automated_scope_passed") is True
        and env.get("run1_runtime_verified") is True
        and env.get("run1_challenge_input_passed") is True
        and env.get("run2_automated_scope_passed") is True
        and env.get("run2_runtime_verified") is True
        and env.get("same_snapshot_digest_across_runs") is True
        and env.get("run2_per_test_dirs_isolated") is True
        and env.get("run2_pollution_detected") is False
    )
    if not real_runtime:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            REWARD_DUAL_PATH_EVIDENCE_PATH,
            "real Windows + Godot 4.5.1 + C# dual-path runtime evidence (not doc/diagram/schema-only or protocol fixture)",
            {
                "protocol_fixture_only": env.get("protocol_fixture_only"),
                "evidence_authenticity": env.get("evidence_authenticity"),
                "os_platform": os_platform,
                "godot_version": godot_version,
                "godot_genuine": env.get("godot_genuine"),
                "dotnet_genuine": env.get("dotnet_genuine"),
            },
            REWARD_DUAL_PATH_EVIDENCE_PATH,
        ))
    return {
        "ok": real_runtime,
        "os_platform": os_platform,
        "godot_version": godot_version,
        "dotnet_version": env.get("dotnet_version"),
        "protocol_fixture_only": env.get("protocol_fixture_only"),
        "evidence_authenticity": env.get("evidence_authenticity"),
        "run1_id": env.get("run1_id"),
        "run2_id": env.get("run2_id"),
    }


def check_prerequisites(
    root: Path | str,
    *,
    include_alignment_probes: bool = True,
) -> dict[str, Any]:
    """AC-1: Re-verify Stories 4.9, 4.10, 5.7, zero overlapping pending ops, and exact before digests."""
    root_path = observability._validate_root(root)
    diagnostics: list[dict[str, Any]] = []

    # 1. Story 4.9 consumer alignment audit
    align_report = alignment.audit_b_route_consumer_alignment(
        root_path,
        probe_temp_contracts=include_alignment_probes,
    )
    align_ok = bool(align_report.get("ok"))
    if not align_ok:
        for d in align_report.get("diagnostics") or []:
            diagnostics.append(d)
        if not align_report.get("diagnostics"):
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.BUNDLE,
                "story_4_9_consumer_alignment",
                "Story 4.9 consumer alignment audit ok=True",
                align_report.get("status"),
                "docs/workflows/b-route-consumer-alignment.md",
            ))

    # 2. Story 4.10 E2E Windows fault & recovery readiness
    e2e_locators: list[dict[str, Any]] = []
    e2e_ok = True
    for rel in E2E_PREREQ_FILES:
        try:
            raw = _read_bytes(root_path, rel)
            assert raw is not None
            e2e_locators.append({"path": rel, "exists": True, "raw_digest": codec.raw_digest(raw)})
        except (OSError, ValueError, codec.CodecError) as exc:
            e2e_ok = False
            e2e_locators.append({"path": rel, "exists": False, "raw_digest": None})
            diagnostics.append(_diag(
                exc.diagnostic.reason_code if isinstance(exc, codec.CodecError) else codec.ReasonCode.FILE_NOT_FOUND,
                codec.Stage.PATH,
                rel,
                "existing Story 4.10 E2E Windows fault/recovery deliverable",
                str(exc)[:200],
                rel,
            ))

    # 3. Story 5.7 Windows real-input Reward dual-path evidence
    ev_raw: bytes | None = None
    ev_doc: dict[str, Any] | None = None
    try:
        ev_raw, ev_doc = _read_json(root_path, REWARD_DUAL_PATH_EVIDENCE_PATH)
    except (OSError, ValueError, codec.CodecError) as exc:
        diagnostics.append(_diag(
            exc.diagnostic.reason_code if isinstance(exc, codec.CodecError) else codec.ReasonCode.FILE_NOT_FOUND,
            codec.Stage.PATH,
            REWARD_DUAL_PATH_EVIDENCE_PATH,
            "readable committed Story 5.7 reward-dual-path-evidence.v1.json",
            str(exc)[:200],
            REWARD_DUAL_PATH_EVIDENCE_PATH,
        ))

    dual_report = dual_path.verify_reward_dual_path_evidence(root_path)
    dual_ok = bool(dual_report.get("ok"))
    if not dual_ok:
        for d in dual_report.get("diagnostics") or []:
            diagnostics.append(d)
    real_runtime_check = _check_real_windows_godot_evidence(ev_doc or {}, diagnostics)

    # 4. Zero unresolved overlapping pending operations
    pending_clear = True
    overlapping_pending: list[str] = []
    try:
        op_scope._legacy_pending(root_path, None)
        policy_scopes = set(_policy_scope_ids())
        for row in journal.active_operation_inventory(root_path):
            op_scopes = set((row.get("frozen") or {}).get("scope_ids") or [])
            if op_scopes & policy_scopes:
                overlapping_pending.append(str(row.get("operation_id")))
        if overlapping_pending:
            pending_clear = False
            diagnostics.append(_diag(
                codec.ReasonCode.PENDING,
                codec.Stage.BUNDLE,
                "policy:default",
                "zero unresolved overlapping pending operations",
                {"overlapping_operations": overlapping_pending},
                journal.OPERATION_STORE + "/pending.json",
            ))
    except codec.CodecError as err:
        pending_clear = False
        diagnostics.append(err.diagnostic.to_dict())

    # 5. Exact current before digests
    before_digests: dict[str, str | None] = {}
    for key, rel in (
        ("policy_raw_digest", POLICY_PATH),
        ("origins_raw_digest", ORIGINS_PATH),
        ("catalog_raw_digest", CATALOG_PATH),
        ("adr_0040_raw_digest", ADR_0040_PATH),
        ("reward_dual_path_evidence_digest", REWARD_DUAL_PATH_EVIDENCE_PATH),
    ):
        try:
            raw = _read_bytes(root_path, rel)
            assert raw is not None
            before_digests[key] = codec.raw_digest(raw)
        except (OSError, ValueError, codec.CodecError) as exc:
            before_digests[key] = None
            diagnostics.append(_diag(
                exc.diagnostic.reason_code if isinstance(exc, codec.CodecError) else codec.ReasonCode.FILE_NOT_FOUND,
                codec.Stage.PATH,
                rel,
                f"existing readable file {rel}",
                str(exc)[:200],
                rel,
            ))

    ok = (
        len(diagnostics) == 0
        and align_ok
        and e2e_ok
        and dual_ok
        and real_runtime_check.get("ok") is True
        and pending_clear
        and all(v is not None for v in before_digests.values())
    )
    return {
        "ok": ok,
        "consumer_alignment_ok": align_ok,
        "e2e_recovery_ready": e2e_ok,
        "e2e_locators": e2e_locators,
        "reward_dual_path_ok": dual_ok,
        "real_windows_godot_evidence": real_runtime_check,
        "pending_clear": pending_clear,
        "overlapping_pending": overlapping_pending,
        "before_digests": before_digests,
        "diagnostics": diagnostics,
    }


def verify_frozen_a_and_b_origin_boundary(
    root: Path | str,
    *,
    candidate_policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """AC-2: Re-verify frozen-A refs, B-origin tasks 134/135, live Task statuses, and anti-downgrade."""
    root_path = observability._validate_root(root)
    diagnostics: list[dict[str, Any]] = []

    pol_raw, pol_doc = _read_json(root_path, POLICY_PATH)
    orig_raw, orig_doc = _read_json(root_path, ORIGINS_PATH)
    cat_raw, cat_doc = _read_json(root_path, CATALOG_PATH)
    _, master_doc = _read_json(root_path, task_resolver.TRIPLET["master"])

    policy_to_check = candidate_policy if candidate_policy is not None else pol_doc
    sb = (policy_to_check or {}).get("switch_boundary") if isinstance(policy_to_check, dict) else None
    frozen_a_refs = (policy_to_check or {}).get("frozen_a_refs") if isinstance(policy_to_check, dict) else None

    if not isinstance(sb, dict):
        diagnostics.append(_diag(
            codec.ReasonCode.SCHEMA_MISMATCH,
            codec.Stage.CONTENT,
            POLICY_PATH,
            "policy.switch_boundary object",
            type(sb).__name__,
            POLICY_PATH,
        ))
    else:
        if sb.get("a_write_allowed") is not True:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                POLICY_PATH,
                {"a_write_allowed": True},
                {"a_write_allowed": sb.get("a_write_allowed")},
                POLICY_PATH,
            ))
        if list(sb.get("allowed_a_operations") or []) != list(ALLOWED_A_OPERATIONS):
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                POLICY_PATH,
                list(ALLOWED_A_OPERATIONS),
                sb.get("allowed_a_operations"),
                POLICY_PATH,
            ))

    if not isinstance(frozen_a_refs, list) or not frozen_a_refs:
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.CONTENT,
            POLICY_PATH,
            "nonempty policy.frozen_a_refs",
            frozen_a_refs,
            POLICY_PATH,
        ))
    else:
        if isinstance(pol_doc, dict) and candidate_policy is not None:
            if frozen_a_refs != pol_doc.get("frozen_a_refs"):
                diagnostics.append(_diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    POLICY_PATH,
                    "candidate policy preserves exact frozen_a_refs without stripping legacy boundaries",
                    "frozen_a_refs_modified",
                    POLICY_PATH,
                ))
        for fref in frozen_a_refs:
            if not isinstance(fref, dict):
                continue
            for fentry in fref.get("files") or []:
                if not isinstance(fentry, dict):
                    continue
                fpath = fentry.get("path")
                expected_dg = fentry.get("raw_digest")
                if type(fpath) is not str or not fpath:
                    continue
                fraw = _read_bytes(root_path, fpath, optional=fpath.startswith("logs/"))
                if fraw is None:
                    if not fpath.startswith("logs/"):
                        diagnostics.append(_diag(
                            codec.ReasonCode.FILE_NOT_FOUND,
                            codec.Stage.PATH,
                            fpath,
                            "existing frozen_a_refs tracked file",
                            None,
                            fpath,
                        ))
                elif codec.raw_digest(fraw) != expected_dg:
                    diagnostics.append(_diag(
                        codec.ReasonCode.DIGEST_MISMATCH,
                        codec.Stage.CONTENT,
                        fpath,
                        expected_dg,
                        codec.raw_digest(fraw),
                        fpath,
                    ))

    # Check origins.tasks keeps B-origin tasks 134 & 135 with plan_refs, binding_refs, source_refs
    b_tasks_by_id: dict[int, dict[str, Any]] = {}
    if isinstance(orig_doc, dict) and isinstance(orig_doc.get("tasks"), list):
        for row in orig_doc["tasks"]:
            if isinstance(row, dict) and type(row.get("task_id")) is int:
                b_tasks_by_id[row["task_id"]] = row
    for tid in EXPECTED_B_TASK_IDS:
        row = b_tasks_by_id.get(tid)
        if (
            not isinstance(row, dict)
            or not row.get("plan_refs")
            or not row.get("binding_refs")
            or not row.get("source_refs")
        ):
            diagnostics.append(_diag(
                codec.ReasonCode.MAPPING_MISMATCH,
                codec.Stage.BUNDLE,
                str(tid),
                f"B-origin task {tid} preserved with plan_refs, binding_refs, and source_refs",
                row,
                ORIGINS_PATH,
            ))

    # Ensure legacy tasks 1..133 are NOT stripped from tasks.json and 134/135 retain live status "done"
    master_tasks: dict[int, dict[str, Any]] = {}
    if isinstance(master_doc, dict) and isinstance((master_doc.get("master") or {}).get("tasks"), list):
        for row in master_doc["master"]["tasks"]:
            if isinstance(row, dict) and type(row.get("id")) is int:
                master_tasks[row["id"]] = row

    legacy_ids = sorted(tid for tid in master_tasks if tid <= 133)
    b_task_statuses = {str(tid): (master_tasks.get(tid) or {}).get("status") for tid in EXPECTED_B_TASK_IDS}
    if len(legacy_ids) < 133:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            task_resolver.TRIPLET["master"],
            "all 133 legacy tasks preserved",
            {"legacy_task_count": len(legacy_ids)},
            task_resolver.TRIPLET["master"],
        ))
    for tid in EXPECTED_B_TASK_IDS:
        if b_task_statuses.get(str(tid)) != "done":
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                str(tid),
                "live Task status 'done' preserved",
                b_task_statuses.get(str(tid)),
                task_resolver.TRIPLET["master"],
            ))
        if tid in PRESERVED_LEGACY_REF_TASK_IDS:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                str(tid),
                "disjoint B-origin and frozen legacy task sets",
                tid,
                ORIGINS_PATH,
            ))

    # Ensure catalog.task_index agrees with origins.tasks for all B-origin tasks
    cat_tasks = {
        row["task_id"]: row
        for row in ((cat_doc or {}).get("task_index") or [])
        if isinstance(row, dict) and type(row.get("task_id")) is int
    }
    for tid in EXPECTED_B_TASK_IDS:
        if tid not in cat_tasks:
            diagnostics.append(_diag(
                codec.ReasonCode.MAPPING_MISMATCH,
                codec.Stage.BUNDLE,
                str(tid),
                f"catalog.task_index entry for B-origin task {tid}",
                None,
                CATALOG_PATH,
            ))
    if set(cat_tasks) != set(b_tasks_by_id):
        diagnostics.append(_diag(
            codec.ReasonCode.MAPPING_MISMATCH,
            codec.Stage.BUNDLE,
            CATALOG_PATH,
            sorted(b_tasks_by_id),
            sorted(cat_tasks),
            CATALOG_PATH,
        ))

    return {
        "ok": len(diagnostics) == 0,
        "legacy_task_count": len(legacy_ids),
        "preserved_b_task_ids": sorted(b_tasks_by_id),
        "b_task_statuses": b_task_statuses,
        "allowed_a_operations": list((sb or {}).get("allowed_a_operations") or []),
        "a_write_allowed": (sb or {}).get("a_write_allowed") if isinstance(sb, dict) else None,
        "frozen_a_refs_count": len(frozen_a_refs) if isinstance(frozen_a_refs, list) else 0,
        "b_downgrade_to_a_forbidden": True,
        "policy_raw_digest": codec.raw_digest(pol_raw) if pol_raw is not None else None,
        "origins_raw_digest": codec.raw_digest(orig_raw) if orig_raw is not None else None,
        "catalog_raw_digest": codec.raw_digest(cat_raw) if cat_raw is not None else None,
        "diagnostics": diagnostics,
    }


def _copy_if_exists(src_root: Path, dst_root: Path, rel: str) -> None:
    src = src_root / rel
    if not src.exists():
        return
    dst = dst_root / rel
    if src.is_dir():
        shutil.copytree(
            src,
            dst,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns(".godot", ".mono", "TestResults", ".vs", "bin", "obj", "__pycache__"),
        )
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)


def _materialize_isolated_governance_workspace(src_root: Path, dst_root: Path) -> None:
    """Copy minimal governance + taskmaster + all referenced source/proof files into an isolated temp workspace."""
    for rel in (
        "docs/planning/b-route",
        "docs/adr",
        "docs/workflows/chapter3-task-scope.json",
        "docs/workflows/chapter3-source-set.json",
        "docs/testing/mvg",
        "docs/gdd",
        "docs/prd",
        "docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08",
        ".taskmaster/tasks/tasks.json",
        ".taskmaster/tasks/tasks_back.json",
        ".taskmaster/tasks/tasks_gameplay.json",
        "Game.Core/Contracts",
        "Game.Core/Services/Reward",
        "Game.Godot/Scenes/Reward.tscn",
        "Game.Godot/Scripts/Reward",
        "Game.Godot/Scripts/RewardScene.gd",
        "Game.Godot/Scripts/Main.gd",
        "scripts/python/inventory_b_route_reward_scope.py",
    ):
        _copy_if_exists(src_root, dst_root, rel)

    # Dynamically copy every file referenced by committed B-route records (plans/bindings/origins/policy)
    b_route_dir = src_root / "docs/planning/b-route"
    if b_route_dir.is_dir():
        for json_file in sorted(b_route_dir.rglob("*.json")):
            if "schemas" in json_file.parts:
                continue
            try:
                doc = codec.strict_json_loads(json_file.read_bytes())
            except Exception:
                continue
            for node in records._walk(doc):
                for key in ("path", "ref"):
                    val = node.get(key)
                    if type(val) is str and val:
                        ref_path = val.partition("#")[0]
                        if (
                            ref_path
                            and not ref_path.startswith(("http://", "https://"))
                            and not ref_path.startswith("logs/")
                            and "/" in ref_path
                        ):
                            _copy_if_exists(src_root, dst_root, ref_path)

    # Copy local 3A/3B log artifacts and single snapshot.json if available on disk (skip bulky raw/*.bin; live ROOT keeps full frozen-A checks)
    for opt_log_dir in (
        "logs/ci/2026-11-26/b-route-protection/reward-52-prot/snapshot.json",
        "logs/ci/2026-11-26/b-route-sources/reward-52-src-r5/prepare-01/prepare",
        "logs/ci/mvg-planning/reward-52-mvg-r9/accepted-chain/admission-review.json",
        "logs/ci/mvg-planning/reward-52-mvg-r9/handoff.json",
    ):
        _copy_if_exists(src_root, dst_root, opt_log_dir)


def build_switch_request(
    root: Path | str,
    *,
    operation_id: str = DEFAULT_OPERATION_ID,
    action: str = "switch_default_to_b",
    candidate_policy: dict[str, Any] | None = None,
    rehearsal_receipt_ref: str | None = None,
    rehearsal_receipt_digest: str | None = None,
    compensates: dict[str, Any] | None = None,
    consumer_alignment_ok: bool = True,
    e2e_recovery_ready: bool = True,
) -> dict[str, Any]:
    """Build a schema-valid policy-switch or policy-compensation request bound to exact live before digests."""
    root_path = Path(root).resolve()
    pol_raw, pol_doc = _read_json(root_path, POLICY_PATH)
    orig_raw, _ = _read_json(root_path, ORIGINS_PATH)
    cat_raw, _ = _read_json(root_path, CATALOG_PATH)
    ev_raw = _read_bytes(root_path, REWARD_DUAL_PATH_EVIDENCE_PATH)
    assert pol_raw is not None and orig_raw is not None and cat_raw is not None and ev_raw is not None

    if candidate_policy is None:
        target_route = "B" if action == "switch_default_to_b" else "A"
        candidate_policy = build_candidate_policy(
            root_path,
            current_policy_doc=pol_doc,
            target_default_route=target_route,
            a_write_allowed=True,
        )

    request: dict[str, Any] = {
        "schema_version": REQUEST_SCHEMA,
        "producer": PRODUCER,
        "operation_id": operation_id,
        "action": action,
        "target_scope": TARGET_SCOPE,
        "contract_version": CONTRACT_VERSION,
        "candidate_policy": deepcopy(candidate_policy),
        "candidate_policy_digest": codec.canonical_digest(candidate_policy),
        "expected_before": {
            "policy_raw_digest": codec.raw_digest(pol_raw),
            "origins_raw_digest": codec.raw_digest(orig_raw),
            "catalog_raw_digest": codec.raw_digest(cat_raw),
        },
        "prerequisites": {
            "consumer_alignment_ok": bool(consumer_alignment_ok),
            "e2e_recovery_ready": bool(e2e_recovery_ready),
            "reward_dual_path_evidence_path": REWARD_DUAL_PATH_EVIDENCE_PATH,
            "reward_dual_path_evidence_digest": codec.raw_digest(ev_raw),
            "rehearsal_receipt_ref": rehearsal_receipt_ref,
            "rehearsal_receipt_digest": rehearsal_receipt_digest,
        },
        "compensates": deepcopy(compensates),
    }
    journal.validate_operation_request(request)
    return request


def build(
    root: Path | str,
    request: dict[str, Any],
    *,
    read_operation_id: str | None = None,
) -> tuple[adoption.Snapshot, dict[str, Any]]:
    """Validate policy-switch/compensation request against live authority and freeze targets."""
    root_path = Path(root).resolve()
    journal.validate_operation_request(request)
    _require(
        request.get("schema_version") == REQUEST_SCHEMA and request.get("producer") == PRODUCER,
        REQUEST_SCHEMA,
        request.get("schema_version"),
        codec.ReasonCode.SCHEMA_MISMATCH,
        entity_id=request.get("operation_id"),
    )
    operation_id = request["operation_id"]
    action = request["action"]
    candidate_policy = request["candidate_policy"]
    _require(
        codec.canonical_digest(candidate_policy) == request["candidate_policy_digest"],
        request["candidate_policy_digest"],
        codec.canonical_digest(candidate_policy),
        codec.ReasonCode.DIGEST_MISMATCH,
        entity_id=operation_id,
    )
    _require(
        request["target_scope"] == TARGET_SCOPE and request["contract_version"] == CONTRACT_VERSION,
        {"target_scope": TARGET_SCOPE, "contract_version": CONTRACT_VERSION},
        {"target_scope": request["target_scope"], "contract_version": request["contract_version"]},
        codec.ReasonCode.SCHEMA_MISMATCH,
        entity_id=operation_id,
    )

    snapshot = adoption.Snapshot(root_path)
    task_join = adoption._task_context(snapshot)
    policy_raw = snapshot.read(POLICY_PATH)
    origins_raw = snapshot.read(ORIGINS_PATH)
    catalog_raw = snapshot.read(CATALOG_PATH)
    adr_raw = snapshot.read(ADR_0040_PATH)
    ev_raw = snapshot.read(REWARD_DUAL_PATH_EVIDENCE_PATH)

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

    prereq = request["prerequisites"]
    _require(
        prereq["consumer_alignment_ok"] is True and prereq["e2e_recovery_ready"] is True,
        {"consumer_alignment_ok": True, "e2e_recovery_ready": True},
        prereq,
        codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )
    _require(
        prereq["reward_dual_path_evidence_path"] == REWARD_DUAL_PATH_EVIDENCE_PATH
        and codec.raw_digest(ev_raw) == prereq["reward_dual_path_evidence_digest"],
        prereq["reward_dual_path_evidence_digest"],
        codec.raw_digest(ev_raw),
        codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
        resume_ref=REWARD_DUAL_PATH_EVIDENCE_PATH,
    )
    ev_doc = codec.strict_json_loads(ev_raw)
    ev_diags: list[dict[str, Any]] = []
    ev_real = _check_real_windows_godot_evidence(ev_doc, ev_diags)
    _require(
        ev_real["ok"] is True,
        "real Windows + Godot 4.5.1 + C# reward dual-path evidence",
        ev_diags or ev_real,
        codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=REWARD_DUAL_PATH_EVIDENCE_PATH,
    )

    current_policy = codec.strict_json_loads(policy_raw)
    current_origins = codec.strict_json_loads(origins_raw)
    current_catalog = codec.strict_json_loads(catalog_raw)

    # Validate current committed bundle before applying policy transition
    with commit.read_operation_context(read_operation_id):
        records.published_bundle(root_path, catalog_raw=catalog_raw, task_join=task_join)

    # Validate candidate policy monotonicity and boundary preservation
    _require(
        candidate_policy["policy_id"] == current_policy["policy_id"]
        and candidate_policy["policy_revision"] == current_policy["policy_revision"] + 1,
        {
            "policy_id": current_policy["policy_id"],
            "policy_revision": current_policy["policy_revision"] + 1,
        },
        {
            "policy_id": candidate_policy["policy_id"],
            "policy_revision": candidate_policy["policy_revision"],
        },
        codec.ReasonCode.REVISION_MISMATCH,
        entity_id=operation_id,
        resume_ref=POLICY_PATH,
    )
    _require(
        candidate_policy["frozen_a_refs"] == current_policy["frozen_a_refs"],
        "preserved policy.frozen_a_refs",
        "frozen_a_refs_changed",
        codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=POLICY_PATH,
    )
    sb = candidate_policy["switch_boundary"]
    _require(
        sb["a_write_allowed"] is True
        and list(sb["allowed_a_operations"]) == list(ALLOWED_A_OPERATIONS),
        {"a_write_allowed": True, "allowed_a_operations": list(ALLOWED_A_OPERATIONS)},
        sb,
        codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=POLICY_PATH,
    )

    binding_digest = compute_rehearsal_binding_digest(
        candidate_policy,
        target_scope=TARGET_SCOPE,
        contract_version=CONTRACT_VERSION,
    )

    is_rehearsal = root_path in _ACTIVE_REHEARSAL_ROOTS

    if action == "switch_default_to_b":
        _require(
            sb["default_route"] == "B",
            "default_route == 'B' for switch_default_to_b",
            sb["default_route"],
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
            resume_ref=POLICY_PATH,
        )
        _require(
            request.get("compensates") is None,
            "compensates must be null for switch_default_to_b",
            request.get("compensates"),
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
            resume_ref=POLICY_PATH,
        )
        # Non-rehearsal live switch MUST bind a non-null verified rehearsal receipt!
        reh_ref = prereq.get("rehearsal_receipt_ref")
        reh_dg = prereq.get("rehearsal_receipt_digest")
        if not is_rehearsal:
            _require(
                reh_ref is not None and reh_dg is not None,
                "non-null verified rehearsal_receipt_ref and rehearsal_receipt_digest for non-rehearsal switch_default_to_b",
                {"rehearsal_receipt_ref": reh_ref, "rehearsal_receipt_digest": reh_dg},
                codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                entity_id=operation_id,
                resume_ref=POLICY_PATH,
            )
        if reh_ref is not None:
            reh_raw = snapshot.read(reh_ref)
            _require(
                reh_dg is not None and codec.raw_digest(reh_raw) == reh_dg,
                reh_dg,
                codec.raw_digest(reh_raw),
                codec.ReasonCode.INPUT_STALE,
                entity_id=operation_id,
                resume_ref=reh_ref,
            )
            reh_doc = codec.strict_json_loads(reh_raw)
            _require(
                isinstance(reh_doc, dict)
                and reh_doc.get("schema_version") == REHEARSAL_RECEIPT_SCHEMA
                and reh_doc.get("ok") is True
                and reh_doc.get("rehearsal_binding_digest") == binding_digest
                and reh_doc.get("target_scope") == TARGET_SCOPE
                and reh_doc.get("contract_version") == CONTRACT_VERSION
                and reh_doc.get("compensation_preserved_post_edits") is True
                and reh_doc.get("compensation_preserved_task_status") is True
                and reh_doc.get("compensation_preserved_b_origins") is True,
                {"rehearsal_binding_digest": binding_digest, "ok": True},
                {
                    "rehearsal_binding_digest": None if not isinstance(reh_doc, dict) else reh_doc.get("rehearsal_binding_digest"),
                    "ok": None if not isinstance(reh_doc, dict) else reh_doc.get("ok"),
                },
                codec.ReasonCode.INPUT_STALE,
                entity_id=operation_id,
                resume_ref=reh_ref,
            )
    else:
        _require(
            sb["default_route"] == "A",
            "default_route == 'A' for compensate_policy_switch",
            sb["default_route"],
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
            "valid compensates relation referencing prior switch operation",
            comp,
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        prior_op_id = comp["operation_id"]
        codec.validate_business_id(prior_op_id)
        prior_commit_rel = f"docs/planning/b-route/commits/{prior_op_id}.json"
        prior_commit_raw = snapshot.read(prior_commit_rel)
        prior_vr = records.validate_record(prior_commit_raw, path=prior_commit_rel)
        _require(
            prior_vr.ok,
            "schema-valid prior commit receipt for compensation",
            None if prior_vr.ok else prior_vr.diagnostic.to_dict(),
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
            resume_ref=prior_commit_rel,
        )
        prior_commit_doc = codec.strict_json_loads(prior_commit_raw)
        _require(
            isinstance(prior_commit_doc, dict)
            and prior_commit_doc.get("operation_id") == prior_op_id
            and TARGET_SCOPE in (prior_commit_doc.get("scopes") or [])
            and any(
                isinstance(t, dict) and t.get("path") == POLICY_PATH
                for t in (prior_commit_doc.get("targets") or [])
            ),
            "prior policy:default commit receipt matching compensates.operation_id",
            {"operation_id": prior_op_id, "scopes": None if not isinstance(prior_commit_doc, dict) else prior_commit_doc.get("scopes")},
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
            resume_ref=prior_commit_rel,
        )
        _require(
            comp.get("frozen_digest") == prior_commit_doc.get("operation_digest"),
            prior_commit_doc.get("operation_digest"),
            comp.get("frozen_digest"),
            codec.ReasonCode.DIGEST_MISMATCH,
            entity_id=operation_id,
            resume_ref=prior_commit_rel,
        )
        prior_op_rel = journal._operation_ref(prior_op_id)
        if (root_path / prior_op_rel).is_file():
            prior_op = journal.read_operation(root_path, operation_id=prior_op_id)
            _require(
                prior_op.get("schema_version") == OPERATION_SCHEMA
                and prior_op.get("frozen_digest") == prior_commit_doc.get("operation_digest")
                and comp == _relation_for(prior_op),
                _relation_for(prior_op) if prior_op.get("schema_version") == OPERATION_SCHEMA else OPERATION_SCHEMA,
                comp,
                codec.ReasonCode.DIGEST_MISMATCH,
                entity_id=operation_id,
                resume_ref=prior_op_rel,
            )
        else:
            expected_effects = codec.canonical_digest(prior_commit_doc["targets"])
            expected_req_dg = codec.raw_digest(prior_commit_raw)
            _require(
                comp.get("effects_digest") == expected_effects
                and comp.get("request_raw_digest") == expected_req_dg,
                {"effects_digest": expected_effects, "request_raw_digest": expected_req_dg},
                {"effects_digest": comp.get("effects_digest"), "request_raw_digest": comp.get("request_raw_digest")},
                codec.ReasonCode.DIGEST_MISMATCH,
                entity_id=operation_id,
                resume_ref=prior_commit_rel,
            )

    # Pin all B-origin task IDs from task-origins.v1.json (never downgrade B tasks to A!)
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

    authority_refs_map: dict[str, tuple[str, str]] = {
        ADR_0040_PATH: ("newrouge.adr-markdown.v1", codec.raw_digest(adr_raw)),
        CATALOG_PATH: ("newrouge.b-route-catalog.v1", codec.raw_digest(catalog_raw)),
        ORIGINS_PATH: ("newrouge.b-route-origins.v1", codec.raw_digest(origins_raw)),
        REWARD_DUAL_PATH_EVIDENCE_PATH: ("newrouge.b-route-reward-dual-path-evidence.v1", codec.raw_digest(ev_raw)),
    }
    for fref in candidate_policy.get("frozen_a_refs", []):
        for fentry in fref.get("files", []):
            fpath = fentry["path"]
            fraw = snapshot.read(fpath, optional=fpath.startswith("logs/"))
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
    if prereq.get("rehearsal_receipt_ref") is not None and prereq.get("rehearsal_receipt_digest") is not None:
        authority_refs_map[prereq["rehearsal_receipt_ref"]] = (
            REHEARSAL_RECEIPT_SCHEMA,
            prereq["rehearsal_receipt_digest"],
        )
    authority_refs = [
        {"path": p, "schema_version": sv, "raw_digest": d}
        for p, (sv, d) in sorted(authority_refs_map.items())
    ]

    scope_ids = _policy_scope_ids()
    allocations = {
        "policy_id": candidate_policy["policy_id"],
        "policy_revision": candidate_policy["policy_revision"],
        "target_scope": TARGET_SCOPE,
        "contract_version": CONTRACT_VERSION,
        "preserved_b_task_ids": preserved_b_task_ids,
        "task_definitions": {str(tid): snapshot.tasks[tid] for tid in preserved_b_task_ids if tid in snapshot.tasks},
    }
    switch_meta = {
        "action": action,
        "target_scope": TARGET_SCOPE,
        "contract_version": CONTRACT_VERSION,
        "candidate_policy_digest": request["candidate_policy_digest"],
        "policy_before_digest": codec.raw_digest(policy_raw),
        "policy_after_digest": codec.raw_digest(after_policy_raw),
        "origins_digest": codec.raw_digest(origins_raw),
        "catalog_before_digest": codec.raw_digest(catalog_raw),
        "rehearsal_binding_digest": binding_digest,
        "preserved_b_task_ids": preserved_b_task_ids,
    }
    frozen = {
        "producer": PRODUCER,
        "request": deepcopy(request),
        "allocations": allocations,
        "scope_ids": scope_ids,
        "authority_refs": authority_refs,
        "targets": [target],
        "switch_meta": switch_meta,
    }
    journal._operation_schema(frozen, "Frozen", schema_id=OPERATION_SCHEMA)

    # Dry-run validate future receipt + catalog bundle before any disk write!
    candidates: dict[str, bytes] = {
        POLICY_PATH: after_policy_raw,
        CATALOG_PATH: catalog_raw,
    }
    full_receipt = projection.receipt_for_frozen(
        operation_id=operation_id,
        frozen=frozen,
        resolved_definitions=[],
        catalog_before=catalog_raw,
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
    meta = envelope["frozen"]["switch_meta"]
    return {
        "producer": PRODUCER,
        "operation_id": envelope["operation_id"],
        "state": envelope["state"],
        "action": meta["action"],
        "target_scope": meta["target_scope"],
        "contract_version": meta["contract_version"],
        "scope_ids": envelope["frozen"]["scope_ids"],
        "request_digest": envelope["request_digest"],
        "frozen_digest": envelope["frozen_digest"],
        "policy_revision": envelope["frozen"]["allocations"]["policy_revision"],
        "rehearsal_binding_digest": meta["rehearsal_binding_digest"],
        "resume_ref": journal._operation_ref(envelope["operation_id"]),
        "formal_adoption": False,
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
                "complete governed policy_switch evidence",
                f"{type(error).__name__}: {error}",
                entity_id=operation_id if type(operation_id) is str else None,
            )

    return checked


def _run_prepare_or_reserve(root: Path, operation_id: str, request_raw: bytes, *, reserve_only: bool = False) -> dict[str, Any]:
    root = Path(root).resolve()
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
        "existing prepared policy_switch operation",
        operation_id,
        codec.ReasonCode.FILE_NOT_FOUND,
        entity_id=operation_id,
    )
    if existing is not None:
        _require(
            existing["schema_version"] == OPERATION_SCHEMA,
            OPERATION_SCHEMA,
            existing["schema_version"],
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        _require(
            existing["request_digest"] == codec.canonical_digest(request),
            "same ID and complete request for policy_switch",
            operation_id,
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        if commit.validate_local(root, existing) is not None:
            return _op_result(existing)
        request = existing["frozen"]["request"]
        request_raw = base64.b64decode(existing["request_raw_base64"], validate=True)

    op_scope.initialize_lock_namespace(root)
    read_op = operation_id if existing is not None else None
    snapshot, frozen = build(root, request, read_operation_id=read_op)
    if existing is not None:
        _require(
            frozen["allocations"] == existing["frozen"]["allocations"]
            and frozen["scope_ids"] == existing["frozen"]["scope_ids"]
            and frozen["targets"] == existing["frozen"]["targets"],
            "unchanged frozen policy_switch operation between prepare and reserve",
            operation_id,
            codec.ReasonCode.INPUT_STALE,
            entity_id=operation_id,
        )
        frozen = existing["frozen"]

    with op_scope.business_guard(root, frozen["scope_ids"], operation_id=operation_id):
        snapshot.verify()
        current = journal.operation_inventory(root)
        live_existing = next((row for row in current if row["operation_id"] == operation_id), None)
        _require(
            not reserve_only or live_existing is not None,
            "existing prepared policy_switch operation under lease",
            operation_id,
            codec.ReasonCode.FILE_NOT_FOUND,
            entity_id=operation_id,
        )
        if live_existing is not None:
            _require(
                live_existing["request_digest"] == codec.canonical_digest(request)
                and live_existing["frozen"] == frozen,
                "unchanged persisted policy_switch operation under lease",
                operation_id,
                codec.ReasonCode.CONFLICT,
                entity_id=operation_id,
            )
            new_state = "reserved" if (reserve_only or live_existing["state"] == "reserved") else live_existing["state"]
            value = {**live_existing, "state": new_state}
        else:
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
            "complete persisted policy_switch operation",
            operation_id,
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        return _op_result(persisted)


@_public
def prepare(root: Path | str, *, operation_id: str, request: dict[str, Any] | bytes) -> dict[str, Any]:
    raw = request if type(request) is bytes else projection.serialized(request)
    return _run_prepare_or_reserve(Path(root).resolve(), operation_id, raw, reserve_only=False)


@_public
def reserve(root: Path | str, *, operation_id: str) -> dict[str, Any]:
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
    )


@contextmanager
def commit_context(root: Path, *, operation_id: str):
    """Initial apply admission context for shared _b_route_commit.execute."""
    root = Path(root).resolve()
    envelope = journal.read_operation(root, operation_id=operation_id)
    _require(
        envelope["schema_version"] == OPERATION_SCHEMA
        and envelope.get("frozen", {}).get("producer") == PRODUCER
        and envelope["state"] == "reserved",
        "reserved policy_switch operation",
        operation_id,
        codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )
    snapshot, checked_frozen = build(root, envelope["frozen"]["request"], read_operation_id=operation_id)
    _require(
        checked_frozen["allocations"] == envelope["frozen"]["allocations"]
        and checked_frozen["scope_ids"] == envelope["frozen"]["scope_ids"]
        and checked_frozen["targets"] == envelope["frozen"]["targets"]
        and checked_frozen["switch_meta"] == envelope["frozen"]["switch_meta"],
        "unchanged reserved policy_switch semantics before apply freeze",
        operation_id,
        codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
    )
    snapshot.verify()
    yield snapshot, envelope


def verify_saved(root: Path, envelope: dict[str, Any]) -> None:
    """Re-verify saved policy_switch operation envelope during unfinished commit/recover."""
    root = Path(root).resolve()
    journal._operation_validate(root, envelope)
    op_scope._legacy_pending(root, None)
    _require(
        envelope["schema_version"] == OPERATION_SCHEMA
        and envelope["frozen"]["producer"] == PRODUCER,
        OPERATION_SCHEMA,
        envelope["schema_version"],
        codec.ReasonCode.SCHEMA_MISMATCH,
        entity_id=envelope.get("operation_id"),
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
        "same reviewed policy_switch rules",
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
            "unchanged policy_switch input or exact sealed policy target image",
            rel,
            codec.ReasonCode.INPUT_STALE,
        )
        facts.file(name, actual)

    for ref in envelope["frozen"]["authority_refs"]:
        if ref["path"] == records.CATALOG_PATH:
            continue
        actual = _digest(_read(root, ref["path"], optional=True))
        key = str(root / ref["path"])
        if ref["path"].startswith("logs/") and actual is None and key not in intent["files"]:
            continue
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


def _execute_commit_lifecycle(root: Path, operation_id: str, request: dict[str, Any]) -> dict[str, Any]:
    """Run prepare -> reserve -> apply -> verify -> publish through shared commit owner."""
    prep = prepare(root, operation_id=operation_id, request=request)
    resv = reserve(root, operation_id=operation_id)
    app = commit.execute(root, operation_id=operation_id, stage="apply")
    ver = commit.execute(root, operation_id=operation_id, stage="verify")
    pub = commit.execute(root, operation_id=operation_id, stage="publish")
    return {
        "prepare": prep,
        "reserve": resv,
        "apply": app,
        "verify": ver,
        "publish": pub,
    }


def _write_non_reserved_log_json(root: Path, log_rel: str, payload: dict[str, Any], *, overwrite: bool = False) -> Path:
    target, cleaned, root_path = observability.validate_reserved_log_write_path(
        root, log_rel, suffix=".json", field="rehearsal_log",
    )
    if alignment._is_alignment_reserved_report_path(cleaned):
        _fail(
            codec.ReasonCode.UNSAFE_PATH,
            "non-reserved logs/**/*.json path",
            cleaned,
            resume_ref=cleaned,
            stage=codec.Stage.PATH,
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    observability._check_ancestors_no_reparse(root_path, target)
    inventory.no_reparse(target)
    data = projection.serialized(payload)
    if overwrite:
        tmp = target.with_name(f".{target.name}.tmp")
        with tmp.open("wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, target)
    else:
        if os.path.lexists(target):
            _fail(
                codec.ReasonCode.CONFLICT,
                "non-existing log path (no overwrite)",
                cleaned,
                resume_ref=cleaned,
                stage=codec.Stage.TARGET,
            )
        with target.open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    return target


def run_isolated_rehearsal(
    root: Path | str,
    *,
    operation_id: str = DEFAULT_OPERATION_ID,
    candidate_policy: dict[str, Any] | None = None,
    rehearsal_log_path: str | None = None,
    overwrite_log: bool = False,
) -> dict[str, Any]:
    """AC-3: Isolated switch + post-edit/status + governed compensation rehearsal.

    Never mutates live `catalog.v1.json`, `policy.v1.json`, or Knowledge pointers.
    """
    root_path = observability._validate_root(root)
    live_before = _governance_snapshot(root_path)
    _, live_policy_doc = _read_json(root_path, POLICY_PATH)
    cand = deepcopy(candidate_policy) if candidate_policy is not None else build_candidate_policy(
        root_path,
        current_policy_doc=live_policy_doc,
        target_default_route="B",
        a_write_allowed=True,
    )
    binding_digest = compute_rehearsal_binding_digest(
        cand,
        target_scope=TARGET_SCOPE,
        contract_version=CONTRACT_VERSION,
    )

    diagnostics: list[dict[str, Any]] = []
    switch_ok = False
    idempotent_noop_ok = False
    compensation_ok = False
    post_edit_preserved = False
    task_status_preserved = False
    b_origins_preserved = False
    drift_invalidates_binding = False
    rehearsal_switch_rev: int | None = None
    rehearsal_comp_rev: int | None = None

    with tempfile.TemporaryDirectory(prefix="nr-b-switch-rehearsal-") as td:
        iso_root = Path(td) / "workspace"
        iso_root.mkdir()
        _materialize_isolated_governance_workspace(root_path, iso_root)

        with _active_rehearsal_workspace(iso_root):
            # (a) Candidate switch apply in isolated workspace
            sw_req = build_switch_request(
                iso_root,
                operation_id=operation_id,
                action="switch_default_to_b",
                candidate_policy=cand,
                rehearsal_receipt_ref=None,
                rehearsal_receipt_digest=None,
            )
            sw_lifecycle = _execute_commit_lifecycle(iso_root, operation_id, sw_req)
        _, switched_pol = _read_json(iso_root, POLICY_PATH)
        _, switched_cat = _read_json(iso_root, CATALOG_PATH)
        rehearsal_switch_rev = switched_pol["policy_revision"]
        switch_ok = (
            sw_lifecycle["publish"]["published"] is True
            and switched_pol["switch_boundary"]["default_route"] == "B"
            and switched_pol["switch_boundary"]["a_write_allowed"] is True
            and any(
                sh.get("scope_id") == TARGET_SCOPE
                and sh["receipt_ref"]["entity_id"] == operation_id
                for sh in switched_cat["scope_heads"]
            )
        )

        # Idempotent repeat of exact same operation_id + request returns noop=True
        repeat_pub = commit.execute(iso_root, operation_id=operation_id, stage="publish")
        idempotent_noop_ok = repeat_pub.get("published") is True and repeat_pub.get("noop") is True

        # (b) Simulate post-switch legitimate Task status progress + human post-edit
        tasks_path = iso_root / task_resolver.TRIPLET["master"]
        master_doc = codec.strict_json_loads(tasks_path.read_bytes())
        simulated_task_id = 84
        for row in master_doc["master"]["tasks"]:
            if row.get("id") == simulated_task_id:
                row["status"] = "in-progress"
                break
        tasks_after_progress_bytes = projection.serialized(master_doc)
        tasks_path.write_bytes(tasks_after_progress_bytes)
        tasks_after_progress_digest = codec.raw_digest(tasks_after_progress_bytes)

        human_note_path = iso_root / "docs/workflows/rehearsal-post-edit-note.md"
        human_note_bytes = b"# Rehearsal Post-Edit Marker\nPreserved across policy compensation.\n"
        human_note_path.parent.mkdir(parents=True, exist_ok=True)
        human_note_path.write_bytes(human_note_bytes)
        human_note_digest = codec.raw_digest(human_note_bytes)

        # (c) Governed compensation rehearsal restoring default_route="A" monotonically (rev + 1)
        sw_envelope = journal.read_operation(iso_root, operation_id=operation_id)
        comp_op_id = f"{operation_id}-comp-rehearsal"
        comp_candidate = build_candidate_policy(
            iso_root,
            current_policy_doc=switched_pol,
            target_default_route="A",
            a_write_allowed=True,
        )
        comp_req = build_switch_request(
            iso_root,
            operation_id=comp_op_id,
            action="compensate_policy_switch",
            candidate_policy=comp_candidate,
            rehearsal_receipt_ref=None,
            rehearsal_receipt_digest=None,
            compensates=_relation_for(sw_envelope),
        )
        comp_lifecycle = _execute_commit_lifecycle(iso_root, comp_op_id, comp_req)
        _, comp_pol = _read_json(iso_root, POLICY_PATH)
        _, comp_orig = _read_json(iso_root, ORIGINS_PATH)
        rehearsal_comp_rev = comp_pol["policy_revision"]

        compensation_ok = (
            comp_lifecycle["publish"]["published"] is True
            and comp_pol["policy_revision"] == rehearsal_switch_rev + 1
            and comp_pol["switch_boundary"]["default_route"] == "A"
            and comp_pol["switch_boundary"]["a_write_allowed"] is True
            and comp_pol["frozen_a_refs"] == cand["frozen_a_refs"]
        )
        post_edit_preserved = (
            human_note_path.is_file()
            and codec.raw_digest(human_note_path.read_bytes()) == human_note_digest
        )
        task_status_preserved = (
            codec.raw_digest(tasks_path.read_bytes()) == tasks_after_progress_digest
            and next(
                r.get("status")
                for r in codec.strict_json_loads(tasks_path.read_bytes())["master"]["tasks"]
                if r.get("id") == simulated_task_id
            )
            == "in-progress"
        )
        comp_b_ids = sorted(row["task_id"] for row in comp_orig.get("tasks", []))
        res_134 = task_resolver.resolve_task_origin(iso_root, 134)
        res_135 = task_resolver.resolve_task_origin(iso_root, 135)
        b_origins_preserved = (
            all(tid in comp_b_ids for tid in EXPECTED_B_TASK_IDS)
            and res_134.get("ok") is True
            and res_134.get("route") == "B"
            and res_135.get("ok") is True
            and res_135.get("route") == "B"
        )

        # (d) Drift check: mutating candidate_policy or contract_version invalidates binding digest
        drifted_cand = deepcopy(cand)
        drifted_cand["switch_boundary"]["allowed_a_operations"] = ["resume-task"]
        drifted_policy_digest = compute_rehearsal_binding_digest(
            drifted_cand,
            target_scope=TARGET_SCOPE,
            contract_version=CONTRACT_VERSION,
        )
        drifted_contract_digest = compute_rehearsal_binding_digest(
            cand,
            target_scope=TARGET_SCOPE,
            contract_version="newrouge.b-route-policy.v2",
        )
        drift_invalidates_binding = (
            drifted_policy_digest != binding_digest
            and drifted_contract_digest != binding_digest
        )

    live_after = _governance_snapshot(root_path)
    live_untouched = live_before == live_after
    if not live_untouched:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            "isolated_rehearsal",
            "live governance and Knowledge publish pointers byte-identical after rehearsal",
            {"before": live_before, "after": live_after},
            CATALOG_PATH,
        ))

    ok = (
        switch_ok
        and idempotent_noop_ok
        and compensation_ok
        and post_edit_preserved
        and task_status_preserved
        and b_origins_preserved
        and drift_invalidates_binding
        and live_untouched
    )
    receipt = {
        "schema_version": REHEARSAL_RECEIPT_SCHEMA,
        "ok": ok,
        "status": "passed" if ok else "blocked",
        "is_formal_commit": False,
        "live_catalog_mutated": not live_untouched,
        "publish_pointer_mutated": False,
        "operation_id": operation_id,
        "target_scope": TARGET_SCOPE,
        "contract_version": CONTRACT_VERSION,
        "candidate_policy_digest": codec.canonical_digest(cand),
        "rehearsal_binding_digest": binding_digest,
        "rehearsal_switch_policy_revision": rehearsal_switch_rev,
        "rehearsal_compensation_policy_revision": rehearsal_comp_rev,
        "switch_apply_ok": switch_ok,
        "idempotent_noop_ok": idempotent_noop_ok,
        "compensation_apply_ok": compensation_ok,
        "compensation_preserved_post_edits": post_edit_preserved,
        "compensation_preserved_task_status": task_status_preserved,
        "compensation_preserved_b_origins": b_origins_preserved,
        "drift_invalidates_binding": drift_invalidates_binding,
        "preserved_b_task_ids": list(EXPECTED_B_TASK_IDS),
        "rehearsal_log_path": None,
        "diagnostics": diagnostics,
    }
    if rehearsal_log_path is not None:
        written = _write_non_reserved_log_json(root_path, rehearsal_log_path, receipt, overwrite=overwrite_log)
        receipt["rehearsal_log_path"] = rehearsal_log_path
        receipt["rehearsal_log_raw_digest"] = codec.raw_digest(written.read_bytes())
    return receipt


def build_default_switch_record(
    root: Path | str,
    *,
    operation_id: str = DEFAULT_OPERATION_ID,
    rehearsal_binding_digest: str,
    rehearsal_log_path: str | None = DEFAULT_REHEARSAL_LOG_PATH,
    rehearsal_log_raw_digest: str | None = None,
) -> dict[str, Any]:
    """Construct compact versioned summary docs/planning/b-route/default-switch-record.v1.json."""
    root_path = observability._validate_root(root)
    pol_raw, pol_doc = _read_json(root_path, POLICY_PATH)
    orig_raw, orig_doc = _read_json(root_path, ORIGINS_PATH)
    cat_raw, cat_doc = _read_json(root_path, CATALOG_PATH)
    sw_commit_rel = f"docs/planning/b-route/commits/{operation_id}.json"
    commit_raw, _ = _read_json(root_path, sw_commit_rel)
    ev_raw = _read_bytes(root_path, REWARD_DUAL_PATH_EVIDENCE_PATH)
    assert pol_raw is not None and orig_raw is not None and cat_raw is not None and commit_raw is not None and ev_raw is not None

    sb = pol_doc["switch_boundary"]
    preserved_b = sorted(row["task_id"] for row in orig_doc.get("tasks", []))
    return {
        "schema_version": SWITCH_RECORD_SCHEMA,
        "story_key": "5-8-在证据齐备后切换新增需求默认入口为b",
        "operation_id": operation_id,
        "target_scope": TARGET_SCOPE,
        "contract_version": CONTRACT_VERSION,
        "policy": {
            "path": POLICY_PATH,
            "policy_id": pol_doc["policy_id"],
            "policy_revision": pol_doc["policy_revision"],
            "default_route": sb["default_route"],
            "a_write_allowed": sb["a_write_allowed"],
            "allowed_a_operations": list(sb["allowed_a_operations"]),
            "raw_digest": codec.raw_digest(pol_raw),
            "canonical_digest": codec.canonical_digest(pol_doc),
        },
        "commit_receipt": {
            "path": sw_commit_rel,
            "operation_id": operation_id,
            "raw_digest": codec.raw_digest(commit_raw),
        },
        "catalog": {
            "path": CATALOG_PATH,
            "revision": cat_doc["revision"],
            "raw_digest": codec.raw_digest(cat_raw),
        },
        "origins": {
            "path": ORIGINS_PATH,
            "revision": orig_doc["revision"],
            "raw_digest": codec.raw_digest(orig_raw),
            "preserved_b_task_ids": preserved_b,
        },
        "prerequisites": {
            "story_4_9_consumer_alignment_verified": True,
            "story_4_10_windows_fault_recovery_verified": True,
            "story_5_7_reward_dual_path_evidence_path": REWARD_DUAL_PATH_EVIDENCE_PATH,
            "story_5_7_reward_dual_path_evidence_digest": codec.raw_digest(ev_raw),
        },
        "rehearsal": {
            "rehearsal_binding_digest": rehearsal_binding_digest,
            "rehearsal_log_path": rehearsal_log_path,
            "rehearsal_log_raw_digest": rehearsal_log_raw_digest,
            "isolated_compensation_verified": True,
            "live_pointers_mutated_during_rehearsal": False,
        },
        "invariants": {
            "default_b_enabled": sb["default_route"] == "B",
            "a_write_compatibility_retired": False,
            "runtime_verified": False,
            "whole_game_accepted": False,
            "publish_pointer_mutated": False,
            "second_state_machine_created": False,
            "independent_a_exit_gate_remaining": True,
        },
    }


def _write_switch_record_under_boundary(
    root_path: Path,
    *,
    operation_id: str,
    record_doc: dict[str, Any],
) -> None:
    """Persist default-switch-record.v1.json under governed business_guard + writer_boundary."""
    op_scope.initialize_lock_namespace(root_path)
    rec_path = journal._operation_path(root_path, SWITCH_RECORD_PATH)
    rec_path.parent.mkdir(parents=True, exist_ok=True)
    before_pol = _read_bytes(root_path, POLICY_PATH)
    before_cat = _read_bytes(root_path, CATALOG_PATH)

    def unchanged() -> None:
        _require(
            _read_bytes(root_path, POLICY_PATH) == before_pol
            and _read_bytes(root_path, CATALOG_PATH) == before_cat,
            "unchanged policy and catalog while persisting switch record",
            operation_id,
            codec.ReasonCode.INPUT_STALE,
            entity_id=operation_id,
        )

    with op_scope.business_guard(root_path, _policy_scope_ids(), operation_id=operation_id):
        with op_scope.writer_boundary(root_path, recheck=unchanged):
            commit._replace(root_path, SWITCH_RECORD_PATH, projection.serialized(record_doc))


def _extract_rehearsal_ref_from_commit(commit_doc: dict[str, Any]) -> tuple[str | None, str | None]:
    for entry in commit_doc.get("authority") or []:
        if not isinstance(entry, dict):
            continue
        epath = entry.get("path")
        if (
            type(epath) is str
            and epath.startswith("logs/")
            and epath.endswith(".json")
            and "b-route-protection" not in epath
        ):
            return epath, entry.get("after_digest") or entry.get("before_digest")
    return None, None


def apply_default_switch(
    root: Path | str,
    *,
    operation_id: str = DEFAULT_OPERATION_ID,
    rehearsal_log_path: str | None = DEFAULT_REHEARSAL_LOG_PATH,
    write_record: bool = True,
    include_alignment_probes: bool = True,
) -> dict[str, Any]:
    """AC-1..AC-4: Re-verify prereqs + boundary, run isolated rehearsal, and commit live switch."""
    root_path = observability._validate_root(root)
    codec.validate_business_id(operation_id)
    pointers_before = _pointer_snapshot(root_path)

    # Idempotent short-circuit if already committed with exact policy_switch operation_id (journal or clean-clone receipt)
    existing_ops = {row["operation_id"]: row for row in journal.operation_inventory(root_path)}
    commit_rel = f"docs/planning/b-route/commits/{operation_id}.json"
    has_commit_receipt = (root_path / commit_rel).exists()

    if operation_id in existing_ops:
        env = existing_ops[operation_id]
        env_meta = (env.get("frozen") or {}).get("switch_meta") or {}
        _require(
            env.get("schema_version") == OPERATION_SCHEMA
            and (env.get("frozen") or {}).get("producer") == PRODUCER
            and env_meta.get("action") == "switch_default_to_b",
            {"schema_version": OPERATION_SCHEMA, "producer": PRODUCER, "action": "switch_default_to_b"},
            {
                "schema_version": env.get("schema_version"),
                "producer": (env.get("frozen") or {}).get("producer"),
                "action": env_meta.get("action"),
            },
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
            resume_ref=journal._operation_ref(operation_id),
        )
        _require(
            commit.terminal_valid(root_path, env),
            "terminal valid committed switch_default_to_b operation",
            env.get("state"),
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
            resume_ref=journal._operation_ref(operation_id),
        )
        pol_raw, pol_doc = _read_json(root_path, POLICY_PATH)
        env_target = next(
            (t for t in ((env.get("frozen") or {}).get("targets") or []) if isinstance(t, dict) and t.get("path") == POLICY_PATH),
            None,
        )
        sb = (pol_doc or {}).get("switch_boundary") if isinstance(pol_doc, dict) else {}
        _require(
            pol_raw is not None
            and isinstance(env_target, dict)
            and env_target.get("after_raw_digest") == codec.raw_digest(pol_raw)
            and sb.get("default_route") == "B"
            and sb.get("a_write_allowed") is True,
            "committed switch_default_to_b target matching live default-B policy",
            {
                "target_after_digest": None if not isinstance(env_target, dict) else env_target.get("after_raw_digest"),
                "live_policy_digest": None if pol_raw is None else codec.raw_digest(pol_raw),
                "default_route": sb.get("default_route"),
            },
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
            resume_ref=POLICY_PATH,
        )
        pub = commit.execute(root_path, operation_id=operation_id, stage="publish")
        record_recovered = False
        if write_record and not (root_path / SWITCH_RECORD_PATH).exists():
            req_prereq = ((env.get("frozen") or {}).get("request") or {}).get("prerequisites") or {}
            record_doc = build_default_switch_record(
                root_path,
                operation_id=operation_id,
                rehearsal_binding_digest=env_meta["rehearsal_binding_digest"],
                rehearsal_log_path=req_prereq.get("rehearsal_receipt_ref"),
                rehearsal_log_raw_digest=req_prereq.get("rehearsal_receipt_digest"),
            )
            _write_switch_record_under_boundary(root_path, operation_id=operation_id, record_doc=record_doc)
            record_recovered = True
        return {
            "ok": True,
            "status": "committed_noop",
            "operation_id": operation_id,
            "published": pub["published"],
            "noop": pub["noop"],
            "default_b_enabled": True,
            "switch_record_path": SWITCH_RECORD_PATH if (write_record and (root_path / SWITCH_RECORD_PATH).exists()) else None,
            "switch_record_recovered": record_recovered,
            **STATIC_INVARIANTS,
            "diagnostics": [],
        }

    if has_commit_receipt:
        commit_raw, commit_doc = _read_json(root_path, commit_rel)
        assert commit_raw is not None
        vr = records.validate_record(commit_raw, path=commit_rel)
        _require(
            vr.ok and isinstance(commit_doc, dict),
            "schema-valid commit receipt",
            None if vr.ok else vr.diagnostic.to_dict(),
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
            resume_ref=commit_rel,
        )
        policy_target = next(
            (t for t in (commit_doc.get("targets") or []) if isinstance(t, dict) and t.get("path") == POLICY_PATH),
            None,
        )
        _require(
            commit_doc.get("operation_id") == operation_id
            and TARGET_SCOPE in (commit_doc.get("scopes") or [])
            and isinstance(policy_target, dict),
            "policy:default switch_default_to_b commit receipt",
            {"operation_id": commit_doc.get("operation_id"), "scopes": commit_doc.get("scopes")},
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
            resume_ref=commit_rel,
        )
        pol_raw, pol_doc = _read_json(root_path, POLICY_PATH)
        cat_raw, cat_doc = _read_json(root_path, CATALOG_PATH)
        sb = (pol_doc or {}).get("switch_boundary") if isinstance(pol_doc, dict) else {}
        pol_dg = codec.raw_digest(pol_raw) if pol_raw is not None else None
        commit_dg = codec.raw_digest(commit_raw)
        head_match = any(
            isinstance(sh, dict)
            and sh.get("scope_id") == TARGET_SCOPE
            and isinstance(sh.get("receipt_ref"), dict)
            and sh["receipt_ref"].get("path") == commit_rel
            and sh["receipt_ref"].get("digest") == commit_dg
            for sh in ((cat_doc or {}).get("scope_heads") or [])
        )
        _require(
            pol_dg is not None
            and policy_target.get("after_digest") == pol_dg
            and sb.get("default_route") == "B"
            and sb.get("a_write_allowed") is True
            and list(sb.get("allowed_a_operations") or []) == list(ALLOWED_A_OPERATIONS)
            and ((cat_doc or {}).get("policy_ref") or {}).get("digest") == pol_dg
            and head_match,
            "committed clean-clone policy:default switch receipt matching live policy and catalog",
            {
                "policy_digest_match": policy_target.get("after_digest") == pol_dg,
                "default_route": sb.get("default_route"),
                "head_match": head_match,
            },
            codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
            resume_ref=commit_rel,
        )
        record_recovered = False
        if write_record and not (root_path / SWITCH_RECORD_PATH).exists():
            reh_path_rec, reh_dg_rec = _extract_rehearsal_ref_from_commit(commit_doc)
            binding_dg = compute_rehearsal_binding_digest(
                pol_doc,
                target_scope=TARGET_SCOPE,
                contract_version=CONTRACT_VERSION,
            )
            record_doc = build_default_switch_record(
                root_path,
                operation_id=operation_id,
                rehearsal_binding_digest=binding_dg,
                rehearsal_log_path=reh_path_rec,
                rehearsal_log_raw_digest=reh_dg_rec,
            )
            _write_switch_record_under_boundary(root_path, operation_id=operation_id, record_doc=record_doc)
            record_recovered = True
        return {
            "ok": True,
            "status": "committed_noop",
            "operation_id": operation_id,
            "published": True,
            "noop": True,
            "default_b_enabled": True,
            "switch_record_path": SWITCH_RECORD_PATH if (write_record and (root_path / SWITCH_RECORD_PATH).exists()) else None,
            "switch_record_recovered": record_recovered,
            **STATIC_INVARIANTS,
            "diagnostics": [],
        }

    # AC-1: Prerequisites
    prereqs = check_prerequisites(root_path, include_alignment_probes=include_alignment_probes)
    _require(
        prereqs["ok"],
        "all Story 5.8 prerequisites satisfied (4.9, 4.10, 5.7, zero pending, exact before digests)",
        prereqs["diagnostics"],
        codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )

    # AC-2: Frozen-A & B-origin boundary + candidate build
    _, current_policy = _read_json(root_path, POLICY_PATH)
    candidate_policy = build_candidate_policy(
        root_path,
        current_policy_doc=current_policy,
        target_default_route="B",
        a_write_allowed=True,
    )
    boundary = verify_frozen_a_and_b_origin_boundary(root_path, candidate_policy=candidate_policy)
    _require(
        boundary["ok"],
        "valid frozen-A and B-origin boundary",
        boundary["diagnostics"],
        codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )

    # AC-3: Bound isolated switch + compensation rehearsal before live apply
    rehearsal = run_isolated_rehearsal(
        root_path,
        operation_id=operation_id,
        candidate_policy=candidate_policy,
        rehearsal_log_path=rehearsal_log_path,
        overwrite_log=False,
    )
    _require(
        rehearsal["ok"],
        "isolated switch and compensation rehearsal passed",
        rehearsal,
        codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )

    # Re-verify live prerequisites and before digests immediately prior to live commit
    live_check = check_prerequisites(root_path, include_alignment_probes=include_alignment_probes)
    _require(
        live_check["ok"] is True and live_check["before_digests"] == prereqs["before_digests"],
        {"ok": True, "before_digests": prereqs["before_digests"]},
        {"ok": live_check["ok"], "before_digests": live_check["before_digests"], "diagnostics": live_check.get("diagnostics")},
        codec.ReasonCode.INPUT_STALE if live_check["before_digests"] != prereqs["before_digests"] else codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=POLICY_PATH,
    )

    # AC-4: Governed live commit via shared journal / receipt / catalog-last
    req = build_switch_request(
        root_path,
        operation_id=operation_id,
        action="switch_default_to_b",
        candidate_policy=candidate_policy,
        rehearsal_receipt_ref=rehearsal.get("rehearsal_log_path"),
        rehearsal_receipt_digest=rehearsal.get("rehearsal_log_raw_digest"),
        consumer_alignment_ok=True,
        e2e_recovery_ready=True,
    )
    lifecycle = _execute_commit_lifecycle(root_path, operation_id, req)

    record_written_path: str | None = None
    if write_record:
        record_doc = build_default_switch_record(
            root_path,
            operation_id=operation_id,
            rehearsal_binding_digest=rehearsal["rehearsal_binding_digest"],
            rehearsal_log_path=rehearsal.get("rehearsal_log_path"),
            rehearsal_log_raw_digest=rehearsal.get("rehearsal_log_raw_digest"),
        )
        _write_switch_record_under_boundary(root_path, operation_id=operation_id, record_doc=record_doc)
        record_written_path = SWITCH_RECORD_PATH

    pointers_after = _pointer_snapshot(root_path)
    _require(
        pointers_before == pointers_after,
        "Knowledge publish pointers untouched by policy switch",
        {"before": pointers_before, "after": pointers_after},
        codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )

    return {
        "ok": True,
        "status": "committed",
        "operation_id": operation_id,
        "published": lifecycle["publish"]["published"],
        "noop": lifecycle["publish"]["noop"],
        "policy_revision": candidate_policy["policy_revision"],
        "default_b_enabled": True,
        "rehearsal_binding_digest": rehearsal["rehearsal_binding_digest"],
        "rehearsal_log_path": rehearsal.get("rehearsal_log_path"),
        "switch_record_path": record_written_path,
        **STATIC_INVARIANTS,
        "diagnostics": [],
    }


def _verify_post_switch_enforcement_probes(root: Path, *, run_isolated_probes: bool) -> dict[str, Any]:
    """AC-5: Verify post-switch enforcement on live repo + isolated multi-entrypoint negative/positive probes."""
    diagnostics: list[dict[str, Any]] = []
    checks: dict[str, Any] = {}

    # 1. Live B-origin tasks 134 and 135 resolve to route="B"
    res_134 = task_resolver.resolve_task_origin(root, 134)
    res_135 = task_resolver.resolve_task_origin(root, 135)
    b_tasks_live_ok = (
        res_134.get("ok") is True
        and res_134.get("route") == "B"
        and res_135.get("ok") is True
        and res_135.get("route") == "B"
    )
    checks["live_b_tasks_resolve_b"] = b_tasks_live_ok
    if not b_tasks_live_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            "tasks:134,135",
            "live B-origin tasks 134 and 135 resolve to route='B'",
            {"134": res_134.get("route"), "135": res_135.get("route")},
            ORIGINS_PATH,
        ))

    # 2. Live proven frozen-A task 128 bounded operability (when local protection snapshot exists) and disallowed op blocked,
    #    plus unproven legacy task 84 fail-closed under resume-task
    has_local_prot = (root / "logs/ci/2026-11-26/b-route-protection/reward-52-prot/snapshot.json").is_file()
    if has_local_prot:
        res_128_ok = task_resolver.resolve_task_origin(root, 128, operation="resume-task")
        res_128_bad = task_resolver.resolve_task_origin(root, 128, operation="compile-triplet")
        res_84_unproven = task_resolver.resolve_task_origin(root, 84, operation="resume-task")
        frozen_a_live_ok = (
            res_128_ok.get("ok") is True
            and res_128_ok.get("route") == "A"
            and (res_128_ok.get("frozen_a_boundary") or {}).get("a_write_allowed") is True
            and (res_128_ok.get("frozen_a_boundary") or {}).get("default_route") == "B"
            and res_128_bad.get("ok") is False
            and res_128_bad.get("route") == "blocked"
            and res_128_bad.get("route_required") == "B"
            and res_84_unproven.get("ok") is False
            and res_84_unproven.get("route") == "blocked"
            and res_84_unproven.get("route_required") == "B"
        )
        checks["live_frozen_a_bounded_operable"] = frozen_a_live_ok
        if not frozen_a_live_ok:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.BUNDLE,
                "task:128,84",
                "proven frozen legacy task 128 allowed under resume-task and blocked under disallowed op; unproven task 84 blocked",
                {
                    "task_128_resume_task": {"ok": res_128_ok.get("ok"), "route": res_128_ok.get("route")},
                    "task_128_disallowed": {"ok": res_128_bad.get("ok"), "route": res_128_bad.get("route"), "route_required": res_128_bad.get("route_required")},
                    "task_84_unproven": {"ok": res_84_unproven.get("ok"), "route": res_84_unproven.get("route"), "route_required": res_84_unproven.get("route_required")},
                },
                POLICY_PATH,
            ))
    else:
        checks["live_frozen_a_bounded_operable"] = "clean_clone_deferred_to_policy_check"

    # 3. Live Knowledge projection & Planning Page preview reflect switched policy without mutating pointers
    ptrs_before = _pointer_snapshot(root)
    proj = knowledge_projection.build_b_route_knowledge_projection(root, mode="workspace_preview")
    page = planning_page.inspect_planning_page_state(root, mode="workspace_preview")
    ptrs_after = _pointer_snapshot(root)
    surfaces_ok = (
        proj.get("ok") is True
        and proj.get("policy_default_route") == "B"
        and page.get("ok") is True
        and ptrs_before == ptrs_after
    )
    checks["live_projection_and_planning_page_consistent"] = surfaces_ok
    if not surfaces_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            "surfaces",
            "Knowledge projection (policy_default_route='B') and Planning Page ok=True with untouched publish pointers",
            {
                "proj_ok": proj.get("ok"),
                "policy_default_route": proj.get("policy_default_route"),
                "page_ok": page.get("ok"),
                "pointers_unchanged": ptrs_before == ptrs_after,
            },
            POLICY_PATH,
        ))

    # 4. Legal non-Flow other_verification & non-self-done integration owner check on committed Plan/Binding
    _, plan_doc = _read_json(root, f"docs/planning/b-route/plans/{EXPECTED_PLAN_ID}/1.json")
    _, binding_doc = _read_json(root, f"docs/planning/b-route/bindings/{EXPECTED_PLAN_ID}/5.json")
    other_verif_reqs = [
        r for r in (plan_doc or {}).get("requirement_verification", [])
        if isinstance(r, dict) and r.get("disposition") == "other_verification"
    ]
    non_flow_ok = bool(other_verif_reqs) and bool((binding_doc or {}).get("other_verification_refs"))
    checks["legal_non_flow_other_verification_preserved"] = non_flow_ok
    if not non_flow_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            EXPECTED_PLAN_ID,
            "legal non-Flow other_verification requirements and binding other_verification_refs preserved",
            {"other_verif_reqs": len(other_verif_reqs)},
            f"docs/planning/b-route/bindings/{EXPECTED_PLAN_ID}/5.json",
        ))

    import _mvg_manifest as mvg_manifest
    _, m1_crit = _read_json(root, "docs/testing/mvg/m1-critical.json")
    dedicated_owners = mvg_manifest._dedicated_integration_owner_task_ids(m1_crit.get("flows") or [])
    blocking_ids = set((m1_crit.get("coverage") or {}).get("blocking_task_ids") or [])
    no_self_lock = not bool(dedicated_owners & blocking_ids)
    checks["dedicated_integration_owner_no_self_lock"] = no_self_lock
    if not no_self_lock:
        diagnostics.append(_diag(
            codec.ReasonCode.DIGEST_CYCLE,
            codec.Stage.CONTENT,
            "docs/testing/mvg/m1-critical.json",
            "no dedicated integration owner self-lock",
            sorted(dedicated_owners & blocking_ids),
            "docs/testing/mvg/m1-critical.json",
        ))

    if not run_isolated_probes:
        return {"ok": len(diagnostics) == 0, "checks": checks, "diagnostics": diagnostics}

    # 5. Isolated post-switch probes (zero writes to root):
    #    (a) New unmapped Task 999 rejected with route_required="B" across resolver, ch6 gate, recovery gate, and label N/A bypass attempt
    #    (b) B-origin task 134 with stripped binding/source rejected
    #    (c) Same-ID different-content & unknown post-edit conflict guards + idempotent repeat noop
    with tempfile.TemporaryDirectory(prefix="nr-b-post-switch-probes-") as td:
        tmp = Path(td) / "repo"
        tmp.mkdir()
        _materialize_isolated_governance_workspace(root, tmp)

        # (a) Add new unmapped Task 999 with fake N/A labels (must NOT fall back to A or bypass!)
        m_path = tmp / task_resolver.TRIPLET["master"]
        b_path = tmp / task_resolver.TRIPLET["back"]
        m_doc = codec.strict_json_loads(m_path.read_bytes())
        b_doc = codec.strict_json_loads(b_path.read_bytes())
        m_doc["master"]["tasks"].append({
            "id": 999,
            "title": "Unmapped Post-Switch Requirement Task",
            "description": "Synthetic new task without B governance.",
            "status": "pending",
            "priority": "medium",
            "dependencies": [],
            "labels": ["N/A", "mvg:N/A"],
        })
        b_doc.append({
            "id": "NG-0999",
            "taskmaster_id": 999,
            "title": "Unmapped Post-Switch Requirement Task",
            "status": "pending",
            "labels": ["N/A", "mvg:N/A"],
        })
        m_path.write_bytes(projection.serialized(m_doc))
        b_path.write_bytes(projection.serialized(b_doc))

        t999_origin = task_resolver.resolve_task_origin(tmp, 999, operation="run-single-task-chapter6")
        t999_gate = ch6_gate.evaluate_chapter6_gate(tmp, 999, operation="run-single-task-chapter6")
        t999_rec = ch6_recovery.evaluate_chapter6_recovery(
            tmp,
            999,
            operation="resume",
            recommendation_only=True,
            consumer="resume_task",
        )
        t999_page = planning_page.execute_planning_page_action(
            tmp,
            {
                "action": "chapter6",
                "sub_action": "gate",
                "mode": "workspace_preview",
                "task_id": 999,
                "recommendation_only": True,
            },
        )
        unmapped_rejected = (
            t999_origin.get("ok") is False
            and t999_origin.get("route") == "blocked"
            and t999_origin.get("route_required") == "B"
            and t999_gate.get("ok") is False
            and t999_gate.get("execution_allowed") is False
            and t999_rec.get("ok") is False
            and t999_page.get("ok") is False
        )
        checks["unmapped_new_task_999_rejected_all_entrypoints"] = unmapped_rejected
        checks["na_label_bypass_rejected"] = unmapped_rejected
        if not unmapped_rejected:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.BUNDLE,
                "task:999",
                "new unmapped task 999 (even with N/A labels) rejected with route_required='B' across all entrypoints",
                {
                    "origin": {"ok": t999_origin.get("ok"), "route": t999_origin.get("route"), "route_required": t999_origin.get("route_required")},
                    "gate_ok": t999_gate.get("ok"),
                    "recovery_ok": t999_rec.get("ok"),
                    "page_ok": t999_page.get("ok"),
                },
                POLICY_PATH,
            ))

        # (b) B-origin task 134 missing binding_refs/source_refs fails closed
        tmp_broken = Path(td) / "repo_broken_b"
        tmp_broken.mkdir()
        _materialize_isolated_governance_workspace(root, tmp_broken)
        orig_p = tmp_broken / ORIGINS_PATH
        orig_d = codec.strict_json_loads(orig_p.read_bytes())
        for row in orig_d["tasks"]:
            if row.get("task_id") == 134:
                row["binding_refs"] = []
                row["source_refs"] = []
        orig_p.write_bytes(projection.serialized(orig_d))
        t134_broken_origin = task_resolver.resolve_task_origin(tmp_broken, 134)
        t134_broken_gate = ch6_gate.evaluate_chapter6_gate(tmp_broken, 134, operation="run-single-task-chapter6")
        broken_b_rejected = (
            t134_broken_origin.get("ok") is False
            and t134_broken_origin.get("route") == "blocked"
            and t134_broken_gate.get("ok") is False
            and t134_broken_gate.get("execution_allowed") is False
        )
        checks["b_task_missing_binding_source_rejected"] = broken_b_rejected
        if not broken_b_rejected:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.BUNDLE,
                "task:134",
                "B-origin task missing binding/source rejected across resolver and Chapter 6 gate",
                {"origin_ok": t134_broken_origin.get("ok"), "gate_ok": t134_broken_gate.get("ok")},
                ORIGINS_PATH,
            ))

        # (d) Conflict guard: same operation_id with different content & unknown post-edit fail closed (requires local snapshot.json for bundle validation)
        if has_local_prot:
            tmp_conf = Path(td) / "repo_conflict"
            tmp_conf.mkdir()
            _materialize_isolated_governance_workspace(root, tmp_conf)
            _, cur_pol = _read_json(tmp_conf, POLICY_PATH)
            comp_cand_1 = build_candidate_policy(tmp_conf, current_policy_doc=cur_pol, target_default_route="A", a_write_allowed=True)
            comp_req_1 = build_switch_request(
                tmp_conf,
                operation_id="OP-b-route-switch-conflict-probe",
                action="compensate_policy_switch",
                candidate_policy=comp_cand_1,
                compensates=_relation_for_committed(tmp_conf, DEFAULT_OPERATION_ID),
            )
            prepare(tmp_conf, operation_id="OP-b-route-switch-conflict-probe", request=comp_req_1)
            comp_req_2 = deepcopy(comp_req_1)
            comp_req_2["compensates"]["effects_digest"] = "sha256:" + "4" * 64
            same_id_diff_blocked = False
            try:
                prepare(tmp_conf, operation_id="OP-b-route-switch-conflict-probe", request=comp_req_2)
            except codec.CodecError as err:
                same_id_diff_blocked = err.diagnostic.reason_code == codec.ReasonCode.CONFLICT

            # Unknown post-edit on policy.v1.json before reserve/apply fails closed
            pol_file = tmp_conf / POLICY_PATH
            pol_file.write_bytes(pol_file.read_bytes() + b"\n")
            unknown_post_edit_blocked = False
            try:
                reserve(tmp_conf, operation_id="OP-b-route-switch-conflict-probe")
            except codec.CodecError as err:
                unknown_post_edit_blocked = err.diagnostic.reason_code in (
                    codec.ReasonCode.INPUT_STALE,
                    codec.ReasonCode.CONFLICT,
                )

            checks["same_id_different_content_blocked"] = same_id_diff_blocked
            checks["unknown_post_edit_blocked"] = unknown_post_edit_blocked
            if not (same_id_diff_blocked and unknown_post_edit_blocked):
                diagnostics.append(_diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.BUNDLE,
                    "conflict_guards",
                    {"same_id_different_content_blocked": True, "unknown_post_edit_blocked": True},
                    {"same_id_different_content_blocked": same_id_diff_blocked, "unknown_post_edit_blocked": unknown_post_edit_blocked},
                    POLICY_PATH,
                ))
        else:
            checks["same_id_different_content_blocked"] = "clean_clone_deferred_missing_local_logs"
            checks["unknown_post_edit_blocked"] = "clean_clone_deferred_missing_local_logs"

    return {
        "ok": len(diagnostics) == 0,
        "checks": checks,
        "diagnostics": diagnostics,
    }


def _verify_docs_and_skills_sync(root: Path) -> dict[str, Any]:
    """AC-6: Verify AGENTS.md, owning doc, and 8 governed Skills accurately reflect Story 5.8 switch."""
    diagnostics: list[dict[str, Any]] = []
    agents_raw = _read_bytes(root, "AGENTS.md")
    owning_raw = _read_bytes(root, OWNING_DOC_PATH, optional=True)
    assert agents_raw is not None
    agents_text = agents_raw.decode("utf-8-sig")
    owning_text = owning_raw.decode("utf-8-sig") if owning_raw is not None else ""

    agents_ok = (
        "b-route-default-switch.md" in agents_text
        and "OP-b-route-default-switch-58" in agents_text
        and "a_write_compatibility_retired=false" in agents_text
    )
    if not agents_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.CONTENT,
            "AGENTS.md",
            "AGENTS.md references Story 5.8 default-B switch (OP-b-route-default-switch-58, b-route-default-switch.md, a_write_compatibility_retired=false)",
            "missing_story_5_8_sync",
            "AGENTS.md",
        ))

    owning_ok = (
        bool(owning_text)
        and "b-route-default-switch-verify" in owning_text
        and "OP-b-route-default-switch-58" in owning_text
        and "a_write_compatibility_retired=false" in owning_text
        and all(sec in owning_text for sec in ("input_contract", "output_contract", "identity_preservation", "recovery_procedure"))
    )
    if not owning_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.CONTENT,
            OWNING_DOC_PATH,
            "owning doc with contract/recovery sections and Story 5.8 switch boundaries",
            "missing_or_incomplete",
            OWNING_DOC_PATH,
        ))

    skill_issues: list[dict[str, Any]] = []
    for skill_rel in alignment.GOVERNED_SKILLS:
        sraw = _read_bytes(root, skill_rel, optional=True)
        if sraw is None:
            skill_issues.append({"skill": skill_rel, "reason": "missing"})
            continue
        stext = sraw.decode("utf-8-sig")
        req_tokens = alignment.PER_SKILL_REQUIRED_TOKENS.get(skill_rel, ())
        missing_req = [tok for tok in req_tokens if tok not in stext]
        has_58 = "Story 5.8" in stext or "OP-b-route-default-switch-58" in stext
        claims_a_retired = "a_write_compatibility_retired=true" in stext.lower()
        if missing_req or not has_58 or claims_a_retired:
            skill_issues.append({
                "skill": skill_rel,
                "missing_required_tokens": missing_req,
                "has_story_5_8_sync": has_58,
                "claims_a_retired": claims_a_retired,
            })

    if skill_issues:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "governed_skills",
            "all 8 governed Skills preserve required tokens, reflect Story 5.8 default-B switch, and never claim A is retired",
            skill_issues,
            ".agents/skills",
        ))

    return {
        "ok": len(diagnostics) == 0,
        "agents_md_synced": agents_ok,
        "owning_doc_synced": owning_ok,
        "skills_checked_count": len(alignment.GOVERNED_SKILLS),
        "skill_issues": skill_issues,
        "diagnostics": diagnostics,
    }


def verify_default_switch(
    root: Path | str,
    *,
    record_path: str = SWITCH_RECORD_PATH,
    run_isolated_probes: bool = True,
) -> dict[str, Any]:
    """Read-only Story 5.8 default-B switch verifier (clean-clone safe, zero live mutation)."""
    root_path = observability._validate_root(root)
    diagnostics: list[dict[str, Any]] = []
    before_gov = _governance_snapshot(root_path)

    # 1. Verify committed policy.v1.json, OP-b-route-default-switch-58.json, catalog.v1.json, and default-switch-record.v1.json
    pol_raw, pol_doc = _read_json(root_path, POLICY_PATH, optional=True)
    orig_raw, orig_doc = _read_json(root_path, ORIGINS_PATH, optional=True)
    cat_raw, cat_doc = _read_json(root_path, CATALOG_PATH, optional=True)
    commit_raw, commit_doc = _read_json(root_path, SWITCH_COMMIT_PATH, optional=True)
    rec_raw, rec_doc = _read_json(root_path, record_path, optional=True)

    formal_chain_ok = True
    if pol_raw is None or orig_raw is None or cat_raw is None or commit_raw is None:
        formal_chain_ok = False
        diagnostics.append(_diag(
            codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            codec.Stage.BUNDLE,
            DEFAULT_OPERATION_ID,
            "committed policy.v1.json, task-origins.v1.json, catalog.v1.json, and OP-b-route-default-switch-58.json",
            {
                "policy": pol_raw is not None,
                "origins": orig_raw is not None,
                "catalog": cat_raw is not None,
                "commit_receipt": commit_raw is not None,
            },
            SWITCH_COMMIT_PATH,
        ))
    else:
        for rel, raw in (
            (POLICY_PATH, pol_raw),
            (ORIGINS_PATH, orig_raw),
            (CATALOG_PATH, cat_raw),
            (SWITCH_COMMIT_PATH, commit_raw),
        ):
            vr = records.validate_record(raw, path=rel)
            if not vr.ok:
                formal_chain_ok = False
                diagnostics.append(vr.diagnostic.to_dict())

        sb = (pol_doc or {}).get("switch_boundary") if isinstance(pol_doc, dict) else {}
        pol_dg = codec.raw_digest(pol_raw)
        commit_dg = codec.raw_digest(commit_raw)
        pref = (cat_doc or {}).get("policy_ref") if isinstance(cat_doc, dict) else {}
        head_match = any(
            isinstance(sh, dict)
            and sh.get("scope_id") == TARGET_SCOPE
            and isinstance(sh.get("receipt_ref"), dict)
            and sh["receipt_ref"].get("path") == SWITCH_COMMIT_PATH
            and sh["receipt_ref"].get("digest") == commit_dg
            for sh in ((cat_doc or {}).get("scope_heads") or [])
        )
        commit_targets_policy = any(
            isinstance(t, dict)
            and t.get("path") == POLICY_PATH
            and t.get("after_digest") == pol_dg
            for t in ((commit_doc or {}).get("targets") or [])
        )
        if not (
            type((pol_doc or {}).get("policy_revision")) is int
            and pol_doc["policy_revision"] >= 2
            and sb.get("default_route") == "B"
            and sb.get("a_write_allowed") is True
            and list(sb.get("allowed_a_operations") or []) == list(ALLOWED_A_OPERATIONS)
            and (commit_doc or {}).get("operation_id") == DEFAULT_OPERATION_ID
            and commit_targets_policy
            and pref.get("digest") == pol_dg
            and head_match
        ):
            formal_chain_ok = False
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.BUNDLE,
                DEFAULT_OPERATION_ID,
                "governed policy_revision >= 2 with default_route='B', a_write_allowed=True, matching OP-b-route-default-switch-58.json and catalog policy:default head",
                {
                    "policy_revision": None if not isinstance(pol_doc, dict) else pol_doc.get("policy_revision"),
                    "default_route": sb.get("default_route"),
                    "a_write_allowed": sb.get("a_write_allowed"),
                    "commit_targets_policy": commit_targets_policy,
                    "policy_ref_matches": pref.get("digest") == pol_dg,
                    "policy_default_head_matches": head_match,
                },
                CATALOG_PATH,
            ))

    # Verify versioned minimal switch record
    record_ok = False
    if rec_raw is None or not isinstance(rec_doc, dict):
        diagnostics.append(_diag(
            codec.ReasonCode.FILE_NOT_FOUND,
            codec.Stage.PATH,
            record_path,
            "committed versioned default-switch-record.v1.json",
            None,
            record_path,
        ))
    else:
        ev_raw = _read_bytes(root_path, REWARD_DUAL_PATH_EVIDENCE_PATH, optional=True)
        expected_binding = (
            compute_rehearsal_binding_digest(
                pol_doc,
                target_scope=TARGET_SCOPE,
                contract_version=CONTRACT_VERSION,
            )
            if isinstance(pol_doc, dict)
            else None
        )
        reh_sec = rec_doc.get("rehearsal") if isinstance(rec_doc.get("rehearsal"), dict) else {}
        reh_log_rel = reh_sec.get("rehearsal_log_path")
        reh_log_dg = reh_sec.get("rehearsal_log_raw_digest")
        reh_log_ok = (
            type(reh_log_rel) is str
            and bool(reh_log_rel)
            and type(reh_log_dg) is str
            and reh_log_dg.startswith("sha256:")
        )
        if reh_log_ok:
            reh_log_raw = _read_bytes(root_path, reh_log_rel, optional=True)
            if reh_log_raw is not None:
                reh_log_doc = codec.strict_json_loads(reh_log_raw)
                reh_log_ok = (
                    codec.raw_digest(reh_log_raw) == reh_log_dg
                    and isinstance(reh_log_doc, dict)
                    and reh_log_doc.get("ok") is True
                    and reh_log_doc.get("rehearsal_binding_digest") == expected_binding
                )
            elif isinstance(commit_doc, dict):
                commit_reh_path, commit_reh_dg = _extract_rehearsal_ref_from_commit(commit_doc)
                if commit_reh_path is not None:
                    reh_log_ok = commit_reh_path == reh_log_rel and commit_reh_dg == reh_log_dg
        orig_preserved = sorted(
            r["task_id"]
            for r in ((orig_doc or {}).get("tasks") or [])
            if isinstance(r, dict) and type(r.get("task_id")) is int
        )
        record_ok = (
            rec_doc.get("schema_version") == SWITCH_RECORD_SCHEMA
            and rec_doc.get("operation_id") == DEFAULT_OPERATION_ID
            and rec_doc.get("target_scope") == TARGET_SCOPE
            and rec_doc.get("contract_version") == CONTRACT_VERSION
            and pol_raw is not None
            and (rec_doc.get("policy") or {}).get("raw_digest") == codec.raw_digest(pol_raw)
            and commit_raw is not None
            and (rec_doc.get("commit_receipt") or {}).get("raw_digest") == codec.raw_digest(commit_raw)
            and cat_raw is not None
            and (rec_doc.get("catalog") or {}).get("raw_digest") == codec.raw_digest(cat_raw)
            and orig_raw is not None
            and (rec_doc.get("origins") or {}).get("raw_digest") == codec.raw_digest(orig_raw)
            and (rec_doc.get("origins") or {}).get("preserved_b_task_ids") == orig_preserved
            and ev_raw is not None
            and (rec_doc.get("prerequisites") or {}).get("story_5_7_reward_dual_path_evidence_digest") == codec.raw_digest(ev_raw)
            and expected_binding is not None
            and reh_sec.get("rehearsal_binding_digest") == expected_binding
            and reh_log_ok
            and (rec_doc.get("invariants") or {}).get("default_b_enabled") is True
            and (rec_doc.get("invariants") or {}).get("a_write_compatibility_retired") is False
            and (rec_doc.get("invariants") or {}).get("whole_game_accepted") is False
        )
        if not record_ok:
            diagnostics.append(_diag(
                codec.ReasonCode.DIGEST_MISMATCH,
                codec.Stage.CONTENT,
                record_path,
                "default-switch-record.v1.json digests, rehearsal binding/log, and invariants match committed policy/commit/catalog/origins/evidence",
                rec_doc.get("invariants"),
                record_path,
            ))

    # 2. Story 4.9 consumer alignment & Story 5.7 dual-path evidence re-verification
    align_report = alignment.audit_b_route_consumer_alignment(root_path, probe_temp_contracts=True)
    align_pre = align_report.get("pre_switch_coverage_report") or {}
    align_post_switch_ok = (
        align_report.get("ok") is True
        and align_report.get("default_b_enabled") is True
        and align_report.get("a_write_compatibility_retired") is False
        and align_pre.get("switch_blocked") is False
        and align_pre.get("a_exit_blocked") is True
        and align_pre.get("epic5_remaining_gates") == ["independent_a_exit_gate_and_revocation"]
    )
    if not align_post_switch_ok:
        for d in align_report.get("diagnostics") or []:
            diagnostics.append(d)
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            "story_4_9_post_switch_alignment",
            {
                "ok": True,
                "default_b_enabled": True,
                "a_write_compatibility_retired": False,
                "switch_blocked": False,
                "a_exit_blocked": True,
                "epic5_remaining_gates": ["independent_a_exit_gate_and_revocation"],
            },
            {
                "ok": align_report.get("ok"),
                "default_b_enabled": align_report.get("default_b_enabled"),
                "a_write_compatibility_retired": align_report.get("a_write_compatibility_retired"),
                "switch_blocked": align_pre.get("switch_blocked"),
                "a_exit_blocked": align_pre.get("a_exit_blocked"),
                "epic5_remaining_gates": align_pre.get("epic5_remaining_gates"),
            },
            "docs/workflows/b-route-consumer-alignment.md",
        ))

    dual_report = dual_path.verify_reward_dual_path_evidence(root_path)
    dual_post_switch_ok = (
        dual_report.get("ok") is True
        and dual_report.get("default_b_enabled") is True
        and dual_report.get("a_write_compatibility_retired") is False
        and dual_report.get("protocol_fixture_only") is False
    )
    if not dual_post_switch_ok:
        for d in dual_report.get("diagnostics") or []:
            diagnostics.append(d)
        if not dual_report.get("diagnostics"):
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.BUNDLE,
                "story_5_7_post_switch_dual_path",
                {"ok": True, "default_b_enabled": True},
                {"ok": dual_report.get("ok"), "default_b_enabled": dual_report.get("default_b_enabled")},
                REWARD_DUAL_PATH_EVIDENCE_PATH,
            ))

    # 3. AC-2 frozen-A & B-origin boundary
    boundary = verify_frozen_a_and_b_origin_boundary(root_path)
    diagnostics.extend(boundary["diagnostics"])

    # 4. AC-3 isolated compensation probe (proves post-switch policy can be compensated cleanly without downgrading B tasks)
    has_local_prot = (root_path / "logs/ci/2026-11-26/b-route-protection/reward-52-prot/snapshot.json").is_file()
    rehearsal_probe: dict[str, Any] = {"ok": True, "executed": False}
    if run_isolated_probes and formal_chain_ok and has_local_prot:
        rehearsal_probe = _run_post_switch_compensation_probe(root_path)
        diagnostics.extend(rehearsal_probe["diagnostics"])
    elif run_isolated_probes and formal_chain_ok and not has_local_prot:
        rehearsal_probe = {"ok": True, "executed": False, "status": "clean_clone_deferred_missing_local_logs"}

    # 5. AC-5 post-switch enforcement probes
    enforcement = _verify_post_switch_enforcement_probes(root_path, run_isolated_probes=run_isolated_probes)
    diagnostics.extend(enforcement["diagnostics"])

    # 6. AC-6 docs & Skills sync
    docs_sync = _verify_docs_and_skills_sync(root_path)
    diagnostics.extend(docs_sync["diagnostics"])

    # 7. Verify zero mutation on live repo
    after_gov = _governance_snapshot(root_path)
    zero_mutation = before_gov == after_gov
    if not zero_mutation:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.BUNDLE,
            "read_only_verifier",
            "zero mutation to repository files during verification",
            "mutation_detected",
            CATALOG_PATH,
        ))

    ok = (
        len(diagnostics) == 0
        and formal_chain_ok
        and record_ok
        and align_post_switch_ok
        and dual_post_switch_ok
        and boundary["ok"]
        and rehearsal_probe["ok"]
        and enforcement["ok"]
        and docs_sync["ok"]
        and zero_mutation
    )
    default_b_enabled = bool(formal_chain_ok and align_post_switch_ok and dual_post_switch_ok)
    invariants = {
        "default_b_enabled": default_b_enabled,
        "a_exit_blocked": True,
        **STATIC_INVARIANTS,
    }
    return {
        "schema_version": VERIFY_REPORT_SCHEMA,
        "ok": ok,
        "status": "passed" if ok else "blocked",
        "reason_code": "ok" if ok else (diagnostics[0]["reason_code"] if diagnostics else codec.ReasonCode.CONFLICT.value),
        "operation_id": DEFAULT_OPERATION_ID,
        "formal_chain_ok": formal_chain_ok,
        "switch_record_ok": record_ok,
        "consumer_alignment_post_switch_ok": align_post_switch_ok,
        "reward_dual_path_post_switch_ok": dual_post_switch_ok,
        "frozen_a_and_b_origin_boundary": boundary,
        "post_switch_compensation_probe": rehearsal_probe,
        "post_switch_enforcement": enforcement,
        "docs_and_skills_sync": docs_sync,
        "diagnostics": diagnostics,
        **invariants,
        "invariants": invariants,
    }


def _run_post_switch_compensation_probe(root: Path) -> dict[str, Any]:
    """Verify in an isolated temp copy that a committed default-B policy compensates cleanly preserving post-edits/status/B origins."""
    diagnostics: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="nr-b-post-switch-comp-") as td:
        iso = Path(td) / "workspace"
        iso.mkdir()
        _materialize_isolated_governance_workspace(root, iso)

        # Simulate a post-switch Task status progress + human edit
        m_path = iso / task_resolver.TRIPLET["master"]
        m_doc = codec.strict_json_loads(m_path.read_bytes())
        for row in m_doc["master"]["tasks"]:
            if row.get("id") == 84:
                row["status"] = "in-progress"
                break
        m_bytes = projection.serialized(m_doc)
        m_path.write_bytes(m_bytes)
        m_dg = codec.raw_digest(m_bytes)

        note = iso / "docs/workflows/post-switch-human-edit.md"
        note_bytes = b"# Human post-edit\n"
        note.write_bytes(note_bytes)
        note_dg = codec.raw_digest(note_bytes)

        _, cur_pol = _read_json(iso, POLICY_PATH)
        comp_cand = build_candidate_policy(iso, current_policy_doc=cur_pol, target_default_route="A", a_write_allowed=True)
        comp_id = "OP-b-route-default-switch-58-comp-verify"
        comp_req = build_switch_request(
            iso,
            operation_id=comp_id,
            action="compensate_policy_switch",
            candidate_policy=comp_cand,
            compensates=_relation_for_committed(iso, DEFAULT_OPERATION_ID),
        )
        lc = _execute_commit_lifecycle(iso, comp_id, comp_req)
        _, after_pol = _read_json(iso, POLICY_PATH)
        _, after_orig = _read_json(iso, ORIGINS_PATH)
        r134 = task_resolver.resolve_task_origin(iso, 134)
        r135 = task_resolver.resolve_task_origin(iso, 135)
        ok = (
            lc["publish"]["published"] is True
            and after_pol["policy_revision"] == cur_pol["policy_revision"] + 1
            and after_pol["switch_boundary"]["default_route"] == "A"
            and after_pol["switch_boundary"]["a_write_allowed"] is True
            and codec.raw_digest(m_path.read_bytes()) == m_dg
            and codec.raw_digest(note.read_bytes()) == note_dg
            and sorted(r["task_id"] for r in after_orig["tasks"]) == list(EXPECTED_B_TASK_IDS)
            and r134.get("ok") is True and r134.get("route") == "B"
            and r135.get("ok") is True and r135.get("route") == "B"
        )
        if not ok:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.BUNDLE,
                comp_id,
                "post-switch compensation preserves post-edits, Task status, and B-origin tasks 134/135",
                {"policy_revision": after_pol.get("policy_revision"), "r134": r134.get("route"), "r135": r135.get("route")},
                POLICY_PATH,
            ))
        return {
            "ok": ok,
            "executed": True,
            "compensated_policy_revision": after_pol.get("policy_revision"),
            "post_edit_preserved": codec.raw_digest(note.read_bytes()) == note_dg,
            "task_status_preserved": codec.raw_digest(m_path.read_bytes()) == m_dg,
            "b_origins_preserved": r134.get("route") == "B" and r135.get("route") == "B",
            "diagnostics": diagnostics,
        }


def validate_rehearsal_log_path(
    root: Path | str,
    log_rel: Any,
    *,
    require_non_existing: bool = True,
) -> tuple[Path, str, Path]:
    """Validate optional --rehearsal-log path strictly under non-reserved logs/**/*.json."""
    target, cleaned, root_path = observability.validate_reserved_log_write_path(
        root, log_rel, suffix=".json", field="rehearsal_log",
    )
    if alignment._is_alignment_reserved_report_path(cleaned):
        _fail(
            codec.ReasonCode.UNSAFE_PATH,
            "non-reserved logs/**/*.json path",
            cleaned,
            resume_ref=cleaned,
            stage=codec.Stage.PATH,
        )
    observability._check_ancestors_no_reparse(root_path, target)
    if os.path.lexists(target):
        inventory.no_reparse(target)
        if require_non_existing:
            _fail(
                codec.ReasonCode.CONFLICT,
                "non-existing rehearsal_log path (no overwrite)",
                cleaned,
                resume_ref=cleaned,
                stage=codec.Stage.TARGET,
            )
    return target, cleaned, root_path


def validate_switch_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate optional --report path strictly under non-reserved logs/**/*.json without overwrite."""
    return alignment.validate_alignment_report_path(root, report_rel)


def write_switch_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Write optional --report strictly under non-reserved logs/**/*.json without overwrite."""
    return alignment.write_alignment_report(root, report_rel, payload)
